'use strict';

const $ = id => document.getElementById(id);
const DEFAULTS = {record_artist:'Artist',record_song:'Song',video_name:'Aura Mix',heading:'AURA',title:'Empire Phonk',subtitle:'AURA BOOSTER',title_scale:100,subtitle_scale:100,title_position_x:0,title_position_y:0,title_offset_y:0,subtitle_offset_y:0,color:'#0066FF',style:'youtube',visualizer_mode:'phonk',composition_side:'right',char_zoom:1.35,intro_animation:true,techno_text:'TECHNO MIX',techno_color:'#39FF14',techno_effect:'pulse',techno_beat_style:'classic',techno_bounce:1,techno_sensitivity:1,techno_shake:.65,image_mode:'overlay',shuffle:false,seed:42,gpu:false,encoder:'auto',render_preset:'fast',wave_strength:1.25,heading_opacity:.30,timeline_width:100,timeline_offset:0,show_timeline_times:true,show_timeline_bar:true};
const FIELD_IDS = {record_artist:'record-artist',record_song:'record-song',video_name:'video-name',heading:'heading',title:'title',subtitle:'subtitle',title_scale:'title-scale',subtitle_scale:'subtitle-scale',title_position_x:'title-position-x',title_position_y:'title-position-y',title_offset_y:'title-offset-y',subtitle_offset_y:'subtitle-offset-y',color:'theme-color',style:'style',visualizer_mode:'visualizer-mode',composition_side:'composition-side',char_zoom:'char-zoom',intro_animation:'intro-animation',techno_text:'techno-text',techno_color:'techno-color',techno_effect:'techno-effect',techno_beat_style:'techno-beat-style',techno_bounce:'techno-bounce',techno_sensitivity:'techno-sensitivity',techno_shake:'techno-shake',image_mode:'image-mode',shuffle:'shuffle',encoder:'encoder',render_preset:'render-preset',wave_strength:'wave-strength',heading_opacity:'heading-opacity',timeline_width:'timeline-width',timeline_offset:'timeline-offset',show_timeline_times:'show-timeline-times',show_timeline_bar:'show-timeline-bar'};
const TECHNO_EFFECT_IDS = ['pulse', 'aura_wave', 'glitch', 'dream', 'strobe', 'cyber'];
const VIZZY_EFFECT_IDS = ['record_label', 'white_visualizer', 'syrex', 'neon_drink', 'aria_edge', 'anime_dubstep'];
const VALID_BEAT_STYLES = (typeof VeedStylesCore !== 'undefined' && VeedStylesCore.ALL_BEAT_STYLE_IDS) || ['classic','bars','blocks','wave','mirror','cyber_wave','veed_formation','veed_trio_wave','veed_formation_circle','veed_simi','veed_formation_thin_aligned','veed_frequency_lines','veed_formation_rounded','veed_echo_lines','veed_formation_aligned','veed_formation_thin','veed_harmony','veed_waves','veed_ripple_wave','veed_beam','veed_static'];
function normalizeBeatStyleValue(style, mode) {
  if (style === 'veed_bars') return 'veed_formation_thin_aligned';
  if (VALID_BEAT_STYLES.includes(style)) return style;
  return mode === 'techno_mix' ? 'blocks' : DEFAULTS.techno_beat_style;
}
const STORAGE_KEY = 'aura-studio-project-v1';
const TERMINAL = new Set(['completed','failed','cancelled','interrupted']);
const state = {image:null,audio:[],base:null,cleanCard:null,layout:null,ready:false,uploads:0,activeJob:null,currentAudioId:null,previewKey:null,previewLayoutKey:null,dirty:true,pendingSeek:0,modeTransitionFrom:null,modeTransitionWaiting:false,modeTransitionStart:0,frameError:false};
const player = $('audio-player');
const canvas = $('preview-canvas');
const ctx = canvas.getContext('2d');
let recordAnalyser, recordSamples, recordKernel;
let audioContext, analyser, frequencies, timeSamples, magnitudes;
let beatSpectrum = new AuraSpectrum();
let technoFrequencyBytes = new Uint8Array(1024);
const technoPreset = new TechnoVisualizerPreset();
const phonkAura = new PhonkAuraEditor();
let previewTimer, previewRunning = false, previewAgain = false, pollTimer;

function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
  const use = document.createElementNS('http://www.w3.org/2000/svg','use');
  use.setAttribute('href','#i-'+name); svg.append(use); return svg;
}
function button(label, className, action, iconName) {
  const node = document.createElement('button'); node.type='button'; node.className=className;
  if(iconName) node.append(icon(iconName)); if(label) node.append(document.createTextNode(label));
  node.addEventListener('click',action); return node;
}
function toast(message, error=false) {
  const node = document.createElement('div'); node.className='toast'+(error?' error':''); node.textContent=message;
  $('toasts').append(node); setTimeout(()=>node.remove(),error?10000:5000);
}
function formatTime(value, hours=false) {
  const s = Math.max(0,Math.floor(value || 0)), h=Math.floor(s/3600), m=Math.floor((s%3600)/60);
  return (h || hours ? String(h).padStart(2,'0')+':' : '')+String(m).padStart(2,'0')+':'+String(s%60).padStart(2,'0');
}
function formatBytes(value) { return value>=1024**3 ? (value/1024**3).toFixed(2)+' GB' : value>=1024**2 ? (value/1024**2).toFixed(1)+' MB' : (value/1024).toFixed(1)+' KB'; }
function readyTracks() { return state.audio.filter(track=>track.id && !track.error); }
function totalDuration() { return readyTracks().reduce((sum,track)=>sum+track.duration,0); }
function isNeon(s) {
  return s.visualizer_mode==='techno' && (s.techno_effect==='cyber' || (state.dreamNeon && s.techno_effect==='dream')) && s.techno_beat_style==='classic';
}
function currentSettings() {
  const result={...DEFAULTS};
  for(const [key,id] of Object.entries(FIELD_IDS)) result[key]=$(id).type==='checkbox'?$(id).checked:$(id).type==='range'?Number($(id).value):$(id).value;
  // Mix hides the title input, but old projects can still have an empty value.
  result.techno_text=result.techno_text.trim()||DEFAULTS.techno_text;
  if(result.visualizer_mode==='vizzy'){
    const vizzyValue=$('vizzy-effect')?.value;
    result.visualizer_mode='techno';
    result.techno_effect=VIZZY_EFFECT_IDS.includes(vizzyValue)?vizzyValue:VIZZY_EFFECT_IDS[0];
  }
  if(result.visualizer_mode==='phonk-aura'){
    if(typeof phonkAura!=='undefined') result.phonk_aura=phonkAura.value();
    result.visualizer_mode='techno';result.techno_effect='phonk-aura';
  }
  result.techno_beat_style=normalizeBeatStyleValue(result.techno_beat_style,result.visualizer_mode);
  if(result.visualizer_mode==='techno_mix'){
    if(result.techno_effect!=='cyber')result.techno_effect='mix';
    if(result.techno_beat_style==='classic')result.techno_beat_style=result.techno_effect==='cyber'?'cyber_wave':'blocks';
  }else if(result.techno_effect!=='phonk-aura'&&!VIZZY_EFFECT_IDS.includes(result.techno_effect)&&!TECHNO_EFFECT_IDS.includes(result.techno_effect)){
    result.techno_effect=DEFAULTS.techno_effect;
  }
  if(result.render_preset==='neon24' && (!isNeon(result)||!['auto','cpu'].includes(result.encoder)||!state.neon24))result.render_preset='fast';
  result.color=result.color.toUpperCase();result.techno_color=result.techno_color.toUpperCase();return result;
}
let lastVisualizerMode = null, timelineBeforeMix = null;
function applySettings(settings) {
  if(!settings.techno_text?.trim())settings={...settings,techno_text:DEFAULTS.techno_text};
  if(typeof phonkAura!=='undefined') phonkAura.set(settings.phonk_aura||phonkAura.defaults);
  // The saved renderer ID can belong to an AURA or Vizzy layout rather than
  // an option in the Techno dropdown. Restore each ID to its own control.
  const effect = settings.techno_effect;
  const vizzy = $('vizzy-effect');
  const vizzyOptions = vizzy?.options ? [...vizzy.options].map(option=>option.value) : VIZZY_EFFECT_IDS;
  const technoSelect = $('techno-effect');
  const technoOptions = technoSelect?.options ? [...technoSelect.options].map(option=>option.value) : TECHNO_EFFECT_IDS;
  if(settings.visualizer_mode==='techno' || settings.visualizer_mode==='vizzy'){
    if(effect==='phonk-aura') settings={...settings,visualizer_mode:'phonk-aura'};
    else if(effect==='mix') settings={...settings,visualizer_mode:'techno_mix'};
    else if(vizzyOptions.includes(effect)){
      vizzy.value=effect;
      settings={...settings,visualizer_mode:'vizzy'};
    }else if(settings.visualizer_mode==='vizzy'&&!vizzyOptions.includes(vizzy?.value)){
      vizzy.value=vizzyOptions[0]||VIZZY_EFFECT_IDS[0];
    }
  }
  if(!technoOptions.includes(effect)){
    settings={...settings,techno_effect:DEFAULTS.techno_effect};
  }
  if(settings.gpu&&!settings.encoder) settings={...settings,encoder:'nvidia'};
  if(settings.techno_beat_style!==undefined) settings={...settings,techno_beat_style:normalizeBeatStyleValue(settings.techno_beat_style,settings.visualizer_mode)};
  for(const [key,id] of Object.entries(FIELD_IDS)) {
    if($(id).type==='checkbox') $(id).checked=Boolean(settings[key]??DEFAULTS[key]); else $(id).value=settings[key]??DEFAULTS[key];
  }
  syncSettings();
  lastVisualizerMode = $('visualizer-mode').value;
  if (lastVisualizerMode !== 'techno_mix') timelineBeforeMix = null;
}
let restoringProject = true;
function saveProject() {
  if(restoringProject)return;
  try { localStorage.setItem(STORAGE_KEY,JSON.stringify({heading_version:6,settings:{...currentSettings(),phonk_aura:phonkAura.value()},image_id:state.image?.id,audio_ids:readyTracks().map(t=>t.id),job_id:state.activeJob?.id})); } catch(_) { /* Storage may be disabled by the browser. */ }
}
function describeError(data) {
  const detail=data?.detail;
  if(typeof detail==='string') return detail;
  if(Array.isArray(detail)) return 'Kiểm tra lại dữ liệu: '+detail.map(item=>(item.loc?.slice(1).join('.')||'')+' '+item.msg).join('; ');
  return 'Không thể hoàn tất thao tác. Hãy thử lại.';
}
async function api(path, options={}) {
  const response=await fetch(path,options);
  const data=await response.json().catch(()=>({detail:'Máy chủ chưa phản hồi. Kiểm tra cửa sổ Aura Studio.'}));
  if(!response.ok) throw Object.assign(new Error(describeError(data)), {status:response.status,detail:data.detail});
  return data;
}
function post(path, payload) {
  const options={method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)};
  if(path==='/api/preview')options.signal=AbortSignal.timeout(60000);
  return api(path,options);
}
function uploadFile(file,onProgress) {
  return new Promise((resolve,reject)=>{
    const request=new XMLHttpRequest(); request.open('PUT','/api/uploads?name='+encodeURIComponent(file.name));
    request.setRequestHeader('Content-Type','application/octet-stream');
    request.upload.onprogress=event=>{if(event.lengthComputable) onProgress(Math.round(event.loaded/event.total*100));};
    request.onload=()=>{
      let data; try { data=JSON.parse(request.responseText); } catch(_) { reject(new Error('Máy chủ không phản hồi đúng.'));return; }
      if(request.status>=200 && request.status<300) resolve(data); else reject(new Error(describeError(data)));
    };
    request.onerror=()=>reject(new Error('Mất kết nối với studio. Giữ cửa sổ máy chủ mở rồi thử lại.'));
    request.send(file);
  });
}

