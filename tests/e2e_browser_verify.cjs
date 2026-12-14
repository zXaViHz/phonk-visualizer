'use strict';

const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');

function resolvePlaywright() {
  const candidates = [];
  try {
    candidates.push(require.resolve('playwright'));
  } catch (_) {}
  candidates.push(
    'C:\\Users\\dlouh\\AppData\\Local\\npm-cache\\_npx\\e41f203b7505f1fb\\node_modules\\playwright'
  );
  const npxRoot = path.join(process.env.LOCALAPPDATA || '', 'npm-cache', '_npx');
  if (fs.existsSync(npxRoot)) {
    for (const entry of fs.readdirSync(npxRoot)) {
      candidates.push(path.join(npxRoot, entry, 'node_modules', 'playwright'));
    }
  }
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      return require(candidate);
    }
  }
  throw new Error('Playwright module could not be resolved.');
}

function resolveChromiumExecutable() {
  const candidates = [
    process.env.E2E_CHROMIUM_PATH,
    'C:/Users/dlouh/AppData/Local/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-win64/chrome-headless-shell.exe',
  ].filter(Boolean);
  for (const exe of candidates) {
    if (fs.existsSync(exe)) return exe;
  }
  return undefined;
}

function parseArgs(argv) {
  const args = {};
  for (let i = 0; i < argv.length; i += 1) {
    const token = argv[i];
    if (!token.startsWith('--')) continue;
    const key = token.slice(2);
    const next = argv[i + 1];
    if (next === undefined || next.startsWith('--')) {
      args[key] = true;
    } else {
      args[key] = next;
      i += 1;
    }
  }
  return args;
}

function parseWavMonoFloat32(filePath) {
  const buf = fs.readFileSync(filePath);
  if (buf.toString('ascii', 0, 4) !== 'RIFF' || buf.toString('ascii', 8, 12) !== 'WAVE') {
    throw new Error(`Invalid WAV header: ${filePath}`);
  }
  let offset = 12;
  let audioFormat = 1;
  let numChannels = 1;
  let sampleRate = 44100;
  let bitsPerSample = 16;
  let dataOffset = -1;
  let dataSize = 0;
  while (offset + 8 <= buf.length) {
    const chunkId = buf.toString('ascii', offset, offset + 4);
    const chunkSize = buf.readUInt32LE(offset + 4);
    const body = offset + 8;
    if (chunkId === 'fmt ') {
      audioFormat = buf.readUInt16LE(body);
      numChannels = buf.readUInt16LE(body + 2);
      sampleRate = buf.readUInt32LE(body + 4);
      bitsPerSample = buf.readUInt16LE(body + 14);
    } else if (chunkId === 'data') {
      dataOffset = body;
      dataSize = Math.min(chunkSize, buf.length - body);
      break;
    }
    offset = body + chunkSize + (chunkSize % 2);
  }
  if (dataOffset < 0) {
    throw new Error(`No data chunk in WAV: ${filePath}`);
  }
  const bytesPerSample = bitsPerSample / 8;
  const frameCount = Math.floor(dataSize / (bytesPerSample * numChannels));
  const mono = new Float32Array(frameCount);
  for (let i = 0; i < frameCount; i += 1) {
    let sum = 0;
    for (let ch = 0; ch < numChannels; ch += 1) {
      const pos = dataOffset + (i * numChannels + ch) * bytesPerSample;
      if (audioFormat === 3 && bitsPerSample === 32) {
        sum += buf.readFloatLE(pos);
      } else if (audioFormat === 1 && bitsPerSample === 16) {
        sum += buf.readInt16LE(pos) / 32768.0;
      } else {
        throw new Error(`Unsupported WAV format=${audioFormat}, bits=${bitsPerSample}`);
      }
    }
    mono[i] = sum / numChannels;
  }
  return { sampleRate, base64Float32: Buffer.from(mono.buffer).toString('base64'), length: mono.length };
}

function attachErrorCollectors(page) {
  const consoleErrors = [];
  const pageErrors = [];
  page.on('console', (msg) => {
    if (msg.type() === 'error') {
      consoleErrors.push(msg.text());
    }
  });
  page.on('pageerror', (err) => {
    pageErrors.push(String(err && err.stack ? err.stack : err));
  });
  return { consoleErrors, pageErrors };
}

