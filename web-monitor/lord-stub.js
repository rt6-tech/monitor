export const elMap = new Map();
let nextId = 1;
export const allocId = () => nextId++;
export const getDomElement = (id) => elMap.get(id);

const API = 'http://127.0.0.1:8081';

const state = {
  info: { cpuModel: 'Connecting to Archcraft telemetry...', cores: navigator.hardwareConcurrency || 4, geo: false, tick: 100, home: { zone: 'Asia/Kolkata', cc: 'IN', lat: 25.5941, lon: 85.1376 } },
  sample: {
    t: Date.now(),
    cpu: 0,
    cores: Array(navigator.hardwareConcurrency || 4).fill(0),
    mem: { total: 0, used: 0, cache: 0, swapTotal: 0, swapUsed: 0 },
    net: { rx: 0, tx: 0, ifaces: [] },
    disk: { read: 0, write: 0, disks: [] },
    load: [0, 0, 0],
    tasks: { total: 0, running: 0 },
    temp: null,
    fan: null,
    volt: null,
  },
  processes: { t: Date.now(), total: 0, hz: 100, list: [] },
  connections: { t: Date.now(), ok: true, others: 0, list: [] },
  wantProcs: false,
  wantConns: false,
};

let inflightSample = false;
let inflightSlow = false;

async function pollFast() {
  if (inflightSample) return;
  inflightSample = true;
  try {
    const r = await fetch(`${API}/sample`);
    if (r.ok) state.sample = await r.json();
  } catch (e) { /* daemon offline */ }
  finally { inflightSample = false; }
}

async function pollSlow() {
  if (inflightSlow) return;
  inflightSlow = true;
  try {
    if (state.wantProcs) {
      const r = await fetch(`${API}/processes`);
      if (r.ok) state.processes = await r.json();
    }
    if (state.wantConns) {
      const r = await fetch(`${API}/connections`);
      if (r.ok) state.connections = await r.json();
    }
  } catch (e) { /* daemon offline */ }
  finally { inflightSlow = false; }
}

fetch(`${API}/info`).then((r) => r.ok && r.json()).then((d) => { if (d) state.info = d; }).catch(() => {});
setInterval(pollFast, 250);
setInterval(pollSlow, 1000);

function makeDeepStub(path = 'lord') {
  const fn = function () { return makeDeepStub(`${path}()`); };
  return new Proxy(fn, {
    get(target, prop) {
      if (prop === Symbol.toPrimitive) return () => '';
      if (prop === Symbol.iterator) return function* () {};
      if (prop === 'toString' || prop === 'valueOf') return () => '';
      if (prop === 'length') return 0;
      if (prop === 'then') return undefined;
      return makeDeepStub(`${path}.${String(prop)}`);
    },
    apply() { return makeDeepStub(`${path}()`); },
  });
}

const baseLord = {
  version: '0.8.9-web',
  now: () => performance.now(),
  screen: { width: window.innerWidth || 1280, height: window.innerHeight || 800 },
  getLayout: (id) => {
    const el = getDomElement(id);
    if (!el) return [0, 0, 800, 600];
    const r = el.getBoundingClientRect();
    return [r.left, r.top, r.width, r.height];
  },
  setStyle: (id, key, val) => {
    const el = getDomElement(id);
    if (el) el.style[key] = val;
  },
  measureText: (str, size = 13) => (str ? String(str).length * (size * 0.56) : 0),
  clipboard: { get: () => '', set: () => {} },
  prefs: { get: () => null, set: () => {} },
  keyboard: {
    current: () => ({ xkb: 'us', layout: 'us', variant: '', model: 'pc105', options: '' }),
    list: () => [{ xkb: 'us', layout: 'us', name: 'English (US)' }],
    layouts: () => ['us'],
    set: () => {},
  },
  sys: { home: () => '/home/liveuser', user: () => 'liveuser', hostname: () => 'archcraft' },
  monitor: {
    start: () => { pollFast(); },
    stop: () => {},
    want: (procs, conns) => {
      state.wantProcs = !!procs;
      state.wantConns = !!conns;
      if (procs || conns) pollSlow();
    },
    wantVoltage: () => {},
    wantGpu: () => {},
    info: () => state.info,
    sample: () => state.sample,
    processes: () => state.processes,
    connections: () => state.connections,
    detail: () => {},
    detailInfo: () => null,
    voltage: () => null,
    gpu: () => null,
  },
};

window.lord = new Proxy(baseLord, {
  get(target, prop) {
    if (prop in target) return target[prop];
    return makeDeepStub(`lord.${String(prop)}`);
  },
});