let lastBeatGridColor = null;
function renderBeatStyleCardThumb(miniCanvas, styleId, accentHex) {
  const mctx = miniCanvas.getContext('2d');
  const w = miniCanvas.width, h = miniCanvas.height;
  mctx.clearRect(0, 0, w, h);
  mctx.fillStyle = '#070c09';
  mctx.fillRect(0, 0, w, h);
  const core = typeof VeedStylesCore !== 'undefined' ? VeedStylesCore : null;
  if (core && core.isVeedStyle(styleId)) {
    const sample48 = new Float32Array(48);
    for (let i = 0; i < 48; i++) sample48[i] = 0.55 + 0.35 * Math.cos((i / 47) * Math.PI * 2.5);
    const frameState = {
      values48: sample48,
      kickPulse: 0.75,
      rms: 0.35,
      bounce: 1.0,
      sensitivity: 1.0,
      accentHex: accentHex || '#39FF14',
      palette: core.deriveVeedPalette(accentHex || '#39FF14'),
      width: w,
      height: h,
      hudRect: { x: 0, y: 0, w, h },
      frameIndex: 9,
      fps: 30,
      dt: 1 / 30,
      buffers: core.createVeedBuffers(),
    };
    if (typeof VeedBarsStyles !== 'undefined' && core.VEED_BAR_STYLE_IDS.includes(styleId)) {
      VeedBarsStyles.renderVeedBarStyle(mctx, styleId, frameState);
    } else if (typeof VeedWaveStyles !== 'undefined' && core.VEED_WAVE_STYLE_IDS.includes(styleId)) {
      VeedWaveStyles.renderVeedWaveStyle(mctx, styleId, frameState);
    } else {
      core.renderVeedStyle(mctx, styleId, frameState);
    }
    return;
  }
  const p = new TechnoVisualizerPreset();
  const freq = new Uint8Array(256);
  for (let i = 0; i < 256; i++) freq[i] = Math.round(140 + 80 * Math.cos(i * 0.08));
  p.kickPulse = 0.65;
  if (styleId === 'classic') {
    mctx.fillStyle = accentHex || '#39FF14';
    mctx.font = 'bold 11px sans-serif';
    mctx.textAlign = 'center';
    mctx.textBaseline = 'middle';
    mctx.fillText('NEON HUD', w / 2, h / 2);
  } else {
    p.drawBottomBeat(mctx, w, h, freq, styleId, accentHex || '#39FF14', 1.0, 1 / 30, null, 1.0, 30);
  }
}
function initBeatStyleGrid() {
  const grid = $('techno-beat-style-grid');
  const sel = $('techno-beat-style');
  if (!grid || !sel || grid.children.length > 0) return;
  for (const opt of [...sel.options]) {
    const card = document.createElement('button');
    card.type = 'button';
    card.className = 'beat-style-card';
    card.dataset.beatStyle = opt.value;
    card.setAttribute('aria-pressed', 'false');
    const c = document.createElement('canvas');
    c.width = 128;
    c.height = 48;
    const lbl = document.createElement('span');
    lbl.textContent = opt.textContent.replace(/^VEED\s*·\s*/i, '');
    card.title = opt.textContent;
    card.append(c, lbl);
    card.addEventListener('click', () => {
      sel.value = opt.value;
      sel.dispatchEvent(new Event('change', { bubbles: true }));
    });
    grid.append(card);
  }
}
function syncBeatStyleGrid(activeStyle, accentHex, mixMode) {
  initBeatStyleGrid();
  const grid = $('techno-beat-style-grid');
  if (!grid) return;
  const colorChanged = lastBeatGridColor !== accentHex;
  lastBeatGridColor = accentHex;
  for (const card of grid.querySelectorAll('.beat-style-card')) {
    const st = card.dataset.beatStyle;
    card.hidden = Boolean(mixMode && st === 'classic');
    const selected = st === activeStyle;
    card.classList.toggle('selected', selected);
    card.setAttribute('aria-pressed', String(selected));
    if (colorChanged) {
      const miniCanvas = card.querySelector('canvas');
      if (miniCanvas) renderBeatStyleCardThumb(miniCanvas, st, accentHex);
    }
  }
}