function saveDataUrlPng(dataUrl, destPath) {
  const prefix = 'data:image/png;base64,';
  if (!dataUrl.startsWith(prefix)) {
    throw new Error('Canvas did not export PNG data URL');
  }
  const buf = Buffer.from(dataUrl.slice(prefix.length), 'base64');
  fs.mkdirSync(path.dirname(destPath), { recursive: true });
  fs.writeFileSync(destPath, buf);
  return {
    path: destPath,
    bytes: buf.length,
    sha256: crypto.createHash('sha256').update(buf).digest('hex'),
  };
}

async function runInspectUi(browser, task) {
  const context = await browser.newContext();
  const page = await context.newPage();
  const { consoleErrors, pageErrors } = attachErrorCollectors(page);
  try {
    await page.goto(task.url, { waitUntil: 'networkidle' });
    const info = await page.evaluate(() => {
      const readSelect = (id) => {
        const el = document.getElementById(id);
        if (!el) return null;
        return [...el.options].map((o) => ({
          value: o.value,
          text: (o.textContent || '').trim(),
          hidden: o.hidden,
          disabled: o.disabled,
        }));
      };
      const cards = [
        ...document.querySelectorAll(
          '[data-beat-style], [data-style], [data-veed-style], .beat-style-card, .style-card'
        ),
      ].map((el) => ({
        tag: el.tagName,
        beatStyle: el.dataset.beatStyle || el.dataset.style || el.dataset.veedStyle || null,
        text: (el.textContent || '').trim(),
        hidden: el.hidden,
        classes: el.className,
      }));
      return {
        title: document.title,
        visualizerModes: readSelect('visualizer-mode'),
        beatStyleOptions: readSelect('techno-beat-style'),
        technoEffects: readSelect('techno-effect'),
        renderPresets: readSelect('render-preset'),
        hasTechnoColor: Boolean(document.getElementById('techno-color')),
        cardPickerCount: cards.length,
        cardPickerItems: cards,
      };
    });
    return { ok: true, ...info, consoleErrors, pageErrors };
  } finally {
    await context.close();
  }
}

async function runTestMigration(browser, task) {
  const context = await browser.newContext();
  const page = await context.newPage();
  const { consoleErrors, pageErrors } = attachErrorCollectors(page);
  try {
    await page.goto(task.url, { waitUntil: 'domcontentloaded' });
    const legacyState = task.legacyState || {
      heading_version: 6,
      settings: {
        visualizer_mode: 'techno_mix',
        techno_beat_style: task.legacyStyle || 'veed_bars',
        techno_color: '#39FF14',
      },
      image_id: null,
      audio_ids: [],
    };
    await page.evaluate((payload) => {
      localStorage.setItem('aura-studio-project-v1', JSON.stringify(payload));
    }, legacyState);

    consoleErrors.length = 0;
    pageErrors.length = 0;
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForTimeout(300);

    const result = await page.evaluate(() => {
      const sel = document.getElementById('techno-beat-style');
      const modeSel = document.getElementById('visualizer-mode');
      let stored = null;
      try {
        stored = JSON.parse(localStorage.getItem('aura-studio-project-v1') || 'null');
      } catch (_) {}
      const activeCard = document.querySelector(
        '[data-beat-style].selected, [data-beat-style].active, [data-beat-style][aria-pressed="true"], ' +
        '[data-style].selected, [data-style].active, [data-style][aria-pressed="true"]'
      );
      return {
        selectValue: sel ? sel.value : null,
        visualizerModeValue: modeSel ? modeSel.value : null,
        stored,
        activeCardStyle: activeCard
          ? activeCard.dataset.beatStyle || activeCard.dataset.style || null
          : null,
      };
    });
    return { ok: true, ...result, consoleErrors, pageErrors };
  } finally {
    await context.close();
  }
}

