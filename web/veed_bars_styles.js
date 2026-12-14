/* 8 VEED.io Bar and Radial Bar Sound Wave styles for Web Canvas (M2). */
(function(root) {
  'use strict';

  function getCore() {
    return (
      (typeof VeedStylesCore !== 'undefined' && VeedStylesCore) ||
      (typeof window !== 'undefined' && window.VeedStylesCore) ||
      (typeof globalThis !== 'undefined' && globalThis.VeedStylesCore) ||
      (typeof require === 'function' ? require('./veed_styles_core.js') : null)
    );
  }

  function ensureStyleSmoothed(buffers, styleId, count) {
    if (!buffers.by_style || typeof buffers.by_style !== 'object') {
      buffers.by_style = {};
    }
    let arr = buffers.by_style[styleId];
    if (!arr || arr.length < count) {
      arr = new Float32Array(Math.max(96, count));
      buffers.by_style[styleId] = arr;
    }
    return arr;
  }

  function syncTailBuffer(buffers, activeArr, count) {
    if (!buffers.smoothed || buffers.smoothed.length < 96) {
      buffers.smoothed = new Float32Array(96);
    }
    const n = Math.min(96, count, activeArr.length);
    for (let i = 0; i < n; i++) buffers.smoothed[i] = activeArr[i];
    for (let i = n; i < 96; i++) buffers.smoothed[i] = 0;
  }

  function computeBarAmplitudes(
    core,
    values48,
    count,
    kickPulse,
    rms,
    bounce,
    sensitivity,
    fps,
    buffers,
    styleId,
    gamma = 0.95,
    mirrorFreq = false
  ) {
    const arr = ensureStyleSmoothed(buffers, styleId, count);
    const attackC = core.smoothFactor(0.03, fps);
    const decayC = core.smoothFactor(0.60, fps);
    let maxV = 0;
    for (let i = 0; i < (values48 ? values48.length : 0); i++) {
      if (values48[i] > maxV) maxV = values48[i];
    }
    const isSilent = rms < 0.002 && maxV < 0.002 && kickPulse < 0.002;
    const out = new Array(count);
    const half = Math.max(1, (count - 1) / 2.0);

    for (let i = 0; i < count; i++) {
      const pos = mirrorFreq ? Math.abs(i - half) / half : i / Math.max(1, count - 1);
      const bandIdx = Math.min(47, core.roundHalfUp(Math.pow(pos, 1.22) * 47.0));
      let target;
      if (isSilent) {
        target = 0.0;
      } else {
        const raw = core.clamp((Number(values48[bandIdx]) || 0.0) * sensitivity, 0.0, 1.0);
        const kickCurve = Math.exp(-2.2 * pos);
        const perceptual = Math.pow(raw, gamma);
        const beatMult = 0.56 + kickPulse * (0.42 * kickCurve + 0.12) * bounce;
        const transientKick = kickPulse * (0.16 * kickCurve * bounce);
        const baseEnergy = Math.min(0.35, rms * 1.35 * sensitivity);
        const val = (perceptual + baseEnergy * 0.45) * beatMult + transientKick;
        target = core.softKneeCompress(val, 0.75, bounce);
      }
      const prev = arr[i];
      const coeff = target > prev ? attackC : decayC;
      let nxt = prev + (target - prev) * coeff;
      if (nxt < 0.0005) nxt = 0.0;
      arr[i] = nxt;
      out[i] = nxt;
    }
    syncTailBuffer(buffers, arr, count);
    return out;
  }

  function envelopeForBarStyle(core, styleId, u, i) {
    if (styleId === 'veed_formation') {
      const lobe1 = Math.exp(-Math.pow((u - 0.23) / 0.13, 2));
      const lobe2 = 0.88 * Math.exp(-Math.pow((u - 0.79) / 0.13, 2));
      const midRipple = 0.28 * (0.5 + 0.5 * Math.sin(u * Math.PI * 6.0)) * Math.sin(u * Math.PI);
      return core.clamp(0.18 + 0.82 * (lobe1 + lobe2 + midRipple), 0.16, 1.0);
    }
    if (styleId === 'veed_formation_thin_aligned') {
      const p1 = 0.96 * Math.exp(-Math.pow((u - 0.14) / 0.14, 2));
      const p2 = 0.84 * Math.exp(-Math.pow((u - 0.38) / 0.11, 2));
      const p3 = 0.62 * Math.exp(-Math.pow((u - 0.68) / 0.12, 2));
      const p4 = 0.74 * Math.exp(-Math.pow((u - 0.89) / 0.10, 2));
      const fine = 0.82 + 0.18 * Math.sin(i * 1.35);
      return core.clamp((0.12 + 0.88 * Math.max(p1, p2, p3, p4)) * fine, 0.10, 1.0);
    }
    if (styleId === 'veed_frequency_lines') {
      const b1 = 0.82 * Math.exp(-Math.pow((u - 0.09) / 0.08, 2));
      const b2 = 1.00 * Math.exp(-Math.pow((u - 0.33) / 0.09, 2));
      const b3 = 0.72 * Math.exp(-Math.pow((u - 0.63) / 0.08, 2));
      const b4 = 0.88 * Math.exp(-Math.pow((u - 0.86) / 0.08, 2));
      const comb = 0.55 + 0.45 * Math.abs(Math.cos(i * 1.15));
      return core.clamp((0.10 + 0.90 * Math.max(b1, b2, b3, b4)) * comb, 0.08, 1.0);
    }
    if (styleId === 'veed_formation_rounded') {
      const c1 = 0.92 * Math.exp(-Math.pow((u - 0.16) / 0.09, 2));
      const c2 = 0.58 * Math.exp(-Math.pow((u - 0.38) / 0.08, 2));
      const c3 = 0.98 * Math.exp(-Math.pow((u - 0.64) / 0.11, 2));
      const c4 = 0.78 * Math.exp(-Math.pow((u - 0.89) / 0.09, 2));
      return core.clamp(0.16 + 0.84 * Math.max(c1, c2, c3, c4), 0.15, 1.0);
    }
    if (styleId === 'veed_formation_aligned') {
      const a1 = 0.86 * Math.exp(-Math.pow((u - 0.12) / 0.08, 2));
      const a2 = 0.56 * Math.exp(-Math.pow((u - 0.32) / 0.07, 2));
      const a3 = 1.00 * Math.exp(-Math.pow((u - 0.63) / 0.10, 2));
      const a4 = 0.64 * Math.exp(-Math.pow((u - 0.90) / 0.09, 2));
      const tooth = 0.75 + 0.25 * Math.cos(i * 1.4);
      return core.clamp((0.12 + 0.88 * Math.max(a1, a2, a3, a4)) * tooth, 0.10, 1.0);
    }
    if (styleId === 'veed_formation_thin') {
      const t1 = 0.94 * Math.exp(-Math.pow((u - 0.16) / 0.11, 2));
      const t2 = 0.88 * Math.exp(-Math.pow((u - 0.46) / 0.11, 2));
      const t3 = 0.90 * Math.exp(-Math.pow((u - 0.86) / 0.11, 2));
      const spire = 0.65 + 0.35 * Math.abs(Math.sin(i * 1.25));
      return core.clamp((0.08 + 0.92 * Math.max(t1, t2, t3)) * spire, 0.07, 1.0);
    }
    if (styleId === 'veed_static') {
      const s1 = 0.95 * Math.exp(-Math.pow((u - 0.22) / 0.14, 2));
      const s2 = 0.86 * Math.exp(-Math.pow((u - 0.50) / 0.11, 2));
      const s3 = 0.90 * Math.exp(-Math.pow((u - 0.74) / 0.12, 2));
      const s4 = 0.62 * Math.exp(-Math.pow((u - 0.94) / 0.09, 2));
      return core.clamp(0.32 + 0.68 * Math.max(s1, s2, s3, s4), 0.30, 1.0);
    }
    return 0.5 + 0.5 * Math.sin(u * Math.PI);
  }

  function drawCapsuleBar(ctx, x, top, barW, hPx, radius, fillCss) {
    ctx.fillStyle = fillCss;
    if (radius <= 0 || barW <= 2 || hPx <= 2 || !ctx.roundRect) {
      ctx.fillRect(x, top, barW, hPx);
      return;
    }
    const r = Math.max(1, Math.min(radius, Math.floor(barW / 2), Math.floor(hPx / 2)));
    ctx.beginPath();
    ctx.roundRect(x, top, barW, hPx, r);
    ctx.fill();
  }

  function renderVeedBarStyle(ctx, styleId, frameState) {
    const core = getCore();
    if (!core) return;
    let norm = core.normalizeBeatStyle(styleId);
    if (!core.VEED_BAR_STYLE_IDS.includes(norm)) norm = 'veed_formation';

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
    const palette = frameState.palette || core.deriveVeedPalette(frameState.accentHex || '#39FF14');
    const buffers = frameState.buffers || core.createVeedBuffers();

    const primaryRgb = palette.rgb ? palette.rgb.primary : core.hexToRgb(palette.primary);
    const tintRgb = palette.rgb ? palette.rgb.tintLight : core.hexToRgb(palette.tintLight);

    ctx.save();
    ctx.shadowBlur = 0;
    ctx.translate(hudRect.x, hudRect.y);
    ctx.beginPath();
    ctx.rect(0, 0, hudW, hudH);
    ctx.clip();

    if (norm === 'veed_formation_circle') {
      const cx = hudW / 2.0;
      const cy = hudH / 2.0;
      const minSide = Math.min(hudW, hudH);
      const spokeCount = 64;
      const rawBars = computeBarAmplitudes(
        core, values48, 16, kickPulse, rms, bounce, sensitivity, fps, buffers, norm, 0.92, false
      );
      const baseR = minSide * 0.305;
      const maxSpan = minSide * 0.135;
      const minSpan = minSide * 0.022;
      const halfThick = Math.max(1, core.roundHalfUp(minSide * 0.0042));
      const boxSize = 2 * halfThick + 1;
      const fillMain = core.rgbaCss(primaryRgb, 0.95);
      const fillTip = core.rgbaCss(tintRgb, 0.90);

      for (let i = 0; i < spokeCount; i++) {
        const qI = i % 16;
        const bandI = qI < 8 ? qI : 15 - qI;
        const angle = (i / spokeCount) * 2.0 * Math.PI - Math.PI / 2.0;
        const lobe = 0.35 + 0.65 * (0.5 + 0.5 * Math.cos(angle * 4.0 - 0.35));
        const amp = rawBars[bandI] * lobe;
        const span = minSpan + amp * maxSpan;
        const r0 = Math.max(minSide * 0.215, baseR - span * 0.40);
        const r1 = Math.min(minSide * 0.445, baseR + span * 0.60);
        const length = Math.max(1.0, r1 - r0);
        const steps = Math.max(2, core.roundHalfUp(length / 1.5));
        const cosA = Math.cos(angle);
        const sinA = Math.sin(angle);
        for (let sIdx = 0; sIdx <= steps; sIdx++) {
          const t = sIdx / steps;
          const r = r0 + t * length;
          const px = core.roundHalfUp(cx + cosA * r);
          const py = core.roundHalfUp(cy + sinA * r);
          ctx.fillStyle = t > 0.82 && amp > 0.25 ? fillTip : fillMain;
          ctx.fillRect(px - halfThick, py - halfThick, boxSize, boxSize);
        }
      }
      ctx.restore();
      return;
    }

    const cfgMap = {
      veed_formation: { count: 52, padX: 0.08, duty: 0.54, aligned: false, roundMode: 'subtle', gamma: 0.92 },
      veed_formation_thin_aligned: { count: 96, padX: 0.06, duty: 0.38, aligned: true, roundMode: 'none', gamma: 0.95 },
      veed_frequency_lines: { count: 60, padX: 0.07, duty: 0.50, aligned: false, roundMode: 'none', gamma: 1.15 },
      veed_formation_rounded: { count: 38, padX: 0.09, duty: 0.62, aligned: false, roundMode: 'pill', gamma: 0.90 },
      veed_formation_aligned: { count: 44, padX: 0.08, duty: 0.62, aligned: true, roundMode: 'none', gamma: 0.95 },
      veed_formation_thin: { count: 84, padX: 0.06, duty: 0.36, aligned: false, roundMode: 'none', gamma: 1.05 },
      veed_static: { count: 36, padX: 0.10, duty: 1.00, aligned: false, roundMode: 'none', gamma: 0.88 },
    };
    const cfg = cfgMap[norm];
    const count = cfg.count;
    const bars = frameState.cyberBars || computeBarAmplitudes(
      core,
      values48,
      count,
      kickPulse,
      rms,
      bounce,
      sensitivity,
      fps,
      buffers,
      norm,
      cfg.gamma,
      norm === 'veed_formation' || norm === 'veed_static'
    );

    const padX = core.roundHalfUp(hudW * cfg.padX);
    const usableW = Math.max(32.0, hudW - 2 * padX);
    const step = usableW / count;
    const centerY = core.roundHalfUp(hudH * 0.54);
    const baseline = core.roundHalfUp(hudH * 0.92);
    const minTopPad = Math.max(6, core.roundHalfUp(hudH * 0.08));
    const maxBotPad = Math.min(hudH - 4, core.roundHalfUp(hudH * 0.95));

    const fillPrimary = core.rgbaCss(primaryRgb, 0.95);
    const fillTint = core.rgbaCss(tintRgb, 0.92);

    for (let i = 0; i < count; i++) {
      const u = i / Math.max(1, count - 1);
      const env = envelopeForBarStyle(core, norm, u, i);
      const amp = bars[i] * env;

      let barW, ix;
      if (norm === 'veed_static') {
        const x0 = core.roundHalfUp(padX + i * step);
        const x1 = core.roundHalfUp(padX + (i + 1) * step);
        barW = Math.max(2, x1 - x0);
        ix = x0;
      } else {
        barW = Math.max(2, core.roundHalfUp(step * cfg.duty));
        if (norm === 'veed_formation_rounded') {
          barW = Math.max(5, barW);
        } else if (norm === 'veed_formation_thin' || norm === 'veed_formation_thin_aligned') {
          barW = Math.max(2, Math.min(barW, core.roundHalfUp(step * 0.44)));
        }
        ix = core.roundHalfUp(padX + i * step + (step - barW) / 2.0);
      }

      if (cfg.aligned) {
        const minH = Math.max(6, core.roundHalfUp(hudH * 0.038));
        const maxH = Math.min(baseline - minTopPad, core.roundHalfUp(hudH * 0.39));
        const hPx = Math.max(minH, core.roundHalfUp(minH + amp * (maxH - minH)));
        const top = Math.max(minTopPad, baseline - hPx);
        const actualH = Math.max(2, baseline - top);
        ctx.fillStyle = fillPrimary;
        ctx.fillRect(ix, top, barW, actualH);
      } else {
        const maxHalf = Math.min(centerY - minTopPad, maxBotPad - centerY, core.roundHalfUp(hudH * 0.195));
        let minHalf = Math.max(2, core.roundHalfUp(hudH * (norm === 'veed_static' ? 0.032 : 0.014)));
        if (norm === 'veed_formation_rounded') {
          minHalf = Math.max(Math.floor(barW / 2), minHalf);
        }
        const rawHalf = minHalf + amp * Math.max(2.0, maxHalf - minHalf);
        let halfH;
        if (norm === 'veed_static') {
          const qStep = Math.max(2, core.roundHalfUp(hudH * 0.018));
          halfH = Math.max(minHalf, Math.min(maxHalf, core.roundHalfUp(rawHalf / qStep) * qStep));
        } else {
          halfH = Math.max(minHalf, Math.min(maxHalf, core.roundHalfUp(rawHalf)));
        }

        const top = centerY - halfH;
        const hPx = 2 * halfH;
        const colorCss = norm === 'veed_formation_thin' && i % 5 === 2 ? fillTint : fillPrimary;
        if (cfg.roundMode === 'pill') {
          drawCapsuleBar(ctx, ix, top, barW, hPx, Math.floor(barW / 2), colorCss);
        } else if (cfg.roundMode === 'subtle') {
          drawCapsuleBar(ctx, ix, top, barW, hPx, Math.max(1, Math.floor(barW / 4)), colorCss);
        } else {
          ctx.fillStyle = colorCss;
          ctx.fillRect(ix, top, barW, hPx);
        }
      }
    }

    ctx.restore();
  }

  const VeedBarsStyles = {
    computeBarAmplitudes,
    renderVeedBarStyle,
  };

  root.VeedBarsStyles = VeedBarsStyles;
  if (typeof window !== 'undefined' && window !== root) window.VeedBarsStyles = VeedBarsStyles;
  if (typeof module !== 'undefined' && module.exports) module.exports = VeedBarsStyles;
})(typeof globalThis !== 'undefined' ? globalThis : this);
