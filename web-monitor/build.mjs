import { build } from 'esbuild';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const dir = path.dirname(fileURLToPath(import.meta.url));
const root = path.dirname(dir);

await build({
  entryPoints: [path.join(dir, 'entry.jsx')],
  outfile: path.join(dir, 'bundle.js'),
  bundle: true,
  format: 'iife',
  target: 'es2022',
  jsx: 'automatic',
  alias: {
    '@lordos/sdk': path.join(root, 'sdk', 'index.js'),
    '@lordos/runtime': path.join(dir, 'runtime-shim.jsx'),
  },
});
console.log('Built web-monitor/bundle.js');