async function runLivePlayback(browser, task) {
  const context = await browser.newContext();
  const page = await context.newPage();
  const { consoleErrors, pageErrors } = attachErrorCollectors(page);
  try {
    await page.goto(task.url, { waitUntil: 'networkidle' });
    await page.locator('#image-input').setInputFiles(task.image);
    await page.waitForFunction(() => {
      const sel = document.getElementById('image-selected');
      const ph = document.getElementById('preview-placeholder');
      return sel && !sel.hidden && ph && ph.hidden;
    }, null, { timeout: 15000 });

    await page.locator('#audio-input').setInputFiles(task.audio);
    await page.waitForFunction(() => {
      const btn = document.getElementById('play-button');
      return btn && !btn.disabled;
    }, null, { timeout: 15000 });

    const mode = task.visualizerMode || 'techno_mix';
    const style = task.style || 'blocks';
    const setupInfo = await page.evaluate(
      ({ mode, style, color, effect, bounce, sensitivity, shake }) => {
        const setVal = (id, val, ev = 'change') => {
          const el = document.getElementById(id);
          if (!el) return false;
          el.value = String(val);
          el.dispatchEvent(new Event(ev, { bubbles: true }));
          return true;
        };
        setVal('visualizer-mode', mode, 'change');

        let styleSelectable = true;
        let availableOptions = [];
        let usedCardClick = false;
        if (mode !== 'phonk') {
          if (effect && (mode !== 'techno_mix' || effect === 'cyber')) {
            setVal('techno-effect', effect, 'change');
          }
          const sel = document.getElementById('techno-beat-style');
          availableOptions = sel ? [...sel.options].map((o) => o.value) : [];
          const card = document.querySelector(
            `[data-beat-style="${style}"], [data-style="${style}"], [data-veed-style="${style}"]`
          );
          if (card) {
            card.click();
            usedCardClick = true;
          }
          if (!sel || !availableOptions.includes(style)) {
            styleSelectable = false;
          } else {
            if (sel.value !== style) {
              setVal('techno-beat-style', style, 'change');
            }
          }
          if (color) setVal('techno-color', color.toLowerCase(), 'input');
          if (bounce !== undefined) setVal('techno-bounce', bounce, 'input');
          if (sensitivity !== undefined) setVal('techno-sensitivity', sensitivity, 'input');
          if (shake !== undefined) setVal('techno-shake', shake, 'input');
        } else if (color) {
          setVal('theme-color', color.toLowerCase(), 'input');
        }
        return {
          styleSelectable,
          availableOptions,
          usedCardClick,
          selectedStyle: document.getElementById('techno-beat-style')?.value || null,
          selectedMode: document.getElementById('visualizer-mode')?.value || null,
        };
      },
      {
        mode,
        style,
        color: task.color,
        effect: task.effect,
        bounce: task.bounce,
        sensitivity: task.sensitivity,
        shake: task.shake,
      }
    );

    if (mode !== 'phonk' && !setupInfo.styleSelectable) {
      return {
        ok: false,
        reason: `Style '${style}' is not selectable in #techno-beat-style`,
        ...setupInfo,
        consoleErrors,
        pageErrors,
      };
    }

    // Wait past the 650ms debounce in app.js before checking preview completion.
    await page.waitForTimeout(800);
    await page.waitForFunction(() => {
      const loading = document.getElementById('preview-loading');
      const stateNode = document.getElementById('preview-state');
      const ph = document.getElementById('preview-placeholder');
      return (
        loading && loading.hidden &&
        ph && ph.hidden &&
        stateNode && (stateNode.textContent || '').includes('XEM TRƯỚC')
      );
    }, null, { timeout: 15000 });

    await page.click('#play-button');
    await page.waitForFunction(() => {
      const p = document.getElementById('audio-player');
      return p && !p.paused && p.currentTime > 0.04;
    }, null, { timeout: 8000 });

    const frameCount = Number(task.frames || 3);
    const intervalMs = Number(task.intervalMs || 220);
    const outDir = task.outDir;
    const prefix = task.prefix || `${mode}_${style}`;
    const captured = [];

    for (let i = 0; i < frameCount; i += 1) {
      if (i > 0) await page.waitForTimeout(intervalMs);
      const snap = await page.evaluate(() => {
        const c = document.getElementById('preview-canvas');
        const p = document.getElementById('audio-player');
        const ctx = c.getContext('2d');
        const img = ctx.getImageData(0, 0, c.width, c.height).data;
        let minLuma = 255;
        let maxLuma = 0;
        let nonBlack = 0;
        for (let idx = 0; idx < img.length; idx += 64) {
          const luma = img[idx] + img[idx + 1] + img[idx + 2];
          if (luma > 30) nonBlack += 1;
          const avg = luma / 3;
          if (avg < minLuma) minLuma = avg;
          if (avg > maxLuma) maxLuma = avg;
        }
        return {
          dataUrl: c.toDataURL('image/png'),
          paused: p.paused,
          currentTime: p.currentTime,
          readyState: p.readyState,
          nonBlackSamples: nonBlack,
          lumaRange: maxLuma - minLuma,
        };
      });
      const hash = crypto.createHash('sha256').update(snap.dataUrl).digest('hex');
      let savedPath = null;
      if (outDir) {
        savedPath = path.join(outDir, `${prefix}_live_${i}.png`);
        saveDataUrlPng(snap.dataUrl, savedPath);
      }
      captured.push({
        index: i,
        path: savedPath,
        sha256: hash,
        paused: snap.paused,
        currentTime: snap.currentTime,
        readyState: snap.readyState,
        nonBlackSamples: snap.nonBlackSamples,
        lumaRange: snap.lumaRange,
      });
    }

    const playbackStatus = await page.evaluate(() => {
      const p = document.getElementById('audio-player');
      return { paused: p.paused, currentTime: p.currentTime, readyState: p.readyState };
    });

    const uniqueHashes = new Set(captured.map((f) => f.sha256));
    const allNonBlank = captured.every((f) => f.nonBlackSamples > 0 || f.lumaRange > 2);

    return {
      ok: true,
      ...setupInfo,
      ...playbackStatus,
      frames: captured,
      distinctFrameCount: uniqueHashes.size,
      allNonBlank,
      consoleErrors,
      pageErrors,
    };
  } finally {
    await context.close();
  }
}

