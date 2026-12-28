'use strict';

class PhonkAuraEditor {
  constructor() {
    this.settings = {};
    this.defaults = {};
    this.inputs = new Map();
    this.cache = new Map();
    this.pending = new Map();
    this.failed = new Map();
    this.layers = null;
    this.loadGeneration = 0;
    this.buffer = document.createElement('canvas');
    this.buffer.width = 1920;
    this.buffer.height = 1080;
    this.wave = document.createElement('canvas');
    this.wave.width = 1920;
    this.wave.height = 1080;
  }

  async init(panel, onChange, onDirty, upload, onError) {
    this.onChange = onChange;
    this.onDirty = onDirty;
    this.onError = onError;
    const response = await fetch('/api/phonk-aura/config');
    if (!response.ok) throw new Error('Hãy khởi động lại Aura Studio để nạp phonk AURA.');
    const config = await response.json();
    // A running export may keep the older, monochrome server defaults in memory.
    this.defaults = {...config.defaults, saturation:1, artwork_saturation:1};
    this.analysisKeys = config.analysis_keys;
    this.layerKeys = config.layer_keys;
    this.settings = {...this.defaults};
    const palette = document.createElement('div');
    palette.className = 'aura-palette';
    for (const [label, saturation] of [['Giữ màu ảnh gốc', 1], ['Đen trắng', 0]]) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'button button-small button-ghost';
      button.textContent = label;button.dataset.saturation = String(saturation);
      button.addEventListener('click', () => {
        this.set({...this.settings, saturation, artwork_saturation:saturation});
        onChange();
      });
      palette.append(button);
    }
    const kick = document.createElement('button');
    kick.type = 'button';
    kick.className = 'button button-small button-ghost';
    kick.textContent = 'Áp dụng sóng bắt kick';
    kick.addEventListener('click', () => {
      const settings = this.value();
      for (const key of ['spectrum_height','attack','release','peak_decay']) settings[key] = this.defaults[key];
      this.set(settings);
      onChange();
    });
    
