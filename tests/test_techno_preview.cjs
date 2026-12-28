const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
let now = 1000;
const sandbox = {window: {}, performance: {now: () => now}};
vm.runInNewContext(fs.readFileSync('web/veed_styles_core.js', 'utf8'), sandbox);
vm.runInNewContext(fs.readFileSync('web/veed_bars_styles.js', 'utf8'), sandbox);
vm.runInNewContext(fs.readFileSync('web/veed_wave_styles.js', 'utf8'), sandbox);
vm.runInNewContext(fs.readFileSync('web/techno_preset.js', 'utf8'), sandbox);
const VeedStylesCore = sandbox.window.VeedStylesCore;
assert.ok(VeedStylesCore, 'VeedStylesCore must attach to sandbox.window');
assert.equal(VeedStylesCore.VEED_STYLE_IDS.length, 15);
const preset = new sandbox.window.TechnoVisualizerPreset();
const calls = [];
const shadowBlurs = [];
const ctx = new Proxy({}, {get: (target, key) => {
  if (key === 'measureText') return () => ({width: 500});
  if (key === 'createLinearGradient') return () => ({addColorStop(){}});
  return (...args) => calls.push([key, ...args]);
}, set: (target, key, value) => {
  target[key] = value;
  if (key === 'shadowBlur') shadowBlurs.push(value);
  return true;
}});
const freq = new Uint8Array(1024).fill(224);
const signatures = new Set();
const allBottomStyles = ['blocks', 'bars', 'wave', 'mirror', ...VeedStylesCore.VEED_STYLE_IDS];
for (const style of allBottomStyles) {
  calls.length = 0;
  shadowBlurs.length = 0;
  preset.reset();
  preset.render(ctx, {width:1920, height:1080}, freq, {},
                {effect:'mix', beatStyle:style, shakeIntensity:0});
  assert(!calls.some(c => c[0] === 'fillText'), 'Mix must leave original artwork free of added titles');
  const translates = calls.filter(c => c[0] === 'translate');
  assert.deepEqual(translates[0], ['translate', 960, 540], `Background translate must stay centered at shake=0 for ${style}`);
  if (!VeedStylesCore.isVeedStyle(style)) {
    assert(translates.every(c => c[1] === 960 && c[2] === 540));
  } else {
    const geom = VeedStylesCore.overlayGeometryForStyle(style, 1920, 1080);
    assert(translates.some(c => c[1] === geom.hudX && c[2] === geom.hudY), `VEED ${style} must translate to hudRect`);
  }
  assert(calls.filter(c => c[0] === 'rotate').every(c => c[1] === 0));
  assert(calls.filter(c => c[0] === 'scale').every(c => c[1] === 1.025));
  assert.equal(calls.filter(c => c[0] === 'save').length, calls.filter(c => c[0] === 'restore').length);
  assert(shadowBlurs.length > 0 && shadowBlurs.every(v => v === 0), `shadowBlur must be 0 for ${style}: ${shadowBlurs}`);
  signatures.add(JSON.stringify(calls.filter(c => ['fillRect','lineTo','roundRect','arc','moveTo'].includes(c[0]))));
  now += 300;
}
assert.equal(signatures.size, allBottomStyles.length);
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
vm.runInContext("applySettings({visualizer_mode:'techno_mix',techno_beat_style:'veed_bars'})", settingsSandbox);
saved = vm.runInContext('currentSettings()', settingsSandbox);
assert.equal(saved.techno_beat_style, 'veed_formation_thin_aligned', 'Old veed_bars must migrate to veed_formation_thin_aligned');
vm.runInContext("applySettings({visualizer_mode:'techno_mix',techno_beat_style:'unknown_style'})", settingsSandbox);
saved = vm.runInContext('currentSettings()', settingsSandbox);
assert.equal(saved.techno_beat_style, 'blocks', 'Unknown style in techno_mix must fall back to blocks');
vm.runInContext("applySettings({visualizer_mode:'techno_mix',techno_effect:'cyber',techno_beat_style:'veed_waves',techno_text:''})",settingsSandbox);
assert.equal(elements.get('techno-text').value,'TECHNO MIX');
for(const [input,expected] of [['','TECHNO MIX'],['   ','TECHNO MIX'],['My Mix','My Mix']]){
  elements.get('techno-text').value=input;
  saved=vm.runInContext('currentSettings()',settingsSandbox);
  assert.equal(saved.techno_text,expected);
  assert.equal(saved.techno_effect,'cyber');
  assert.equal(saved.techno_beat_style,'veed_waves');
}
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

