import './lord-stub.js';
import React, { Component } from 'react';
import { createRoot } from 'react-dom/client';
import { AppWindowContext, AppFocusContext } from '../sdk/components.jsx';
import MonitorApp from '../apps/monitor/index.jsx';

class ErrorBox extends Component {
  constructor(props) { super(props); this.state = { err: null }; }
  static getDerivedStateFromError(err) { return { err }; }
  render() {
    if (this.state.err) {
      return (
        <pre style={{ color: '#ff6961', padding: 20, fontSize: 13, whiteSpace: 'pre-wrap' }}>
          {String(this.state.err.stack || this.state.err)}
        </pre>
      );
    }
    return this.props.children;
  }
}

const winCtx = { id: 'monitor-1', focused: true, args: null, mode: 'window', protected: false, overlayHost: null };

createRoot(document.getElementById('root')).render(
  <ErrorBox>
    <AppWindowContext.Provider value={winCtx}>
      <AppFocusContext.Provider value={true}>
        <div style={{ width: '100vw', height: '100vh', background: '#161618', color: '#f5f5f7', fontFamily: 'system-ui, sans-serif', display: 'flex', overflow: 'hidden' }}>
          <MonitorApp />
        </div>
      </AppFocusContext.Provider>
    </AppWindowContext.Provider>
  </ErrorBox>
);
