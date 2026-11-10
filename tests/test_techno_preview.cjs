const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
let now = 1000;
const sandbox = {window: {}, performance: {now: () => now}};
vm.runInNewContext(fs.readFileSync('web/techno_preset.js', 'utf8'), sandbox);
const preset = new sandbox.window.TechnoVisualizerPreset();
const calls = [];
const ctx = new Proxy({}, {get: (target, key) => {
  if (key === 'measureText') return () => ({width: 500});
  if (key === 'createLinearGradient') return () => ({addColorStop(){}});
  return (...args) => calls.push([key, ...args]);
}, set: (target, key, value) => {target[key] = value; return true;}});
const freq = new Uint8Array(1024).fill(120);
const signatures = new Set();
for (const style of ['blocks', 'bars', 'wave', 'mirror']) {
  calls.length = 0;
  preset.render(ctx, {width:1920, height:1080}, freq, {},
                {effect:'mix', beatStyle:style, shakeIntensity:0});
  assert(!calls.some(c => c[0] === 'fillText'), 'Mix must leave original artwork free of added titles');
  assert(calls.filter(c => c[0] === 'translate').every(c => c[1] === 960 && c[2] === 540));
  assert(calls.filter(c => c[0] === 'rotate').every(c => c[1] === 0));
  assert(calls.filter(c => c[0] === 'scale').every(c => c[1] === 1.025));
  assert.equal(calls.filter(c => c[0] === 'save').length, calls.filter(c => c[0] === 'restore').length);
  signatures.add(JSON.stringify(calls.filter(c => ['fillRect','lineTo'].includes(c[0]))));
  now += 300;
}
assert.equal(signatures.size, 4);
calls.length = 0;
preset.render(ctx, {width:1920, height:1080}, freq, {}, {effect:'mix', beatStyle:'blocks', shakeIntensity:1.5});
assert(calls.some(c => c[0] === 'scale' && c[1] > 1.025));
assert(calls.some(c => c[0] === 'translate' && (c[1] !== 960 || c[2] !== 540)));
calls.length = 0;
preset.render(ctx, {width:1920, height:1080}, freq, {}, {effect:'pulse', beatStyle:'classic'});
assert(calls.some(c => c[0] === 'fillText'), 'Switching back must restore classic title immediately');
console.log('Preview: four styles, live switching, zero/strong shake passed');