    const center = document.getElementById('quick-aura-center');
    center.disabled = false;
    center.addEventListener('click', () => {
      const current = this.value();
      this.set({...this.defaults,background_id:current.background_id,artwork_id:current.artwork_id,
        output_height:current.output_height,fps:current.fps,artwork_enabled:true,ribbon_wave:false,
        text:current.text,spectrum_color:'#FFFFFF',spectrum_gradient:false,
        motion_enabled:true,background_pulse:.035,background_shake:.005});
      const mode = document.getElementById('visualizer-mode');
      mode.value = 'phonk-aura';
      mode.dispatchEvent(new Event('change',{bubbles:true}));
      onChange();
    });
    const ribbon = document.createElement('button');
    ribbon.type = 'button';ribbon.className = 'layout-card';
    ribbon.id = 'aura-powerful-mix';ribbon.setAttribute('aria-label','Powerful Mix · Sóng đôi');
    ribbon.innerHTML = '<i class="layout-sample tide-sample" aria-hidden="true"></i><strong>Powerful Mix</strong><small>Sóng đôi chân khung</small>';
    ribbon.addEventListener('click', () => {
      const current = this.value();
      this.set({
        ...this.defaults,
        background_id: current.background_id,
        artwork_id: current.artwork_id,
        output_height: current.output_height,
        fps: current.fps,
        text: current.text,
        ribbon_wave: true,
        enabled: true,
        background_enabled: true,
        background_x: 0.5,
        background_y: 0.5,
        background_scale: 1,
        brightness: 0.92,
        contrast: 1.05,
        saturation: 1,
        blur: 0,
        vignette: 0.42,
        scale: 1,
        opacity: 1,
        artwork_enabled: false,
        spectrum_enabled: true,
        spectrum_y: 1,
        spectrum_x: 0.5,
        spectrum_width: 1,
        spectrum_height: 0.11,
        spectrum_min: 2,
        spectrum_opacity: 1,
        spectrum_color: '#FFFFFF',
        spectrum_color_end: '#E8BC69',
        spectrum_glow: 10,
        bottom_mist: 0.55,
        overlay_particles: 0.75,
        edge_aura: 0.35,
        attack: 0.012,
        release: 0.14,
        peak_decay: 0.045,
        gain: 1,
        sensitivity: 1,
        motion_enabled: true,
        motion_intensity: 1,
        background_pulse: 0.035,
        background_shake: 0.0015,
      });
      const mode = document.getElementById('visualizer-mode');
      mode.value = 'phonk-aura';
      mode.dispatchEvent(new Event('change',{bubbles:true}));
      onChange();
    });
    center.parentElement.append(ribbon);
    const title = text => {
      const h = document.createElement('h3');
      h.className = 'control-title';h.textContent = text;return h;
    };
    panel.append(title('Màu ảnh'),palette);
    const media = document.createElement('div');
    media.className = 'aura-media';
    panel.append(title('Nguồn ảnh'),media);
    for (const [key, label, accept] of [
      ['background_id', 'Nền riêng', 'image/jpeg,image/png,image/webp,video/mp4,video/webm,video/quicktime,.mkv'],
      ['artwork_id', 'Bìa riêng', 'image/jpeg,image/png,image/webp']
    ]) {
      const row = document.createElement('div');
      const heading = document.createElement('label');
      const input = document.createElement('input');
      const status = document.createElement('small');
      const clear = document.createElement('button');
      heading.textContent = label;
      const pick = document.createElement('label');pick.className='media-pick';pick.textContent='Chọn tệp';
      input.type = 'file'; input.accept = accept; input.id = 'aura-' + key;
      heading.htmlFor = input.id;pick.htmlFor=input.id;input.className="visually-hidden";
      clear.type = 'button'; clear.className = 'button button-small button-ghost';
      clear.textContent = 'Về thumbnail';clear.hidden = true;
      status.dataset.media = key;
      clear.addEventListener('click', () => {this.settings[key] = null;status.textContent = 'Dùng thumbnail';clear.hidden=true;onChange();});
      let generation = 0;
      input.addEventListener('change', async () => {
        const file = input.files[0]; if (!file) return;
        const current = ++generation;
        input.disabled = true; clear.disabled = true;
        try {
          const result = await upload(file, percent => {status.textContent = 'Đang tải ' + percent + '%';});
          if (current !== generation) return;
          this.settings[key] = result.id;status.textContent = result.name;clear.hidden=false;onChange();
        } catch (error) {status.textContent = error.message;onError(error.message);}
        finally {input.value = '';input.disabled = false;clear.disabled = false;}
      });
      row.append(heading,input,pick,status,clear);media.append(row);
    }
    panel.append(title('Chỉnh chi tiết'));
    const groups = new Map();
    for (const [key, field] of Object.entries(config.schema.properties)) {
      if (!field.group) continue;
      if (!groups.has(field.group)) {
        const details = document.createElement('details');
        const summary = document.createElement('summary');summary.textContent = field.group;
        details.open = field.group === 'Sóng';details.append(summary);if(field.group==='Sóng') details.append(kick);panel.append(details);groups.set(field.group,details);
      }
      const row = document.createElement('div'); row.className = 'aura-field';
      const label = document.createElement('label');label.textContent = field.title;
      const input = document.createElement(field.enum ? 'select' : 'input');
      input.id = 'aura-' + key;label.htmlFor = input.id;
      if (field.enum) {
        for (const value of field.enum) {const option = document.createElement('option');option.value = value;option.textContent = value;input.append(option);}
      } else if (field.type === 'boolean') input.type = 'checkbox';
      else if (field.type === 'number' || field.type === 'integer') {
        input.type = 'range'; input.min = field.minimum;input.max = field.maximum;
        input.step = field.type === 'integer' ? 1
          : field.maximum > 100 ? 1
          : field.maximum > 10 ? .5
          : field.maximum <= .05 ? .0005
          : field.maximum < .1 ? .001
          : .005;
      } else {input.type = key.includes('color') ? 'color' : 'text';if (field.maxLength) input.maxLength = field.maxLength;}
      const output = document.createElement('output');output.htmlFor = input.id;
      input.addEventListener(input.type === 'range' || input.type === 'text' ? 'input' : 'change', () => {
        this.settings[key] = field.type === 'boolean' ? input.checked : ['integer','number'].includes(field.type) ? Number(input.value) : input.value;
        output.textContent = input.type === 'range' ? input.value : '';
        onChange();
      });
      this.inputs.set(key,{input,output});row.append(label,output,input);groups.get(field.group).append(row);
    }
    for (const key of ['Sóng','Lớp phủ','Âm thanh','Chuyển động','Nền','Bìa','Chữ','Tổng thể','Xuất video']) {
      if (groups.has(key)) panel.append(groups.get(key));
    }
    const presets = document.createElement('div');presets.className = 'aura-presets';
    const name = document.createElement('input');name.placeholder = 'Tên preset tùy chỉnh';name.maxLength = 80;name.setAttribute('aria-label','Tên preset tùy chỉnh');
    const saved = document.createElement('select');saved.setAttribute('aria-label','Preset phonk AURA đã lưu');
    const storageKey = 'aura-phonk-custom-v2';
    const read = () => {try {return JSON.parse(localStorage.getItem(storageKey) || '{}');} catch (_) {return {};}};
    const refresh = () => {saved.replaceChildren();const empty = new Option('Chọn preset đã lưu','');saved.add(empty);for (const key of Object.keys(read())) saved.add(new Option(key,key));};
    const save = document.createElement('button');save.type = 'button';save.className = 'button button-small';save.textContent = 'Lưu preset';
    save.addEventListener('click', () => {if (!name.value.trim()) {name.focus();return;}try {const all = read();all[name.value.trim()] = this.value();localStorage.setItem(storageKey,JSON.stringify(all));refresh();saved.value = name.value.trim();} catch (error) {onError('Không lưu được preset. '+error.message);}});
    saved.addEventListener('change', () => {const value = read()[saved.value];if (value) {this.set(value);name.value = saved.value;onChange();}});
    const reset = document.createElement('button');reset.type = 'button';reset.className = 'button button-small button-ghost';reset.textContent = 'Khôi phục mặc định';
    reset.addEventListener('click', () => {this.set(this.defaults);onChange();});
    const exportButton = document.createElement('button');exportButton.type = 'button';exportButton.className = 'button button-small button-ghost';exportButton.textContent = 'Xuất JSON';
    exportButton.addEventListener('click', () => {
      const blob = new Blob([JSON.stringify({id:'phonk-aura',settings:this.value()},null,2)],{type:'application/json'});
      const url = URL.createObjectURL(blob),a = document.createElement('a');a.href = url;a.download = 'phonk-aura.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    });
    const importInput = document.createElement('input');importInput.type = 'file';importInput.accept = '.json,application/json';importInput.setAttribute('aria-label','Nạp cấu hình JSON phonk AURA');
    importInput.addEventListener('change', async () => {
      const file = importInput.files[0];if (!file) return;
      try {
        const data = JSON.parse(await file.text());
        if (data.id !== 'phonk-aura' || data.settings?.version !== 2) throw new Error('Cần cấu hình phonk AURA phiên bản 2.');
        const response = await fetch('/api/phonk-aura/config/validate', {method:'POST',
          headers:{'Content-Type':'application/json'},body:JSON.stringify(data.settings)});
        if (!response.ok) throw new Error('Giá trị trong cấu hình phonk AURA không hợp lệ.');
        this.set(await response.json());onChange();
      } catch (error) {onError(error.message);}
      finally {importInput.value = '';}
    });
    const library = document.createElement('details'), label = document.createElement('summary');
    label.textContent='Lưu và nhập preset';library.append(label,presets);
    const importLabel = document.createElement('label');
    importInput.id='aura-import-preset';importInput.className='visually-hidden';
    importLabel.htmlFor=importInput.id;importLabel.className='button button-small button-ghost';importLabel.textContent='Nhập JSON';
    presets.append(name,save,saved,reset,exportButton,importInput,importLabel);panel.append(library);refresh();this.set(this.defaults);
    this.status = document.createElement('p');this.status.className = 'field-hint';this.status.setAttribute('role','status');panel.append(this.status);
  }

  value() {return {...this.settings};}

  set(settings) {
    this.settings = {...this.defaults,...settings,version:2};
    for (const button of document.querySelectorAll('.aura-palette [data-saturation]')) {
      button.setAttribute('aria-pressed',String(Number(button.dataset.saturation)===this.settings.saturation &&
        this.settings.artwork_saturation===this.settings.saturation));
    }
    for (const [key,{input,output}] of this.inputs) {
      if (input.type === 'checkbox') input.checked = this.settings[key];else input.value = this.settings[key];
      output.textContent = input.type === 'range' ? input.value : '';
    }
    for (const key of ['background_id','artwork_id']) {
      const status = document.querySelector('[data-media="'+key+'"]');
      if (status) {status.textContent = this.settings[key] ? 'Đã chọn tệp riêng' : 'Dùng thumbnail';status.parentElement.querySelector('button').hidden = !this.settings[key];}
    }
  }

  release() {
    ++this.loadGeneration;
    this.loadingLayers = false;
    if (this.layers?.video) {this.layers.video.pause();this.layers.video.removeAttribute('src');this.layers.video.load();}
    this.layers = null;
    for (const {controller} of this.pending.values()) controller.abort();
    this.pending.clear();this.cache.clear();this.failed.clear();
  }

  async loadLayers(sources) {
    const key = JSON.stringify(sources);
    if (this.layers?.key === key) {++this.loadGeneration;this.loadingLayers=false;return;}
    const generation = ++this.loadGeneration;
    this.loadingLayers = true;
    try {
      await this.decodeLayers(sources,key,generation);
    } finally {
      if (generation === this.loadGeneration) this.loadingLayers = false;
    }
  }

  async decodeLayers(sources,key,generation) {
    const load = async url => {const image = new Image();image.src = url;await image.decode();return image;};
    const [background,artwork,text] = await Promise.all([load(sources.background),load(sources.artwork),load(sources.text)]);
    let video = null;
    if (sources.video) {
      video = document.createElement('video');video.muted = true;video.loop = true;video.preload = 'auto';
      await new Promise((resolve,reject) => {
        const timeout = setTimeout(()=>reject(new Error('Video nền tải quá lâu.')),15000);
        video.onloadeddata = () => {clearTimeout(timeout);resolve();};
        video.onerror = () => {clearTimeout(timeout);reject(new Error('Không mở được video nền.'));};
        video.src = sources.video;
      });
      video.onseeked = () => this.onDirty();
    }
    if (generation !== this.loadGeneration) {if(video) {video.removeAttribute('src');video.load();}return;}
    if (this.layers?.video) {this.layers.video.pause();this.layers.video.removeAttribute('src');this.layers.video.load();}
    this.layers = {key,background,artwork,text,video};this.onDirty();
  }

  analysisKey(audioId, chunk) {return JSON.stringify([audioId,chunk,...this.analysisKeys.map(k=>this.settings[k])]);}

  async ensureAnalysis(audioId, seconds) {
    if (!audioId || !this.analysisKeys) return null;
    const chunk = Math.floor(Math.max(0,seconds)/10),key = this.analysisKey(audioId,chunk);
    if (this.cache.has(key)) return this.cache.get(key);
    if (this.pending.has(key)) return this.pending.get(key).promise;
    if (Date.now()-(this.failed.get(key)||0)<3000) return null;
    const controller = new AbortController();
    const promise = (async () => {
      try {
        this.status.textContent = 'Đang phân tích đoạn nhạc…';
        const response = await fetch('/api/phonk-aura/analysis',{method:'POST',headers:{'Content-Type':'application/json'},signal:controller.signal,
          body:JSON.stringify({audio_id:audioId,chunk,settings:this.value()})});
        const data = await response.json();
        if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Thông số âm thanh chưa hợp lệ.');
        this.cache.set(key,data);
        while (this.cache.size>4) this.cache.delete(this.cache.keys().next().value);
        this.status.textContent = '';this.onDirty();return data;
      } catch (error) {if (error.name !== 'AbortError') {this.failed.set(key,Date.now());this.status.textContent = error.message;}return null;}
      finally {if (this.pending.get(key)?.controller === controller) this.pending.delete(key);}
    })();
    this.pending.set(key,{promise,controller});return promise;
  }

  signal(audioId, seconds, duration) {
    const chunk = Math.floor(Math.max(0,seconds)/10);
    const data = audioId && this.analysisKeys ? this.cache.get(this.analysisKey(audioId,chunk)) : null;
    if (!data) {this.ensureAnalysis(audioId,seconds);return new Array(this.settings.spectrum_points+1).fill(0);}
    if (seconds%10>8 && (chunk+1)*10<duration) this.ensureAnalysis(audioId,(chunk+1)*10);
    const position = Math.max(0,(seconds-data.start)*60),index = Math.min(Math.floor(position),data.frames.length-1);
    const next = data.frames[Math.min(index+1,data.frames.length-1)],fraction = position-Math.floor(position);
    return data.frames[index].map((value,i)=>value*(1-fraction)+next[i]*fraction);
  }

  static parseHex(hex) {
    const h = typeof hex === 'string' && hex.length >= 7 ? hex.slice(1) : 'FFFFFF';
    return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
  }

  static hash01(i, salt) {
    const v = Math.sin((i + 1) * 12.9898 + salt * 78.233) * 43758.5453;
    return v - Math.floor(v);
  }

  overlayDrive(signal) {
    const s = this.settings;
    if (!s.motion_enabled) return 0;
    const bass = signal.length ? (signal[signal.length - 1] || 0) : 0;
    const hit = signal.length > 1 ? Math.min(1, 2 * Math.max(0, ...signal.slice(0, -1))) : 0;
    return Math.min(1, 0.60 * bass + 0.40 * hit) * Math.min(1.5, Math.max(0, s.motion_intensity));
  }

  static contour(values, count=512) {
    return Array.from({length:count},(_,i)=>{
      const position = i*(values.length-1)/(count-1),index = Math.floor(position),f = position-index;
      const a = values[Math.max(0,index-1)],b = values[index],c = values[Math.min(index+1,values.length-1)],d = values[Math.min(index+2,values.length-1)];
      return Math.max(0,Math.min(1,.5*(2*b+(-a+c)*f+(2*a-5*b+4*c-d)*f*f+(-a+3*b-3*c+d)*f*f*f)));
    });
  }

  backgroundRect(signal, seconds) {
    const s = this.settings;
    let zoom = 1, dx = 0, dy = 0;
    if (s.motion_enabled && (s.background_pulse || s.background_shake)) {
      const bass = signal[signal.length-1] || 0;
      const hit = Math.min(1, 2*Math.max(0, ...signal.slice(0,-1)));
      const drive = Math.min(1, .55*bass + .45*hit) * s.motion_intensity;
      const pulse = drive * s.background_pulse;
      const shake = drive * s.background_shake;
      zoom = 1 + pulse + 2*shake;
      if (shake) {
        dx = shake * Math.sin(seconds*31 + .4*Math.sin(seconds*13));
        dy = shake * Math.cos(seconds*37 + .4*Math.sin(seconds*17));
      }
    }
    const width = Math.max(1, Math.round(1920*s.background_scale*zoom));
    const height = Math.max(1, Math.round(1080*s.background_scale*zoom));
    const x = Math.round(1920*(s.background_x+dx)-width/2);
    const y = Math.round(1080*(s.background_y+dy)-height/2);
    return [x, y, width, height];
  }

  draw(target, signal, seconds, playing) {
    const s = this.settings, layers = this.layers;
    target.save();target.fillStyle = '#000';target.fillRect(0,0,target.canvas.width,target.canvas.height);
    if (!layers || !s.enabled) {layers?.video?.pause();target.restore();return;}
    const ctx = this.buffer.getContext('2d');ctx.fillStyle = '#000';ctx.fillRect(0,0,1920,1080);
    if (s.background_enabled) {
      let source = layers.background;
      if (layers.video?.readyState>=2 && Number.isFinite(layers.video.duration)) {
        const video = layers.video,time = seconds%video.duration;
        if (Math.abs(video.currentTime-time)>.06 && !video.seeking) video.currentTime = time;
        if (playing && video.paused) video.play().catch(()=>{});else if (!playing) video.pause();
        source = video;
      }
      const [bx, by, width, height] = this.backgroundRect(signal, seconds);
      ctx.drawImage(source, bx, by, width, height);
      if (s.vignette) {
        ctx.save();ctx.translate(960,540);ctx.scale(960,540);
        const gradient = ctx.createRadialGradient(0,0,0,0,0,1);
        for (let i=0;i<=32;i++) gradient.addColorStop(i/32,'rgba(0,0,0,'+(s.vignette*(i/32)**2)+')');
        ctx.fillStyle = gradient;ctx.fillRect(-1,-1,2,2);ctx.restore();
      }
    } else if(layers.video) layers.video.pause();
    const needsOverlay = s.edge_aura > 0 || s.bottom_mist > 0 || s.overlay_particles > 0;
    const energy = needsOverlay ? this.overlayDrive(signal) : 0;
    const rgbEnd = needsOverlay ? PhonkAuraEditor.parseHex(s.spectrum_color_end) : null;
    const rgbMain = (s.bottom_mist > 0 || s.overlay_particles > 0) ? PhonkAuraEditor.parseHex(s.spectrum_color) : null;
    if (s.edge_aura > 0) {
      const [er, eg, eb] = rgbEnd;
      const alphaPeak = Math.min(0.55, s.edge_aura * (0.14 + 0.86 * energy) * 0.42);
      if (alphaPeak > 0) {
        ctx.save();
        ctx.translate(960, 540);
        ctx.scale(960, 540);
        const gradient = ctx.createRadialGradient(0, 0, 0, 0, 0, 1);
        gradient.addColorStop(0, `rgba(${er},${eg},${eb},0)`);
        gradient.addColorStop(0.55, `rgba(${er},${eg},${eb},0)`);
        for (let i = 1; i <= 16; i++) {
          const t = i / 16;
          gradient.addColorStop(0.55 + 0.45 * t, `rgba(${er},${eg},${eb},${alphaPeak * (t ** 1.8)})`);
        }
        ctx.fillStyle = gradient;
        ctx.fillRect(-1, -1, 2, 2);
        ctx.restore();
      }
    }
    if (s.bottom_mist > 0) {
      const [er, eg, eb] = rgbEnd;
      const [sr, sg, sb] = rgbMain;
      const mr = Math.round(0.75 * er + 0.25 * sr);
      const mg = Math.round(0.75 * eg + 0.25 * sg);
      const mb = Math.round(0.75 * eb + 0.25 * sb);
      const mistPeak = Math.min(0.85, s.bottom_mist * (0.42 + 0.58 * energy) * 0.62);
      if (mistPeak > 0) {
        const linear = ctx.createLinearGradient(0, 626, 0, 1080);
        for (let i = 0; i <= 16; i++) {
          const u = i / 16;
          linear.addColorStop(u, `rgba(${mr},${mg},${mb},${mistPeak * 0.55 * (u ** 2.2)})`);
        }
        ctx.fillStyle = linear;
        ctx.fillRect(0, 626, 1920, 454);
        ctx.save();
        ctx.translate(960, 1080);
        ctx.scale(1920 * 0.72, 1080 * 0.34);
        const radial = ctx.createRadialGradient(0, 0, 0, 0, 0, 1);
        for (let i = 0; i <= 16; i++) {
          const t = i / 16;
          radial.addColorStop(t, `rgba(${mr},${mg},${mb},${mistPeak * 0.55 * ((1 - t) ** 2.0)})`);
        }
        ctx.fillStyle = radial;
        ctx.fillRect(-1, -1, 2, 1);
        ctx.restore();
      }
    }
    if (s.spectrum_enabled && s.ribbon_wave) {
      const base = 1080*s.spectrum_y, left = 1920*(s.spectrum_x-s.spectrum_width/2);
      const width = 1920*s.spectrum_width, bass = signal[signal.length-1] || 0;
      const hit = Math.min(1,2*Math.max(0,...signal.slice(0,-1)));
      const drawRibbons = (rctx, yOffset) => {
        rctx.save();
        for(let i=0;i<2;i++){
          rctx.fillStyle = i ? s.spectrum_color : s.spectrum_color_end;
          rctx.globalAlpha = s.spectrum_opacity*(i ? .94 : .78);
          rctx.beginPath();rctx.moveTo(left,base-yOffset);
          for(let point=0;point<=256;point++){
            const x = point/256;
            const phase = 2*Math.PI*((1.55+.35*i)*x+seconds*(i ? .17 : -.12)+.27*i);
            const crest = (.5+.5*Math.sin(phase+.55*Math.sin(2*Math.PI*x+seconds*.5)))**1.6;
            const amplitude = (.06+.40*bass+.54*hit)*(1-.13*i);
            rctx.lineTo(left+x*width,base-yOffset-s.spectrum_min-1080*s.spectrum_height*amplitude*crest);
          }
          rctx.lineTo(left+width,base-yOffset);rctx.closePath();rctx.fill();
        }
        rctx.restore();
      };
      if (s.spectrum_glow > 0) {
        const padding = Math.ceil(s.spectrum_glow * 4 + 4);
        const ribbonTop = Math.floor(base - 1080 * s.spectrum_height - s.spectrum_min) - 1;
        const ribbonBottom = Math.ceil(base) + 1;
        const top = Math.max(0, ribbonTop - padding);
        const bottom = Math.min(1080, ribbonBottom + padding);
        if (bottom > top) {
          if (this.wave.width !== 1920) this.wave.width = 1920;
          if (this.wave.height !== bottom - top) this.wave.height = bottom - top;
          const wctx = this.wave.getContext('2d');
          wctx.clearRect(0, 0, this.wave.width, this.wave.height);
          drawRibbons(wctx, top);
          ctx.filter = 'blur(' + s.spectrum_glow + 'px)';
          ctx.drawImage(this.wave, 0, top);
          ctx.filter = 'none';
          ctx.drawImage(this.wave, 0, top);
        }
      } else {
        drawRibbons(ctx, 0);
      }
    } else if (s.spectrum_enabled) {
      let values = signal.slice(0,-1);
      if (s.spectrum_mirror) values = [...values.slice().reverse(),...values];
      const wave = PhonkAuraEditor.contour(values);
      const baseline = 1080*s.spectrum_y;
      const extent = Math.ceil(1080*s.spectrum_height+s.spectrum_min/2)+1;
      const top = Math.max(0,Math.floor(baseline)-extent);
      const bottom = Math.min(1080,Math.ceil(baseline)+extent);
      if (this.wave.height !== bottom-top) this.wave.height = bottom-top;
      const wctx = this.wave.getContext('2d');
      wctx.clearRect(0,0,this.wave.width,this.wave.height);
      wctx.beginPath();
      const x = i=>1920*(s.spectrum_x-s.spectrum_width/2+s.spectrum_width*i/(wave.length-1));
      const height = i=>wave[i]*1080*s.spectrum_height+s.spectrum_min/2;
      wave.forEach((value,i)=>{const y = baseline-top-height(i);if(i===0)wctx.moveTo(x(i),y);else wctx.lineTo(x(i),y);});
      for(let i=wave.length-1;i>=0;i--) wctx.lineTo(x(i),baseline-top+height(i));
      wctx.closePath();wctx.fillStyle = s.spectrum_color;
      if (s.spectrum_gradient) {const gradient = wctx.createLinearGradient(0,0,1920,0);gradient.addColorStop(0,s.spectrum_color);gradient.addColorStop(1,s.spectrum_color_end);wctx.fillStyle = gradient;}
      wctx.globalAlpha = s.spectrum_opacity;wctx.fill();wctx.globalAlpha = 1;
      if (s.spectrum_glow) {ctx.filter = 'blur('+s.spectrum_glow+'px)';ctx.drawImage(this.wave,0,top);ctx.filter = 'none';}
      ctx.drawImage(this.wave,0,top);
    }
    if (s.artwork_enabled) {
      const pulse = s.motion_enabled ? signal[signal.length-1]*s.motion_intensity*s.artwork_pulse : 0;
      const zoom = Math.round((1+pulse)*1000)/1000,width = layers.artwork.width*zoom,height = layers.artwork.height*zoom;
      ctx.globalAlpha = s.artwork_opacity;ctx.drawImage(layers.artwork,Math.round(1920*s.artwork_x-width/2),Math.round(1080*s.artwork_y-height/2),Math.round(width),Math.round(height));ctx.globalAlpha = 1;
    }
    if (s.overlay_particles > 0) {
      const [er, eg, eb] = rgbEnd;
      const [sr, sg, sb] = rgbMain;
      ctx.save();
      for (let i = 0; i < 42; i++) {
        const h0 = PhonkAuraEditor.hash01(i, 1.0);
        const h1 = PhonkAuraEditor.hash01(i, 2.0);
        const h2 = PhonkAuraEditor.hash01(i, 3.0);
        const h3 = PhonkAuraEditor.hash01(i, 4.0);
        const vy = 32.0 + 58.0 * h2;
        const vx = 10.0 + 18.0 * (h3 - 0.35);
        const py = 1120.0 - (((h1 * 1160.0 + vy * seconds) % 1160.0 + 1160.0) % 1160.0);
        const sway = 18.0 * (0.4 + 0.6 * h2) * Math.sin(seconds * (0.7 + 0.6 * h3) + h0 * 6.283185307179586);
        const px = (((h0 * 2000.0 + vx * seconds + sway) % 2000.0 + 2000.0) % 2000.0) - 40.0;
        const edgeFade = Math.min(1.0, Math.max(0.0, (py + 20.0) / 160.0)) * Math.min(1.0, Math.max(0.0, (1100.0 - py) / 120.0));
        const twinkle = 0.65 + 0.35 * Math.sin(seconds * (1.8 + 2.2 * h3) + i * 1.7);
        const alpha = Math.min(0.90, s.overlay_particles * (0.18 + 0.42 * h2) * twinkle * (0.75 + 0.55 * energy) * edgeFade);
        if (alpha <= 0.005) continue;
        const mixT = 0.20 + 0.55 * h2;
        const pr = Math.round((1 - mixT) * er + mixT * sr);
        const pg = Math.round((1 - mixT) * eg + mixT * sg);
        const pb = Math.round((1 - mixT) * eb + mixT * sb);
        if (i % 4 === 0) {
          const length = (18.0 + 28.0 * h2) * (1.0 + 0.35 * energy);
          const thickness = 1.4 + 1.4 * h2;
          const angle = Math.atan2(-vy, vx);
          const dx = Math.cos(angle) * length * 0.5;
          const dy = Math.sin(angle) * length * 0.5;
          ctx.lineCap = 'round';
          ctx.strokeStyle = `rgba(${pr},${pg},${pb},${alpha * 0.20})`;
          ctx.lineWidth = thickness * 2.6;
          ctx.beginPath();
          ctx.moveTo(px - dx, py - dy);
          ctx.lineTo(px + dx, py + dy);
          ctx.stroke();
          ctx.strokeStyle = `rgba(${pr},${pg},${pb},${alpha * 0.78})`;
          ctx.lineWidth = thickness;
          ctx.beginPath();
          ctx.moveTo(px - dx, py - dy);
          ctx.lineTo(px + dx, py + dy);
          ctx.stroke();
        } else {
          const radius = (1.6 + 3.2 * (h2 ** 1.3)) * (1.0 + 0.25 * energy);
          ctx.fillStyle = `rgba(${pr},${pg},${pb},${alpha * 0.22})`;
          ctx.beginPath();
          ctx.arc(px, py, radius * 2.4, 0, Math.PI * 2);
          ctx.fill();
          ctx.fillStyle = `rgba(${pr},${pg},${pb},${alpha * 0.85})`;
          ctx.beginPath();
          ctx.arc(px, py, radius, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      ctx.restore();
    }
    if(s.text_enabled) ctx.drawImage(layers.text,0,0);
    const width = target.canvas.width*s.scale,height = target.canvas.height*s.scale;
    target.globalAlpha = s.opacity;target.drawImage(this.buffer,(target.canvas.width-width)/2,(target.canvas.height-height)/2,width,height);target.restore();
  }
}