function syncSettings() {
  const settings=currentSettings();
  const mode = $('visualizer-mode').value;
  $('aura-layouts').hidden = mode !== 'phonk' && mode !== 'phonk-aura';
  $('quick-aura-center').setAttribute('aria-pressed',String(mode === 'phonk-aura' && phonkAura.settings.artwork_enabled && !phonkAura.settings.ribbon_wave));
  $('aura-powerful-mix')?.setAttribute('aria-pressed',String(mode === 'phonk-aura' && phonkAura.settings.ribbon_wave));
  const ready=settings.image_mode==='ready',clear=settings.image_mode==='clear',imageOnly=ready||clear;
  $('color-value').textContent=settings.color;
  $('wave-strength-value').textContent=settings.wave_strength.toFixed(2)+'×';
  $('heading-opacity-value').textContent=Math.round(settings.heading_opacity*100)+'%';
  $('title-scale-value').textContent=settings.title_scale+'%';
  $('subtitle-scale-value').textContent=settings.subtitle_scale+'%';
  $('title-position-x-value').textContent=(settings.title_position_x>0?'+':'')+settings.title_position_x+'%';
  $('title-position-y-value').textContent=(settings.title_position_y>0?'+':'')+settings.title_position_y+' px';
  for(const key of ['title_offset_y','subtitle_offset_y']) $(FIELD_IDS[key]+'-value').textContent=(settings[key]>0?'+':'')+settings[key]+' px';
  $('char-zoom-value').textContent=settings.char_zoom.toFixed(2)+'×';
  $('char-zoom').disabled=imageOnly||settings.composition_side==='center';
  $('timeline-width-value').textContent=settings.timeline_width+'%';
  $('timeline-offset-value').textContent=(settings.timeline_offset>0?'+':'')+settings.timeline_offset+' px';
  $('techno-color-value').textContent=settings.techno_color;
  $('techno-bounce-value').textContent=settings.techno_bounce.toFixed(2)+'×';
  $('techno-shake-value').textContent=settings.techno_shake.toFixed(2)+'×';
  $('techno-sensitivity-value').textContent=settings.techno_sensitivity.toFixed(2)+'×';
  $('techno-effect-hint').textContent=({aura_wave:'Sóng trắng và đen phủ đáy khung hình, chuyển động theo bass.',mix:'Ảnh đầy khung và beat ở đáy như mẫu. Chọn kiểu beat và kéo mức rung; 0 là tắt rung.',pulse:'Rung nhẹ theo từng nhịp kick; ảnh, chữ và sóng cùng chuyển động.',glitch:'Ảnh tách màu và quét ngang ngắn theo nhịp.',dream:'Ánh sáng nở mềm, chuyển động chậm và êm hơn.',strobe:'Flash ngắn theo kick, tương phản mạnh hơn.',cyber:'Tia sét điện nổ theo kick, khung HUD góc công nghệ, tương phản Neon đôi Hồng & Lam.'})[settings.techno_effect]||'';
  const techno=settings.visualizer_mode!=='phonk',mix=settings.visualizer_mode==='techno_mix';
  const auraWave = !mix && techno && settings.techno_effect === 'aura_wave';
  const record = $('visualizer-mode').value==='vizzy';
  $('vizzy-picker').hidden=!record;
  $('quick-aura-wave').hidden=record;
  $('record-fields').hidden=!record;

  $('quick-aura-wave').setAttribute('aria-pressed', String(auraWave));
  $('wave-strength-controls').hidden = techno && !auraWave;
  for (const selector of ['label[for="techno-beat-style"]','#techno-beat-style','#techno-beat-style-grid',
                          '#techno-beat-style-grid + p','label[for="techno-color"]','#techno-controls .color-field']) {
    document.querySelector(selector).hidden = auraWave || record;
  }
  $('techno-effect').querySelector('option[value="aura_wave"]').hidden=mix;
  $('techno-effect').hidden=record;
  document.querySelector('label[for="techno-effect"]').hidden=record;
  $('techno-text').hidden=mix||auraWave||record;
  document.querySelector('label[for="techno-text"]').hidden=mix||auraWave||record;
  $('techno-beat-style').querySelector('option[value="classic"]').hidden=mix;
  syncBeatStyleGrid(settings.techno_beat_style,settings.techno_color,mix);
  $('intro-animation').closest('label').hidden=techno;
  $('techno-text').disabled=settings.techno_effect==='mix'||settings.techno_beat_style!=='classic';
  for(const el of document.querySelectorAll('#techno-effect-hint,#techno-controls .field-hint:last-child,#techno-shake,label[for="techno-shake"]'))el.hidden=record;
  $('techno-controls').hidden=!techno;$('phonk-controls').hidden=techno;
  if(technoPreset&&state.currentAudioId===null)technoPreset.reset();
  $('format-size').textContent=settings.render_preset==='draft'?'1280 × 720':'1920 × 1080';
  const neonOption=$('render-preset').querySelector('[value="neon24"]');
  neonOption.hidden=neonOption.disabled=!(state.neon24 && isNeon(settings) && ['auto','cpu'].includes(settings.encoder));
  if($('render-preset').value==='neon24' && neonOption.disabled)$('render-preset').value='fast';
  $('format-fps').textContent=['draft','neon24'].includes(settings.render_preset)?'24 FPS':'30 FPS';
  $('render-preset-hint').textContent=settings.render_preset==='draft'?'720p / 24 fps: giảm thời gian dựng và độ chi tiết hình ảnh. Âm thanh AAC stereo 192 kbps.':settings.render_preset==='balanced'?'Full HD 1080p / 30 fps: ưu tiên chi tiết và hiệu quả nén, có thể dựng lâu hơn.':'Full HD 1080p / 30 fps: ưu tiên tốc độ dựng. Âm thanh AAC stereo 192 kbps.';
  if(techno&&settings.render_preset!=='draft')$('render-preset-hint').textContent=settings.render_preset==='balanced'?'Techno giữ 1080p/30fps, ưu tiên chi tiết; bitrate video tối đa 12 Mbps.':'Techno giữ 1080p/30fps, nén CPU nhanh hơn; bitrate video tối đa 8 Mbps. Có thể giảm chi tiết khi chuyển động mạnh; chọn Ưu tiên chất lượng nếu cần.';
  if(techno && settings.techno_effect==='cyber' && settings.render_preset!=='draft'){
    $('render-preset-hint').textContent=settings.render_preset==='balanced'
      ? 'Cyber 1080p/30 fps · Ưu tiên chi tiết khi rung mạnh. CPU dùng tối đa 16 Mbps.'
      : 'Cyber 1080p/30 fps · Cân bằng tốc độ và dung lượng (~4 GB/giờ, tối đa 10 Mbps).';
  }
  $('encoder-hint').textContent=settings.encoder==='auto'?'Tự động ưu tiên CPU trên máy có từ 8 luồng; máy ít luồng thử GPU trước. Tốc độ tùy phần cứng và hiệu ứng.':settings.encoder==='cpu'?'Dùng CPU; số luồng tự điều chỉnh theo máy. Độ phân giải và FPS theo chế độ xuất.':'Thử GPU đã chọn; nếu encoder gặp lỗi, ứng dụng thử bộ dựng khác. Độ phân giải và FPS theo chế độ xuất.';
  if(isNeon(settings) && ['auto','cpu'].includes(settings.encoder) && ['fast','neon24'].includes(settings.render_preset)){
    $('render-preset-hint').textContent=!state.neon24?'Mở lại START.cmd sau khi đóng máy chủ cũ để dùng Neon nhanh.':
      settings.render_preset==='neon24'?'Neon nhanh · 1080p/24 fps. Hai dải neon và chữ giữ theo nhạc. Chuyển động kém mượt hơn 30 fps.':
      'Hai dải neon · 1080p/30 fps. Chọn Neon nhanh để xuất ở 24 fps. CPU dùng tối đa 16 Mbps.';
  }
  if(settings.techno_effect==='phonk-aura' && settings.visualizer_mode==='techno' && settings.render_preset==='fast' && settings.encoder==='cpu'){
    $('encoder-hint').textContent='CPU mã hóa MP4. Khi cảnh và GPU hỗ trợ, GPU ghép ảnh và sóng để tăng tốc.';
  }
  $('heading-opacity').setAttribute('aria-valuetext',Math.round(settings.heading_opacity*100)+'% độ rõ chữ AURA');
  document.querySelectorAll('.swatch').forEach(node=>node.classList.toggle('selected',node.dataset.color===settings.color));
  for(const id of ['heading','title','subtitle','title-scale','subtitle-scale','title-position-x','title-position-y','title-offset-y','subtitle-offset-y','heading-opacity','composition-side']) $(id).disabled=imageOnly;
  document.querySelectorAll('[data-heading-opacity]').forEach(node=>{
    const selected=Math.abs(Number(node.dataset.headingOpacity)-settings.heading_opacity)<.001;
    node.classList.toggle('selected',selected);node.setAttribute('aria-pressed',String(selected));node.disabled=imageOnly;
  });
  $('heading-opacity-hint').textContent=imageOnly?'Chế độ giữ ảnh nguyên bản không phủ chữ mới. Chọn “Giữ ảnh & thêm chữ” để bật lại.':'Kéo sang phải để chữ AURA hiện rõ hơn. Mức này cũng áp dụng khi xuất MP4.';
  $('text-size-hint').textContent=imageOnly?'Chế độ giữ ảnh nguyên bản không thêm chữ mới. Chọn “Giữ ảnh & thêm chữ” để bật lại.':'100% là cỡ mặc định. Thay đổi áp dụng cho cả xem trước và MP4, không đổi độ phân giải hay FPS.';
  const centered=settings.composition_side==='center',subjectSide=settings.composition_side==='left'?'trái':'phải',textSide=settings.composition_side==='right'?'trái':'phải';
  $('mode-hint').textContent=ready?'Dùng nguyên thumbnail tràn khung, không phủ thêm AURA hay tiêu đề. Sóng và thanh thời lượng vẫn hoạt động.':clear?'Giữ thumbnail rõ nét bên trong khung, không crop, làm mờ hay phủ chữ mới. Nền mờ chỉ nằm ngoài khung.':centered?'Giữ toàn bộ thumbnail, đặt nhân vật ở giữa và chữ bên phải. Zoom cận cảnh tắt ở bố cục này.':settings.image_mode==='raw'?`Tách nhân vật cận cảnh bên ${subjectSide}, đặt chữ bên ${textSide}. Lần đầu có thể cần tải model.`:`Giữ ảnh gốc; đặt chữ bên ${textSide} theo bố cục mẫu.`;
  const auraActive=settings.techno_effect==='phonk-aura'&&settings.visualizer_mode==='techno';
  $('phonk-aura-controls').hidden=!auraActive;
  for (const el of document.querySelectorAll('#image-mode,#composition-side,#char-zoom,#mode-hint,label[for="image-mode"],label[for="composition-side"],label[for="char-zoom"]')) el.hidden=auraActive;
  if(auraActive){
    $('techno-controls').hidden=true;$('phonk-controls').hidden=true;$('quick-aura-wave').hidden=true;
    $('format-size').textContent=(settings.phonk_aura.output_height*16/9)+' × '+settings.phonk_aura.output_height;
    $('format-fps').textContent=settings.phonk_aura.fps+' FPS';
  }else if(phonkAura.layers || phonkAura.loadingLayers || phonkAura.pending.size){phonkAura.release();}
  state.frameError=false;state.dirty=true;saveProject();queuePreview();updateControls();
}
for(const id of Object.values(FIELD_IDS)) $(id).addEventListener($(id).type==='checkbox'||$(id).tagName==='SELECT'?'change':'input',syncSettings);
$('techno-effect').addEventListener('change',()=>{
  technoPreset.selectEffect($('techno-effect').value);state.frameError=false;state.dirty=true;
});
$('visualizer-mode').addEventListener('change',()=>{
  const nextMode=$('visualizer-mode').value;
  if(nextMode==='techno_mix'){
    if(lastVisualizerMode!=='techno_mix'){
      timelineBeforeMix={bar:$('show-timeline-bar').checked,times:$('show-timeline-times').checked};
    }
    if($('techno-beat-style').value==='classic')$('techno-beat-style').value='cyber_wave';
    if(['','pulse','aura_wave','record_label'].includes($('techno-effect').value))$('techno-effect').value='cyber';
    $('show-timeline-times').checked=false;$('show-timeline-bar').checked=false;
  }else{
    if(lastVisualizerMode==='techno_mix'){
      if(timelineBeforeMix){
        $('show-timeline-bar').checked=timelineBeforeMix.bar;
        $('show-timeline-times').checked=timelineBeforeMix.times;
        timelineBeforeMix=null;
      }else if(!$('show-timeline-bar').checked&&!$('show-timeline-times').checked){
        $('show-timeline-bar').checked=true;$('show-timeline-times').checked=true;
      }
    }
    if(nextMode==='techno')$('techno-beat-style').value='classic';
  }
  lastVisualizerMode=nextMode;
  syncSettings();
  if(state.base){
    const previous=document.createElement('canvas');previous.width=canvas.width;previous.height=canvas.height;
    previous.getContext('2d').drawImage(canvas,0,0);state.modeTransitionFrom=previous;
  }
  state.modeTransitionWaiting=Boolean(state.image?.id&&state.modeTransitionFrom);
  state.modeTransitionStart=0;state.previewKey=null;state.dirty=true;
  beatSpectrum.reset();technoPreset.reset();queuePreview(0);
});
$('vizzy-effect').addEventListener('change',syncSettings);
$('quick-aura-wave').addEventListener('click',()=>{
  $('techno-effect').value='aura_wave';
  $('visualizer-mode').value='techno';
  $('visualizer-mode').dispatchEvent(new Event('change', {bubbles:true}));
});
$('quick-speed').addEventListener('click',()=>{
  if(state.neon24 && isNeon(currentSettings())){
    $('encoder').value='cpu';$('render-preset').value='neon24';syncSettings();
    toast('Đã chọn Neon nhanh · Full HD 1080p / 24 fps.');
    return;
  }
  $('encoder').value='auto';$('render-preset').value='fast';syncSettings();
  toast('Đã chọn xuất nhanh Full HD 1080p / 30 fps, âm thanh AAC stereo.');
});
document.querySelectorAll('.swatch').forEach(node=>node.addEventListener('click',()=>{ $('theme-color').value=node.dataset.color;syncSettings(); }));
document.querySelectorAll('[data-heading-opacity]').forEach(node=>node.addEventListener('click',()=>{
  $('heading-opacity').value=node.dataset.headingOpacity;syncSettings();
}));

function bindDropZone(node,input,handler) {
  node.addEventListener('click',()=>input.click());
  if(node.tagName!=='BUTTON') node.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();input.click();}});
  for(const eventName of ['dragenter','dragover']) node.addEventListener(eventName,event=>{event.preventDefault();node.classList.add('drag-over');});
  for(const eventName of ['dragleave','drop']) node.addEventListener(eventName,event=>{event.preventDefault();node.classList.remove('drag-over');});
  node.addEventListener('drop',event=>handler([...event.dataTransfer.files]));
  input.addEventListener('change',()=>{handler([...input.files]);input.value='';});
}
async function selectImage(files) {
  const file=files[0]; if(!file) return;
  if(!/\.(png|jpe?g|webp)$/i.test(file.name)) {toast('Hãy chọn ảnh JPG, PNG hoặc WebP.',true);return;}
  if(file.size>30*1024**2){toast('Ảnh tối đa 30 MB. Hãy chọn ảnh nhỏ hơn.',true);return;}
  const oldUrl=state.image?.localUrl;
  state.uploads++; state.image={name:file.name,localUrl:URL.createObjectURL(file)};state.base=null;state.previewKey=null;state.previewLayoutKey=null;
  const selected=state.image;
  if(oldUrl) URL.revokeObjectURL(oldUrl);
  $('image-thumb').src=state.image.localUrl; $('image-name').textContent=file.name; $('image-info').textContent='Đang tải ảnh…';
  $('image-selected').hidden=false;$('image-drop').hidden=true;$('image-upload-progress').hidden=false;
  $('image-upload-progress').firstElementChild.style.width='0%';state.dirty=true;updateControls();
  try {
    const metadata=await uploadFile(file,percent=>{ if(state.image===selected)$('image-upload-progress').firstElementChild.style.width=percent+'%'; });
    if(state.image!==selected)return;
    state.image={...metadata,localUrl:selected.localUrl};
    $('image-info').textContent=`${metadata.width} × ${metadata.height} · ${formatBytes(metadata.bytes)}`;
    saveProject();queuePreview(0);
  } catch(error) {
    if(state.image!==selected)return;
    toast(error.message,true);if(state.image?.localUrl)URL.revokeObjectURL(state.image.localUrl);
    state.image=null;$('image-selected').hidden=true;$('image-drop').hidden=false;state.base=null;
  } finally {state.uploads--;if(!state.image||state.image.localUrl===selected.localUrl)$('image-upload-progress').hidden=true;updateControls();}
}
bindDropZone($('image-drop'),$('image-input'),selectImage);
$('change-image').addEventListener('click',()=>{if(!state.uploads)$('image-input').click();});
async function addAudio(files) {
  const added=[];
  for(const file of files) {
    if(!/\.(mp3|wav|flac|m4a|aac|ogg|opus)$/i.test(file.name)){toast('Bỏ qua định dạng chưa hỗ trợ: '+file.name,true);continue;}
    if(file.size>20*1024**3){toast(file.name+': mỗi tệp nhạc tối đa 20 GB.',true);continue;}
    if(state.audio.length>=300){toast('Mỗi bản mix tối đa 300 tệp nhạc.',true);break;}
    const track={localId:crypto.randomUUID(),name:file.name,bytes:file.size,uploading:true,percent:0};
    state.audio.push(track);added.push({file,track});state.uploads++;
  }
  renderTracks();updateControls();
  // Upload up to 3 audio files concurrently.
  const workers = [];
  let cursor = 0;
  async function uploadWorker() {
    while (cursor < added.length) {
      const idx = cursor++;
      const {file, track} = added[idx];
      try {
        const metadata=await uploadFile(file,percent=>{track.percent=percent;renderTracks();});
        Object.assign(track,metadata,{uploading:false});
      } catch(error) { track.uploading=false;track.error=error.message;toast(file.name+': '+error.message,true); }
      finally {state.uploads--;renderTracks();updateControls();saveProject();}
    }
  }
  for (let w = 0; w < Math.min(3, added.length); w++) workers.push(uploadWorker());
  await Promise.all(workers);
}
bindDropZone($('audio-drop'),$('audio-input'),addAudio);
$('add-audio').addEventListener('click',()=>$('audio-input').click());

