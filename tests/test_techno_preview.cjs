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
const freq = new Uint8Array(1024).fill(224);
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

// Exercise the same settings functions used for saving, reloading and export.
const appSource = fs.readFileSync('web/app.js', 'utf8');
const elements = new Map();
const settingsSandbox = {document: {getElementById(id) {
  if (!elements.has(id)) elements.set(id, {type:'text',value:'',checked:false});
  return elements.get(id);
}}, syncSettings() {}};
vm.createContext(settingsSandbox);
vm.runInContext(appSource.slice(appSource.indexOf('const $ ='), appSource.indexOf('const STORAGE_KEY')),
                settingsSandbox);
vm.runInContext(appSource.slice(appSource.indexOf('function currentSettings()'),
                               appSource.indexOf('function saveProject()')), settingsSandbox);
vm.runInContext("applySettings({visualizer_mode:'techno_mix',techno_beat_style:'classic'})", settingsSandbox);
let saved = vm.runInContext('currentSettings()', settingsSandbox);
assert.equal(saved.visualizer_mode, 'techno_mix');
assert.equal(saved.techno_effect, 'mix');
assert.equal(saved.techno_beat_style, 'blocks');
vm.runInContext("applySettings({visualizer_mode:'phonk',title_offset_y:-45,subtitle_offset_y:80})", settingsSandbox);
saved = vm.runInContext('currentSettings()', settingsSandbox);
assert.equal(Number(saved.title_offset_y), -45);
assert.equal(Number(saved.subtitle_offset_y), 80);
vm.runInContext("applySettings({visualizer_mode:'techno',techno_effect:'mix'})", settingsSandbox);
assert.equal(elements.get('visualizer-mode').value, 'techno_mix', 'Old saved Mix projects must migrate');
vm.runInContext("applySettings({visualizer_mode:'techno',techno_effect:'pulse'})", settingsSandbox);
saved = vm.runInContext('currentSettings()', settingsSandbox);
assert.equal(saved.visualizer_mode, 'techno');
assert.equal(saved.techno_effect, 'pulse');
console.log('Separate preset and saved-project migration passed');

preset.reset();
const peaks=[],rests=[];
for(let frame=0;frame<90;frame++){
  now=5000+frame*1000/30;
  const beat=frame%15<2;
  const audio=new Uint8Array(1024).fill(beat?235:90);
  for(let bin=2;bin<=8;bin++)audio[bin]=beat?250:0;
  preset.render(ctx,{width:1920,height:1080},audio,{},
                {effect:'mix',beatStyle:'blocks',shakeIntensity:1});
  if(frame%15===0)peaks.push(preset.kickPulse);
  if(frame%15===12)rests.push(preset.kickPulse);
}
assert(peaks.every(value=>value>.6));
assert(rests.every(value=>value<.15));
console.log('Preview: six kick pulses pop and release between beats');
