#!/usr/bin/env python3
import http.server
import json
import os
import pwd
import socket
import struct
import time
from pathlib import Path

CLK_TCK = os.sysconf(os.sysconf_names["SC_CLK_TCK"])
PAGE_SIZE = os.sysconf(os.sysconf_names["SC_PAGE_SIZE"])
UID_SELF = os.getuid()
CPU_COUNT = os.cpu_count() or 1

def read_text(path, default=""):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return default

def get_cpu_model():
    for line in read_text("/proc/cpuinfo").splitlines():
        if line.startswith("model name"):
            return line.split(":", 1)[1].strip()
    return "Linux CPU"

CPU_MODEL = get_cpu_model()

class Sampler:
    def __init__(self):
        self.prev_cpu = None
        self.prev_net = None
        self.prev_disk = None
        self.prev_proc_ticks = {}
        self.prev_proc_time = time.monotonic()
        self.last_temp_scan = 0
        self.cached_temp = None
        self.cached_fan = None

    def _read_cpu_times(self):
        out = {}
        for line in read_text("/proc/stat").splitlines():
            if line.startswith("cpu"):
                parts = line.split()
                vals = [int(x) for x in parts[1:8]]
                total = sum(vals)
                idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
                out[parts[0]] = (total, idle)
            else:
                break
        return out

    def _read_net_bytes(self):
        rx = tx = 0
        for line in read_text("/proc/net/dev").splitlines()[2:]:
            if ":" not in line:
                continue
            iface, rest = line.split(":", 1)
            iface = iface.strip()
            if iface == "lo":
                continue
            cols = rest.split()
            rx += int(cols[0])
            tx += int(cols[8])
        return rx, tx

    def _read_disk_sectors(self):
        rd = wr = 0
        disks = []
        block_devs = set()
        try:
            for name in os.listdir("/sys/block"):
                if os.path.exists(f"/sys/block/{name}/device"):
                    block_devs.add(name)
        except OSError:
            pass

        for line in read_text("/proc/diskstats").splitlines():
            parts = line.split()
            if len(parts) < 14:
                continue
            name = parts[2]
            if name not in block_devs:
                continue
            r_sec = int(parts[5])
            w_sec = int(parts[9])
            rd += r_sec * 512
            wr += w_sec * 512
            model = read_text(f"/sys/block/{name}/device/model").strip() or name
            size_sec = int(read_text(f"/sys/block/{name}/size", "0").strip() or 0)
            rota = read_text(f"/sys/block/{name}/queue/rotational", "0").strip() == "1"
            disks.append({
                "name": name,
                "model": model,
                "size": size_sec * 512,
                "rota": rota,
                "sensor": None,
                "temp": None,
                "tempT": None,
                "tempMax": None,
                "tempCrit": None,
                "tempIdle": False,
                "awake": True,
                "read": 0,
                "write": 0,
            })
        return rd, wr, disks

    def _read_hwmon(self):
        now = time.monotonic()
        if now - self.last_temp_scan < 2.0:
            return self.cached_temp, self.cached_fan
        self.last_temp_scan = now
        temp = None
        fan = None
        try:
            for hw in os.listdir("/sys/class/hwmon"):
                base = f"/sys/class/hwmon/{hw}"
                chip = read_text(f"{base}/name").strip()
                if temp is None and chip in ("coretemp", "k10temp", "zenpower", "acpitz"):
                    val = read_text(f"{base}/temp1_input").strip()
                    if val.isdigit():
                        temp = int(val) / 1000.0
                if fan is None:
                    fval = read_text(f"{base}/fan1_input").strip()
                    if fval.isdigit() and int(fval) > 0:
                        fan = int(fval)
        except OSError:
            pass
        self.cached_temp, self.cached_fan = temp, fan
        return temp, fan

    def sample(self):
        now_m = time.monotonic()
        now_ms = int(time.time() * 1000)

        # CPU
        cur_cpu = self._read_cpu_times()
        cpu_total = 0.0
        cores = [0.0] * CPU_COUNT
        if self.prev_cpu:
            dt = max(1e-6, now_m - self.prev_cpu[0])
            prev_map = self.prev_cpu[1]
            if "cpu" in cur_cpu and "cpu" in prev_map:
                d_tot = max(1, cur_cpu["cpu"][0] - prev_map["cpu"][0])
                d_idl = max(0, cur_cpu["cpu"][1] - prev_map["cpu"][1])
                cpu_total = max(0.0, min(1.0, 1.0 - (d_idl / d_tot)))
            for i in range(CPU_COUNT):
                k = f"cpu{i}"
                if k in cur_cpu and k in prev_map:
                    d_tot = max(1, cur_cpu[k][0] - prev_map[k][0])
                    d_idl = max(0, cur_cpu[k][1] - prev_map[k][1])
                    cores[i] = max(0.0, min(1.0, 1.0 - (d_idl / d_tot)))
        self.prev_cpu = (now_m, cur_cpu)

        # Memory
        meminfo = {}
        for line in read_text("/proc/meminfo").splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meminfo[k] = int(v.strip().split()[0]) * 1024
        m_tot = meminfo.get("MemTotal", 0)
        m_avail = meminfo.get("MemAvailable", meminfo.get("MemFree", 0))
        m_cache = meminfo.get("Cached", 0) + meminfo.get("Buffers", 0) + meminfo.get("SReclaimable", 0)
        m_used = max(0, m_tot - m_avail)
        s_tot = meminfo.get("SwapTotal", 0)
        s_used = max(0, s_tot - meminfo.get("SwapFree", 0))

        # Network
        rx_b, tx_b = self._read_net_bytes()
        rx_rate = tx_rate = 0.0
        if self.prev_net:
            dt = max(0.05, now_m - self.prev_net[0])
            rx_rate = max(0.0, (rx_b - self.prev_net[1]) / dt)
            tx_rate = max(0.0, (tx_b - self.prev_net[2]) / dt)
        self.prev_net = (now_m, rx_b, tx_b)

        # Disk
        rd_b, wr_b, disks = self._read_disk_sectors()
        rd_rate = wr_rate = 0.0
        if self.prev_disk:
            dt = max(0.05, now_m - self.prev_disk[0])
            rd_rate = max(0.0, (rd_b - self.prev_disk[1]) / dt)
            wr_rate = max(0.0, (wr_b - self.prev_disk[2]) / dt)
        self.prev_disk = (now_m, rd_b, wr_b)

        # Load & Tasks
        load_parts = read_text("/proc/loadavg").split()
        load = [float(load_parts[0]), float(load_parts[1]), float(load_parts[2])] if len(load_parts) >= 3 else [0.0, 0.0, 0.0]
        tasks_pair = load_parts[3].split("/") if len(load_parts) >= 4 and "/" in load_parts[3] else ["0", "0"]
        tasks = {"running": int(tasks_pair[0]), "total": int(tasks_pair[1])}

        temp, fan = self._read_hwmon()

        return {
            "t": now_ms,
            "cpu": cpu_total,
            "cores": cores,
            "mem": {"total": m_tot, "used": m_used, "cache": m_cache, "swapTotal": s_tot, "swapUsed": s_used},
            "net": {"rx": rx_rate, "tx": tx_rate, "ifaces": []},
            "disk": {"read": rd_rate, "write": wr_rate, "disks": disks},
            "load": load,
            "tasks": tasks,
            "temp": temp,
            "fan": fan,
            "volt": None,
        }

    def processes(self):
        now_m = time.monotonic()
        dt = max(0.1, now_m - self.prev_proc_time)
        self.prev_proc_time = now_m
        new_ticks = {}
        plist = []
        user_cache = {}

        for entry in os.scandir("/proc"):
            if not entry.name.isdigit():
                continue
            pid = int(entry.name)
            try:
                st_info = entry.stat()
                uid = st_info.st_uid
                stat_txt = read_text(f"/proc/{pid}/stat")
                rparen = stat_txt.rfind(")")
                if rparen == -1:
                    continue
                name = stat_txt[stat_txt.find("(") + 1 : rparen]
                fields = stat_txt[rparen + 2 :].split()
                state = fields[0]
                ppid = int(fields[1])
                utime = int(fields[11])
                stime = int(fields[12])
                threads = int(fields[17])
                starttime = int(fields[19])
                rss_pages = int(fields[21])

                tot_ticks = utime + stime
                key = (pid, starttime)
                new_ticks[key] = tot_ticks
                prev_t = self.prev_proc_ticks.get(key)
                cpu_pct = ((tot_ticks - prev_t) / CLK_TCK / dt * 100.0) if prev_t is not None else 0.0

                cmd = read_text(f"/proc/{pid}/cmdline").replace("\x00", " ").strip() or name
                try:
                    exe = os.readlink(f"/proc/{pid}/exe")
                except OSError:
                    exe = ""

                if uid not in user_cache:
                    try:
                        user_cache[uid] = pwd.getpwuid(uid).pw_name
                    except KeyError:
                        user_cache[uid] = str(uid)

                prot = "init" if pid == 1 else ("kernel" if ppid == 2 or pid == 2 else None)
                plist.append({
                    "pid": pid,
                    "ppid": ppid,
                    "uid": uid,
                    "user": user_cache[uid],
                    "name": name,
                    "cmd": cmd,
                    "exe": exe,
                    "state": state,
                    "threads": threads,
                    "cpu": round(max(0.0, cpu_pct), 2),
                    "rss": rss_pages * PAGE_SIZE,
                    "start": starttime,
                    "st": starttime,
                    "self": uid == UID_SELF,
                    "prot": prot,
                    "app": name,
                    "appName": name,
                    "appIcon": None,
                })
            except OSError:
                continue

        self.prev_proc_ticks = new_ticks
        return {"t": int(time.time() * 1000), "total": len(plist), "hz": CLK_TCK, "list": plist}

    def connections(self):
        conns = []
        cid = 1
        for proto, fam, path in [("tcp", 4, "/proc/net/tcp"), ("tcp", 6, "/proc/net/tcp6"), ("udp", 4, "/proc/net/udp"), ("udp", 6, "/proc/net/udp6")]:
            for line in read_text(path).splitlines()[1:]:
                parts = line.split()
                if len(parts) < 10:
                    continue
                l_hex, r_hex = parts[1], parts[2]
                st_hex = parts[3]
                l_ip_h, l_port_h = l_hex.split(":")
                r_ip_h, r_port_h = r_hex.split(":")
                lport = int(l_port_h, 16)
                rport = int(r_port_h, 16)
                if fam == 4:
                    local = socket.inet_ntoa(struct.pack("<I", int(l_ip_h, 16)))
                    remote = socket.inet_ntoa(struct.pack("<I", int(r_ip_h, 16)))
                else:
                    local = "::"
                    remote = "::"
                is_listen = (proto == "tcp" and st_hex == "0A") or (proto == "udp" and rport == 0)
                scope = "local" if remote.startswith("127.") or remote in ("0.0.0.0", "::") else ("lan" if remote.startswith(("10.", "192.168.", "172.")) else "internet")
                conns.append({
                    "id": cid,
                    "proto": proto,
                    "fam": fam,
                    "state": st_hex,
                    "dir": "listen" if is_listen else "out",
                    "local": local,
                    "lport": lport,
                    "remote": remote,
                    "rport": rport,
                    "scope": scope,
                    "cc": "IN" if scope == "internet" else "",
                    "pid": 0,
                    "self": True,
                    "name": "system",
                    "exe": "",
                    "sent": 0,
                    "recv": 0,
                    "app": "lordos",
                    "appName": "System",
                    "appIcon": None,
                })
                cid += 1
        return {"t": int(time.time() * 1000), "ok": True, "others": 0, "list": conns}

SAMPLER = Sampler()

class Handler(http.server.BaseHTTPRequestHandler):
    def _send_json(self, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/info"):
            self._send_json({
                "cpuModel": CPU_MODEL,
                "cores": CPU_COUNT,
                "geo": False,
                "tick": CLK_TCK,
                "home": {"zone": "Asia/Kolkata", "cc": "IN", "lat": 25.5941, "lon": 85.1376},
            })
        elif self.path.startswith("/sample"):
            self._send_json(SAMPLER.sample())
        elif self.path.startswith("/processes"):
            self._send_json(SAMPLER.processes())
        elif self.path.startswith("/connections"):
            self._send_json(SAMPLER.connections())
        else:
            self._send_json({"ok": True})

    def log_message(self, format, *args):
        pass

if __name__ == "__main__":
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8081), Handler)
    print("Telemetry daemon listening on http://127.0.0.1:8081")
    srv.serve_forever()