function renderTracks() {
  const list=$('track-list');list.replaceChildren();
  state.audio.forEach((track,index)=>{
    const row=document.createElement('div');row.className='track-row'+(track.error?' failed':'');
    const number=document.createElement('span');number.className='track-number';number.textContent=String(index+1).padStart(2,'0');row.append(number);
    const playing=track.id===state.currentAudioId && !player.paused;
    const play=button('', 'track-play'+(playing?' active':''),()=>playTrack(track.id),playing?'pause':'play');
    play.setAttribute('aria-label',(playing?'Tạm dừng ':'Phát ')+track.name);play.disabled=!track.id||Boolean(track.error);row.append(play);
    const details=document.createElement('div');details.className='track-details';
    const name=document.createElement('span');name.className='track-name';name.textContent=track.name;name.title=track.name;details.append(name);
    const meta=document.createElement('div');meta.className='track-meta';
    meta.textContent=track.uploading?(track.percent===100?'Đang đọc audio…':'Đang tải '+track.percent+'%'):formatBytes(track.bytes)+' · '+(track.name.split('.').pop()||'audio').toUpperCase();details.append(meta);
    if(track.error){const error=document.createElement('p');error.className='track-error';error.textContent=track.error;details.append(error);}
    row.append(details);
    const duration=document.createElement('span');duration.className='track-duration';duration.textContent=track.duration?formatTime(track.duration):'—';row.append(duration);
    const moves=document.createElement('div');moves.className='track-move';
    for(const [offset,key,label] of [[-1,'up','Đưa bài lên'],[1,'down','Đưa bài xuống']]) {
      const move=button('','icon-button',()=>{const next=index+offset;[state.audio[index],state.audio[next]]=[state.audio[next],state.audio[index]];renderTracks();updateControls();saveProject();},key);
      move.setAttribute('aria-label',label);move.disabled=index+offset<0||index+offset>=state.audio.length;moves.append(move);
    }
    row.append(moves);
    const remove=button('','icon-button track-remove',()=>{
      if(track.id===state.currentAudioId){player.pause();player.removeAttribute('src');state.currentAudioId=null;}
      state.audio=state.audio.filter(item=>item!==track);renderTracks();updateControls();saveProject();state.dirty=true;
    },'close');remove.setAttribute('aria-label','Bỏ '+track.name);row.append(remove);list.append(row);
  });
  const count=readyTracks().length;
  $('track-count').textContent=String(count);
  $('playlist-summary').textContent=count?`${count} tệp nhạc · ${formatTime(totalDuration())} tổng thời lượng`:'Tự đọc audio, ghép nhạc và tạo sóng.';
  $('playlist-foot').hidden=!state.audio.length;
  $('audio-drop').hidden=state.audio.length>0;
}
function updateControls() {
  const hasAudio=readyTracks().length>0, busy=state.activeJob && !TERMINAL.has(state.activeJob.status);
  const ready=state.ready && Boolean(state.image?.id) && hasAudio && !state.uploads && !busy;
  $('preview-render').disabled=!ready;$('full-render').disabled=!ready;$('reset-button').disabled=Boolean(busy)||state.uploads>0;
  $('image-drop').disabled=state.uploads>0;$('change-image').disabled=state.uploads>0;
  $('play-button').disabled=!hasAudio;$('seek').disabled=!hasAudio;
  $('total-time').textContent=formatTime(totalDuration());
  const mix=totalDuration();
  $('export-summary').textContent=state.uploads?'Đang tải và đọc tệp của bạn…':ready?`${readyTracks().length} bài · ${formatTime(mix)} · ${$('visualizer-mode').value==='phonk-aura' ? phonkAura.settings.output_height+'p / '+phonkAura.settings.fps+'fps' : currentSettings().render_preset==='draft'?'720p / 24fps':currentSettings().render_preset==='neon24'?'1080p / 24fps':'1080p / 30fps'}`:!state.image?.id?'Thêm thumbnail và ít nhất một tệp nhạc.':!hasAudio?'Thêm nhạc để tạo sóng và dựng video.':busy?'Video đang được dựng trên máy của bạn.':'Đang kiểm tra bộ dựng video…';
  $('preview-placeholder').hidden=Boolean(state.base);
  $('preview-caption').textContent=!state.image?.id?'Chọn ảnh và nhạc để xem trước. Nhấn phát để kiểm tra sóng.':!hasAudio?'Bố cục đang hiển thị. Thêm nhạc để nghe và xem sóng.':currentSettings().shuffle?'Bản xuất sẽ xáo trộn bài. Trình nghe thử phát theo danh sách đang hiển thị.':'Nhấn phát để nghe và xem sóng theo chính audio đã chọn.';
  state.dirty=true;
}

function queuePreview(delay=650) { clearTimeout(previewTimer);previewTimer=setTimeout(updatePreview,delay); }
$('retry-preview').addEventListener('click',()=>queuePreview(0));
const NON_PREVIEW_KEYS = new Set(['techno_beat_style','techno_bounce','techno_sensitivity','techno_text','video_name','shuffle','seed','gpu','encoder','render_preset','wave_strength']);
function previewLayoutKey(imageId, settings) {
  const filtered = {};
  for (const [k, v] of Object.entries(settings)) { if (!NON_PREVIEW_KEYS.has(k)) filtered[k] = v; }
  if (filtered.phonk_aura && phonkAura.layerKeys) {
    const keys = ['background_id','artwork_id',...phonkAura.layerKeys];
    filtered.phonk_aura = Object.fromEntries(keys.map(key=>[key,settings.phonk_aura[key]]));
  }
  return JSON.stringify({image_id: imageId, settings: filtered});
}
async function updatePreview() {
  $('retry-preview').hidden=true;
  if(!state.image?.id)return;
  if(previewRunning){previewAgain=true;return;}
  const payload={image_id:state.image.id,settings:currentSettings()};
  const layoutKey=previewLayoutKey(payload.image_id,payload.settings);
  // If only beat-style/bounce/sensitivity/text changed, the server preview is identical.
  if(state.base && layoutKey===state.previewLayoutKey){
    state.previewKey=JSON.stringify(payload);
    if(state.modeTransitionWaiting){
      state.modeTransitionWaiting=false;
      state.modeTransitionStart=performance.now();
      state.dirty=true;
    }
    return;
  }
  const key=JSON.stringify(payload);
  if(key===state.previewKey)return;
  previewRunning=true;previewAgain=false;$('preview-loading').hidden=false;
  $('preview-state').lastChild.textContent='ĐANG CẬP NHẬT';
  try {
    let result;
    try {
      result=await post('/api/preview',payload);
    } catch(error) {
      const oldEffectSchema=error.status===422 && Array.isArray(error.detail) &&
        error.detail.some(issue=>issue.loc?.at(-1)==='techno_effect' && issue.type==='literal_error');
      if(payload.settings.techno_effect!=='aura_wave'||!oldEffectSchema) throw error;
      // Older running servers can supply the background. The browser draws the wave itself.
      result=await post('/api/preview',{...payload,settings:{...payload.settings,
        techno_effect:'pulse',techno_shake:payload.settings.techno_shake*.25}});
    }
    if($('visualizer-mode').value==="vizzy" && !result.vizzy_windows){
      throw new Error("Aura Studio đang chạy bản cũ. Hãy đóng cửa sổ server, mở lại START.cmd rồi tải lại trang.");
    }
    const image=new Image();image.src=result.image_url;await image.decode();
    if(result.aura && layoutKey===previewLayoutKey(state.image?.id,currentSettings()))await phonkAura.loadLayers(result.aura);
    let technoLayers=null;
    if(result.techno_layers){
      const rest=new Image(),peak=new Image();rest.src=result.techno_layers.rest_url;peak.src=result.techno_layers.peak_url;
      await Promise.all([rest.decode(),peak.decode()]);technoLayers={rest,peak,shake_px:result.techno_layers.shake_px};
    }
    let cleanCard=null;
    if(result.intro_url){try{cleanCard=new Image();cleanCard.src=result.intro_url;await cleanCard.decode();}catch{cleanCard=null;}}
    const currentLayoutKey=previewLayoutKey(state.image?.id,currentSettings());
    if(layoutKey===currentLayoutKey) {
      if(state.vizzyVideo){state.vizzyVideo.pause();state.vizzyVideo.removeAttribute("src");state.vizzyVideo.load();}
      state.vizzyVideo=null;
      if(result.vizzy_clip){
        const video=document.createElement("video"),fg=new Image();
        video.muted=true;video.loop=true;video.preload="auto";video.src=result.vizzy_clip;
        fg.src=result.image_url+"/vizzy-foreground";
        state.vizzyVideo=video;state.vizzyForeground=fg;
      }
      state.vizzyWindows=result.vizzy_windows;state.vizzy=result.vizzy;state.base=image;state.cleanCard=cleanCard;state.layout=result.layout;
      state.previewKey=JSON.stringify({image_id:state.image?.id,settings:currentSettings()});
      state.previewLayoutKey=layoutKey;
      state.technoLayers=technoLayers;
      if(state.modeTransitionWaiting){state.modeTransitionWaiting=false;state.modeTransitionStart=performance.now();}
      state.dirty=true;updateControls();
    } else previewAgain=true;
  } catch(error) {
    if(state.modeTransitionWaiting){state.modeTransitionWaiting=false;state.modeTransitionFrom=null;state.dirty=true;}
    if(layoutKey===previewLayoutKey(state.image?.id,currentSettings())){
      $('retry-preview').hidden=false;
      toast(error.name==='TimeoutError'?'Studio chưa trả lời sau 60 giây. Hãy thử lại bố cục.':error.message,true);
    }
  }
  finally {
    previewRunning=false;$('preview-loading').hidden=true;
    // Keep a real dot plus text rather than changing the indicator's child nodes.
    $('preview-state').replaceChildren(Object.assign(document.createElement('span'),{className:'status-dot'}),document.createTextNode('XEM TRƯỚC'));
    if(previewAgain){previewAgain=false;queuePreview(0);}
  }
}

