"""E2E Web Preview <-> MP4 parity and preset tests for Powerful Mix (Phonk AURA)."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import subprocess
import time
import unittest

import numpy as np
from PIL import Image, ImageDraw

from tests.e2e_parity_rubric import _pearson, load_rgb_image
from tests.test_e2e_veed_styles import IsolatedStudioServer, _assert_valid_mp4_probe


BROWSER_HELPER_JS = r"""'use strict';

const fs = require('node:fs');
const path = require('node:path');

function resolvePlaywright() {
  const candidates = [];
  try {
    candidates.push(require.resolve('playwright'));
  } catch (_) {}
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
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    path.join(process.env.LOCALAPPDATA || '', 'Google', 'Chrome', 'Application', 'chrome.exe'),
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
  ].filter(Boolean);
  for (const exe of candidates) {
    if (fs.existsSync(exe)) return exe;
  }
  const msPlaywright = path.join(process.env.LOCALAPPDATA || '', 'ms-playwright');
  if (fs.existsSync(msPlaywright)) {
    for (const entry of fs.readdirSync(msPlaywright)) {
      for (const rel of [
        path.join(entry, 'chrome-headless-shell-win64', 'chrome-headless-shell.exe'),
        path.join(entry, 'chrome-win64', 'chrome.exe'),
      ]) {
        const full = path.join(msPlaywright, rel);
        if (fs.existsSync(full)) return full;
      }
    }
  }
  return undefined;
}

function attachErrorCollectors(page) {
  const consoleErrors = [];
  const pageErrors = [];
  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text());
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
  return destPath;
}

async function runPresetAudit(browser, spec) {
  const context = await browser.newContext();
  const page = await context.newPage();
  const { consoleErrors, pageErrors } = attachErrorCollectors(page);
  try {
    await page.goto(spec.url, { waitUntil: 'networkidle' });
    await page.waitForFunction(() => Boolean(document.getElementById('aura-powerful-mix')));

    // Select phonk-aura and dirty unrelated settings before clicking Powerful Mix.
    const dirtyState = await page.evaluate(() => {
      const mode = document.getElementById('visualizer-mode');
      mode.value = 'phonk-aura';
      mode.dispatchEvent(new Event('change', { bubbles: true }));

      const setCheck = (id, val) => {
        const el = document.getElementById(id);
        el.checked = Boolean(val);
        el.dispatchEvent(new Event('change', { bubbles: true }));
      };
      const setRange = (id, val) => {
        const el = document.getElementById(id);
        el.value = String(val);
        el.dispatchEvent(new Event('input', { bubbles: true }));
      };
      setCheck('aura-text_enabled', true);
      setRange('aura-blur', 12);
      setRange('aura-artwork_rotation', 45);
      setRange('aura-scale', 0.8);
      setRange('aura-opacity', 0.7);
      setCheck('aura-spectrum_mirror', true);
      setRange('aura-vignette', 0.9);
      return phonkAura.value();
    });

    await page.click('#aura-powerful-mix');
    await page.waitForTimeout(100);

    const powerfulMixState = await page.evaluate(() => {
      const shakeInput = document.getElementById('aura-background_shake');
      const shakeOut = document.querySelector('output[for="aura-background_shake"]');
      const btn = document.getElementById('aura-powerful-mix');
      return {
        visualizerMode: document.getElementById('visualizer-mode').value,
        powerfulPressed: btn ? btn.getAttribute('aria-pressed') : null,
        settings: phonkAura.value(),
        shakeInput: shakeInput ? {
          type: shakeInput.type,
          min: shakeInput.min,
          max: shakeInput.max,
          step: shakeInput.step,
          value: shakeInput.value,
          valueAsNumber: shakeInput.valueAsNumber,
          outputText: shakeOut ? shakeOut.textContent : null,
        } : null,
        domChecks: {
          textEnabled: document.getElementById('aura-text_enabled')?.checked,
          blur: document.getElementById('aura-blur')?.value,
          artworkRotation: document.getElementById('aura-artwork_rotation')?.value,
          scale: document.getElementById('aura-scale')?.value,
          opacity: document.getElementById('aura-opacity')?.value,
          spectrumMirror: document.getElementById('aura-spectrum_mirror')?.checked,
        },
      };
    });

    await page.click('#quick-aura-center');
    await page.waitForTimeout(100);

    const quickCenterState = await page.evaluate(() => {
      const btn = document.getElementById('quick-aura-center');
      return {
        visualizerMode: document.getElementById('visualizer-mode').value,
        centerPressed: btn ? btn.getAttribute('aria-pressed') : null,
        settings: phonkAura.value(),
      };
    });

    return {
      ok: true,
      dirtyState,
      powerfulMixState,
      quickCenterState,
      consoleErrors,
      pageErrors,
    };
  } finally {
    await context.close();
  }
}