async function runDeterministicBatch(browser, url, tasks) {
  const context = await browser.newContext();
  const page = await context.newPage();
  const { consoleErrors, pageErrors } = attachErrorCollectors(page);
  const imageIdCache = new Map();
  const wavCache = new Map();
  const results = [];

  try {
    await page.goto(url, { waitUntil: 'networkidle' });
    await page.evaluate(() => {
      window.__e2eLayerCache = new Map();
      window.__e2eWavCache = new Map();
    });

    for (const task of tasks) {
      const taskErrStartConsole = consoleErrors.length;
      const taskErrStartPage = pageErrors.length;

      let imageId = task.imageId || imageIdCache.get(task.image);
      if (!imageId) {
        const imgBytes = fs.readFileSync(task.image);
        const imgName = path.basename(task.image);
        imageId = await page.evaluate(
          async ({ b64, name }) => {
            const bin = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
            const resp = await fetch('/api/uploads?name=' + encodeURIComponent(name), {
              method: 'PUT',
              headers: { 'Content-Type': 'application/octet-stream' },
              body: bin,
            });
            if (!resp.ok) throw new Error('Image upload failed: ' + resp.status);
            const data = await resp.json();
            return data.id;
          },
          { b64: imgBytes.toString('base64'), name: imgName }
        );
        imageIdCache.set(task.image, imageId);
      }

      const wavKey = task.wav;
      if (!wavCache.has(wavKey)) {
        const parsed = parseWavMonoFloat32(task.wav);
        wavCache.set(wavKey, parsed);
        await page.evaluate(
          ({ key, b64, sampleRate }) => {
            const raw = atob(b64);
            const bytes = new Uint8Array(raw.length);
            for (let i = 0; i < raw.length; i += 1) bytes[i] = raw.charCodeAt(i);
            window.__e2eWavCache.set(key, {
              sampleRate,
              samples: new Float32Array(bytes.buffer),
            });
          },
          { key: wavKey, b64: parsed.base64Float32, sampleRate: parsed.sampleRate }
        );
      }

      const evalResult = await page.evaluate(
        async (t) => {
          const mode = t.visualizerMode || 'techno_mix';
          const effect = mode === 'techno_mix' ? (t.effect === 'cyber' ? 'cyber' : 'mix') : (t.effect || 'pulse');
          const settings = {
            visualizer_mode: mode,
            techno_beat_style: t.style || 'bars',
            techno_color: t.color || '#39FF14',
            techno_effect: effect,
            techno_bounce: Number(t.bounce ?? 1.0),
            techno_sensitivity: Number(t.sensitivity ?? 1.0),
            techno_shake: Number(t.shake ?? 0.65),
            show_timeline_bar: false,
            show_timeline_times: false,
          };

          const prevResp = await fetch('/api/preview', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ image_id: t.imageId, settings }),
          });
          const prevData = await prevResp.json().catch(() => ({}));
          if (!prevResp.ok) {
            return { ok: false, status: prevResp.status, detail: prevData.detail || prevData };
          }
          if (!prevData.techno_layers) {
            return { ok: false, status: 500, detail: 'Missing techno_layers in preview response' };
          }

          let layers = window.__e2eLayerCache.get(prevData.id);
          if (!layers) {
            const loadImg = (src) =>
              new Promise((resolve, reject) => {
                const im = new Image();
                im.onload = () => resolve(im);
                im.onerror = () => reject(new Error('Failed to load layer: ' + src));
                im.src = src;
              });
            const [rest, peak] = await Promise.all([
              loadImg(prevData.techno_layers.rest_url),
              loadImg(prevData.techno_layers.peak_url),
            ]);
            layers = { rest, peak, shake_px: prevData.techno_layers.shake_px };
            window.__e2eLayerCache.set(prevData.id, layers);
          }

          const wav = window.__e2eWavCache.get(t.wavKey);
          const fps = Number(t.fps || 30);
          const width = Number(t.width || 1920);
          const height = Number(t.height || 1080);
          const targetSet = new Set((t.frameIndices || [9]).map((n) => Number(n)));
          const maxFrame = Math.max(...targetSet);

          const canvas = document.createElement('canvas');
          canvas.width = width;
          canvas.height = height;
          const ctx = canvas.getContext('2d');
          const preset = new window.TechnoVisualizerPreset();

          const history = new Float32Array(2048);
          const freqData = new Uint8Array(1024);
          let pos = 0;
          const captures = {};

          for (let frameIdx = 0; frameIdx <= maxFrame; frameIdx += 1) {
            const nextPos = Math.round(((frameIdx + 1) * wav.sampleRate) / fps);
            const hop = nextPos - pos;
            if (hop >= 2048) {
              const start = nextPos - 2048;
              for (let j = 0; j < 2048; j += 1) {
                const idx = start + j;
                history[j] = idx >= 0 && idx < wav.samples.length ? wav.samples[idx] : 0;
              }
            } else if (hop > 0) {
              history.copyWithin(0, hop);
              for (let j = 0; j < hop; j += 1) {
                const idx = pos + j;
                history[2048 - hop + j] = idx < wav.samples.length ? wav.samples[idx] : 0;
              }
            }
            pos = nextPos;

            const analysis = window.AuraSpectrum.analyzePCM(history, wav.sampleRate, fps);
            for (let b = 0; b < 1024; b += 1) {
              const mag = analysis.magnitudes[b] || 0;
              const db = 20 * Math.log10(Math.max(1e-6, mag));
              freqData[b] = Math.max(0, Math.min(255, Math.round(((db + 100) / 70) * 255)));
            }

            preset.render(ctx, canvas, freqData, layers.rest, {
              text: t.text || 'TECHNO MIX',
              accent: settings.techno_color,
              effect, mode, cyberFrame: t.cyberFrames?.[frameIdx],
              beatStyle: settings.techno_beat_style,
              bounceIntensity: settings.techno_bounce,
              shakeIntensity: settings.techno_shake,
              sensitivity: settings.techno_sensitivity,
              analysis,
              elapsed: frameIdx / fps,
              fps,
              layers,
              live: false,
            });

            if (targetSet.has(frameIdx)) {
              captures[String(frameIdx)] = canvas.toDataURL('image/png');
            }
          }
          return { ok: true, previewId: prevData.id, captures };
        },
        { ...task, imageId, wavKey }
      );

      const taskConsoleErrors = consoleErrors.slice(taskErrStartConsole);
      const taskPageErrors = pageErrors.slice(taskErrStartPage);

      if (!evalResult.ok) {
        results.push({
          id: task.id || null,
          ok: false,
          status: evalResult.status,
          detail: evalResult.detail,
          consoleErrors: taskConsoleErrors,
          pageErrors: taskPageErrors,
        });
        continue;
      }

      const files = {};
      const prefix = task.prefix || `${task.style || 'style'}_f`;
      for (const [fIdx, dataUrl] of Object.entries(evalResult.captures)) {
        const dest = path.join(task.outDir, `${prefix}${fIdx}.png`);
        files[fIdx] = saveDataUrlPng(dataUrl, dest);
      }

      results.push({
        id: task.id || null,
        ok: true,
        previewId: evalResult.previewId,
        files,
        consoleErrors: taskConsoleErrors,
        pageErrors: taskPageErrors,
      });
    }
    return results;
  } finally {
    await context.close();
  }
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const mode = args.mode;
  if (!mode) {
    throw new Error('Missing required --mode argument');
  }

  const playwright = resolvePlaywright();
  const executablePath = resolveChromiumExecutable();
  const launchOpts = {
    headless: true,
    args: ['--autoplay-policy=no-user-gesture-required'],
  };
  if (executablePath) launchOpts.executablePath = executablePath;

  const browser = await playwright.chromium.launch(launchOpts);
  let output;
  try {
    if (mode === 'inspect-ui') {
      output = await runInspectUi(browser, { url: args.url });
    } else if (mode === 'test-migration') {
      output = await runTestMigration(browser, { url: args.url, legacyStyle: args['legacy-style'] });
    } else if (mode === 'live-playback') {
      output = await runLivePlayback(browser, {
        url: args.url,
        image: args.image,
        audio: args.audio,
        visualizerMode: args['visualizer-mode'] || 'techno_mix',
        style: args.style || 'blocks',
        color: args.color,
        effect: args.effect,
        bounce: args.bounce,
        sensitivity: args.sensitivity,
        shake: args.shake,
        outDir: args['out-dir'],
        prefix: args.prefix,
        frames: args.frames || 3,
        intervalMs: args['interval-ms'] || 220,
      });
    } else if (mode === 'deterministic-capture') {
      const frameIndices = String(args.frames || '9')
        .split(',')
        .map((s) => Number(s.trim()))
        .filter((n) => !Number.isNaN(n));
      const res = await runDeterministicBatch(browser, args.url, [
        {
          id: 'cli',
          image: args.image,
          wav: args.wav,
          visualizerMode: args['visualizer-mode'] || 'techno_mix',
          style: args.style || 'bars',
          color: args.color || '#39FF14',
          effect: args.effect || 'pulse',
          bounce: args.bounce ?? 1.0,
          sensitivity: args.sensitivity ?? 1.0,
          shake: args.shake ?? 0.65,
          fps: Number(args.fps || 30),
          width: Number(args.width || 1920),
          height: Number(args.height || 1080),
          frameIndices,
          outDir: args['out-dir'],
          prefix: args.prefix || `${args.style || 'bars'}_det_`,
        },
      ]);
      output = res[0];
    } else if (mode === 'batch') {
      const spec = JSON.parse(fs.readFileSync(args.batch, 'utf8'));
      const url = spec.url || args.url;
      const out = {};
      if (spec.inspectUi) {
        out.inspectUi = await runInspectUi(browser, { url });
      }
      if (spec.testMigration) {
        out.testMigration = await runTestMigration(browser, { url, ...spec.testMigration });
      }
      if (Array.isArray(spec.liveTasks) && spec.liveTasks.length) {
        out.liveResults = {};
        for (const t of spec.liveTasks) {
          out.liveResults[t.id] = await runLivePlayback(browser, { url, ...t });
        }
      }
      if (Array.isArray(spec.detTasks) && spec.detTasks.length) {
        const detList = await runDeterministicBatch(browser, url, spec.detTasks);
        out.detResults = {};
        for (const item of detList) {
          out.detResults[item.id] = item;
        }
      }
      output = out;
    } else {
      throw new Error(`Unsupported mode: ${mode}`);
    }
  } finally {
    await browser.close();
  }

  const serialized = JSON.stringify(output, null, 2);
  if (args['out-json']) {
    fs.mkdirSync(path.dirname(args['out-json']), { recursive: true });
    fs.writeFileSync(args['out-json'], serialized, 'utf8');
  }
  process.stdout.write(serialized + '\n');
}

main().catch((err) => {
  process.stderr.write(String(err && err.stack ? err.stack : err) + '\n');
  process.exit(1);
});