function ensureAudioGraph() {
  if(!audioContext) {
    const AudioContextClass=window.AudioContext||window.webkitAudioContext;
    if(!AudioContextClass)return;
    audioContext=new AudioContextClass({sampleRate:44100});const source=audioContext.createMediaElementSource(player);
    analyser=audioContext.createAnalyser();analyser.fftSize=2048;analyser.smoothingTimeConstant=0;
    frequencies=new Float32Array(analyser.frequencyBinCount);timeSamples=new Float32Array(2048);
    magnitudes=new Float32Array(analyser.frequencyBinCount);beatSpectrum=new AuraSpectrum(audioContext.sampleRate);
    recordAnalyser=audioContext.createAnalyser();recordAnalyser.fftSize=32768;
    recordSamples=new Float32Array(recordAnalyser.fftSize);source.connect(recordAnalyser);
    source.connect(analyser);analyser.connect(audioContext.destination);
  }
  if(audioContext.state==='suspended')audioContext.resume().catch(()=>{});
}
function mixElapsed() {
  const tracks=readyTracks(), index=tracks.findIndex(track=>track.id===state.currentAudioId);
  if(index<0)return 0;
  return tracks.slice(0,index).reduce((sum,track)=>sum+track.duration,0)+player.currentTime;
}
// Sample the exporter's envelopes independently of display refresh rate.
const cyberChunks = new Map();
function cyberSignal(track, seconds, settings) {
  if (!track || (settings.techno_effect!=='cyber' && !isNeon(settings)))return null;
  const neon=state.neon24 && isNeon(settings) &&
    ['fast','neon24'].includes(settings.render_preset) && ['auto','cpu'].includes(settings.encoder);
  if (!neon && (settings.visualizer_mode!=='techno_mix' ||
      !['cyber_wave','veed_formation_thin_aligned','veed_formation_aligned'].includes(settings.techno_beat_style))) return null;
  const tracks=readyTracks(), pos=tracks.findIndex(item=>item.id===track.id);
  if(pos<0)return null;
  const elapsed=tracks.slice(0,pos).reduce((sum,item)=>sum+item.duration,0)+seconds;
  const duration=tracks.reduce((sum,item)=>sum+item.duration,0);
  const fps=settings.render_preset==='neon24'?24:30, stride=10*fps;
  const frame=Math.max(0,Math.min(Math.ceil(duration*fps)-1,Math.floor(elapsed*fps+1e-7))), chunk=Math.floor(frame/stride);
  const load=index=>{
    const args={audio_id:tracks[0].id,chunk:index,style:settings.techno_beat_style,
      bounce:settings.techno_bounce,sensitivity:settings.techno_sensitivity};
    if(neon)args.fps=fps;
    if(settings.techno_effect==='dream')args.effect='dream';
    if(tracks.length>1)args.following_ids=tracks.slice(1).map(item=>item.id);
    const key=JSON.stringify(args);
    if(!cyberChunks.has(key)){
      const entry={};
      cyberChunks.set(key,entry);
      if(cyberChunks.size>5)cyberChunks.delete(cyberChunks.keys().next().value);
      entry.ready=post('/api/cyber/analysis',args).then(data=>{
        entry.frames=data.frames;state.dirty=true;
      }).catch(()=>{entry.failed=true;});
    }
    return cyberChunks.get(key);
  };
  const entry=load(chunk);
  if(frame%stride>=7*fps && (chunk+1)*10<duration)load(chunk+1);
  return {ready:entry.ready,values:entry.frames?.[frame%stride]};
}
let audioSelection = 0;
async function setAudioSource(track,seconds,play) {
  if(!track)return;
  const selection = ++audioSelection;
  const changed=state.currentAudioId!==track.id;
  state.currentAudioId=track.id;state.pendingSeek=seconds;
  if(changed){beatSpectrum.reset();technoPreset.reset();player.src=track.url;player.load();}
  else if(player.readyState>=1){player.currentTime=Math.min(seconds,Math.max(0,player.duration-.01));state.pendingSeek=0;}
  const signal=cyberSignal(track,seconds,currentSettings());
  if(signal && play){
    await Promise.race([signal.ready,new Promise(resolve=>setTimeout(resolve,800))]);
    if(selection!==audioSelection || state.currentAudioId!==track.id)return;
  }
  if(currentSettings().techno_effect==='phonk-aura'){
    await phonkAura.ensureAnalysis(track.id,seconds);
    if(selection!==audioSelection || state.currentAudioId!==track.id)return;
  }
  if(play) {
    ensureAudioGraph();
    try {await player.play();} catch(error){toast('Chưa phát được nhạc trong trình duyệt. Bạn vẫn có thể dựng MP4.',true);}
  }
  renderTracks();state.dirty=true;
}
async function playTrack(id) {
  const track=readyTracks().find(item=>item.id===id);if(!track)return;
  if(state.currentAudioId===id&&!player.paused){player.pause();return;}
  await setAudioSource(track,state.currentAudioId===id?player.currentTime:0,true);
}
$('play-button').addEventListener('click',async()=>{
  if(!player.paused){player.pause();return;}
  const tracks=readyTracks(), current=tracks.find(track=>track.id===state.currentAudioId);
  const resume=current&&mixElapsed()<totalDuration()-.05;
  await setAudioSource(resume?current:tracks[0],resume?player.currentTime:0,true);
});
$('seek').addEventListener('input',()=>{
  beatSpectrum.reset();
  let target=Number($('seek').value)/1000*totalDuration(); const tracks=readyTracks();
  for(let i=0;i<tracks.length;i++) {
    if(target<tracks[i].duration || i===tracks.length-1){setAudioSource(tracks[i],Math.min(target,tracks[i].duration-.01),!player.paused);break;}
    target-=tracks[i].duration;
  }
});
player.addEventListener('loadedmetadata',()=>{if(state.pendingSeek>0){player.currentTime=Math.min(state.pendingSeek,Math.max(0,player.duration-.01));state.pendingSeek=0;}state.dirty=true;});
for(const eventName of ['play','pause'])player.addEventListener(eventName,()=>{$('play-button').replaceChildren(icon(player.paused?'play':'pause'));$('play-button').setAttribute('aria-label',player.paused?'Phát nhạc xem sóng':'Tạm dừng nhạc');renderTracks();state.dirty=true;});
player.addEventListener('timeupdate',()=>{$('play-time').textContent=formatTime(mixElapsed());$('seek').value=String(totalDuration()?mixElapsed()/totalDuration()*1000:0);state.dirty=true;});
player.addEventListener('ended',()=>{const tracks=readyTracks(),index=tracks.findIndex(track=>track.id===state.currentAudioId);if(index>=0&&index<tracks.length-1)setAudioSource(tracks[index+1],0,true);});
player.addEventListener('error',()=>{if(player.getAttribute('src'))toast('Trình duyệt chưa phát được định dạng này. Bộ dựng vẫn có thể xử lý tệp audio.',true);});