async function runParityCapture(browser, spec) {
  const context = await browser.newContext();
  const page = await context.newPage();
  const { consoleErrors, pageErrors } = attachErrorCollectors(page);
  try {
    await page.goto(spec.url, { waitUntil: 'networkidle' });
    await page.waitForFunction(() => Boolean(document.getElementById('aura-powerful-mix')));

    await page.locator('#image-input').setInputFiles(spec.image);
    await page.waitForFunction(() => {
      const sel = document.getElementById('image-selected');
      const ph = document.getElementById('preview-placeholder');
      return sel && !sel.hidden && ph && ph.hidden;
    }, null, { timeout: 15000 });

    await page.locator('#audio-input').setInputFiles(spec.audio);
    await page.waitForFunction(() => {
      const btn = document.getElementById('play-button');
      return btn && !btn.disabled;
    }, null, { timeout: 15000 });

    await page.click('#aura-powerful-mix');

    await page.waitForFunction(() => {
      const loading = document.getElementById('preview-loading');
      return (
        loading && loading.hidden &&
        typeof phonkAura !== 'undefined' &&
        phonkAura.layers &&
        !phonkAura.loadingLayers &&
        phonkAura.layers.background &&
        phonkAura.layers.background.complete
      );
    }, null, { timeout: 20000 });

    // Exercise the studio analysis API (/api/phonk-aura/analysis) and live UI seek draw path.
    const liveSeekInfo = await page.evaluate(async () => {
      const tracks = readyTracks();
      if (!tracks.length) throw new Error('No ready tracks');
      const track = tracks[0];
      await phonkAura.ensureAnalysis(track.id, 0);
      await setAudioSource(track, 0.8, false);
      drawFrame();
      return {
        trackId: track.id,
        duration: track.duration,
        settings: phonkAura.value(),
        layerKey: phonkAura.layers?.key || null,
      };
    });

    const captures = {};
    for (const t of spec.timestamps) {
      const dataUrl = await page.evaluate((seconds) => {
        const track = readyTracks()[0];
        const sig = phonkAura.signal(track.id, seconds, track.duration);
        phonkAura.draw(ctx, sig, seconds, false);
        return canvas.toDataURL('image/png');
      }, Number(t));
      const dest = path.join(spec.outDir, `web_t_${String(t).replace('.', '_')}.png`);
      captures[String(t)] = saveDataUrlPng(dataUrl, dest);
    }

    return {
      ok: true,
      liveSeekInfo,
      captures,
      consoleErrors,
      pageErrors,
    };
  } finally {
    await context.close();
  }
}