// Verify mirror visualizer bilateral symmetry across multiple canvas widths
// both with and without ctx.roundRect available
for(const hasRoundRect of [true, false]){
  for(const width of [320, 640, 1000, 1280, 1920]){
    const calls = [];
    const testCtx = {
      save(){}, restore(){}, beginPath(){}, fill(){}, stroke(){}, clearRect(){},
      ...(hasRoundRect ? {roundRect(x,y,w,h,r){ calls.push({x,y,w,h,r}); }} : {}),
      fillRect(x,y,w,h){ if(w < width) calls.push({x,y,w,h}); }
    };
    preset.reset();
    const testFreq = new Uint8Array(1024).fill(160);
    preset.render(testCtx, {width, height:1080}, testFreq, null,
                  {effect:'mix', beatStyle:'mirror', bounceIntensity:1.5});
    assert.equal(calls.length, 64, `Expected 64 mirror bars at width ${width}`);
    for(let i=0;i<32;i++){
      const left = calls[i], right = calls[63-i];
      assert.equal(left.h, right.h, `Bar ${i} height must be symmetrical`);
      assert.equal(left.y, right.y, `Bar ${i} y must be symmetrical`);
      assert.equal(left.w, right.w, `Bar ${i} width must be identical`);
      const leftDist = left.x;
      const rightDist = width - (right.x + right.w);
      assert.equal(leftDist, rightDist,
                   `Bar ${i} horizontal distance from border must be identical: left=${leftDist}, right=${rightDist} at width ${width} (roundRect=${hasRoundRect})`);
    }
  }
}
console.log('Preview: mirror visualizer strict bilateral symmetry verified (with and without roundRect)');

// Verify bounce dynamics scaling across intensities in frontend
const testAudio = new Uint8Array(1024).fill(200);
for (let bin = 2; bin <= 8; bin++) testAudio[bin] = 250;
const bounceLifts = [];
for (const b of [0.5, 1.0, 2.0]) {
  preset.reset();
  preset.render(ctx, {width: 1280, height: 720}, testAudio, null,
                {effect: 'mix', beatStyle: 'wave', bounceIntensity: b});
  bounceLifts.push(preset.bottomBars[0]);
}
assert(bounceLifts[0] < bounceLifts[1] && bounceLifts[1] < bounceLifts[2],
       `Bounce intensity must scale amplitude: ${bounceLifts}`);
console.log('Preview: wave bounce dynamics intensity scaling verified');

// Verify 1080p web preview proportions align with reference video and backend export
const fhdCalls = [];
const fhdCtx = {
  save(){}, restore(){}, beginPath(){}, fill(){}, stroke(){}, clearRect(){},
  roundRect(x,y,w,h,r){ fhdCalls.push({x,y,w,h,r}); },
  fillRect(x,y,w,h){ if(w < 1920 && h < 1080) fhdCalls.push({x,y,w,h}); }
};
preset.reset();
preset.render(fhdCtx, {width: 1920, height: 1080}, testAudio, null,
              {effect: 'mix', beatStyle: 'mirror', bounceIntensity: 2.0});
const mirrorCenter = fhdCalls[31];
assert(mirrorCenter.h >= 85 && mirrorCenter.h <= 115,
       `1080p mirror peak height must match reference ~10% screen scale: ${mirrorCenter.h}`);
assert(mirrorCenter.y + mirrorCenter.h <= 1070,
       `1080p mirror bottom must leave bottom margin without clipping: ${mirrorCenter.y + mirrorCenter.h}`);
const centerY = mirrorCenter.y + mirrorCenter.h / 2;
assert(Math.abs(centerY - 1015.2) < 2,
       `1080p mirror center must be at ~0.94 screen height: ${centerY}`);

fhdCalls.length = 0;
preset.reset();
preset.render(fhdCtx, {width: 1920, height: 1080}, testAudio, null,
              {effect: 'mix', beatStyle: 'blocks', bounceIntensity: 2.0});
const blockUnits = fhdCalls.map(c => c.h + 3);
assert.equal(blockUnits[0], 10, `1080p block unit must be 10px: ${blockUnits[0]}`);
console.log('Preview: 1080p reference video alignment and boundary margins verified');