function roundRect(x,y,w,h,r) { ctx.beginPath();ctx.roundRect(x,y,w,h,r); }
function drawModeTransition() {
  if(!state.modeTransitionFrom||state.modeTransitionWaiting||!state.modeTransitionStart)return;
  const progress=Math.min(1,(performance.now()-state.modeTransitionStart)/360);
  if(progress>=1){state.modeTransitionFrom=null;state.modeTransitionStart=0;return;}
  ctx.save();ctx.globalAlpha=1-progress;ctx.drawImage(state.modeTransitionFrom,0,0,canvas.width,canvas.height);ctx.restore();
}
function drawTimeline(L,settings,elapsed,total) {
  if(!settings.show_timeline_bar)return;
  const ratio=total?Math.min(1,elapsed/total):0,color=settings.visualizer_mode!=='phonk'?settings.techno_color:settings.color;
  const reference=settings.style==='youtube';
  ctx.save();roundRect(L.bar_x,L.bar_y,L.bar_w,L.bar_h,L.bar_h/2);ctx.clip();
  ctx.fillStyle=reference?'rgba(160,175,160,.86)':'rgba(80,80,80,.82)';ctx.fillRect(L.bar_x,L.bar_y,L.bar_w,L.bar_h);
  ctx.fillStyle=color;ctx.fillRect(L.bar_x,L.bar_y,L.bar_w*ratio,L.bar_h);ctx.restore();
  const dotX=L.bar_x+L.bar_w*ratio,dotY=L.bar_y+L.bar_h/2;
  ctx.save();ctx.shadowBlur=14;ctx.shadowColor=color;ctx.fillStyle=color;ctx.beginPath();ctx.arc(dotX,dotY,reference?8:7,0,Math.PI*2);ctx.fill();ctx.restore();
  if(settings.show_timeline_times){
    ctx.font=`900 ${L.timer_size}px Montserrat,Arial,sans-serif`;ctx.fillStyle=reference?'#d0d7d0':color;ctx.textBaseline='top';ctx.textAlign='left';
    ctx.fillText(formatTime(elapsed,!reference&&total>=3600),L.bar_x+(reference?4:0),L.timer_y);
    ctx.textAlign='right';ctx.fillStyle=reference?'#d0d7d0':'#ffffff';ctx.fillText(formatTime(total,total>=3600),L.bar_x+L.bar_w-(reference?10:0),L.timer_y);
  }
}
function introPreviewBase(settings,elapsed) {
  return state.base;
}
function drawIntroCard(settings,elapsed,total) {
  const card=state.cleanCard,L=state.layout;
  if(!settings.intro_animation||settings.image_mode==='ready'||settings.image_mode==='clear'||!card||!L||elapsed>=2||settings.visualizer_mode!=='phonk')return;
  const right=settings.composition_side==='right',cx=L.card_x+(right?.25:.75)*L.card_w+L.card_w*settings.title_position_x/100*(right?1:-1),cy=L.card_y+L.card_h/2+settings.title_position_y;
  const ease=p=>{p=Math.max(0,Math.min(1,p));return 1-(1-p)**3;},t=elapsed;
  ctx.save();ctx.beginPath();ctx.rect(L.card_x,L.card_y,L.card_w,L.card_h);ctx.clip();
  ctx.drawImage(card,L.card_x,L.card_y,L.card_w,L.card_h);
  // Translucent frosting settles into the permanent blurred text panel.
  const blur=1-ease(t/1.8),g=ctx.createLinearGradient(L.card_x,L.card_y,L.card_x+L.card_w,L.card_y);
  if(right){g.addColorStop(0,`rgba(230,238,244,${.17*blur})`);g.addColorStop(.55,`rgba(230,238,244,${.17*blur})`);g.addColorStop(.72,'rgba(230,238,244,0)');g.addColorStop(1,'rgba(230,238,244,0)');}
  else{g.addColorStop(0,'rgba(230,238,244,0)');g.addColorStop(.28,'rgba(230,238,244,0)');g.addColorStop(.45,`rgba(230,238,244,${.17*blur})`);g.addColorStop(1,`rgba(230,238,244,${.17*blur})`);}
  ctx.fillStyle=g;ctx.fillRect(L.card_x,L.card_y,L.card_w,L.card_h);
  const aura=ease((t-.1)/1.9),headingX=L.card_x+(right?.25:.75)*L.card_w+(right?220:-220)*(1-aura),alpha=settings.heading_opacity*Math.min(1,t/1.2);
  ctx.save();ctx.beginPath();ctx.rect(right?L.card_x:L.card_x+L.card_w/2,L.card_y,L.card_w/2,L.card_h);ctx.clip();
  if(settings.heading.trim()){ctx.globalAlpha=alpha;ctx.fillStyle='#fff';ctx.font='900 300px Montserrat,Arial,sans-serif';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(settings.heading,headingX,L.card_y+195,Math.min(1080,L.card_w/2));}ctx.restore();ctx.globalAlpha=1;
  const reveal=ease((t-.25)/1.05),dy=24*(1-reveal);
  if(reveal){
    ctx.globalAlpha=reveal;ctx.fillStyle=settings.color;
    ctx.textAlign='center';ctx.textBaseline='middle';if(settings.title.trim()){ctx.fillStyle=settings.color;ctx.font=`800 ${70*settings.title_scale/100}px Montserrat,Arial,sans-serif`;ctx.fillText(settings.title,cx,cy-55+dy+settings.title_offset_y,700);}
    if(settings.subtitle.trim()){ctx.fillStyle='#fff';ctx.font=`900 ${94*settings.subtitle_scale/100}px Montserrat,Arial,sans-serif`;ctx.fillText(settings.subtitle,cx,cy+60+dy+settings.subtitle_offset_y,760);}ctx.globalAlpha=1;
  }
  const tp=settings.show_timeline_bar?ease((t-.45)/.95):0;
  if(tp){const x0=L.bar_x,x1=x0+L.bar_w,y=L.bar_y;ctx.globalAlpha=tp;ctx.fillStyle='#fff';ctx.font='700 20px Montserrat,Arial,sans-serif';ctx.textBaseline='bottom';if(settings.show_timeline_times){ctx.textAlign='left';ctx.fillText('00:00',x0,y-7);ctx.textAlign='right';ctx.fillText(formatTime(total,total>=3600),x1,y-7);}ctx.fillStyle='rgba(190,205,200,.88)';roundRect(x0,y,L.bar_w,L.bar_h,L.bar_h/2);ctx.fill();ctx.fillStyle=settings.color;roundRect(x0,y,Math.max(1,L.bar_w*t/Math.max(total,1)),L.bar_h,L.bar_h/2);ctx.fill();ctx.beginPath();ctx.arc(x0+L.bar_w*t/Math.max(total,1),y+L.bar_h/2,7,0,Math.PI*2);ctx.fill();ctx.globalAlpha=1;}
  ctx.restore();
}
function drawRecordLabel(settings){
  const [low,high,bands,segments]=state.vizzy;
  ctx.drawImage(state.base,0,0,canvas.width,canvas.height);
  const video=state.vizzyVideo,fg=state.vizzyForeground;
  if(video?.readyState>=2 && fg?.naturalWidth && Number.isFinite(video.duration)){
    const target=mixElapsed()%video.duration;
    if(Math.abs(target-video.currentTime)>.18)video.currentTime=target;
    if(player.paused)video.pause();else if(video.paused)video.play().catch(()=>{});
    ctx.drawImage(video,0,0,canvas.width,canvas.height);
    ctx.drawImage(fg,0,0,canvas.width,canvas.height);
  }
  const rate=audioContext?.sampleRate||44100;
  const windows=state.vizzyWindows||[[172,"gaussian"]];
  const key=JSON.stringify([rate,low,high,bands,windows]);
  if(recordKernel?.key!==key){
    recordKernel={key,banks:windows.map(([ms,taper])=>{
      const n=Math.floor(Math.round(rate*ms/1000)/8);
      const window=Array.from({length:n},(_,j)=>{
        const cosine=Math.cos(2*Math.PI*j/(n-1));
        if(taper==="hann")return .5-.5*cosine;
        if(taper==="hamming")return .54-.46*cosine;
        return Math.exp(-.5*((j-(n-1)/2)/(n/6))**2);
      });
      const norm=2/window.reduce((a,b)=>a+b,0);
      return {pcm:new Float32Array(n),filters:Array.from({length:bands},(_,i)=>{
        const re=new Float32Array(n),im=new Float32Array(n);
        const step=2*Math.PI*(low+(high-low)*i/(bands-1))*8/rate;
        for(let j=0;j<n;j++){re[j]=norm*window[j]*Math.cos(step*j);im[j]=norm*window[j]*Math.sin(step*j);}
        return {re,im};
      })};
    })};
  }
  const active=recordAnalyser&&!player.paused;
  if(active)recordAnalyser.getFloatTimeDomainData(recordSamples);
  const spectra=recordKernel.banks.map(({pcm,filters})=>{
    pcm.fill(0);
    if(active){
      const start=recordSamples.length-pcm.length*8;
      for(let j=0;j<pcm.length;j++)for(let k=0;k<8;k++)pcm[j]+=(recordSamples[start+j*8+k]||0)/8;
    }
    return filters.map(({re,im})=>{
      let a=0,b=0;for(let j=0;j<pcm.length;j++){a+=pcm[j]*re[j];b+=pcm[j]*im[j];}
      return Math.hypot(a,b);
    });
  });
  ctx.save();ctx.scale(canvas.width/1920,canvas.height/1080);
  const kick=.2*Math.max(...spectra[0]);
  for(const [index,[x0,y0,x1,y1,dx,dy,thickness,color]] of segments.entries()){
    const levels=spectra[Math.min(index,spectra.length-1)];
    ctx.fillStyle=color;
    const effect=settings.techno_effect;
    if(effect==="aria_edge"){
      ctx.fillStyle="rgba(0,0,0,"+(.50*Math.exp(-12*settings.techno_bounce*Math.sqrt(kick)))+")";
      ctx.fillRect(0,92,1920,899);
      continue;
    }
    if(["neon_drink","anime_dubstep","phonk-aura"].includes(effect)){
      ctx.beginPath();
      for(let i=0;i<bands;i++){
        const u=i/(bands-1);
        const h=245*(1-Math.exp(-3.8*settings.techno_bounce*Math.sqrt(settings.techno_sensitivity*levels[i])));
        const x=x0+(x1-x0)*u,y=y0+dy*h*Math.sin(Math.PI*u);
        if(i===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);
      }
      ctx.closePath();ctx.fill();
      continue;
    }
    levels.forEach((amp,i)=>{
      if(effect==="white_visualizer" && i%4 || effect==="syrex" && i%2)return;
      const h=245*(1-Math.exp(-3.8*settings.techno_bounce*Math.sqrt(settings.techno_sensitivity*(amp+kick))));
      const u=i/(bands-1),x=x0+(x1-x0)*u,y=y0+(y1-y0)*u,r=thickness/2;
      ctx.beginPath();ctx.roundRect(Math.min(x,x+dx*h)-r,Math.min(y,y+dy*h)-r,
        thickness+Math.abs(dx*h),thickness+Math.abs(dy*h),effect==="record_label"?r:0);ctx.fill();
    });
  }
  ctx.restore();
}
function drawFrame() {
  if(state.modeTransitionWaiting&&state.modeTransitionFrom){ctx.drawImage(state.modeTransitionFrom,0,0,canvas.width,canvas.height);return;}
  if(!state.base){ctx.fillStyle='#090e0c';ctx.fillRect(0,0,1920,1080);return;}
  const L=state.layout, settings=currentSettings(), color=settings.color,
    total=totalDuration(), elapsed=Math.min(mixElapsed(),total),ratio=total?Math.min(1,elapsed/total):0;
  if(settings.visualizer_mode==='techno'&&settings.techno_effect==='phonk-aura'){
    const track=readyTracks().find(item=>item.id===state.currentAudioId);
    phonkAura.draw(ctx,phonkAura.signal(track?.id,player.currentTime||0,track?.duration||0),mixElapsed(),!player.paused);
    drawModeTransition();return;
  }
  if(settings.visualizer_mode==='techno'&&$('visualizer-mode').value==='vizzy'&&state.vizzy){
    drawRecordLabel(settings);drawModeTransition();return;
  }
  if(settings.visualizer_mode!=='phonk') {
    let analysis=null;
    if(settings.techno_effect==='aura_wave'||settings.techno_effect==='mix'||settings.techno_beat_style!=='classic'||settings.visualizer_mode==='techno_mix'){
      if(analyser&&!player.paused){
        analyser.getFloatTimeDomainData(timeSamples);
        analysis=AuraSpectrum.analyzePCM(timeSamples,audioContext?.sampleRate||44100);
      }
    }
    if(analyser&&!player.paused){analyser.smoothingTimeConstant=0;analyser.getByteFrequencyData(technoFrequencyBytes);}
    else technoFrequencyBytes.fill(0);
    const cyberFrame=settings.techno_effect==='cyber' || isNeon(settings) ? cyberSignal(readyTracks().find(t=>t.id===state.currentAudioId),player.currentTime,settings)?.values : null;
    const fps=settings.render_preset==='neon24'?24:30;
    technoPreset.render(ctx,canvas,technoFrequencyBytes,introPreviewBase(settings,elapsed),{text:settings.techno_text,accent:settings.techno_color,
      effect:settings.techno_effect,mode:settings.visualizer_mode,beatStyle:settings.techno_beat_style,bounceIntensity:settings.techno_bounce,shakeIntensity:settings.techno_shake,
      strength:settings.wave_strength,sensitivity:settings.techno_sensitivity,analysis,cyberFrame,elapsed:cyberFrame?Math.floor(elapsed*fps+1e-7)/fps:elapsed,fps,layers:state.technoLayers,live:!cyberFrame&&!player.paused});
    drawTimeline(L,settings,elapsed,total);
    drawModeTransition();
    return;
  }
  ctx.drawImage(introPreviewBase(settings,elapsed),0,0,1920,1080);
  if(analyser)analyser.smoothingTimeConstant=0;
  drawTimeline(L,settings,elapsed,total);
  drawIntroCard(settings,elapsed,total);
  let rms=0;
  if(analyser&&!player.paused) {
    analyser.getFloatFrequencyData(frequencies);analyser.getFloatTimeDomainData(timeSamples);
    for(let i=0;i<frequencies.length;i++)magnitudes[i]=Math.pow(10,frequencies[i]/20)*2;
    for(const sample of timeSamples)rms+=sample*sample;
    rms=Math.sqrt(rms/timeSamples.length);
  } else if(magnitudes) magnitudes.fill(0);
  const values=beatSpectrum.update(magnitudes||[],rms,settings.wave_strength);
  const bottom=L.wave_y+L.wave_h-3,height=L.wave_h-15;
  const points=[];
  for(let i=0;i<values.length;i++) {
    points.push([L.wave_x+i/(values.length-1)*(L.wave_w-1),bottom-values[i]*height]);
  }
  const curve=()=>{
    ctx.beginPath();ctx.moveTo(...points[0]);
    for(let i=1;i<points.length-1;i++)ctx.quadraticCurveTo(...points[i],(points[i][0]+points[i+1][0])/2,(points[i][1]+points[i+1][1])/2);
    ctx.lineTo(...points[points.length-1]);
  };
  ctx.save();ctx.beginPath();ctx.rect(L.wave_x,L.wave_y,L.wave_w,L.wave_h);ctx.clip();
  curve();ctx.lineTo(L.wave_x+L.wave_w-1,bottom);ctx.lineTo(L.wave_x,bottom);ctx.closePath();
  const fill=ctx.createLinearGradient(0,bottom-height,0,bottom);fill.addColorStop(0,color+'88');fill.addColorStop(1,color+'16');ctx.fillStyle=fill;ctx.fill();
  curve();ctx.strokeStyle=color;ctx.lineWidth=3;ctx.shadowColor=color;ctx.shadowBlur=9;ctx.stroke();ctx.restore();
  drawModeTransition();
}
let lastFrame=0;
function animate(now) {
  if(now-lastFrame>($('visualizer-mode').value==='phonk-aura'?15:32)&&!state.frameError&&(state.dirty||!player.paused||beatSpectrum.values.some(v=>v>.0005)||(technoPreset.hasActiveTail?technoPreset.hasActiveTail():(technoPreset.kickPulse>.0005||technoPreset.bottomBars.some(v=>v>.0005)||technoPreset.smoothedBars.some(v=>v>.0005)))||state.modeTransitionFrom)) {
    try{drawFrame();state.dirty=false;}
    catch(error){state.frameError=true;state.dirty=false;console.error('Aura preview frame failed:',error);}
    lastFrame=now;
  }
  requestAnimationFrame(animate);
}
requestAnimationFrame(animate);
document.fonts.ready.then(()=>{state.dirty=true;});

