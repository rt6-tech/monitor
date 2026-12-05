import React, { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react';
import { createPortal as reactCreatePortal } from 'react-dom';
import { elMap, allocId } from './lord-stub.js';

// Events & keyboard
const listeners = new Map();
const instances = new Map();
export function addListener(ev, fn) {
  if (!listeners.has(ev)) listeners.set(ev, new Set());
  listeners.get(ev).add(fn);
  return () => listeners.get(ev)?.delete(fn);
}
export const register = (inst) => instances.set(inst.id, inst);
export const unregister = (inst) => instances.delete(inst.id);
export const instanceOf = (id) => instances.get(id) || null;
export const ops = { created: 0, updated: 0, last: null, total: 0 };
export const wrapTick = () => {};
export const currentPriority = () => 0;
export const setKeyFilter = () => {};
export const setKeyFocus = () => {};
export const setModGrab = () => {};

// Keymap
let layout = 'us';
export const layouts = ['us'];
export const setLayout = (name) => { layout = name; };
export const getLayout = () => layout;
export const nativeKey = () => {};
export const modifiers = () => 0;
export const capsLock = () => false;
export const translate = () => '';

// Style helpers
export const color = (v) => v;
export const flatten = (s) => (Array.isArray(s) ? Object.assign({}, ...s.filter(Boolean)) : { ...(s || {}) });
export const normalize = flatten;
export const applyStyle = () => {};

function convertStyle(styleProp) {
  const flat = flatten(styleProp);
  if (flat.paddingHorizontal != null) { flat.paddingLeft = flat.paddingHorizontal; flat.paddingRight = flat.paddingHorizontal; delete flat.paddingHorizontal; }
  if (flat.paddingVertical != null) { flat.paddingTop = flat.paddingVertical; flat.paddingBottom = flat.paddingVertical; delete flat.paddingVertical; }
  if (flat.marginHorizontal != null) { flat.marginLeft = flat.marginHorizontal; flat.marginRight = flat.marginHorizontal; delete flat.marginHorizontal; }
  if (flat.marginVertical != null) { flat.marginTop = flat.marginVertical; flat.marginBottom = flat.marginVertical; delete flat.marginVertical; }
  if (flat.insetInlineStart != null) { flat.left = flat.insetInlineStart; delete flat.insetInlineStart; }
  if (flat.insetInlineEnd != null) { flat.right = flat.insetInlineEnd; delete flat.insetInlineEnd; }
  if (flat.translateX != null || flat.translateY != null) {
    flat.transform = `${flat.transform || ''} translate(${flat.translateX || 0}px, ${flat.translateY || 0}px)`.trim();
    delete flat.translateX; delete flat.translateY;
  }
  return flat;
}

// Components
export const View = forwardRef(function View({ style, children, onClick, onMouseDown, onMouseEnter, onMouseLeave, onMouseMove, onWheel }, ref) {
  const domRef = useRef(null);
  const idRef = useRef(null);
  if (!idRef.current) idRef.current = allocId();

  useEffect(() => {
    const inst = { id: idRef.current, el: domRef.current };
    elMap.set(idRef.current, domRef.current);
    register(inst);
    return () => { elMap.delete(idRef.current); unregister(inst); };
  }, []);

  useImperativeHandle(ref, () => ({ id: idRef.current, el: domRef.current }));

  const css = { display: 'flex', flexDirection: 'column', boxSizing: 'border-box', position: 'relative', ...convertStyle(style) };
  return (
    <div
      ref={domRef}
      style={css}
      onClick={onClick}
      onMouseDown={onMouseDown ? (e) => onMouseDown({ x: e.clientX, y: e.clientY, button: e.button, stopPropagation: () => e.stopPropagation() }) : undefined}
      onMouseEnter={onMouseEnter}
      onMouseLeave={onMouseLeave}
      onMouseMove={onMouseMove ? (e) => onMouseMove({ x: e.clientX, y: e.clientY }) : undefined}
      onWheel={onWheel ? (e) => onWheel({ deltaX: e.deltaX, deltaY: e.deltaY, shift: e.shiftKey, stopPropagation: () => e.stopPropagation() }) : undefined}
    >
      {children}
    </div>
  );
});

export const Text = forwardRef(function Text({ style, children }, ref) {
  return <span ref={ref} style={{ boxSizing: 'border-box', ...convertStyle(style) }}>{children}</span>;
});

export const Image = forwardRef(function Image({ src, style }, ref) {
  return <img ref={ref} src={src || ''} alt="" style={convertStyle(style)} />;
});

export const Terminal = View;
export const Surface = View;
export const MediaView = View;
export const SoundWave = View;

// Screen & displays
const primary = { id: 1, x: 0, y: 0, w: window.innerWidth || 1280, h: window.innerHeight || 800, main: true, scale: 1 };
export const screen = { width: primary.w, height: primary.h, displays: [primary], mirror: false };
export const displays = () => screen.displays;
export const mainDisplay = () => primary;
export const displayAt = () => primary;
export const displayFor = () => primary;
export const mainBox = () => ({ left: 0, top: 0, width: primary.w, height: primary.h });
export const onScreenChange = () => () => {};

// Host, layers, portals & hooks
export const THEME_OWNED = Symbol('lordos.themeOwned');
export const setHostGuard = () => {};
export const setRootErrorHandler = () => {};
export const holdKeyboard = () => () => {};
export const shellHasKeyboard = () => false;
export const keyboardLayer = () => null;
export const onCommit = () => () => {};
export const onShellKeyboard = () => () => {};
export const layerContainer = () => document.body;
export const overlayTree = () => null;
export const setFocusRing = () => {};
export const createPortal = (children, container) => reactCreatePortal(children, container || document.body);
export const hostRoots = () => [];
export const render = () => {};
export const useClock = (format = (d) => d.toISOString(), intervalMs = 1000) => {
  const [val, setVal] = useState(() => format(new Date()));
  useEffect(() => {
    const id = setInterval(() => setVal(format(new Date())), intervalMs);
    return () => clearInterval(id);
  }, [intervalMs]);
  return val;
};
export const useStats = () => ({});
export const system = { version: '0.8.9-web' };
