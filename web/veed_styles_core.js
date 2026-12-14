/* Canonical 15 VEED.io Sound Wave registry, geometry, color derivation, and math helpers. */
(function(root) {
  'use strict';

  const LEGACY_STYLE_IDS = Object.freeze(['classic', 'bars', 'blocks', 'wave', 'mirror', 'cyber_wave']);

  const VEED_BAR_STYLE_IDS = Object.freeze([
    'veed_formation',
    'veed_formation_circle',
    'veed_formation_thin_aligned',
    'veed_frequency_lines',
    'veed_formation_rounded',
    'veed_formation_aligned',
    'veed_formation_thin',
    'veed_static',
  ]);

  const VEED_WAVE_STYLE_IDS = Object.freeze([
    'veed_trio_wave',
    'veed_simi',
    'veed_echo_lines',
    'veed_harmony',
    'veed_waves',
    'veed_ripple_wave',
    'veed_beam',
  ]);

  const VEED_CIRCULAR_STYLE_IDS = Object.freeze([
    'veed_formation_circle',
    'veed_ripple_wave',
  ]);

  const VEED_STYLE_IDS = Object.freeze([
    'veed_formation',
    'veed_trio_wave',
    'veed_formation_circle',
    'veed_simi',
    'veed_formation_thin_aligned',
    'veed_frequency_lines',
    'veed_formation_rounded',
    'veed_echo_lines',
    'veed_formation_aligned',
    'veed_formation_thin',
    'veed_harmony',
    'veed_waves',
    'veed_ripple_wave',
    'veed_beam',
    'veed_static',
  ]);

  const ALL_BEAT_STYLE_IDS = Object.freeze([...LEGACY_STYLE_IDS, ...VEED_STYLE_IDS]);

  const LEGACY_STYLE_MIGRATION = Object.freeze({
    veed_bars: 'veed_formation_thin_aligned',
  });

  const STYLE_REGISTRY = Object.freeze({
    classic: { id: 'classic', label: 'Classic Neon', grid: null, family: 'legacy', layout: 'classic', isVeed: false, isCircular: false },
    bars: { id: 'bars', label: 'Bars', grid: null, family: 'legacy', layout: 'strip', isVeed: false, isCircular: false },
    blocks: { id: 'blocks', label: 'Blocks', grid: null, family: 'legacy', layout: 'strip', isVeed: false, isCircular: false },
    wave: { id: 'wave', label: 'Wave', grid: null, family: 'legacy', layout: 'strip', isVeed: false, isCircular: false },
    mirror: { id: 'mirror', label: 'Mirror', grid: null, family: 'legacy', layout: 'strip', isVeed: false, isCircular: false },
    cyber_wave: { id: 'cyber_wave', label: 'Cyber Dual Wave', grid: null, family: 'legacy', layout: 'strip', isVeed: false, isCircular: false },
    veed_formation: { id: 'veed_formation', label: 'VEED · Formation', grid: 'R1C1', family: 'bar', layout: 'strip', isVeed: true, isCircular: false },
    veed_trio_wave: { id: 'veed_trio_wave', label: 'VEED · Trio Wave', grid: 'R1C2', family: 'wave', layout: 'strip', isVeed: true, isCircular: false },
    veed_formation_circle: { id: 'veed_formation_circle', label: 'VEED · Formation Circle', grid: 'R2C1', family: 'bar', layout: 'circle', isVeed: true, isCircular: true },
    veed_simi: { id: 'veed_simi', label: 'VEED · Simi', grid: 'R2C2', family: 'wave', layout: 'strip', isVeed: true, isCircular: false },
    veed_formation_thin_aligned: { id: 'veed_formation_thin_aligned', label: 'VEED · Formation Thin Aligned', grid: 'R3C1', family: 'bar', layout: 'strip', isVeed: true, isCircular: false },
    veed_frequency_lines: { id: 'veed_frequency_lines', label: 'VEED · Frequency Lines', grid: 'R3C2', family: 'bar', layout: 'strip', isVeed: true, isCircular: false },
    veed_formation_rounded: { id: 'veed_formation_rounded', label: 'VEED · Formation Rounded', grid: 'R4C1', family: 'bar', layout: 'strip', isVeed: true, isCircular: false },
    veed_echo_lines: { id: 'veed_echo_lines', label: 'VEED · Echo Lines', grid: 'R4C2', family: 'wave', layout: 'strip', isVeed: true, isCircular: false },
    veed_formation_aligned: { id: 'veed_formation_aligned', label: 'VEED · Formation Aligned', grid: 'R5C1', family: 'bar', layout: 'strip', isVeed: true, isCircular: false },
    veed_formation_thin: { id: 'veed_formation_thin', label: 'VEED · Formation Thin', grid: 'R5C2', family: 'bar', layout: 'strip', isVeed: true, isCircular: false },
    veed_harmony: { id: 'veed_harmony', label: 'VEED · Harmony', grid: 'R6C1', family: 'wave', layout: 'strip', isVeed: true, isCircular: false },
    veed_waves: { id: 'veed_waves', label: 'VEED · Waves', grid: 'R6C2', family: 'wave', layout: 'strip', isVeed: true, isCircular: false },
    veed_ripple_wave: { id: 'veed_ripple_wave', label: 'VEED · Ripple Wave', grid: 'R7C1', family: 'wave', layout: 'circle', isVeed: true, isCircular: true },
    veed_beam: { id: 'veed_beam', label: 'VEED · Beam', grid: 'R7C2', family: 'wave', layout: 'strip', isVeed: true, isCircular: false },
    veed_static: { id: 'veed_static', label: 'VEED · Static', grid: 'R8C1', family: 'bar', layout: 'strip', isVeed: true, isCircular: false },
  });

  function roundHalfUp(value) {
    return Math.floor(Number(value) + 0.5);
  }

  function roundU8(value) {
    return Math.max(0, Math.min(255, roundHalfUp(value)));
  }

  function clamp(value, low, high) {
    return Math.max(low, Math.min(high, value));
  }

  function bottomStripHeight(height) {
    const fraction = 0.32;
    return Math.min(height, Math.max(2, Math.ceil((height * fraction + 4) / 2) * 2));
  }

  function isVeedStyle(style) {
    return VEED_STYLE_IDS.includes(style);
  }

  function isCircularStyle(style) {
    return VEED_CIRCULAR_STYLE_IDS.includes(style);
  }

  function normalizeBeatStyle(style, effect = 'pulse') {
    let candidate = String(style || '').trim();
    if (Object.prototype.hasOwnProperty.call(LEGACY_STYLE_MIGRATION, candidate)) {
      candidate = LEGACY_STYLE_MIGRATION[candidate];
    }
    if (candidate === 'classic' && effect === 'mix') return 'blocks';
    if (ALL_BEAT_STYLE_IDS.includes(candidate)) return candidate;
    return effect === 'mix' ? 'blocks' : 'classic';
  }

  function overlayGeometryForStyle(style, width, height, effect = null) {
    let norm = String(style || '').trim();
    if (Object.prototype.hasOwnProperty.call(LEGACY_STYLE_MIGRATION, norm)) {
      norm = LEGACY_STYLE_MIGRATION[norm];
    }
    if (!ALL_BEAT_STYLE_IDS.includes(norm)) norm = 'classic';
    const w = Math.trunc(width);
    const h = Math.trunc(height);
    if (effect === 'aura_wave') {
      const strip = Math.min(h, 2 * Math.ceil((h * .44 + 4) / 2));
      return {style:norm, hudX:0, hudY:h-strip, hudW:w, hudH:strip, x:0, y:h-strip,
              width:w, height:strip, pipeW:w, pipeH:strip, pipeWidth:w, pipeHeight:strip,
              overlayX:0, overlayY:h-strip, compactBottom:false, pixelFormat:'rgba', isCircular:false};
    }
    const indexedAligned = ['veed_formation_thin_aligned', 'veed_formation_aligned'].includes(norm);

    if (effect === 'cyber') {
      const hudW = w + (w % 2);
      const hudH = h + (h % 2);
      return {
        style: norm,
        hudX: 0, hudY: 0, hudW, hudH,
        x: 0, y: 0, width: hudW, height: hudH,
        pipeW: hudW, pipeH: hudH, pipeWidth: hudW, pipeHeight: hudH,
        overlayX: 0, overlayY: 0,
        compactBottom: false,
        pixelFormat: indexedAligned ? 'pal8' : 'rgba',
        isCircular: false,
      };
    }

    if (norm === 'classic') {
      const hudW = Math.max(2, roundHalfUp(w * 0.60 / 2.0) * 2);
      const hudH = Math.max(2, roundHalfUp(h * 0.40 / 2.0) * 2);
      const hudX = Math.floor((w - hudW) / 2);
      const hudY = roundHalfUp((h * 0.76 - hudH * 0.76) / 2.0) * 2;
      return {
        style: norm,
        hudX, hudY, hudW, hudH,
        x: hudX, y: hudY, width: hudW, height: hudH,
        pipeW: hudW, pipeH: hudH, pipeWidth: hudW, pipeHeight: hudH,
        overlayX: hudX, overlayY: hudY,
        compactBottom: false,
        pixelFormat: 'rgba',
        isCircular: false,
      };
    }

    if (VEED_CIRCULAR_STYLE_IDS.includes(norm)) {
      const side = Math.max(2, roundHalfUp(h * 0.56 / 2.0) * 2);
      const hudX = roundHalfUp((w - side) / 2.0);
      const hudY = roundHalfUp((h - side) / 2.0);
      return {
        style: norm,
        hudX, hudY, hudW: side, hudH: side,
        x: hudX, y: hudY, width: side, height: side,
        pipeW: side, pipeH: side, pipeWidth: side, pipeHeight: side,
        overlayX: hudX, overlayY: hudY,
        compactBottom: false,
        pixelFormat: 'rgba',
        isCircular: true,
      };
    }

    if (VEED_STYLE_IDS.includes(norm) || norm === 'cyber_wave') {
      const hudW = w + (w % 2);
      const hudH = Math.max(2, roundHalfUp(h * 0.40 / 2.0) * 2);
      const hudX = 0;
      const hudY = h - hudH;
      const cropTop = indexedAligned ? Math.floor(hudH * .52 / 2) * 2 : 0;
      return {
        style: norm,
        hudX, hudY, hudW, hudH,
        x: hudX, y: hudY, width: hudW, height: hudH,
        pipeW: hudW, pipeH: hudH - cropTop, pipeWidth: hudW, pipeHeight: hudH - cropTop,
        overlayX: hudX, overlayY: hudY + cropTop,
        compactBottom: false,
        pixelFormat: indexedAligned ? 'pal8' : 'rgba',
        isCircular: false,
      };
    }

    // Legacy bottom styles: bars, blocks, wave, mirror
    const hudW = w + (w % 2);
    const hudH = Math.max(2, roundHalfUp(h * 0.40 / 2.0) * 2);
    const pipeH = bottomStripHeight(hudH);
    const hudX = 0;
    const hudY = h - hudH;
    const overlayY = h - pipeH;
    return {
      style: norm,
      hudX, hudY, hudW, hudH,
      x: hudX, y: hudY, width: hudW, height: hudH,
      pipeW: hudW, pipeH, pipeWidth: hudW, pipeHeight: pipeH,
      overlayX: 0, overlayY,
      compactBottom: true,
      pixelFormat: 'pal8',
      isCircular: false,
    };
  }

  function hexToRgb(color) {
    if (Array.isArray(color) && color.length >= 3) {
      return [roundU8(color[0]), roundU8(color[1]), roundU8(color[2])];
    }
    let raw = String(color || '').trim().replace(/^#/, '');
    if (raw.length === 3) {
      raw = raw[0] + raw[0] + raw[1] + raw[1] + raw[2] + raw[2];
    }
    if (/^[0-9a-fA-F]{6}$/.test(raw)) {
      return [
        parseInt(raw.slice(0, 2), 16),
        parseInt(raw.slice(2, 4), 16),
        parseInt(raw.slice(4, 6), 16),
      ];
    }
    return [57, 255, 20];
  }

  function rgbToHex(rgb) {
    return '#' + [rgb[0], rgb[1], rgb[2]]
      .map(v => roundU8(v).toString(16).padStart(2, '0'))
      .join('')
      .toUpperCase();
  }

  function rgbaCss(color, alpha = 1.0) {
    const [r, g, b] = Array.isArray(color) ? color : hexToRgb(color);
    const a = clamp(Number(alpha), 0, 1);
    return `rgba(${roundU8(r)},${roundU8(g)},${roundU8(b)},${a})`;
  }

  function rgbToHsl(r, g, b) {
    const rn = r / 255.0;
    const gn = g / 255.0;
    const bn = b / 255.0;
    const cmax = Math.max(rn, gn, bn);
    const cmin = Math.min(rn, gn, bn);
    const delta = cmax - cmin;
    const l = (cmax + cmin) / 2.0;
    if (delta < 1e-9) return [0.0, 0.0, l];
    const s = delta / (1.0 - Math.abs(2.0 * l - 1.0));
    let h;
    if (cmax === rn) {
      h = 60.0 * (((((gn - bn) / delta) % 6.0) + 6.0) % 6.0);
    } else if (cmax === gn) {
      h = 60.0 * (((bn - rn) / delta) + 2.0);
    } else {
      h = 60.0 * (((rn - gn) / delta) + 4.0);
    }
    h = ((h % 360.0) + 360.0) % 360.0;
    return [h, s, l];
  }

  function hslToRgb(h, s, l) {
    const hn = ((Number(h) % 360.0) + 360.0) % 360.0;
    const sn = clamp(Number(s), 0.0, 1.0);
    const ln = clamp(Number(l), 0.0, 1.0);
    const c = (1.0 - Math.abs(2.0 * ln - 1.0)) * sn;
    const x = c * (1.0 - Math.abs(((hn / 60.0) % 2.0) - 1.0));
    const m = ln - c / 2.0;
    let rp = 0, gp = 0, bp = 0;
    if (hn < 60.0) { rp = c; gp = x; bp = 0; }
    else if (hn < 120.0) { rp = x; gp = c; bp = 0; }
    else if (hn < 180.0) { rp = 0; gp = c; bp = x; }
    else if (hn < 240.0) { rp = 0; gp = x; bp = c; }
    else if (hn < 300.0) { rp = x; gp = 0; bp = c; }
    else { rp = c; gp = 0; bp = x; }
    return [
      roundU8((rp + m) * 255.0),
      roundU8((gp + m) * 255.0),
      roundU8((bp + m) * 255.0),
    ];
  }

  function deriveVeedPalette(accentHex) {
    const [r, g, b] = hexToRgb(accentHex);
    const primary = [r, g, b];
    const tintLight = [
      roundU8(r + (255 - r) * 0.48),
      roundU8(g + (255 - g) * 0.48),
      roundU8(b + (255 - b) * 0.48),
    ];
    const glow = [
      roundU8(r + (255 - r) * 0.25),
      roundU8(g + (255 - g) * 0.25),
      roundU8(b + (255 - b) * 0.25),
    ];
    const [h, s, l] = rgbToHsl(r, g, b);
    let complement, triadA, triadB, triadC;
    if (s < 0.08) {
      complement = hslToRgb(0.0, 0.0, l > 0.5 ? 0.28 : 0.78);
      triadA = hslToRgb(0.0, 0.0, clamp(l + (l > 0.5 ? -0.22 : 0.28), 0.18, 0.88));
      triadB = hslToRgb(0.0, 0.0, clamp(l + (l > 0.5 ? -0.38 : 0.45), 0.22, 0.92));
      triadC = hslToRgb(0.0, 0.0, clamp(l + (l > 0.5 ? -0.12 : 0.60), 0.30, 0.95));
    } else {
      const effS = clamp(s, 0.65, 1.0);
      const effL = clamp(l, 0.36, 0.68);
      complement = hslToRgb((h + 180.0) % 360.0, effS, effL);
      triadA = hslToRgb((h + 120.0) % 360.0, effS, effL);
      triadB = hslToRgb((h + 240.0) % 360.0, effS, effL);
      triadC = hslToRgb((h + 30.0) % 360.0, effS, Math.min(0.78, effL + 0.10));
    }

    const rgb = { primary, tintLight, complement, triadA, triadB, triadC, glow };
    return {
      primary: rgbToHex(primary),
      tintLight: rgbToHex(tintLight),
      complement: rgbToHex(complement),
      triadA: rgbToHex(triadA),
      triadB: rgbToHex(triadB),
      triadC: rgbToHex(triadC),
      glow: rgbToHex(glow),
      rgb,
    };
  }

  function softKneeCompress(val, knee = 0.75, bounce = 1.0) {
    const denom = 0.35 + 0.25 * Math.max(0.5, Number(bounce));
    const x = Number(val);
    if (x <= 0.0) return 0.0;
    if (x <= knee) return x;
    return Math.min(1.0, knee + (1.0 - knee) * Math.tanh((x - knee) / denom));
  }

  function smoothFactor(baseFactor, fps = 30.0) {
    const safeFps = Math.max(1.0, Number(fps));
    const f = clamp(Number(baseFactor), 0.0, 1.0);
    return 1.0 - Math.pow(f, 30.0 / safeFps);
  }

  function smoothStep(prev, target, attack = 0.03, decay = 0.62, fps = 30.0) {
    const coeff = smoothFactor(target > prev ? attack : decay, fps);
    const nxt = prev + (target - prev) * coeff;
    return nxt < 0.0005 ? 0.0 : nxt;
  }

  function framePhase(frameIndex, fps = 30.0, speed = 1.0) {
    const t = Math.max(0.0, Number(frameIndex)) / Math.max(1.0, Number(fps));
    const twoPi = 2.0 * Math.PI;
    return (((t * Number(speed) * twoPi) % twoPi) + twoPi) % twoPi;
  }

  function createVeedBuffers() {
    return {
      smoothed: new Float32Array(96),
      peaks: new Float32Array(96),
      history: [],
      phase: 0.0,
    };
  }

  function pushRingBuffer(history, item, maxLen = 8) {
    history.push(item);
    if (history.length > maxLen) {
      history.splice(0, history.length - maxLen);
    }
    return history;
  }

  function computeFallbackBars(values48, count, kickPulse, bounce, sensitivity, fps, buffers, styleIdx) {
    if (!buffers.smoothed || buffers.smoothed.length < 96) {
      buffers.smoothed = new Float32Array(96);
    }
    const smoothed = buffers.smoothed;
    const out = new Array(count);
    const attackC = smoothFactor(0.03, fps);
    const decayC = smoothFactor(0.62, fps);
    for (let i = 0; i < count; i++) {
      const pos = i / Math.max(1, count - 1);
      const bandIdx = Math.min(47, roundHalfUp(Math.pow(pos, 1.25) * 47.0));
      const raw = clamp((Number(values48[bandIdx]) || 0.0) * sensitivity, 0.0, 1.0);
      const kickCurve = Math.exp(-2.5 * pos);
      const perceptual = Math.pow(raw, 0.95);
      const beatMult = 0.56 + kickPulse * (0.42 * kickCurve + 0.12) * bounce;
      const transientKick = kickPulse * (0.16 * kickCurve * bounce);
      const val = perceptual * beatMult + transientKick + 0.04 * styleIdx * 0.05 * raw;
      const target = softKneeCompress(val, 0.75, bounce);
      const prev = smoothed[i];
      const coeff = target > prev ? attackC : decayC;
      let nxt = prev + (target - prev) * coeff;
      if (nxt < 0.0005) nxt = 0.0;
      smoothed[i] = nxt;
      out[i] = nxt;
    }
    return out;
  }

  function renderVeedFallback(ctx, styleId, frameState) {
    const norm = normalizeBeatStyle(styleId);
    const resolvedStyle = VEED_STYLE_IDS.includes(norm) ? norm : 'veed_formation_thin_aligned';
    const idx = VEED_STYLE_IDS.indexOf(resolvedStyle);
    const meta = STYLE_REGISTRY[resolvedStyle];

    const hudRect = frameState.hudRect || {
      x: 0,
      y: 0,
      w: frameState.width || 1920,
      h: frameState.height || 432,
    };
    const hudW = hudRect.w;
    const hudH = hudRect.h;
    const values48 = frameState.values48 || new Float32Array(48);
    const kickPulse = Number(frameState.kickPulse ?? frameState.kick_pulse ?? 0);
    const rms = Number(frameState.rms ?? 0);
    const bounce = Number(frameState.bounce ?? 1);
    const sensitivity = Number(frameState.sensitivity ?? 1);
    const fps = Number(frameState.fps ?? 30);
    const frameIndex = Number(frameState.frameIndex ?? frameState.frame_index ?? 0);
    const palette = frameState.palette || deriveVeedPalette(frameState.accentHex || '#39FF14');
    const buffers = frameState.buffers || createVeedBuffers();

    const primaryRgb = palette.rgb ? palette.rgb.primary : hexToRgb(palette.primary);
    const tintRgb = palette.rgb ? palette.rgb.tintLight : hexToRgb(palette.tintLight);
    const compRgb = palette.rgb ? palette.rgb.complement : hexToRgb(palette.complement);
    const triadCRgb = palette.rgb ? palette.rgb.triadC : hexToRgb(palette.triadC);

    ctx.save();
    ctx.shadowBlur = 0;
    ctx.translate(hudRect.x, hudRect.y);
    ctx.beginPath();
    ctx.rect(0, 0, hudW, hudH);
    ctx.clip();

    if (meta.isCircular) {
      const cx = hudW / 2.0;
      const cy = hudH / 2.0;
      const minSide = Math.min(hudW, hudH);
      if (resolvedStyle === 'veed_formation_circle') {
        const count = 48;
        const bars = computeFallbackBars(values48, count, kickPulse, bounce, sensitivity, fps, buffers, idx);
        const innerR = minSide * 0.20;
        const maxSpan = minSide * 0.20;
        const lineW = Math.max(2, roundHalfUp(minSide * 0.012));
        ctx.lineWidth = lineW;
        ctx.lineCap = 'butt';
        for (let i = 0; i < count; i++) {
          const angle = (i / count) * 2.0 * Math.PI - Math.PI / 2.0;
          const ext = Math.max(3.0, bars[i] * maxSpan);
          const r0 = innerR;
          const r1 = Math.min(minSide * 0.44, innerR + ext);
          ctx.strokeStyle = rgbaCss(i % 2 === 0 ? primaryRgb : tintRgb, 240 / 255);
          ctx.beginPath();
          ctx.moveTo(cx + Math.cos(angle) * r0, cy + Math.sin(angle) * r0);
          ctx.lineTo(cx + Math.cos(angle) * r1, cy + Math.sin(angle) * r1);
          ctx.stroke();
        }
      } else {
        const bars = computeFallbackBars(values48, 48, kickPulse, bounce, sensitivity, fps, buffers, idx);
        const phase = framePhase(frameIndex, fps, 1.2);
        const ringColors = [compRgb, triadCRgb, tintRgb, primaryRgb];
        ctx.lineWidth = Math.max(2, roundHalfUp(minSide * 0.008));
        const steps = 48;
        for (let ring = 0; ring < 4; ring++) {
          const baseR = minSide * (0.15 + ring * 0.065);
          const amp = minSide * (0.012 + 0.03 * (rms + kickPulse * 0.5));
          ctx.strokeStyle = rgbaCss(ringColors[ring], 220 / 255);
          ctx.beginPath();
          for (let sI = 0; sI <= steps; sI++) {
            const ang = (sI / steps) * 2.0 * Math.PI;
            const band = bars[sI % 48];
            const r = Math.min(minSide * 0.44, baseR + Math.sin(ang * (3 + ring) + phase + ring) * amp * (0.4 + band));
            const px = cx + Math.cos(ang) * r;
            const py = cy + Math.sin(ang) * r;
            if (sI === 0) ctx.moveTo(px, py);
            else ctx.lineTo(px, py);
          }
          ctx.stroke();
        }
      }
      ctx.restore();
      return;
    }

    const scaleH = hudH / 432.0;
    const scaleW = hudW / 1920.0;
    const padY = Math.max(4, roundHalfUp(8.0 * scaleH));
    const padX = Math.max(4, roundHalfUp(8.0 * scaleW));

    if (meta.family === 'bar') {
      const barCounts = {
        veed_formation: 48,
        veed_formation_circle: 48,
        veed_formation_thin_aligned: 96,
        veed_frequency_lines: 64,
        veed_formation_rounded: 36,
        veed_formation_aligned: 56,
        veed_formation_thin: 72,
        veed_static: 40,
      };
      const count = barCounts[resolvedStyle] || 48;
      const bars = computeFallbackBars(values48, count, kickPulse, bounce, sensitivity, fps, buffers, idx);
      const usableW = Math.max(16.0, hudW - 2 * padX);
      const step = usableW / count;
      const barW = Math.max(2, roundHalfUp(step * (resolvedStyle === 'veed_static' ? 0.72 : 0.55)));
      const maxBarH = Math.min(hudH - 2 * padY, hudH * 0.40);
      const alignedBottom = resolvedStyle === 'veed_formation_thin_aligned' || resolvedStyle === 'veed_formation_aligned';
      const baseline = hudH - padY;
      const centerY = hudH * 0.55;
      const isRounded = resolvedStyle === 'veed_formation' || resolvedStyle === 'veed_formation_rounded';

      for (let i = 0; i < count; i++) {
        const ext = Math.max(4.0, bars[i] * maxBarH);
        const x = padX + i * step + (step - barW) / 2.0;
        let top, hPx;
        if (alignedBottom) {
          top = Math.max(padY, baseline - ext);
          hPx = Math.max(2.0, baseline - top);
        } else {
          top = Math.max(padY, centerY - ext / 2.0);
          const bottom = Math.min(baseline, top + ext);
          hPx = Math.max(2.0, bottom - top);
        }
        const ix = roundHalfUp(x);
        const iy = roundHalfUp(top);
        const ih = Math.max(1, roundHalfUp(hPx));
        ctx.fillStyle = rgbaCss(i % 3 !== 0 ? primaryRgb : tintRgb, 240 / 255);
        if (isRounded && ctx.roundRect) {
          const rad = Math.max(1, Math.min(Math.floor(barW / 2), roundHalfUp(ih / 2.0)));
          ctx.beginPath();
          ctx.roundRect(ix, iy, barW, ih, rad);
          ctx.fill();
        } else {
          ctx.fillRect(ix, iy, barW, ih);
        }
      }
      ctx.restore();
      return;
    }

    // Strip wave styles
    const bars = computeFallbackBars(values48, 48, kickPulse, bounce, sensitivity, fps, buffers, idx);
    const phase = framePhase(frameIndex, fps, 1.0 + idx * 0.12);
    const usableW = Math.max(16.0, hudW - 2 * padX);
    const centerY = hudH * 0.55;
    const maxAmp = Math.min(hudH * 0.32, (hudH - 2 * padY) * 0.45);
    const lineW = Math.max(2, roundHalfUp(3.0 * scaleH));

    ctx.lineWidth = lineW;
    ctx.strokeStyle = rgbaCss(primaryRgb, 240 / 255);
    ctx.beginPath();
    for (let i = 0; i < 48; i++) {
      const t = i / 47.0;
      const px = padX + t * usableW;
      const env = Math.sin(t * Math.PI);
      const amp = Math.max(3.0, bars[i] * maxAmp * (0.4 + 0.6 * env));
      const y1 = clamp(centerY - Math.sin(t * 6.0 + phase + idx * 0.4) * amp, padY, hudH - padY);
      if (i === 0) ctx.moveTo(px, y1);
      else ctx.lineTo(px, y1);
    }
    ctx.stroke();

    ctx.lineWidth = Math.max(1, lineW - 1);
    ctx.strokeStyle = rgbaCss(tintRgb, 200 / 255);
    ctx.beginPath();
    for (let i = 0; i < 48; i++) {
      const t = i / 47.0;
      const px = padX + t * usableW;
      const env = Math.sin(t * Math.PI);
      const amp = Math.max(3.0, bars[i] * maxAmp * (0.4 + 0.6 * env));
      const y2 = clamp(centerY + Math.cos(t * 5.0 - phase + idx * 0.3) * amp * 0.75, padY, hudH - padY);
      if (i === 0) ctx.moveTo(px, y2);
      else ctx.lineTo(px, y2);
    }
    ctx.stroke();
    ctx.restore();
  }

  const VeedStylesCore = {
    LEGACY_STYLE_IDS,
    VEED_BAR_STYLE_IDS,
    VEED_WAVE_STYLE_IDS,
    VEED_CIRCULAR_STYLE_IDS,
    VEED_STYLE_IDS,
    ALL_BEAT_STYLE_IDS,
    STYLE_REGISTRY,
    LEGACY_STYLE_MIGRATION,
    roundHalfUp,
    roundU8,
    clamp,
    bottomStripHeight,
    normalizeBeatStyle,
    isVeedStyle,
    isCircularStyle,
    overlayGeometryForStyle,
    hexToRgb,
    rgbToHex,
    rgbaCss,
    rgbToHsl,
    hslToRgb,
    deriveVeedPalette,
    softKneeCompress,
    smoothFactor,
    smoothStep,
    framePhase,
    createVeedBuffers,
    pushRingBuffer,
    renderVeedFallback,
    renderVeedStyle: renderVeedFallback,
  };

  root.VeedStylesCore = VeedStylesCore;
  if (typeof window !== 'undefined' && window !== root) window.VeedStylesCore = VeedStylesCore;
  if (typeof module !== 'undefined' && module.exports) module.exports = VeedStylesCore;
})(typeof globalThis !== 'undefined' ? globalThis : this);