async function startRender(mode) {
  if(!state.image?.id||!readyTracks().length)return;
  $('preview-render').disabled=true;$('full-render').disabled=true;player.pause();
  try {
    const job=await post('/api/jobs',{image_id:state.image.id,audio_ids:readyTracks().map(t=>t.id),settings:currentSettings(),mode,preview_seconds:15});
    state.activeJob=job;saveProject();showJob(job);pollJob(job.id);
  } catch(error){toast(error.message,true);updateControls();}
}
$('preview-render').addEventListener('click',()=>startRender('preview'));
$('full-render').addEventListener('click',()=>startRender('full'));
const STAGE_NAMES={queued:'Chờ dựng',prepare:'Chuẩn bị',layout:'Dựng ảnh và chữ',audio:'Xử lý nhạc',render:'Dựng sóng & video',completed:'Hoàn thành',failed:'Có lỗi',cancelled:'Đã hủy',interrupted:'Bị gián đoạn'};
function showJob(job) {
  const finished=TERMINAL.has(job.status),completed=job.status==='completed';
  $('render-idle').hidden=true;$('job-status').hidden=false;
  $('job-kicker').textContent=completed?'BẢN MIX CỦA BẠN ĐÃ SẴN SÀNG':finished?'BẢN DỰNG ĐÃ DỪNG':job.mode==='preview'?'ĐANG TẠO BẢN THỬ 15 GIÂY':'ĐANG TẠO VIDEO';
  $('job-message').textContent=job.message||STAGE_NAMES[job.stage]||'Đang xử lý…';
  const detail=[];
  if(job.render_duration)detail.push(formatTime(job.render_duration)+' video');
  if(job.bytes)detail.push(formatBytes(job.bytes));
  if(job.encoder)detail.push(({libx264:'CPU',h264_amf:'GPU AMD',h264_nvenc:'GPU NVIDIA'})[job.encoder]||job.encoder);
  if(job.speed>0&&!finished)detail.push(job.speed.toFixed(1)+'× tốc độ');
  if(job.eta_seconds>1&&!finished)detail.push('Còn khoảng '+formatTime(job.eta_seconds));
  $('job-detail').textContent=detail.join(' · ');
  $('render-progress-fill').style.width=Math.round(Math.max(0,Math.min(1,job.progress||0))*100)+'%';
  $('job-percent').textContent=Math.round((job.progress||0)*100)+'%';$('job-phase').textContent=STAGE_NAMES[job.stage]||job.stage;
  $('cancel-render').hidden=finished;$('cancel-render').disabled=false;
  $('job-error').hidden=!job.error;$('job-error-text').textContent=job.error||'';
  $('job-result').hidden=!completed;$('back-to-edit').hidden=!finished;
  if(completed){$('download-video').href=job.download_url;$('download-tracklist').href=job.tracklist_url;}
  updateControls();
}
async function pollJob(id) {
  clearTimeout(pollTimer);
  try {
    const job=await api('/api/jobs/'+id);
    if(state.activeJob?.id!==id)return;
    const wasFinished=TERMINAL.has(state.activeJob.status);state.activeJob=job;showJob(job);saveProject();
    if(TERMINAL.has(job.status)) {
      if(!wasFinished&&job.status==='completed')toast('Video đã sẵn sàng. Bạn có thể xem và tải MP4.');
      if(!wasFinished&&job.status==='completed'&&job.mode==='preview')watchJob(job);
      refreshHistoryCount();return;
    }
  }catch(error){$('job-detail').textContent='Đang kết nối lại với máy chủ… Giữ cửa sổ Aura Studio mở.';}
  if(state.activeJob?.id===id)pollTimer=setTimeout(()=>pollJob(id),1200);
}
$('cancel-render').addEventListener('click',async()=>{
  if(!state.activeJob)return;$('cancel-render').disabled=true;
  try {state.activeJob=await post('/api/jobs/'+state.activeJob.id+'/cancel',{});showJob(state.activeJob);saveProject();}
  catch(error){toast(error.message,true);$('cancel-render').disabled=false;}
});
$('back-to-edit').addEventListener('click',()=>{state.activeJob=null;clearTimeout(pollTimer);$('job-status').hidden=true;$('render-idle').hidden=false;saveProject();updateControls();});
function watchJob(job) {player.pause();$('result-title').textContent=(job.mode==='preview'?'Bản thử MP4 · đúng bộ xuất: ':'')+job.settings.video_name;$('result-video').src=job.video_url;if(!$('result-dialog').open)$('result-dialog').showModal();}
$('watch-result').addEventListener('click',()=>{if(state.activeJob?.status==='completed')watchJob(state.activeJob);});
$('result-dialog').addEventListener('close',()=>$('result-video').pause());

async function refreshHistoryCount() {
  try{const {jobs}=await api('/api/jobs');$('history-count').textContent=String(jobs.length);$('history-count').hidden=!jobs.length;}catch(_){}
}
async function loadHistory() {
  const list=$('history-list');list.replaceChildren();const loading=document.createElement('p');loading.className='history-empty';loading.textContent='Đang mở thư viện…';list.append(loading);
  try {
    const {jobs}=await api('/api/jobs');list.replaceChildren();
    if(!jobs.length){loading.textContent='Video bạn tạo sẽ được lưu ở đây.';list.append(loading);return;}
    for(const job of jobs) {
      const row=document.createElement('article');row.className='history-card';
      if(job.thumbnail_url){const img=document.createElement('img');img.src=job.thumbnail_url;img.alt='Bố cục '+job.settings.video_name;row.append(img);}
      else{const placeholder=document.createElement('div');placeholder.className='history-placeholder';placeholder.append(icon('music'));row.append(placeholder);}
      const info=document.createElement('div');info.className='history-info';
      const title=document.createElement('h3');title.textContent=job.settings.video_name;info.append(title);
      const date=document.createElement('p');date.textContent=new Date(job.created*1000).toLocaleString('vi-VN')+' · '+(job.mode==='preview'?'Bản thử':'Bản đầy đủ');info.append(date);
      const status=document.createElement('p');status.className='history-status';status.textContent=STAGE_NAMES[job.stage]||job.status;info.append(status);
      const actions=document.createElement('div');actions.className='history-actions';
      if(job.status==='completed') {
        actions.append(button('Xem video','button button-small button-ghost',()=>watchJob(job),'play'));
        const download=document.createElement('a');download.className='button button-small button-primary';download.href=job.download_url;download.textContent='Tải MP4';download.setAttribute('download','');actions.append(download);
      }
      if(!TERMINAL.has(job.status))actions.append(button('Xem tiến trình','button button-small button-ghost',()=>{state.activeJob=job;showJob(job);pollJob(job.id);$('history-dialog').close();saveProject();}));
      else actions.append(button('Dùng lại thiết kế','button button-small button-ghost',async()=>{
        if(state.activeJob&&!TERMINAL.has(state.activeJob.status)){toast('Hãy chờ hoặc hủy bản dựng hiện tại trước.',true);return;}
        await restoreAssets({settings:job.settings,image_id:job.image_id,audio_ids:job.audio_ids});state.activeJob=null;$('job-status').hidden=true;$('render-idle').hidden=false;$('history-dialog').close();saveProject();updateControls();
      }));
      info.append(actions);row.append(info);list.append(row);
    }
  }catch(error){list.replaceChildren();loading.textContent=error.message;list.append(loading);}
}
async function loadResources() {
  const list=$('resources-list');list.textContent='Đang đọc dung lượng…';
  try {
    const {resources}=await api('/api/resources');list.replaceChildren();
    const groups=[['Video và lịch sử',['job']],['Ảnh và nhạc tải lên',['upload']],['Ảnh tách nền, xem trước và tệp dựng tạm',['subject','preview','work']]];
    for(const [label,kinds] of groups) {
      const heading=document.createElement('h3');heading.textContent=label;list.append(heading);
      const items=resources.filter(item=>kinds.includes(item.kind));
      if(!items.length){const empty=document.createElement('p');empty.className='history-empty';empty.textContent='Chưa có tài nguyên.';list.append(empty);}
      for(const item of items) {
        const row=document.createElement('article');row.className='resource-row';
        const info=document.createElement('div');info.className='history-info';
        const name=document.createElement('h3');name.textContent=item.name;info.append(name);
        const meta=document.createElement('p');meta.textContent=(item.bytes<1024**2?(item.bytes/1024).toFixed(1)+' KB':formatBytes(item.bytes))+' · '+item.id+(item.protected?' · '+item.reason:'');info.append(meta);
        const remove=button('Xóa vĩnh viễn','button button-small button-ghost',async()=>{
          if(!window.confirm('Xóa vĩnh viễn “'+item.name+'”?\n'+(item.kind==='job'?'Video, lịch sử, tracklist và tệp dựng tạm sẽ bị xóa.':item.kind==='upload'?'Thiết kế cũ dùng tệp này sẽ cần tải lên lại.':'Tệp có thể được tạo lại khi cần.')+'\nKhông thể hoàn tác.'))return;
          remove.disabled=true;
          try {
            await api('/api/resources/'+item.kind+'/'+item.id+'?confirm=true',{method:'DELETE'});
            if(item.kind==='upload') {
              if(state.image?.id===item.id){if(state.image.localUrl)URL.revokeObjectURL(state.image.localUrl);state.image=null;state.base=null;state.previewKey=null;$('image-thumb').removeAttribute('src');$('image-selected').hidden=true;$('image-drop').hidden=false;}
              state.audio=state.audio.filter(track=>track.id!==item.id);
              if(state.currentAudioId===item.id){player.pause();player.removeAttribute('src');state.currentAudioId=null;}
              renderTracks();
            }
            if(item.kind==='job') {
              $('result-video').pause();$('result-video').removeAttribute('src');$('result-dialog').close();
              if(state.activeJob?.id===item.id){clearTimeout(pollTimer);state.activeJob=null;$('job-status').hidden=true;$('render-idle').hidden=false;}
            }
            if(['preview','subject','work'].includes(item.kind))state.previewKey=null;
            updateControls();saveProject();toast('Đã xóa tài nguyên.');
          } catch(error){toast(error.message,true);}
          finally {await loadResources();await refreshHistoryCount();if($('history-dialog').open)await loadHistory();}
        });
        remove.disabled=item.protected;remove.title=item.reason||'Xóa vĩnh viễn';info.append(remove);row.append(info);list.append(row);
      }
    }
  } catch(error){list.textContent=error.message;}
}
$('resources-button').addEventListener('click',()=>{$('resources-dialog').showModal();loadResources();});
$('refresh-resources').addEventListener('click',loadResources);
$('history-button').addEventListener('click',()=>{$('history-dialog').showModal();loadHistory();});
$('help-button').addEventListener('click',()=>$('help-dialog').showModal());
document.querySelectorAll('[data-close]').forEach(node=>node.addEventListener('click',()=>$(node.dataset.close).close()));
document.querySelectorAll('dialog').forEach(dialog=>dialog.addEventListener('click',event=>{if(event.target===dialog){const r=dialog.getBoundingClientRect();if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)dialog.close();}}));