// Verify VeedStylesCore geometry, palette derivation, core math, and 15-style bounded rendering at 1080p and 720p
const gStrip1080 = VeedStylesCore.overlayGeometryForStyle('veed_formation', 1920, 1080);
assert.deepEqual([gStrip1080.hudX, gStrip1080.hudY, gStrip1080.hudW, gStrip1080.hudH, gStrip1080.pixelFormat], [0, 648, 1920, 432, 'rgba']);
const gStrip720 = VeedStylesCore.overlayGeometryForStyle('veed_formation', 1280, 720);
assert.deepEqual([gStrip720.hudX, gStrip720.hudY, gStrip720.hudW, gStrip720.hudH, gStrip720.pixelFormat], [0, 432, 1280, 288, 'rgba']);
const gCirc1080 = VeedStylesCore.overlayGeometryForStyle('veed_formation_circle', 1920, 1080);
assert.deepEqual([gCirc1080.hudX, gCirc1080.hudY, gCirc1080.hudW, gCirc1080.hudH, gCirc1080.isCircular], [658, 238, 604, 604, true]);
const gCirc720 = VeedStylesCore.overlayGeometryForStyle('veed_ripple_wave', 1280, 720);
assert.deepEqual([gCirc720.hudX, gCirc720.hudY, gCirc720.hudW, gCirc720.hudH, gCirc720.isCircular], [438, 158, 404, 404, true]);

const palGreen = VeedStylesCore.deriveVeedPalette('#39FF14');
assert.equal(palGreen.primary, '#39FF14');
assert.notEqual(palGreen.complement, palGreen.primary);
for (const mono of ['#000000', '#FFFFFF', '#808080']) {
  const palMono = VeedStylesCore.deriveVeedPalette(mono);
  for (const stop of ['primary', 'tintLight', 'complement', 'triadA', 'triadB', 'triadC', 'glow']) {
    const [r, g, b] = palMono.rgb[stop];
    assert.equal(r, g, `Achromatic ${mono} ${stop} R===G`);
    assert.equal(g, b, `Achromatic ${mono} ${stop} G===B`);
  }
}
assert(VeedStylesCore.softKneeCompress(2.0, 0.75, 2.0) < 1.0);
assert(Math.abs(VeedStylesCore.smoothFactor(0.62, 30) - 0.38) < 1e-6);
assert(Math.abs(VeedStylesCore.framePhase(15, 30, 1) - Math.PI) < 1e-6);

for (const [cw, ch] of [[1920, 1080], [1280, 720]]) {
  for (const style of VeedStylesCore.VEED_STYLE_IDS) {
    const geom = VeedStylesCore.overlayGeometryForStyle(style, cw, ch);
    const localRects = [];
    let activeTx = [0, 0];
    const boundedCtx = {
      save(){}, restore(){}, beginPath(){}, rect(){}, clip(){}, fill(){}, stroke(){}, clearRect(){},
      moveTo(){}, lineTo(){},
      translate(x, y){ activeTx = [x, y]; },
      rotate(){}, scale(){}, drawImage(){},
      roundRect(x, y, w, h, r){ localRects.push({x, y, w, h, tx: activeTx}); },
      fillRect(x, y, w, h){ if (w < cw) localRects.push({x, y, w, h, tx: activeTx}); }
    };
    preset.reset();
    preset.render(boundedCtx, {width: cw, height: ch}, testAudio, null,
                  {effect: 'mix', beatStyle: style, bounceIntensity: 2.0, fps: ch === 720 ? 24 : 30});
    assert(preset.hasActiveTail(), `${style} must maintain active decay tail after kick`);
    for (const box of localRects) {
      assert(box.x >= 0 && box.x + box.w <= geom.hudW, `${style} x out of hudW at ${cw}x${ch}: ${JSON.stringify(box)}`);
      assert(box.y >= 0 && box.y + box.h <= geom.hudH, `${style} y out of hudH at ${cw}x${ch}: ${JSON.stringify(box)}`);
      if (!geom.isCircular) {
        assert(box.h <= Math.ceil(ch * 0.16 + 1), `${style} strip bar height must stay <= 0.16*H: ${box.h}`);
      }
    }
  }
}
console.log('Preview: 15 VEED styles, core math, palette derivation, and 720p/1080p bounds verified');
