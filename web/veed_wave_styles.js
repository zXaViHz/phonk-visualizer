/* 7 VEED.io Continuous Wave and Concentric Ring Sound Wave styles for Web Canvas (M3). */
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

  function getBars() {
    return (
      (typeof VeedBarsStyles !== 'undefined' && VeedBarsStyles) ||
      (typeof window !== 'undefined' && window.VeedBarsStyles) ||
      (typeof globalThis !== 'undefined' && globalThis.VeedBarsStyles) ||
      (typeof require === 'function' ? require('./veed_bars_styles.js') : null)
    );
  }

  function sampleSmoothBand(core, bars, u) {
    if (!bars || !bars.length) return 0.0;
    const n = bars.length;
    const pos = core.clamp(u, 0.0, 1.0) * (n - 1);
    const idx0 = Math.floor(pos);
    const idx1 = Math.min(n - 1, idx0 + 1);
    const frac = pos - idx0;
    return bars[idx0] * (1.0 - frac) + bars[idx1] * frac;
  }

  function drawSymmetricFilledRibbon(core, ctx, padX, usableW, centerY, halfHeights, fillCss) {
    const n = halfHeights.length;
    const step = usableW / Math.max(1, n);
    ctx.fillStyle = fillCss;
    for (let i = 0; i < n; i++) {
      const x0 = core.roundHalfUp(padX + i * step);
      let x1 = core.roundHalfUp(padX + (i + 1) * step);
      if (x1 <= x0) x1 = x0 + 1;
      const hh = Math.max(1, Math.trunc(halfHeights[i]));
      ctx.fillRect(x0, centerY - hh, x1 - x0, 2 * hh);
    }
  }

  function drawStrokedCurve(core, ctx, padX, usableW, ys, halfLw, minY, maxY, fillCss) {
    const n = ys.length;
    const step = usableW / Math.max(1, n);
    ctx.fillStyle = fillCss;
    for (let i = 0; i < n; i++) {
      const x0 = core.roundHalfUp(padX + i * step);
      let x1 = core.roundHalfUp(padX + (i + 1) * step);
      if (x1 <= x0) x1 = x0 + 1;
      const yCurr = ys[i];
      const yPrev = i > 0 ? ys[i - 1] : yCurr;
      const yTop = Math.max(minY, Math.min(yPrev, yCurr) - halfLw);
      const yBot = Math.min(maxY, Math.max(yPrev, yCurr) + halfLw);
      ctx.fillRect(x0, yTop, x1 - x0, Math.max(1, yBot - yTop + 1));
    }
  }

  function drawSymmetricStrokedEnvelope(core, ctx, padX, usableW, centerY, halfHeights, halfLw, minY, maxY, fillCss) {
    const n = halfHeights.length;
    const step = usableW / Math.max(1, n);
    ctx.fillStyle = fillCss;
    for (let i = 0; i < n; i++) {
      const x0 = core.roundHalfUp(padX + i * step);
      let x1 = core.roundHalfUp(padX + (i + 1) * step);
      if (x1 <= x0) x1 = x0 + 1;
      const hhCurr = Math.max(0, Math.trunc(halfHeights[i]));
      const hhPrev = i > 0 ? Math.max(0, Math.trunc(halfHeights[i - 1])) : hhCurr;

      const upCurr = centerY - hhCurr;
      const upPrev = centerY - hhPrev;
      const upTop = Math.max(minY, Math.min(upPrev, upCurr) - halfLw);
      const upBot = Math.min(maxY, Math.max(upPrev, upCurr) + halfLw);

      const dnCurr = centerY - 1 + hhCurr;
      const dnPrev = centerY - 1 + hhPrev;
      const dnTop = Math.max(minY, Math.min(dnPrev, dnCurr) - halfLw);
      const dnBot = Math.min(maxY, Math.max(dnPrev, dnCurr) + halfLw);

      const w = x1 - x0;
      if (upBot >= dnTop - 1) {
        ctx.fillRect(x0, upTop, w, Math.max(1, dnBot - upTop + 1));
      } else {
        ctx.fillRect(x0, upTop, w, Math.max(1, upBot - upTop + 1));
        ctx.fillRect(x0, dnTop, w, Math.max(1, dnBot - dnTop + 1));
      }
    }
  }

  function renderVeedWaveStyle(ctx, styleId, frameState) {
    const core = getCore();
    const barsMod = getBars();
    if (!core || !barsMod) return;
    let norm = core.normalizeBeatStyle(styleId);
    if (!core.VEED_WAVE_STYLE_IDS.includes(norm)) norm = 'veed_trio_wave';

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
    const frameIndex = Math.trunc(Number(frameState.frameIndex ?? frameState.frame_index ?? 0));
    const palette = frameState.palette || core.deriveVeedPalette(frameState.accentHex || '#39FF14');
    const buffers = frameState.buffers || core.createVeedBuffers();

    const primaryRgb = palette.rgb ? palette.rgb.primary : core.hexToRgb(palette.primary);
    const tintRgb = palette.rgb ? palette.rgb.tintLight : core.hexToRgb(palette.tintLight);
    const compRgb = palette.rgb ? palette.rgb.complement : core.hexToRgb(palette.complement);
    const triadARgb = palette.rgb ? palette.rgb.triadA : core.hexToRgb(palette.triadA);
    const triadCRgb = palette.rgb ? palette.rgb.triadC : core.hexToRgb(palette.triadC);
    const glowRgb = palette.rgb ? palette.rgb.glow : core.hexToRgb(palette.glow);

    const bars = barsMod.computeBarAmplitudes(
      core, values48, 32, kickPulse, rms, bounce, sensitivity, fps, buffers, norm, 0.92, false
    );
    let sumEnergy = 0;
    for (let i = 0; i < bars.length; i++) sumEnergy += bars[i];
    const meanEnergy = sumEnergy / Math.max(1, bars.length);
    const phase = core.framePhase(frameIndex, fps, 0.85);

    ctx.save();
    ctx.shadowBlur = 0;
    ctx.translate(hudRect.x, hudRect.y);
    ctx.beginPath();
    ctx.rect(0, 0, hudW, hudH);
    ctx.clip();

    if (norm === 'veed_ripple_wave') {
      const cx = hudW / 2.0;
      const cy = hudH / 2.0;
      const minSide = Math.min(hudW, hudH);
      const halfThick = minSide < 500.0 ? 1 : 2;
      const boxSize = 2 * halfThick + 1;
      const steps = 240;
      const ringAlphas = [0.96, 0.90, 0.84, 0.78, 0.72, 0.66];

      for (let ring = 0; ring < 6; ring++) {
        const baseR = minSide * (0.225 + ring * 0.040);
        const bandVal = bars[(ring * 5) % bars.length];
        const amp = minSide * (0.0035 + 0.0075 * (0.35 * meanEnergy + 0.65 * bandVal));
        const ringRgb = ring < 3 ? glowRgb : tintRgb;
        ctx.fillStyle = core.rgbaCss(ringRgb, ringAlphas[ring]);
        const rPhase = phase * (ring % 2 === 0 ? 1.0 : -0.8) + ring * 0.55;

        for (let sIdx = 0; sIdx < steps; sIdx++) {
          const theta = (sIdx / steps) * 2.0 * Math.PI;
          const harmonic = 0.60 * Math.cos(6.0 * theta + rPhase) + 0.40 * Math.cos(12.0 * theta - phase * 0.5);
          const r = core.clamp(baseR + harmonic * amp, minSide * 0.210, minSide * 0.455);
          const px = core.roundHalfUp(cx + Math.cos(theta) * r);
          const py = core.roundHalfUp(cy + Math.sin(theta) * r);
          ctx.fillRect(px - halfThick, py - halfThick, boxSize, boxSize);
        }
      }
      ctx.restore();
      return;
    }

    const nSlices = 160;
    const padX = core.roundHalfUp(hudW * 0.08);
    const usableW = Math.max(64.0, hudW - 2 * padX);
    const centerY = core.roundHalfUp((hudH * 0.54) / 2.0) * 2;
    const minY = Math.max(6, core.roundHalfUp(hudH * 0.10));
    const maxY = Math.min(hudH - 6, core.roundHalfUp(hudH * 0.94));
    const maxHalf = Math.min(centerY - minY, maxY - centerY, core.roundHalfUp(hudH * 0.195));
    const maxHalfStroke = Math.min(centerY - minY, maxY - centerY, core.roundHalfUp(hudH * 0.35));
    const halfLw = Math.max(1, core.roundHalfUp(hudH * 0.0042));
    const activeScale = core.clamp(0.18 + 0.82 * (0.55 * meanEnergy + 0.45 * kickPulse), 0.12, 1.0);

    if (norm === 'veed_trio_wave') {
      const hhBack = new Array(nSlices);
      const hhMid = new Array(nSlices);
      const hhFront = new Array(nSlices);
      for (let i = 0; i < nSlices; i++) {
        const u = i / (nSlices - 1);
        const win = Math.pow(Math.sin(Math.PI * u), 1.75);
        const bVal = sampleSmoothBand(core, bars, u);
        const scaleU = win * (0.28 + 0.72 * (0.55 * activeScale + 0.45 * bVal));
        const lobe0 = 0.25 + 0.75 * Math.abs(Math.sin(3.0 * Math.PI * u + 0.25));
        const lobe1 = 0.20 + 0.80 * Math.abs(Math.sin(4.0 * Math.PI * u + 1.05));
        const lobe2 = 0.15 + 0.85 * Math.abs(Math.sin(5.0 * Math.PI * u + 2.10));
        hhBack[i] = Math.max(1, Math.min(maxHalf, core.roundHalfUp(1.0 + maxHalf * 0.92 * scaleU * lobe0)));
        hhMid[i] = Math.max(1, Math.min(maxHalf, core.roundHalfUp(1.0 + maxHalf * 0.74 * scaleU * lobe1)));
        hhFront[i] = Math.max(1, Math.min(maxHalf, core.roundHalfUp(1.0 + maxHalf * 0.52 * scaleU * lobe2)));
      }
      drawSymmetricFilledRibbon(core, ctx, padX, usableW, centerY, hhBack, core.rgbaCss(primaryRgb, 0.44));
      drawSymmetricFilledRibbon(core, ctx, padX, usableW, centerY, hhMid, core.rgbaCss(triadCRgb, 0.56));
      drawSymmetricFilledRibbon(core, ctx, padX, usableW, centerY, hhFront, core.rgbaCss(triadARgb, 0.88));
      ctx.restore();
      return;
    }

    if (norm === 'veed_simi') {
      const ysA = new Array(nSlices);
      const ysB = new Array(nSlices);
      for (let i = 0; i < nSlices; i++) {
        const u = i / (nSlices - 1);
        const win = Math.pow(Math.sin(Math.PI * u), 1.35);
        const bVal = sampleSmoothBand(core, bars, u);
        const amp = maxHalfStroke * 0.92 * win * (0.48 + 0.52 * (0.60 * activeScale + 0.40 * bVal));
        const osc = Math.sin(6.0 * Math.PI * u + phase * 0.6);
        const dy = core.roundHalfUp(amp * osc);
        ysA[i] = centerY - dy;
        ysB[i] = centerY - 1 + dy;
      }
      const simiB = [
        core.roundHalfUp(0.45 * triadCRgb[0] + 0.55 * triadARgb[0]),
        core.roundHalfUp(0.45 * triadCRgb[1] + 0.55 * triadARgb[1]),
        core.roundHalfUp(0.45 * triadCRgb[2] + 0.55 * triadARgb[2]),
      ];
      drawStrokedCurve(core, ctx, padX, usableW, ysB, halfLw, minY, maxY, core.rgbaCss(simiB, 0.88));
      drawStrokedCurve(core, ctx, padX, usableW, ysA, halfLw, minY, maxY, core.rgbaCss(primaryRgb, 0.96));
      ctx.restore();
      return;
    }

    if (norm === 'veed_echo_lines') {
      const offsets = [-0.055, 0.0, 0.055];
      const colorsCss = [
        core.rgbaCss(tintRgb, 0.30),
        core.rgbaCss(glowRgb, 0.56),
        core.rgbaCss(primaryRgb, 0.98),
      ];
      for (let eIdx = 0; eIdx < 3; eIdx++) {
        const du = offsets[eIdx];
        const hhEcho = new Array(nSlices);
        for (let i = 0; i < nSlices; i++) {
          const u = i / (nSlices - 1);
          const uShift = core.clamp(u + du, 0.0, 1.0);
          const win = Math.pow(Math.sin(Math.PI * uShift), 1.45);
          const bVal = sampleSmoothBand(core, bars, uShift);
          const amp = maxHalfStroke * (0.72 + 0.12 * eIdx) * win * (0.48 + 0.52 * (0.55 * activeScale + 0.45 * bVal));
          const carrier = 0.34 + 0.66 * Math.abs(Math.sin(3.0 * Math.PI * uShift + phase * 0.45 - eIdx * 0.52));
          hhEcho[i] = Math.max(2, Math.min(maxHalfStroke, core.roundHalfUp(amp * carrier)));
        }
        drawSymmetricStrokedEnvelope(core, ctx, padX, usableW, centerY, hhEcho, halfLw, minY, maxY, colorsCss[eIdx]);
      }
      ctx.restore();
      return;
    }

    if (norm === 'veed_harmony') {
      const hhSecondary = new Array(nSlices);
      const hhPrimary = new Array(nSlices);
      const harmLw = Math.max(2, core.roundHalfUp(hudH * 0.0085));
      for (let i = 0; i < nSlices; i++) {
        const u = i / (nSlices - 1);
        const win = Math.pow(Math.sin(Math.PI * u), 1.25);
        const bVal = sampleSmoothBand(core, bars, u);
        const amp = maxHalfStroke * 0.92 * win * (0.54 + 0.46 * (0.60 * activeScale + 0.40 * bVal));
        const lobeA = 0.32 + 0.68 * Math.abs(Math.sin(3.0 * Math.PI * u + 0.20));
        const lobeB = 0.32 + 0.68 * Math.abs(Math.cos(3.0 * Math.PI * u + 0.20));
        hhPrimary[i] = Math.max(3, Math.min(maxHalfStroke, core.roundHalfUp(amp * lobeA)));
        hhSecondary[i] = Math.max(3, Math.min(maxHalfStroke, core.roundHalfUp(amp * 0.80 * lobeB)));
      }
      drawSymmetricStrokedEnvelope(core, ctx, padX, usableW, centerY, hhSecondary, harmLw, minY, maxY, core.rgbaCss(tintRgb, 0.34));
      drawSymmetricStrokedEnvelope(core, ctx, padX, usableW, centerY, hhPrimary, harmLw, minY, maxY, core.rgbaCss(primaryRgb, 0.96));
      ctx.restore();
      return;
    }

    if (norm === 'veed_waves') {
      const hhOuter = new Array(nSlices);
      const hhMid = new Array(nSlices);
      const hhInner = new Array(nSlices);
      for (let i = 0; i < nSlices; i++) {
        const u = i / (nSlices - 1);
        const win = Math.pow(Math.sin(Math.PI * u), 1.45);
        const bVal = sampleSmoothBand(core, bars, u);
        const scaleU = win * (0.30 + 0.70 * (0.58 * activeScale + 0.42 * bVal));
        const lobeOut = 0.30 + 0.70 * Math.abs(Math.sin(4.0 * Math.PI * u + 0.15));
        const lobeMid = 0.25 + 0.75 * Math.abs(Math.cos(4.0 * Math.PI * u - 0.35));
        const lobeIn = 0.20 + 0.80 * Math.abs(Math.sin(4.0 * Math.PI * u + 0.75));
        hhOuter[i] = Math.max(2, Math.min(maxHalf, core.roundHalfUp(2.0 + maxHalf * 0.94 * scaleU * lobeOut)));
        hhMid[i] = Math.max(2, Math.min(maxHalf, core.roundHalfUp(2.0 + maxHalf * 0.66 * scaleU * lobeMid)));
        hhInner[i] = Math.max(1, Math.min(maxHalf, core.roundHalfUp(1.0 + maxHalf * 0.42 * scaleU * lobeIn)));
      }
      drawSymmetricFilledRibbon(core, ctx, padX, usableW, centerY, hhOuter, core.rgbaCss(primaryRgb, 0.28));
      drawSymmetricFilledRibbon(core, ctx, padX, usableW, centerY, hhMid, core.rgbaCss(primaryRgb, 0.40));
      drawSymmetricFilledRibbon(core, ctx, padX, usableW, centerY, hhInner, core.rgbaCss(primaryRgb, 0.88));
      ctx.restore();
      return;
    }

    // #14 (R7C2): veed_beam
    const hhBeam = new Array(nSlices);
    for (let i = 0; i < nSlices; i++) {
      const u = i / (nSlices - 1);
      const win = Math.pow(Math.sin(Math.PI * u), 1.25);
      const leftTaper = (1.0 - 0.72 * Math.pow(u, 1.15)) * win;
      const lobes = 0.26 + 0.74 * Math.abs(Math.sin(4.5 * Math.PI * u + 0.20));
      const bVal = sampleSmoothBand(core, bars, u * 0.75);
      const scaleU = leftTaper * lobes * (0.34 + 0.66 * (0.60 * activeScale + 0.40 * bVal));
      hhBeam[i] = Math.max(2, Math.min(maxHalf, core.roundHalfUp(2.0 + maxHalf * 0.92 * scaleU)));
    }
    drawSymmetricFilledRibbon(core, ctx, padX, usableW, centerY, hhBeam, core.rgbaCss(primaryRgb, 0.98));
    ctx.restore();
  }

  const VeedWaveStyles = {
    renderVeedWaveStyle,
  };

  root.VeedWaveStyles = VeedWaveStyles;
  if (typeof window !== 'undefined' && window !== root) window.VeedWaveStyles = VeedWaveStyles;
  if (typeof module !== 'undefined' && module.exports) module.exports = VeedWaveStyles;
})(typeof globalThis !== 'undefined' ? globalThis : this);