async function restoreAssets(saved) {
  restoringProject=true;
  player.pause();state.currentAudioId=null;state.base=null;state.previewKey=null;state.image=null;state.audio=[];
  state.modeTransitionFrom=null;state.modeTransitionWaiting=false;state.modeTransitionStart=0;
  applySettings({...DEFAULTS,...saved.settings});
  const ids=[saved.image_id,...(saved.audio_ids||[])].filter(Boolean);
  const results=await Promise.allSettled(ids.map(id=>api('/api/uploads/'+id)));
  for(const result of results)if(result.status==='fulfilled'){
    const metadata=result.value;
    if(metadata.kind==='image')state.image=metadata;else state.audio.push(metadata);
  }
  $('image-selected').hidden=!state.image;$('image-drop').hidden=Boolean(state.image);
  if(state.image){$('image-thumb').src=state.image.url;$('image-name').textContent=state.image.name;$('image-info').textContent=`${state.image.width} × ${state.image.height} · ${formatBytes(state.image.bytes)}`;}
  if(results.some(result=>result.status==='rejected'))toast('Một số tệp cũ không còn tồn tại. Bạn có thể chọn lại.',true);
  restoringProject=false;renderTracks();updateControls();queuePreview(0);saveProject();
}
$('reset-button').addEventListener('click',()=>{
  if(state.activeJob&&!TERMINAL.has(state.activeJob.status))return;
  player.pause();player.removeAttribute('src');state.currentAudioId=null;if(state.image?.localUrl)URL.revokeObjectURL(state.image.localUrl);
  state.image=null;state.audio=[];state.base=null;state.previewKey=null;state.activeJob=null;clearTimeout(pollTimer);
  state.modeTransitionFrom=null;state.modeTransitionWaiting=false;state.modeTransitionStart=0;
  $('image-selected').hidden=true;$('image-drop').hidden=false;$('job-status').hidden=true;$('render-idle').hidden=false;
  $('play-time').textContent='00:00';$('seek').value='0';applySettings(DEFAULTS);renderTracks();updateControls();saveProject();
});

function applyResourceRemoval(result) {
  for(const id of result.upload_ids||[]) {
    if(state.image?.id===id){if(state.image.localUrl)URL.revokeObjectURL(state.image.localUrl);state.image=null;state.base=null;state.previewKey=null;$('image-thumb').removeAttribute('src');$('image-selected').hidden=true;$('image-drop').hidden=false;}
    state.audio=state.audio.filter(track=>track.id!==id);
    if(state.currentAudioId===id){player.pause();player.removeAttribute('src');state.currentAudioId=null;}
  }
  if(result.job_ids?.length){$('result-video').pause();$('result-video').removeAttribute('src');$('result-dialog').close();}
  if(state.activeJob&&result.job_ids?.includes(state.activeJob.id)){clearTimeout(pollTimer);state.activeJob=null;$('job-status').hidden=true;$('render-idle').hidden=false;}
  if(result.upload_ids?.length||result.job_ids?.length||result.deleted){state.previewKey=null;state.dirty=true;renderTracks();updateControls();saveProject();}
}

// Replaces the compact inventory list with a storage overview and a single cleanup action.
async function loadResources() {
  const list=$('resources-list'),summary=$('resources-summary'),cleanup=$('cleanup-resources');
  list.textContent='Đang đọc dung lượng…';summary.textContent='Đang tính dung lượng…';cleanup.disabled=true;
  try {
    const {resources}=await api('/api/resources');list.replaceChildren();
    const groups=[['Video và lịch sử',['job']],['Ảnh và nhạc tải lên',['upload']],['Cache và tệp dựng tạm',['subject','preview','work']]];
    const bytes=resources.filter(item=>item.kind!=='work').reduce((sum,item)=>sum+item.bytes,0);
    const protectedCount=resources.filter(item=>item.protected).length;
    summary.replaceChildren();
    const total=document.createElement('span');total.innerHTML='<strong>'+formatBytes(bytes)+'</strong> đang lưu · '+resources.length+' mục';summary.append(total);
    if(protectedCount){const locked=document.createElement('span');locked.className='summary-protected';locked.textContent='· '+protectedCount+' mục đang được bảo vệ';summary.append(locked);}
    cleanup.disabled=!resources.some(item=>!item.protected);
    for(const [label,kinds] of groups) {
      const items=resources.filter(item=>kinds.includes(item.kind));if(!items.length)continue;
      const group=document.createElement('section');group.className='resource-group';
      const heading=document.createElement('div');heading.className='resource-group-heading';
      const title=document.createElement('h3');title.textContent=label;heading.append(title);
      const meta=document.createElement('span');meta.textContent=items.length+' mục · '+formatBytes(items.filter(item=>item.kind!=='work').reduce((sum,item)=>sum+item.bytes,0));heading.append(meta);group.append(heading);
      for(const item of items) {
        const row=document.createElement('article');row.className='resource-row';
        const info=document.createElement('div');info.className='history-info';
        const name=document.createElement('h3');name.textContent=item.name;info.append(name);
        const detail=document.createElement('p');detail.textContent=formatBytes(item.bytes)+(item.kind==='work'?' · tính trong video tương ứng':'')+' · '+item.id+(item.protected?' · '+item.reason:'');if(item.protected)detail.classList.add('resource-lock');info.append(detail);
        const remove=button('Xóa','button button-small button-ghost',async()=>{
          if(!window.confirm('Xóa vĩnh viễn “'+item.name+'”? Dữ liệu đã xóa không thể khôi phục.'))return;
          remove.disabled=true;
          try {
            const result=await api('/api/resources/'+item.kind+'/'+item.id+'?confirm=true',{method:'DELETE'});
            applyResourceRemoval({...result,upload_ids:item.kind==='upload'?[item.id]:[],job_ids:item.kind==='job'?[item.id]:[]});
            toast('Đã xóa mục · giải phóng '+formatBytes(result.bytes)+'.');
          }catch(error){toast(error.message,true);}
          finally{await loadResources();await refreshHistoryCount();if($('history-dialog').open)await loadHistory();}
        });
        remove.disabled=item.protected;remove.title=item.reason||'Xóa vĩnh viễn';info.append(remove);row.append(info);group.append(row);
      }
      list.append(group);
    }
    if(!resources.length){const empty=document.createElement('div');empty.className='resources-empty';empty.innerHTML='<strong>Kho lưu trữ đã sạch</strong><span>Video, ảnh, nhạc và dữ liệu tạm của Aura Studio sẽ hiện ở đây khi có.</span>';list.append(empty);}
    else {const note=document.createElement('p');note.className='resources-footnote';note.textContent='Dung lượng thư mục dựng tạm đã tính trong video tương ứng.';list.append(note);}
  }catch(error){list.textContent=error.message;summary.textContent='Không đọc được danh sách tài nguyên.';}
}

$('cleanup-resources').addEventListener('click',async()=>{
  const cleanup=$('cleanup-resources');
  try {
    const {resources}=await api('/api/resources');
    const removable=resources.filter(item=>!item.protected),protectedCount=resources.length-removable.length;
    if(!removable.length){toast('Không có mục nào có thể dọn lúc này.',true);return;}
    const estimate=resources.filter(item=>!item.protected&&item.kind!=='work').reduce((sum,item)=>sum+item.bytes,0);
    const warning='Dọn '+removable.length+' mục, giải phóng tối đa khoảng '+formatBytes(estimate)+'. '+
      (protectedCount?protectedCount+' mục đang được bản dựng sử dụng sẽ được giữ lại. ':'')+
      'Video, ảnh, nhạc và cache sẽ bị xóa vĩnh viễn. Tiếp tục?';
    if(!window.confirm(warning))return;
    cleanup.disabled=true;cleanup.textContent='Đang dọn…';
    const result=await api('/api/resources/cleanup?confirm=true',{method:'POST'});applyResourceRemoval(result);
    toast('Đã dọn '+result.deleted+' mục · giải phóng '+formatBytes(result.bytes)+(result.protected?' · giữ lại '+result.protected+' mục đang dùng':'')+'.');
  }catch(error){toast(error.message,true);}
  finally{cleanup.textContent='Dọn dẹp tất cả';await loadResources();await refreshHistoryCount();if($('history-dialog').open)await loadHistory();}
});

async function init() {
  try{
    await phonkAura.init($('phonk-aura-controls'),syncSettings,()=>{state.dirty=true;},async(file,progress)=>{
      state.uploads++;updateControls();
      try{return await uploadFile(file,progress);}finally{state.uploads--;updateControls();}
    },message=>toast(message,true));
  }catch(error){$('system-message').textContent=error.message;$('system-message').hidden=false;}

  let saved;try{saved=JSON.parse(localStorage.getItem(STORAGE_KEY)||'null');}catch(_){}
  // Upgrade former defaults once; retain the user's explicitly adjusted values.
  if(saved&&saved.heading_version!==6) {
    saved.settings={...saved.settings};
    if(!saved.settings.heading_opacity||(saved.heading_version<6&&saved.settings.heading_opacity===.50)) saved.settings.heading_opacity=.30;
    if(saved.heading_version<5) saved.settings.title_position_x=0;
    saved.heading_version=6;
  }
  try {
    const health=await api('/api/health');state.ready=health.ready;state.neon24=health.neon24===true;state.dreamNeon=health.dream_neon===true;
    if(!health.ready){$('system-message').textContent='Bộ dựng video chưa sẵn sàng. Hãy mở ứng dụng bằng start-web.cmd. '+(health.error||'');$('system-message').hidden=false;}
    if(saved){await restoreAssets(saved);if(saved.job_id){try{state.activeJob=await api('/api/jobs/'+saved.job_id);showJob(state.activeJob);saveProject();if(!TERMINAL.has(state.activeJob.status))pollJob(saved.job_id);}catch(_){}}}
    else{applySettings(DEFAULTS);renderTracks();updateControls();restoringProject=false;}
    const url=new URL(location.href);
    if(url.searchParams.get('preset')==='phonk-aura' && phonkAura.defaults.version===2){
      if(url.searchParams.get('tuning')==='recommended'){
        const current=phonkAura.value();
        const tuned={...phonkAura.defaults};
        for(const key of Object.keys(current)){
          if(key.endsWith('_id') || key==='text' || key.startsWith('text_') || key==='fps' || key==='output_height') tuned[key]=current[key];
        }
        phonkAura.set(tuned);
        url.searchParams.delete('tuning');
        toast('Đã áp dụng mức chỉnh hình và nhạc khuyên dùng.');
      }
      const picker=$('visualizer-mode');
      picker.value='phonk-aura';
      picker.dispatchEvent(new Event('change',{bubbles:true}));
      picker.focus();
      url.searchParams.delete('preset');
      history.replaceState(history.state,'',url);
    }
    refreshHistoryCount();
  }catch(error){$('system-message').textContent='Không kết nối được với Aura Studio. Mở start-web.cmd rồi tải lại trang.';$('system-message').hidden=false;}
}
init();