async function main() {
  const specPath = process.argv[2];
  const spec = JSON.parse(fs.readFileSync(specPath, 'utf8'));
  const playwright = resolvePlaywright();
  const executablePath = resolveChromiumExecutable();
  const launchOpts = {
    headless: true,
    args: ['--autoplay-policy=no-user-gesture-required'],
  };
  if (executablePath) launchOpts.executablePath = executablePath;
  const browser = await playwright.chromium.launch(launchOpts);
  try {
    let out;
    if (spec.mode === 'preset-audit') {
      out = await runPresetAudit(browser, spec);
    } else if (spec.mode === 'parity-capture') {
      out = await runParityCapture(browser, spec);
    } else {
      throw new Error('Unknown mode: ' + spec.mode);
    }
    process.stdout.write(JSON.stringify(out, null, 2) + '\n');
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  process.stderr.write(String(err && err.stack ? err.stack : err) + '\n');
  process.exit(1);
});
"""


def _make_parity_cover_png(path: Path, width: int = 1920, height: int = 1080) -> Path:
    """Create a dark textured cover with a symmetric center marker for shake + overlay parity."""
    path.parent.mkdir(parents=True, exist_ok=True)
    y = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]
    r = np.clip(22 + 30 * (1.0 - y) + 18 * np.sin(x * math.pi * 2.0), 0, 255).astype(np.uint8)
    g = np.clip(26 + 24 * y + 14 * np.cos(x * math.pi * 3.0), 0, 255).astype(np.uint8)
    b = np.clip(42 + 48 * (1.0 - y * 0.6) + 12 * np.sin(y * math.pi * 4.0) + 0.0 * x, 0, 255).astype(np.uint8)
    img = Image.fromarray(np.stack([r, g, b], axis=-1), mode="RGB")
    draw = ImageDraw.Draw(img)
    cx, cy = width // 2, height // 2
    # High-contrast symmetric center disc so pulse zoom preserves centroid while shake shifts it.
    draw.ellipse((cx - 46, cy - 46, cx + 46, cy + 46), fill=(235, 240, 248))
    # Subtle off-center geometric accents inside mid-frame for spatial correlation sensitivity.
    draw.rectangle((int(width * 0.22), int(height * 0.36), int(width * 0.30), int(height * 0.50)),
                   fill=(75, 130, 185), outline=(140, 200, 245), width=4)
    draw.ellipse((int(width * 0.70), int(height * 0.36), int(width * 0.78), int(height * 0.52)),
                 fill=(165, 95, 70), outline=(235, 180, 120), width=4)
    img.save(path, format="PNG")
    return path


class PowerfulMixParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = IsolatedStudioServer()
        cls.server.start(timeout_s=20.0)
        cls.helper_js = cls.server.work_dir / "powerful_mix_browser_helper.cjs"
        cls.helper_js.write_text(BROWSER_HELPER_JS, encoding="utf-8")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.close()

    def _run_browser_spec(self, spec: dict, timeout: float = 120.0) -> dict:
        spec_path = self.server.work_dir / f"spec_{spec['mode']}.json"
        spec_path.write_text(json.dumps({"url": self.server.base_url, **spec}, indent=2), encoding="utf-8")
        proc = subprocess.run(
            ["node", str(self.helper_js), str(spec_path)],
            cwd=str(Path(__file__).resolve().parent.parent),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if proc.returncode != 0:
            self.fail(f"Playwright helper failed (rc={proc.returncode}):\nSTDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}")
        return json.loads(proc.stdout)

    def test_powerful_mix_preset_defaults_step_precision_and_isolation(self):
        status, cfg = self.server.http_json("GET", "/api/phonk-aura/config")
        self.assertEqual(status, 200, cfg)
        self.assertGreaterEqual(cfg["revision"], 5)
        props = cfg["schema"]["properties"]
        for field_name in ("bottom_mist", "overlay_particles", "edge_aura"):
            self.assertEqual(cfg["defaults"][field_name], 0)
            self.assertEqual(props[field_name]["group"], "Lớp phủ")
            self.assertEqual(props[field_name]["minimum"], 0)
            self.assertEqual(props[field_name]["maximum"], 1)

        res = self._run_browser_spec({"mode": "preset-audit"})
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["consoleErrors"], [], f"Console errors: {res['consoleErrors']}")
        self.assertEqual(res["pageErrors"], [], f"Page errors: {res['pageErrors']}")

        pm = res["powerfulMixState"]
        self.assertEqual(pm["visualizerMode"], "phonk-aura")
        self.assertEqual(pm["powerfulPressed"], "true")

        s = pm["settings"]
        expected = {
            "ribbon_wave": True,
            "enabled": True,
            "background_enabled": True,
            "background_x": 0.5,
            "background_y": 0.5,
            "background_scale": 1,
            "brightness": 0.92,
            "contrast": 1.05,
            "saturation": 1,
            "blur": 0,
            "vignette": 0.42,
            "scale": 1,
            "opacity": 1,
            "artwork_enabled": False,
            "spectrum_enabled": True,
            "spectrum_y": 1,
            "spectrum_x": 0.5,
            "spectrum_width": 1,
            "spectrum_height": 0.11,
            "spectrum_min": 2,
            "spectrum_opacity": 1,
            "spectrum_color": "#FFFFFF",
            "spectrum_color_end": "#E8BC69",
            "spectrum_glow": 10,
            "bottom_mist": 0.55,
            "overlay_particles": 0.75,
            "edge_aura": 0.35,
            "background_pulse": 0.035,
            "background_shake": 0.0015,
            "text_enabled": False,
            "artwork_rotation": 0,
            "spectrum_mirror": False,
        }
        for key, val in expected.items():
            self.assertEqual(s[key], val, f"Powerful Mix setting mismatch for {key}: got {s[key]!r}, expected {val!r}")

        # Zero bleed in DOM controls from prior toggled settings.
        dom = pm["domChecks"]
        self.assertFalse(dom["textEnabled"])
        self.assertEqual(float(dom["blur"]), 0.0)
        self.assertEqual(float(dom["artworkRotation"]), 0.0)
        self.assertEqual(float(dom["scale"]), 1.0)
        self.assertEqual(float(dom["opacity"]), 1.0)
        self.assertFalse(dom["spectrumMirror"])

        # Range input step must hold 0.0015 accurately without snapping to 0.002.
        shake_input = pm["shakeInput"]
        self.assertIsNotNone(shake_input)
        self.assertEqual(shake_input["type"], "range")
        self.assertLessEqual(float(shake_input["step"]), 0.0005)
        self.assertAlmostEqual(float(shake_input["value"]), 0.0015, places=6)
        self.assertAlmostEqual(float(shake_input["valueAsNumber"]), 0.0015, places=6)
        self.assertEqual(shake_input["outputText"], "0.0015")

        # #quick-aura-center preserves legacy defaults (ribbon_wave=false, shake=0.005, overlays=0).
        qc = res["quickCenterState"]
        self.assertEqual(qc["visualizerMode"], "phonk-aura")
        self.assertEqual(qc["centerPressed"], "true")
        qs = qc["settings"]
        self.assertFalse(qs["ribbon_wave"])
        self.assertTrue(qs["artwork_enabled"])
        self.assertAlmostEqual(float(qs["background_shake"]), 0.005, places=6)
        self.assertEqual(qs["bottom_mist"], 0)
        self.assertEqual(qs["overlay_particles"], 0)
        self.assertEqual(qs["edge_aura"], 0)

    def test_web_preview_and_mp4_export_parity_and_shake_reduction(self):
        cover_path = _make_parity_cover_png(self.server.work_dir / "parity_cover_1080p.png")
        cover_id = self.server.upload_file(cover_path)
        audio_path = self.server.fixture_path("wav_beat")
        audio_id = self.server.upload_id("wav_beat")

        timestamps = [0.2, 0.8, 1.5]
        fps = 30
        out_dir = self.server.work_dir / "web_captures"

        res = self._run_browser_spec(
            {
                "mode": "parity-capture",
                "image": str(cover_path),
                "audio": str(audio_path),
                "timestamps": timestamps,
                "outDir": str(out_dir),
            },
            timeout=150.0,
        )
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["consoleErrors"], [], f"Console errors: {res['consoleErrors']}")
        self.assertEqual(res["pageErrors"], [], f"Page errors: {res['pageErrors']}")

        aura_settings = res["liveSeekInfo"]["settings"]
        self.assertEqual(aura_settings["output_height"], 1080)
        self.assertEqual(aura_settings["fps"], 30)
        self.assertAlmostEqual(float(aura_settings["background_shake"]), 0.0015, places=6)

        # Export Powerful Mix MP4 via /api/jobs using the exact browser settings.
        job, pmix_mp4, pmix_probe = self._export_phonk_aura_mp4(cover_id, audio_id, aura_settings, preview_seconds=1.8)
        _assert_valid_mp4_probe(self, pmix_probe, 1920, 1080, fps)

        # Verify Web Preview <-> MP4 parity across all deterministic timestamps and regions.
        mp4_frames = {}
        for t in timestamps:
            frame_idx = round(t * fps)
            web_rgb = load_rgb_image(Path(res["captures"][str(t)]))
            mp4_rgb = self.server.extract_mp4_frame(pmix_mp4, frame_idx)
            mp4_frames[t] = mp4_rgb
            self.assertEqual(web_rgb.shape, (1080, 1920, 3))
            self.assertEqual(mp4_rgb.shape, (1080, 1920, 3))

            full_corr = _pearson(web_rgb, mp4_rgb)
            full_mae = float(np.abs(web_rgb.astype(np.int16) - mp4_rgb.astype(np.int16)).mean())
            self.assertGreaterEqual(full_corr, 0.92, f"t={t}: full corr={full_corr:.4f}")
            self.assertLessEqual(full_mae, 12.0, f"t={t}: full mae={full_mae:.2f}")

            regions = {
                "upper_particles": (slice(0, 360), 0.90, 12.0),
                "center_backdrop": (slice(360, 720), 0.92, 12.0),
                "bottom_mist_ribbon": (slice(720, 1080), 0.90, 14.0),
            }
            for region_name, (yslice, min_corr, max_mae) in regions.items():
                w_reg = web_rgb[yslice, :]
                m_reg = mp4_rgb[yslice, :]
                corr = _pearson(w_reg, m_reg)
                mae = float(np.abs(w_reg.astype(np.int16) - m_reg.astype(np.int16)).mean())
                self.assertGreaterEqual(corr, min_corr, f"t={t} {region_name}: corr={corr:.4f} < {min_corr}")
                self.assertLessEqual(mae, max_mae, f"t={t} {region_name}: mae={mae:.2f} > {max_mae}")

        # Export a prior-default / no-overlay comparison MP4 (shake=0.005, pulse=0.06, overlays=0).
        prior_settings = {
            **aura_settings,
            "vignette": 0.0,
            "spectrum_glow": 0.0,
            "bottom_mist": 0.0,
            "overlay_particles": 0.0,
            "edge_aura": 0.0,
            "background_pulse": 0.06,
            "background_shake": 0.005,
        }
        _, prior_mp4, _ = self._export_phonk_aura_mp4(cover_id, audio_id, prior_settings, preview_seconds=1.8)
        prior_t_rest = self.server.extract_mp4_frame(prior_mp4, round(0.2 * fps))
        prior_t_beat = self.server.extract_mp4_frame(prior_mp4, round(0.8 * fps))

        # 1. Overlay presence in exported Powerful Mix MP4:
        #    Bottom mist + ribbon glow lifts bottom band vs no-overlay baseline.
        pmix_bot = float(mp4_frames[0.8][760:1040, :].mean())
        prior_bot = float(prior_t_beat[760:1040, :].mean())
        self.assertGreater(pmix_bot - prior_bot, 8.0,
                           f"Expected bottom mist + glow lift in exported MP4: pmix={pmix_bot:.2f}, prior={prior_bot:.2f}")
        #    Upper particle zone differs cleanly between t=0.2 and t=1.5.
        upper_diff = np.abs(mp4_frames[1.5][:340, :].astype(np.int16) - mp4_frames[0.2][:340, :].astype(np.int16))
        self.assertGreater(int((upper_diff.max(axis=2) > 20).sum()), 120)

        # 2. Measurable shake reduction in exported MP4 (t=0.8 peak beat vs t=0.2 quiet lead-in):
        def center_marker_centroid(frame_rgb: np.ndarray) -> tuple[float, float]:
            roi = frame_rgb[480:600, 900:1020].mean(axis=2)
            ys, xs = np.where(roi > 195)
            self.assertGreater(len(xs), 100)
            return float(xs.mean() + 900), float(ys.mean() + 480)

        pmix_c0 = center_marker_centroid(mp4_frames[0.2])
        pmix_c1 = center_marker_centroid(mp4_frames[0.8])
        prior_c0 = center_marker_centroid(prior_t_rest)
        prior_c1 = center_marker_centroid(prior_t_beat)

        pmix_disp = math.hypot(pmix_c1[0] - pmix_c0[0], pmix_c1[1] - pmix_c0[1])
        prior_disp = math.hypot(prior_c1[0] - prior_c0[0], prior_c1[1] - prior_c0[1])
        self.assertGreater(pmix_disp, 0.3, f"Expected non-zero light shake in MP4, got {pmix_disp:.3f}px")
        self.assertLessEqual(pmix_disp, prior_disp * 0.5,
                             f"Expected >=50% shake reduction in MP4: pmix={pmix_disp:.3f}px vs prior={prior_disp:.3f}px")

    def _export_phonk_aura_mp4(self, image_id: str, audio_id: str, aura_settings: dict,
                               preview_seconds: float = 1.8) -> tuple[dict, Path, dict]:
        payload = {
            "image_id": image_id,
            "audio_ids": [audio_id],
            "mode": "preview",
            "preview_seconds": preview_seconds,
            "settings": {
                "visualizer_mode": "techno",
                "techno_effect": "phonk-aura",
                "render_preset": "fast",
                "encoder": "cpu",
                "gpu": False,
                "phonk_aura": aura_settings,
            },
        }
        status, job = self.server.http_json("POST", "/api/jobs", payload, timeout=20.0)
        self.assertEqual(status, 202, f"POST /api/jobs failed ({status}): {job}")
        job_id = job["id"]

        deadline = time.monotonic() + 90.0
        snapshot = job
        while time.monotonic() < deadline:
            st_code, snapshot = self.server.http_json("GET", f"/api/jobs/{job_id}", timeout=10.0)
            self.assertEqual(st_code, 200, snapshot)
            if snapshot["status"] == "completed":
                break
            if snapshot["status"] in {"failed", "cancelled", "interrupted"}:
                pipe_log = self.server.data_dir / "jobs" / job_id / "pipeline.log"
                tail = ""
                if pipe_log.is_file():
                    tail = "\n".join(pipe_log.read_text(encoding="utf-8", errors="replace").splitlines()[-30:])
                self.fail(f"Export job {job_id} ended with {snapshot['status']}: {snapshot.get('error')}\n{tail}")
            time.sleep(0.15)
        else:
            self.fail(f"Export job {job_id} timed out after 90s; last={snapshot}")

        st_dl, video_bytes = self.server.http_raw("GET", snapshot["video_url"], timeout=30.0)
        self.assertEqual(st_dl, 200)
        self.assertGreater(len(video_bytes), 1024)
        exports_dir = self.server.work_dir / "exports"
        exports_dir.mkdir(parents=True, exist_ok=True)
        mp4_path = exports_dir / f"{job_id}.mp4"
        mp4_path.write_bytes(video_bytes)
        probe = self.server.probe_mp4(mp4_path)
        return snapshot, mp4_path, probe
