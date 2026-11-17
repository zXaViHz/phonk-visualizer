"""Opaque-box 4-tier E2E test suite for Techno Mix 15 VEED.io Sound Wave styles + 5 preserved styles."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

import numpy as np
from PIL import Image

from tests.e2e_parity_rubric import (
    ALL_STYLES,
    PRESERVED_STYLES,
    VEED_RADIAL_STYLES,
    VEED_STYLES,
    VEED_SYMMETRIC_HORIZONTAL_STYLES,
    check_color_dominance,
    check_pairwise_distinctness,
    check_veed_rubric,
    color_separation_l2,
    compare_web_mp4,
    compute_frame_metrics,
    load_rgb_image,
    make_beat_wav,
    make_black_cover_png,
    make_heavy_bass_wav,
    make_silence_wav,
    make_textured_cover_png,
)


ROOT = Path(__file__).resolve().parent.parent
BROWSER_SCRIPT = ROOT / "tests" / "e2e_browser_verify.cjs"
RUN_LOCAL_CMD = ROOT / "run.local.cmd"


def resolve_ffmpeg_tools() -> tuple[str, str]:
    """Resolve FFMPEG_BINARY and FFPROBE_BINARY from env or run.local.cmd fallback."""
    ffmpeg = os.environ.get("FFMPEG_BINARY", "").strip()
    ffprobe = os.environ.get("FFPROBE_BINARY", "").strip()
    if (not ffmpeg or not ffprobe) and RUN_LOCAL_CMD.is_file():
        text = RUN_LOCAL_CMD.read_text(encoding="utf-8", errors="replace")
        for line in text.splitlines():
            m = re.search(r'set\s+"?(FFMPEG_BINARY|FFPROBE_BINARY)=([^"\r\n]+)"?', line, re.IGNORECASE)
            if m:
                key, val = m.group(1).upper(), m.group(2).strip()
                if key == "FFMPEG_BINARY" and not ffmpeg:
                    ffmpeg = val
                elif key == "FFPROBE_BINARY" and not ffprobe:
                    ffprobe = val
    if not ffmpeg or not Path(ffmpeg).is_file():
        raise RuntimeError(f"FFMPEG_BINARY missing or invalid: {ffmpeg!r}")
    if not ffprobe or not Path(ffprobe).is_file():
        raise RuntimeError(f"FFPROBE_BINARY missing or invalid: {ffprobe!r}")
    return ffmpeg, ffprobe


def _no_proxy_opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _pick_isolated_port() -> int:
    """Select an ephemeral port >= 10000 avoiding [8857..8900] and active 20-port scan windows."""
    opener = _no_proxy_opener()
    for _ in range(40):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            port = int(sock.getsockname()[1])
        if port < 10000 or 8857 <= port <= 8900:
            continue
        window_busy = False
        for probe_port in range(port, port + 20):
            try:
                with opener.open(f"http://127.0.0.1:{probe_port}/api/health", timeout=0.08):
                    window_busy = True
                    break
            except OSError:
                continue
        if not window_busy:
            return port
    raise RuntimeError("Could not allocate an isolated ephemeral port >= 10000")


class IsolatedStudioServer:
    """Manages an isolated web_server.py instance on a temporary data-dir and ephemeral port."""

    def __init__(self) -> None:
        self.ffmpeg, self.ffprobe = resolve_ffmpeg_tools()
        self.temp_dir = tempfile.TemporaryDirectory(prefix="aura_e2e_")
        self.root = Path(self.temp_dir.name)
        self.data_dir = self.root / "data"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.work_dir = self.root / "work"
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.root / "server.log"
        self.port = _pick_isolated_port()
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.opener = _no_proxy_opener()
        self.proc: subprocess.Popen | None = None
        self._log_file = None
        self._closed = False
        self._export_cache: dict[tuple, tuple[dict, Path, dict]] = {}
        self._fixtures: dict[str, Path] = {}
        self._upload_ids: dict[str, str] = {}

    def start(self, timeout_s: float = 20.0) -> None:
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONNOUSERSITE"] = "1"
        env["FFMPEG_BINARY"] = self.ffmpeg
        env["FFPROBE_BINARY"] = self.ffprobe

        self._log_file = self.log_path.open("w+", encoding="utf-8", errors="replace")
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self.proc = subprocess.Popen(
            [
                sys.executable,
                str(ROOT / "web_server.py"),
                "--data-dir",
                str(self.data_dir),
                "--port",
                str(self.port),
                "--no-browser",
            ],
            cwd=str(ROOT),
            env=env,
            stdout=self._log_file,
            stderr=subprocess.STDOUT,
            creationflags=creationflags,
        )

        try:
            deadline = time.monotonic() + timeout_s
            last_err = ""
            while time.monotonic() < deadline:
                if self.proc.poll() is not None:
                    log_tail = self.read_log_tail()
                    raise RuntimeError(
                        f"Isolated web_server.py exited prematurely with code {self.proc.returncode}:\n{log_tail}"
                    )
                try:
                    status, data = self.http_json("GET", "/api/health", timeout=1.0)
                    if status == 200 and isinstance(data, dict) and data.get("ready") is True:
                        self._prepare_fixtures()
                        return
                    last_err = f"health status={status}, data={data}"
                except OSError as exc:
                    last_err = str(exc)
                time.sleep(0.25)

            log_tail = self.read_log_tail()
            raise RuntimeError(
                f"Isolated web_server.py did not become ready within {timeout_s}s ({last_err}).\n{log_tail}"
            )
        except BaseException:
            self.close()
            raise

    def read_log_tail(self, lines: int = 40) -> str:
        if not self.log_path.is_file():
            return ""
        content = self.log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(content[-lines:])

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            if self.proc is not None and self.proc.poll() is None:
                if os.name == "nt":
                    subprocess.run(
                        ["taskkill", "/PID", str(self.proc.pid), "/T", "/F"],
                        capture_output=True,
                        creationflags=subprocess.CREATE_NO_WINDOW,
                        check=False,
                    )
                else:
                    self.proc.terminate()
                try:
                    self.proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(timeout=5)
        finally:
            if self._log_file is not None:
                self._log_file.close()
                self._log_file = None
            self.temp_dir.cleanup()

    def _prepare_fixtures(self) -> None:
        fix_dir = self.work_dir / "fixtures"
        self._fixtures["cover_black"] = make_black_cover_png(fix_dir / "cover_black.png")
        self._fixtures["cover_textured"] = make_textured_cover_png(fix_dir / "cover_textured.png")
        self._fixtures["wav_beat"] = make_beat_wav(fix_dir / "beat_fixture.wav", duration=2.0)
        self._fixtures["wav_silence"] = make_silence_wav(fix_dir / "silence_fixture.wav", duration=1.5)
        self._fixtures["wav_heavy"] = make_heavy_bass_wav(fix_dir / "heavy_bass.wav", duration=1.5)
        for key, path in self._fixtures.items():
            self._upload_ids[key] = self.upload_file(path)

    def fixture_path(self, key: str) -> Path:
        return self._fixtures[key]

    def upload_id(self, key: str) -> str:
        return self._upload_ids[key]

    def http_raw(self, method: str, path: str, body: bytes | None = None,
                 headers: dict[str, str] | None = None, timeout: float = 15.0) -> tuple[int, bytes]:
        req = urllib.request.Request(self.base_url + path, data=body, method=method, headers=headers or {})
        try:
            with self.opener.open(req, timeout=timeout) as resp:
                return int(resp.status), resp.read()
        except urllib.error.HTTPError as exc:
            return int(exc.code), exc.read()

    def http_json(self, method: str, path: str, payload: dict | None = None,
                  timeout: float = 15.0) -> tuple[int, dict | str]:
        body = None
        headers = {}
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        status, raw = self.http_raw(method, path, body=body, headers=headers, timeout=timeout)
        try:
            return status, json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return status, raw.decode("utf-8", errors="replace")

    def upload_file(self, path: Path) -> str:
        qname = urllib.parse.quote(path.name) if hasattr(urllib, "parse") else path.name
        status, raw = self.http_raw(
            "PUT",
            f"/api/uploads?name={qname}",
            body=path.read_bytes(),
            headers={"Content-Type": "application/octet-stream"},
            timeout=20.0,
        )
        if status != 201:
            raise RuntimeError(f"Upload failed ({status}) for {path}: {raw!r}")
        return json.loads(raw.decode("utf-8"))["id"]

    def post_preview(self, image_key: str, settings: dict) -> tuple[int, dict | str]:
        return self.http_json(
            "POST",
            "/api/preview",
            {"image_id": self.upload_id(image_key), "settings": settings},
            timeout=30.0,
        )

    def probe_mp4(self, mp4_path: Path) -> dict:
        proc = subprocess.run(
            [self.ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(mp4_path)],
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(proc.stdout)

    def export_mp4(self, image_key: str, wav_key: str, settings: dict,
                   preview_seconds: float = 1.6) -> tuple[dict, Path, dict]:
        merged = {
            "visualizer_mode": "techno_mix",
            "techno_beat_style": "blocks",
            "techno_color": "#39FF14",
            "techno_effect": "pulse",
            "techno_bounce": 1.0,
            "techno_sensitivity": 1.0,
            "techno_shake": 0.65,
            "render_preset": "draft",
            "show_timeline_bar": False,
            "show_timeline_times": False,
            **settings,
            "encoder": "cpu",
            "gpu": False,
        }
        cache_key = (image_key, wav_key, float(preview_seconds), json.dumps(merged, sort_keys=True))
        if cache_key in self._export_cache:
            return self._export_cache[cache_key]

        payload = {
            "image_id": self.upload_id(image_key),
            "audio_ids": [self.upload_id(wav_key)],
            "mode": "preview",
            "preview_seconds": preview_seconds,
            "settings": merged,
        }
        status, job = self.http_json("POST", "/api/jobs", payload, timeout=20.0)
        if status != 202 or not isinstance(job, dict):
            raise AssertionError(f"POST /api/jobs failed ({status}): {job}")
        job_id = job["id"]

        deadline = time.monotonic() + 60.0
        snapshot = job
        while time.monotonic() < deadline:
            st_code, snapshot = self.http_json("GET", f"/api/jobs/{job_id}", timeout=10.0)
            if st_code != 200 or not isinstance(snapshot, dict):
                raise AssertionError(f"GET /api/jobs/{job_id} failed ({st_code}): {snapshot}")
            if snapshot["status"] == "completed":
                break
            if snapshot["status"] in {"failed", "cancelled", "interrupted"}:
                pipe_log = self.data_dir / "jobs" / job_id / "pipeline.log"
                tail = ""
                if pipe_log.is_file():
                    tail = "\n".join(pipe_log.read_text(encoding="utf-8", errors="replace").splitlines()[-30:])
                raise AssertionError(
                    f"Export job {job_id} ended with {snapshot['status']}: {snapshot.get('error')}\n{tail}"
                )
            time.sleep(0.15)
        else:
            raise AssertionError(f"Export job {job_id} timed out after 60s; last={snapshot}")

        st_dl, video_bytes = self.http_raw("GET", snapshot["video_url"], timeout=30.0)
        if st_dl != 200 or len(video_bytes) < 1024:
            raise AssertionError(f"MP4 download invalid (status={st_dl}, bytes={len(video_bytes)})")

        exports_dir = self.work_dir / "exports"
        exports_dir.mkdir(parents=True, exist_ok=True)
        mp4_path = exports_dir / f"{job_id}.mp4"
        mp4_path.write_bytes(video_bytes)
        probe = self.probe_mp4(mp4_path)
        result = (snapshot, mp4_path, probe)
        self._export_cache[cache_key] = result
        return result

    def extract_mp4_frame(self, mp4_path: Path, frame_index: int) -> np.ndarray:
        cmd = [
            self.ffmpeg,
            "-v",
            "error",
            "-i",
            str(mp4_path),
            "-vf",
            f"select=eq(n\\,{frame_index})",
            "-fps_mode",
            "passthrough",
            "-frames:v",
            "1",
            "-f",
            "image2pipe",
            "-vcodec",
            "png",
            "pipe:1",
        ]
        proc = subprocess.run(cmd, capture_output=True)
        if proc.returncode != 0 or not proc.stdout:
            raise AssertionError(
                f"FFmpeg frame {frame_index} extraction failed (rc={proc.returncode}) for {mp4_path}: "
                f"{proc.stderr.decode('utf-8', errors='replace')}"
            )
        from io import BytesIO
        with Image.open(BytesIO(proc.stdout)) as img:
            return np.asarray(img.convert("RGB"), dtype=np.uint8)

    def run_browser_cli(self, *cli_args: str, timeout: float = 180.0) -> dict:
        cmd = ["node", str(BROWSER_SCRIPT), *cli_args]
        proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=timeout)
        if proc.returncode != 0:
            raise AssertionError(
                f"Browser driver failed (rc={proc.returncode}):\nSTDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
            )
        return json.loads(proc.stdout)

    def run_browser_batch(self, spec: dict, timeout: float = 240.0) -> dict:
        batch_dir = self.work_dir / "browser_batches"
        batch_dir.mkdir(parents=True, exist_ok=True)
        batch_file = batch_dir / f"batch_{int(time.time() * 1000)}_{os.getpid()}.json"
        batch_file.write_text(json.dumps({"url": self.base_url, **spec}, indent=2), encoding="utf-8")
        return self.run_browser_cli("--mode", "batch", "--batch", str(batch_file), timeout=timeout)


_HARNESS: IsolatedStudioServer | None = None


def setUpModule() -> None:
    global _HARNESS
    _HARNESS = IsolatedStudioServer()
    _HARNESS.start(timeout_s=20.0)


def tearDownModule() -> None:
    global _HARNESS
    if _HARNESS is not None:
        _HARNESS.close()
        _HARNESS = None


def get_harness() -> IsolatedStudioServer:
    if _HARNESS is None:
        raise RuntimeError("Module harness was not initialized")
    return _HARNESS


def _assert_valid_mp4_probe(test: unittest.TestCase, probe: dict, expected_w: int,
                            expected_h: int, expected_fps: int) -> None:
    streams = probe.get("streams", [])
    v_streams = [s for s in streams if s.get("codec_type") == "video"]
    a_streams = [s for s in streams if s.get("codec_type") == "audio"]
    test.assertEqual(len(v_streams), 1, f"Expected 1 video stream, got {streams}")
    test.assertEqual(len(a_streams), 1, f"Expected 1 audio stream, got {streams}")
    v = v_streams[0]
    a = a_streams[0]
    test.assertEqual(v.get("codec_name"), "h264")
    test.assertEqual(v.get("pix_fmt"), "yuv420p")
    test.assertEqual(int(v.get("width", 0)), expected_w)
    test.assertEqual(int(v.get("height", 0)), expected_h)
    test.assertEqual(v.get("r_frame_rate"), f"{expected_fps}/1")
    test.assertGreater(float(probe.get("format", {}).get("duration", 0.0)), 1.0)
    test.assertEqual(a.get("codec_name"), "aac")
    test.assertEqual(int(a.get("sample_rate", 0)), 44100)


class TestHarnessSelfCheck(unittest.TestCase):
    """Proves the isolated server, Playwright live/deterministic modes, FFmpeg extraction, and parity metrics work today."""

    def test_isolated_server_health_and_ui_serving(self):
        h = get_harness()
        st, health = h.http_json("GET", "/api/health")
        self.assertEqual(st, 200)
        self.assertTrue(health.get("ready"))
        st_html, raw_html = h.http_raw("GET", "/")
        self.assertEqual(st_html, 200)
        self.assertIn(b"Aura Studio", raw_html)

    def test_live_chromium_phonk_playback_zero_errors(self):
        h = get_harness()
        out_dir = h.work_dir / "selfcheck_live"
        res = h.run_browser_cli(
            "--mode", "live-playback",
            "--url", h.base_url,
            "--image", str(h.fixture_path("cover_textured")),
            "--audio", str(h.fixture_path("wav_beat")),
            "--visualizer-mode", "phonk",
            "--color", "#00CCFF",
            "--out-dir", str(out_dir),
            "--prefix", "phonk_self",
            "--frames", "3",
            "--interval-ms", "220",
        )
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["consoleErrors"], [], f"Unexpected console.error: {res['consoleErrors']}")
        self.assertEqual(res["pageErrors"], [], f"Unexpected pageerror: {res['pageErrors']}")
        self.assertFalse(res["paused"])
        self.assertGreater(res["currentTime"], 0.05)
        self.assertTrue(res["allNonBlank"], "Live Phonk frames must be non-blank")
        self.assertGreaterEqual(res["distinctFrameCount"], 2, "Live Phonk playback must animate across frames")

    def test_preserved_bars_mirror_classic_web_to_mp4_parity(self):
        h = get_harness()
        out_dir = h.work_dir / "selfcheck_det"
        tasks = [
            {
                "id": "bars_green",
                "image": str(h.fixture_path("cover_black")),
                "wav": str(h.fixture_path("wav_beat")),
                "visualizerMode": "techno_mix",
                "style": "bars",
                "color": "#39FF14",
                "fps": 30,
                "frameIndices": [9],
                "outDir": str(out_dir),
                "prefix": "self_bars_green_f",
            },
            {
                "id": "bars_pink",
                "image": str(h.fixture_path("cover_black")),
                "wav": str(h.fixture_path("wav_beat")),
                "visualizerMode": "techno_mix",
                "style": "bars",
                "color": "#FF3366",
                "fps": 30,
                "frameIndices": [9],
                "outDir": str(out_dir),
                "prefix": "self_bars_pink_f",
            },
            {
                "id": "mirror_green",
                "image": str(h.fixture_path("cover_black")),
                "wav": str(h.fixture_path("wav_beat")),
                "visualizerMode": "techno_mix",
                "style": "mirror",
                "color": "#39FF14",
                "fps": 30,
                "frameIndices": [9],
                "outDir": str(out_dir),
                "prefix": "self_mirror_green_f",
            },
            {
                "id": "classic_green",
                "image": str(h.fixture_path("cover_black")),
                "wav": str(h.fixture_path("wav_beat")),
                "visualizerMode": "techno",
                "style": "classic",
                "effect": "pulse",
                "color": "#39FF14",
                "fps": 30,
                "frameIndices": [9],
                "outDir": str(out_dir),
                "prefix": "self_classic_green_f",
            },
        ]
        batch = h.run_browser_batch({"detTasks": tasks})
        det = batch["detResults"]
        for key in ("bars_green", "bars_pink", "mirror_green", "classic_green"):
            self.assertTrue(det[key]["ok"], det[key])
            self.assertEqual(det[key]["pageErrors"], [])

        # Bars fast 1080p@30fps parity + color separation
        _, mp4_bars_g, probe_bars_g = h.export_mp4(
            "cover_black", "wav_beat",
            {"visualizer_mode": "techno_mix", "techno_beat_style": "bars", "techno_color": "#39FF14", "render_preset": "fast"},
        )
        _assert_valid_mp4_probe(self, probe_bars_g, 1920, 1080, 30)
        _, mp4_bars_p, probe_bars_p = h.export_mp4(
            "cover_black", "wav_beat",
            {"visualizer_mode": "techno_mix", "techno_beat_style": "bars", "techno_color": "#FF3366", "render_preset": "fast"},
        )
        _assert_valid_mp4_probe(self, probe_bars_p, 1920, 1080, 30)

        w_bars_g = compute_frame_metrics(load_rgb_image(Path(det["bars_green"]["files"]["9"]["path"])))
        m_bars_g = compute_frame_metrics(h.extract_mp4_frame(mp4_bars_g, 9))
        ok, fails, details = compare_web_mp4(w_bars_g, m_bars_g)
        self.assertTrue(ok, f"bars green Web-vs-MP4 parity failed: {fails} ({details})")
        self.assertGreaterEqual(m_bars_g["sym_lr"], 0.88)

        w_bars_p = compute_frame_metrics(load_rgb_image(Path(det["bars_pink"]["files"]["9"]["path"])))
        m_bars_p = compute_frame_metrics(h.extract_mp4_frame(mp4_bars_p, 9))
        self.assertGreaterEqual(color_separation_l2(w_bars_g, w_bars_p), 0.20)
        self.assertGreaterEqual(color_separation_l2(m_bars_g, m_bars_p), 0.20)

        # Mirror draft 720p@24fps check + fast 1080p@30fps parity
        _, mp4_mirror_draft, probe_mirror_draft = h.export_mp4(
            "cover_black", "wav_beat",
            {"visualizer_mode": "techno_mix", "techno_beat_style": "mirror", "techno_color": "#39FF14", "render_preset": "draft"},
        )
        _assert_valid_mp4_probe(self, probe_mirror_draft, 1280, 720, 24)
        _, mp4_mirror_fast, _ = h.export_mp4(
            "cover_black", "wav_beat",
            {"visualizer_mode": "techno_mix", "techno_beat_style": "mirror", "techno_color": "#39FF14", "render_preset": "fast"},
        )
        w_mirror = compute_frame_metrics(load_rgb_image(Path(det["mirror_green"]["files"]["9"]["path"])))
        m_mirror = compute_frame_metrics(h.extract_mp4_frame(mp4_mirror_fast, 9))
        ok_m, fails_m, details_m = compare_web_mp4(w_mirror, m_mirror, check_sym_tb=True)
        self.assertTrue(ok_m, f"mirror Web-vs-MP4 parity failed: {fails_m} ({details_m})")
        self.assertGreaterEqual(m_mirror["sym_lr"], 0.88)

        # Classic HUD export + Mode B metrics
        _, mp4_classic, probe_classic = h.export_mp4(
            "cover_black", "wav_beat",
            {"visualizer_mode": "techno", "techno_beat_style": "classic", "techno_effect": "pulse", "techno_color": "#39FF14", "render_preset": "draft"},
        )
        _assert_valid_mp4_probe(self, probe_classic, 1280, 720, 24)
        w_classic = compute_frame_metrics(load_rgb_image(Path(det["classic_green"]["files"]["9"]["path"])), hud_y_min_frac=0.45)
        m_classic = compute_frame_metrics(h.extract_mp4_frame(mp4_classic, 7), hud_y_min_frac=0.45)
        self.assertGreater(w_classic["active_count"], 500)
        self.assertGreater(m_classic["active_count"], 500)


class TestTier1FeatureCoverage(unittest.TestCase):
    """Tier 1: Normal functional contracts for all 15 VEED styles + 5 preserved styles."""

    def test_all_20_styles_present_and_veed_bars_absent_in_ui_and_api(self):
        h = get_harness()
        ui = h.run_browser_cli("--mode", "inspect-ui", "--url", h.base_url)
        self.assertEqual(ui["consoleErrors"], [])
        self.assertEqual(ui["pageErrors"], [])
        options = {o["value"] for o in (ui["beatStyleOptions"] or [])}
        self.assertNotIn("veed_bars", options, "Legacy 'veed_bars' must be removed from UI options")
        for style in ALL_STYLES:
            with self.subTest(ui_style=style):
                self.assertIn(style, options, f"Missing style {style!r} in #techno-beat-style")

        # If M4 visual card picker is present, ensure all 15 VEED styles have cards too
        if ui["cardPickerCount"] > 0:
            card_styles = {c["beatStyle"] for c in ui["cardPickerItems"] if c.get("beatStyle")}
            for style in VEED_STYLES:
                with self.subTest(card_style=style):
                    self.assertIn(style, card_styles, f"Missing visual card for {style!r}")
            self.assertNotIn("veed_bars", card_styles)

        for style in ALL_STYLES:
            with self.subTest(api_preview_style=style):
                mode = "techno" if style == "classic" else "techno_mix"
                st, data = h.post_preview(
                    "cover_black",
                    {"visualizer_mode": mode, "techno_beat_style": style, "techno_effect": "pulse"},
                )
                self.assertEqual(st, 200, f"POST /api/preview failed for {style}: {data}")
                self.assertIsNotNone(data.get("techno_layers"))
                self.assertIsNone(data.get("intro_url"), f"intro_url must be None in {mode} mode to avoid 404")

    def test_color_customization_all_15_veed_styles_web_and_mp4(self):
        h = get_harness()
        out_dir = h.work_dir / "tier1_colors"
        det_tasks = []
        for style in VEED_STYLES:
            for color_name, color_hex in (("green", "#39FF14"), ("pink", "#FF3366")):
                det_tasks.append({
                    "id": f"{style}_{color_name}",
                    "image": str(h.fixture_path("cover_black")),
                    "wav": str(h.fixture_path("wav_beat")),
                    "visualizerMode": "techno_mix",
                    "style": style,
                    "color": color_hex,
                    "fps": 30,
                    "frameIndices": [9],
                    "outDir": str(out_dir),
                    "prefix": f"t1_{style}_{color_name}_f",
                })
        det = h.run_browser_batch({"detTasks": det_tasks})["detResults"]

        for style in VEED_STYLES:
            with self.subTest(style=style):
                g_res = det[f"{style}_green"]
                p_res = det[f"{style}_pink"]
                self.assertTrue(g_res["ok"], g_res)
                self.assertTrue(p_res["ok"], p_res)
                self.assertEqual(g_res["consoleErrors"], [])
                self.assertEqual(g_res["pageErrors"], [])

                w_g = compute_frame_metrics(load_rgb_image(Path(g_res["files"]["9"]["path"])))
                w_p = compute_frame_metrics(load_rgb_image(Path(p_res["files"]["9"]["path"])))
                self.assertGreaterEqual(color_separation_l2(w_g, w_p), 0.20, f"{style}: Web color shift too small")

                _, mp4_g, probe_g = h.export_mp4(
                    "cover_black", "wav_beat",
                    {"visualizer_mode": "techno_mix", "techno_beat_style": style, "techno_color": "#39FF14", "render_preset": "draft"},
                )
                _assert_valid_mp4_probe(self, probe_g, 1280, 720, 24)
                _, mp4_p, probe_p = h.export_mp4(
                    "cover_black", "wav_beat",
                    {"visualizer_mode": "techno_mix", "techno_beat_style": style, "techno_color": "#FF3366", "render_preset": "draft"},
                )
                _assert_valid_mp4_probe(self, probe_p, 1280, 720, 24)

                m_g = compute_frame_metrics(h.extract_mp4_frame(mp4_g, 7))
                m_p = compute_frame_metrics(h.extract_mp4_frame(mp4_p, 7))
                self.assertGreaterEqual(color_separation_l2(m_g, m_p), 0.20, f"{style}: MP4 color shift too small")
                if style not in ("veed_trio_wave", "veed_simi"):
                    ok_g, msg_g = check_color_dominance(m_g["rgb_ratio"], "#39FF14")
                    self.assertTrue(ok_g, msg_g)
                    ok_p, msg_p = check_color_dominance(m_p["rgb_ratio"], "#FF3366")
                    self.assertTrue(ok_p, msg_p)

    def test_headless_chromium_live_rendering_and_distinctness_all_20_styles(self):
        h = get_harness()
        out_dir = h.work_dir / "tier1_live"
        live_tasks = []
        for style in ALL_STYLES:
            mode = "techno" if style == "classic" else "techno_mix"
            live_tasks.append({
                "id": f"live_{style}",
                "image": str(h.fixture_path("cover_black")),
                "audio": str(h.fixture_path("wav_beat")),
                "visualizerMode": mode,
                "style": style,
                "effect": "pulse",
                "color": "#39FF14",
                "frames": 3,
                "intervalMs": 220,
                "outDir": str(out_dir),
                "prefix": f"live_{style}",
            })
        det_tasks = [
            {
                "id": f"det_{style}",
                "image": str(h.fixture_path("cover_black")),
                "wav": str(h.fixture_path("wav_beat")),
                "visualizerMode": "techno_mix",
                "style": style,
                "color": "#39FF14",
                "fps": 30,
                "frameIndices": [9],
                "outDir": str(out_dir),
                "prefix": f"det_{style}_f",
            }
            for style in VEED_STYLES
        ]
        batch = h.run_browser_batch({"liveTasks": live_tasks, "detTasks": det_tasks}, timeout=300.0)

        for style in ALL_STYLES:
            with self.subTest(live_style=style):
                r = batch["liveResults"][f"live_{style}"]
                self.assertTrue(r.get("ok"), r)
                self.assertEqual(r["consoleErrors"], [], f"{style} consoleErrors={r['consoleErrors']}")
                self.assertEqual(r["pageErrors"], [], f"{style} pageErrors={r['pageErrors']}")
                self.assertFalse(r["paused"], f"{style} audio failed to play")
                self.assertGreater(r["currentTime"], 0.05)
                self.assertTrue(r["allNonBlank"], f"{style} produced blank frames")
                self.assertGreaterEqual(r["distinctFrameCount"], 2, f"{style} produced static frames")

        web_metrics = {}
        for style in VEED_STYLES:
            r = batch["detResults"][f"det_{style}"]
            self.assertTrue(r["ok"], r)
            web_metrics[style] = compute_frame_metrics(load_rgb_image(Path(r["files"]["9"]["path"])))
        collisions = check_pairwise_distinctness(web_metrics)
        self.assertEqual(collisions, [], f"Collapsed Web VEED styles: {collisions}")

    def test_mp4_export_validity_all_20_styles(self):
        h = get_harness()
        for style in ALL_STYLES:
            with self.subTest(mp4_style=style):
                mode = "techno" if style == "classic" else "techno_mix"
                _, mp4_path, probe = h.export_mp4(
                    "cover_black", "wav_beat",
                    {"visualizer_mode": mode, "techno_beat_style": style, "techno_effect": "pulse", "techno_color": "#39FF14", "render_preset": "draft"},
                )
                self.assertTrue(mp4_path.is_file())
                _assert_valid_mp4_probe(self, probe, 1280, 720, 24)


class TestTier2BoundaryCases(unittest.TestCase):
    """Tier 2: Boundary conditions, error handling, presets, radial framing, and migration."""

    def test_silence_wav_deterministic_baseline_web_and_mp4(self):
        h = get_harness()
        rep_styles = (
            "veed_formation",
            "veed_formation_thin_aligned",
            "veed_formation_circle",
            "veed_ripple_wave",
            "veed_trio_wave",
            "veed_beam",
        )
        out_dir = h.work_dir / "tier2_silence"
        det_tasks = [
            {
                "id": f"sil_{s}",
                "image": str(h.fixture_path("cover_black")),
                "wav": str(h.fixture_path("wav_silence")),
                "visualizerMode": "techno_mix",
                "style": s,
                "color": "#39FF14",
                "fps": 30,
                "frameIndices": [15],
                "outDir": str(out_dir),
                "prefix": f"sil_{s}_f",
            }
            for s in rep_styles
        ]
        det = h.run_browser_batch({"detTasks": det_tasks})["detResults"]
        for s in rep_styles:
            with self.subTest(silence_style=s):
                self.assertTrue(det[f"sil_{s}"]["ok"], det[f"sil_{s}"])
                self.assertEqual(det[f"sil_{s}"]["pageErrors"], [])
                w_m = compute_frame_metrics(load_rgb_image(Path(det[f"sil_{s}"]["files"]["15"]["path"])))
                _, mp4_path, probe = h.export_mp4(
                    "cover_black", "wav_silence",
                    {"visualizer_mode": "techno_mix", "techno_beat_style": s, "techno_color": "#39FF14", "render_preset": "draft"},
                    preview_seconds=1.5,
                )
                _assert_valid_mp4_probe(self, probe, 1280, 720, 24)
                m_m = compute_frame_metrics(h.extract_mp4_frame(mp4_path, 12))
                # Quiet baseline must stay strictly inside HUD bounds and never trigger NaN/overflow
                if s in VEED_RADIAL_STYLES and m_m["active_count"] > 0:
                    self.assertGreaterEqual(m_m["y_min"], 0.20)
                    self.assertLessEqual(m_m["y_max"], 0.80)
                elif m_m["active_count"] > 0:
                    self.assertGreaterEqual(m_m["y_min"], 0.58)
                    self.assertLessEqual(m_m["y_max"], 0.999)
                self.assertEqual(w_m["width"], 1920)

    def test_heavy_clipped_bass_soft_knee_containment(self):
        h = get_harness()
        rep_styles = (
            "veed_formation",
            "veed_formation_thin_aligned",
            "veed_formation_circle",
            "veed_trio_wave",
            "veed_ripple_wave",
            "veed_beam",
        )
        out_dir = h.work_dir / "tier2_heavy"
        det_tasks = [
            {
                "id": f"heavy_{s}",
                "image": str(h.fixture_path("cover_black")),
                "wav": str(h.fixture_path("wav_heavy")),
                "visualizerMode": "techno_mix",
                "style": s,
                "color": "#39FF14",
                "bounce": 2.0,
                "sensitivity": 2.0,
                "shake": 1.5,
                "fps": 30,
                "frameIndices": [15],
                "outDir": str(out_dir),
                "prefix": f"heavy_{s}_f",
            }
            for s in rep_styles
        ]
        det = h.run_browser_batch({"detTasks": det_tasks})["detResults"]
        for s in rep_styles:
            with self.subTest(heavy_style=s):
                self.assertTrue(det[f"heavy_{s}"]["ok"], det[f"heavy_{s}"])
                w_m = compute_frame_metrics(load_rgb_image(Path(det[f"heavy_{s}"]["files"]["15"]["path"])))
                _, mp4_path, _ = h.export_mp4(
                    "cover_black", "wav_heavy",
                    {
                        "visualizer_mode": "techno_mix",
                        "techno_beat_style": s,
                        "techno_color": "#39FF14",
                        "techno_bounce": 2.0,
                        "techno_sensitivity": 2.0,
                        "techno_shake": 1.5,
                        "render_preset": "fast",
                    },
                    preview_seconds=1.5,
                )
                m_m = compute_frame_metrics(h.extract_mp4_frame(mp4_path, 15))
                for label, metrics in (("web", w_m), ("mp4", m_m)):
                    self.assertGreater(metrics["active_count"], 100, f"{s} ({label}) missing active pixels")
                    if s in VEED_RADIAL_STYLES:
                        self.assertGreaterEqual(metrics["y_min"], 0.19, f"{s} ({label}) clipped top")
                        self.assertLessEqual(metrics["y_max"], 0.81, f"{s} ({label}) clipped bottom")
                    else:
                        self.assertGreaterEqual(metrics["y_min"], 0.56, f"{s} ({label}) overflowed HUD top")
                        self.assertLessEqual(metrics["y_max"], 0.998, f"{s} ({label}) clipped bottom edge")

    def test_draft_720p_vs_fast_1080p_presets(self):
        h = get_harness()
        rep_styles = ("veed_formation", "veed_formation_circle", "veed_trio_wave", "veed_ripple_wave")
        out_dir = h.work_dir / "tier2_presets"
        det = h.run_browser_batch({
            "detTasks": [
                {
                    "id": s,
                    "image": str(h.fixture_path("cover_black")),
                    "wav": str(h.fixture_path("wav_beat")),
                    "visualizerMode": "techno_mix",
                    "style": s,
                    "color": "#39FF14",
                    "fps": 30,
                    "frameIndices": [9],
                    "outDir": str(out_dir),
                    "prefix": f"preset_{s}_f",
                }
                for s in rep_styles
            ]
        })["detResults"]

        for s in rep_styles:
            with self.subTest(preset_style=s):
                self.assertTrue(det[s]["ok"], det[s])
                w_m = compute_frame_metrics(load_rgb_image(Path(det[s]["files"]["9"]["path"])))
                _, mp4_draft, probe_draft = h.export_mp4(
                    "cover_black", "wav_beat",
                    {"visualizer_mode": "techno_mix", "techno_beat_style": s, "render_preset": "draft"},
                )
                _assert_valid_mp4_probe(self, probe_draft, 1280, 720, 24)
                _, mp4_fast, probe_fast = h.export_mp4(
                    "cover_black", "wav_beat",
                    {"visualizer_mode": "techno_mix", "techno_beat_style": s, "render_preset": "fast"},
                )
                _assert_valid_mp4_probe(self, probe_fast, 1920, 1080, 30)

                m_draft = compute_frame_metrics(h.extract_mp4_frame(mp4_draft, 7))
                m_fast = compute_frame_metrics(h.extract_mp4_frame(mp4_fast, 9))
                ok_d, fails_d, _ = compare_web_mp4(w_m, m_draft, min_corr=0.80)
                self.assertTrue(ok_d, f"{s} draft vs web parity failed: {fails_d}")
                ok_f, fails_f, _ = compare_web_mp4(w_m, m_fast, min_corr=0.82)
                self.assertTrue(ok_f, f"{s} fast vs web parity failed: {fails_f}")

    def test_legacy_veed_bars_api_rejection_and_localstorage_migration(self):
        h = get_harness()
        for bad_style in ("veed_bars", "nonexistent_veed_style"):
            with self.subTest(rejected_style=bad_style):
                st_p, _ = h.post_preview(
                    "cover_black",
                    {"visualizer_mode": "techno_mix", "techno_beat_style": bad_style},
                )
                self.assertEqual(st_p, 422, f"/api/preview must reject {bad_style!r} with 422")
                st_j, _ = h.http_json(
                    "POST",
                    "/api/jobs",
                    {
                        "image_id": h.upload_id("cover_black"),
                        "audio_ids": [h.upload_id("wav_beat")],
                        "mode": "preview",
                        "preview_seconds": 1.5,
                        "settings": {"visualizer_mode": "techno_mix", "techno_beat_style": bad_style},
                    },
                )
                self.assertEqual(st_j, 422, f"/api/jobs must reject {bad_style!r} with 422")

        mig = h.run_browser_cli("--mode", "test-migration", "--url", h.base_url)
        self.assertTrue(mig["ok"], mig)
        self.assertEqual(mig["consoleErrors"], [])
        self.assertEqual(mig["pageErrors"], [])
        self.assertEqual(mig["selectValue"], "veed_formation_thin_aligned")
        self.assertEqual(mig["stored"]["settings"]["techno_beat_style"], "veed_formation_thin_aligned")

    def test_radial_circular_styles_centered_square_framing(self):
        h = get_harness()
        out_dir = h.work_dir / "tier2_radial"
        det = h.run_browser_batch({
            "detTasks": [
                {
                    "id": s,
                    "image": str(h.fixture_path("cover_black")),
                    "wav": str(h.fixture_path("wav_beat")),
                    "visualizerMode": "techno_mix",
                    "style": s,
                    "color": "#39FF14",
                    "fps": 30,
                    "frameIndices": [9],
                    "outDir": str(out_dir),
                    "prefix": f"rad_{s}_f",
                }
                for s in VEED_RADIAL_STYLES
            ]
        })["detResults"]

        for s in VEED_RADIAL_STYLES:
            with self.subTest(radial_style=s):
                self.assertTrue(det[s]["ok"], det[s])
                w_m = compute_frame_metrics(load_rgb_image(Path(det[s]["files"]["9"]["path"])))
                _, mp4_fast, _ = h.export_mp4(
                    "cover_black", "wav_beat",
                    {"visualizer_mode": "techno_mix", "techno_beat_style": s, "render_preset": "fast"},
                )
                m_m = compute_frame_metrics(h.extract_mp4_frame(mp4_fast, 9))
                for label, m in (("web", w_m), ("mp4", m_m)):
                    self.assertLessEqual(abs(m["cx"] - 0.50), 0.03, f"{s} ({label}) cx={m['cx']}")
                    self.assertLessEqual(abs(m["cy"] - 0.50), 0.03, f"{s} ({label}) cy={m['cy']}")
                    self.assertTrue(0.85 <= m["aspect"] <= 1.18, f"{s} ({label}) aspect={m['aspect']}")
                    self.assertLess(m["center_hole_cov"], 0.05, f"{s} ({label}) center_hole={m['center_hole_cov']}")
                    self.assertEqual(m["octants_active"], 8, f"{s} ({label}) octants={m['octants_active']}")
                    self.assertGreaterEqual(m["quadrant_balance"], 0.25, f"{s} ({label}) quad={m['quadrant_balance']}")


class TestTier3PairwiseCombinations(unittest.TestCase):
    """Tier 3: Pairwise combinatorial coverage across styles x color x mode x effect x preset."""

    def test_pairwise_style_color_mode_effect_preset_matrix(self):
        h = get_harness()
        colors = ("#39FF14", "#FF3366", "#3CADFF")
        effects = ("pulse", "glitch", "dream", "strobe")
        modes = ("techno_mix", "techno")
        presets = ("draft", "fast")

        # Covering array pairing all 20 styles across colors, modes, effects, and presets
        matrix = []
        for idx, style in enumerate(ALL_STYLES):
            color = colors[idx % len(colors)]
            mode = "techno" if style == "classic" else modes[idx % len(modes)]
            effect = effects[idx % len(effects)]
            preset = presets[idx % len(presets)]
            matrix.append((style, color, mode, effect, preset))

        out_dir = h.work_dir / "tier3_matrix"
        det_tasks = []
        for style, color, mode, effect, preset in matrix:
            det_tasks.append({
                "id": f"m_{style}_{color}_{mode}_{effect}",
                "image": str(h.fixture_path("cover_black")),
                "wav": str(h.fixture_path("wav_beat")),
                "visualizerMode": mode,
                "style": style,
                "color": color,
                "effect": effect,
                "fps": 30,
                "frameIndices": [9],
                "outDir": str(out_dir),
                "prefix": f"t3_{style}_{color.lstrip('#')}_f",
            })
            # Also capture #39FF14 baseline for cross-color separation check
            if color != "#39FF14":
                det_tasks.append({
                    "id": f"base_{style}_{mode}_{effect}",
                    "image": str(h.fixture_path("cover_black")),
                    "wav": str(h.fixture_path("wav_beat")),
                    "visualizerMode": mode,
                    "style": style,
                    "color": "#39FF14",
                    "effect": effect,
                    "fps": 30,
                    "frameIndices": [9],
                    "outDir": str(out_dir),
                    "prefix": f"t3_{style}_39FF14_f",
                })

        det = h.run_browser_batch({"detTasks": det_tasks})["detResults"]

        for style, color, mode, effect, preset in matrix:
            with self.subTest(style=style, color=color, mode=mode, effect=effect, preset=preset):
                w_res = det[f"m_{style}_{color}_{mode}_{effect}"]
                self.assertTrue(w_res["ok"], w_res)
                self.assertEqual(w_res["consoleErrors"], [])
                self.assertEqual(w_res["pageErrors"], [])

                hud_cut = 0.45 if style == "classic" else 0.0
                w_m = compute_frame_metrics(load_rgb_image(Path(w_res["files"]["9"]["path"])), hud_y_min_frac=hud_cut)
                settings = {
                    "visualizer_mode": mode,
                    "techno_beat_style": style,
                    "techno_color": color,
                    "techno_effect": "mix" if mode == "techno_mix" else effect,
                    "render_preset": preset,
                }
                _, mp4_path, probe = h.export_mp4("cover_black", "wav_beat", settings)
                exp_w, exp_h, exp_fps = (1280, 720, 24) if preset == "draft" else (1920, 1080, 30)
                _assert_valid_mp4_probe(self, probe, exp_w, exp_h, exp_fps)
                k = 7 if preset == "draft" else 9
                m_m = compute_frame_metrics(h.extract_mp4_frame(mp4_path, k), hud_y_min_frac=hud_cut)

                self.assertGreater(w_m["active_count"], 50)
                self.assertGreater(m_m["active_count"], 50)
                if style != "classic":
                    ok, fails, details = compare_web_mp4(w_m, m_m, min_corr=0.80)
                    self.assertTrue(ok, f"Parity failed for {(style, color, mode, effect, preset)}: {fails} {details}")

                if color != "#39FF14":
                    w_base = compute_frame_metrics(
                        load_rgb_image(Path(det[f"base_{style}_{mode}_{effect}"]["files"]["9"]["path"])),
                        hud_y_min_frac=hud_cut,
                    )
                    self.assertGreaterEqual(color_separation_l2(w_m, w_base), 0.20)
                    _, mp4_base, _ = h.export_mp4(
                        "cover_black", "wav_beat",
                        {**settings, "techno_color": "#39FF14"},
                    )
                    m_base = compute_frame_metrics(h.extract_mp4_frame(mp4_base, k), hud_y_min_frac=hud_cut)
                    self.assertGreaterEqual(color_separation_l2(m_m, m_base), 0.20)


class TestTier4RealWorldAndRubric(unittest.TestCase):
    """Tier 4: Full browser-to-MP4 workflow parity, explicit 15-style reference rubric, and multi-color scenarios."""

    def test_full_15_veed_styles_web_to_mp4_frame_parity(self):
        h = get_harness()
        out_dir = h.work_dir / "tier4_parity"
        det = h.run_browser_batch({
            "detTasks": [
                {
                    "id": style,
                    "image": str(h.fixture_path("cover_black")),
                    "wav": str(h.fixture_path("wav_beat")),
                    "visualizerMode": "techno_mix",
                    "style": style,
                    "color": "#39FF14",
                    "fps": 30,
                    "frameIndices": [9],
                    "outDir": str(out_dir),
                    "prefix": f"t4_{style}_f",
                }
                for style in VEED_STYLES
            ]
        })["detResults"]

        web_metrics_map = {}
        mp4_metrics_map = {}
        for style in VEED_STYLES:
            with self.subTest(parity_style=style):
                self.assertTrue(det[style]["ok"], det[style])
                self.assertEqual(det[style]["consoleErrors"], [])
                self.assertEqual(det[style]["pageErrors"], [])

                w_m = compute_frame_metrics(load_rgb_image(Path(det[style]["files"]["9"]["path"])))
                _, mp4_path, probe = h.export_mp4(
                    "cover_black", "wav_beat",
                    {"visualizer_mode": "techno_mix", "techno_beat_style": style, "techno_color": "#39FF14", "render_preset": "fast"},
                )
                _assert_valid_mp4_probe(self, probe, 1920, 1080, 30)
                m_m = compute_frame_metrics(h.extract_mp4_frame(mp4_path, 9))

                check_tb = style in VEED_SYMMETRIC_HORIZONTAL_STYLES
                ok, fails, details = compare_web_mp4(w_m, m_m, min_corr=0.82, check_sym_tb=check_tb)
                self.assertTrue(ok, f"{style} Web-vs-MP4 frame 9 parity failed: {fails} ({details})")
                web_metrics_map[style] = w_m
                mp4_metrics_map[style] = m_m

        self.assertEqual(check_pairwise_distinctness(web_metrics_map), [])
        self.assertEqual(check_pairwise_distinctness(mp4_metrics_map), [])

    def test_explicit_15_style_reference_rubric(self):
        h = get_harness()
        out_dir = h.work_dir / "tier4_rubric"
        det = h.run_browser_batch({
            "detTasks": [
                {
                    "id": style,
                    "image": str(h.fixture_path("cover_black")),
                    "wav": str(h.fixture_path("wav_beat")),
                    "visualizerMode": "techno_mix",
                    "style": style,
                    "color": "#39FF14",
                    "fps": 30,
                    "frameIndices": [9],
                    "outDir": str(out_dir),
                    "prefix": f"rubric_{style}_f",
                }
                for style in VEED_STYLES
            ]
        })["detResults"]

        for style in VEED_STYLES:
            with self.subTest(rubric_style=style):
                self.assertTrue(det[style]["ok"], det[style])
                w_m = compute_frame_metrics(load_rgb_image(Path(det[style]["files"]["9"]["path"])))
                w_errs = check_veed_rubric(style, w_m, accent_hex="#39FF14")
                self.assertEqual(w_errs, [], f"Web rubric failed for {style}: {w_errs}")

                _, mp4_path, _ = h.export_mp4(
                    "cover_black", "wav_beat",
                    {"visualizer_mode": "techno_mix", "techno_beat_style": style, "techno_color": "#39FF14", "render_preset": "fast"},
                )
                m_m = compute_frame_metrics(h.extract_mp4_frame(mp4_path, 9))
                m_errs = check_veed_rubric(style, m_m, accent_hex="#39FF14")
                self.assertEqual(m_errs, [], f"MP4 rubric failed for {style}: {m_errs}")

    def test_multi_color_and_preserved_styles_end_to_end(self):
        h = get_harness()
        # Scenario 3: 3-color customization across bar, radial, and wave styles
        colors = ("#39FF14", "#FF3366", "#3CADFF")
        sample_styles = ("veed_formation", "veed_formation_circle", "veed_trio_wave", "veed_beam")
        out_dir = h.work_dir / "tier4_multicolor"

        det_tasks = []
        for s in sample_styles:
            for c in colors:
                det_tasks.append({
                    "id": f"{s}_{c}",
                    "image": str(h.fixture_path("cover_black")),
                    "wav": str(h.fixture_path("wav_beat")),
                    "visualizerMode": "techno_mix",
                    "style": s,
                    "color": c,
                    "fps": 30,
                    "frameIndices": [9],
                    "outDir": str(out_dir),
                    "prefix": f"mc_{s}_{c.lstrip('#')}_f",
                })
        for s in PRESERVED_STYLES:
            det_tasks.append({
                "id": f"pres_{s}",
                "image": str(h.fixture_path("cover_black")),
                "wav": str(h.fixture_path("wav_beat")),
                "visualizerMode": "techno" if s == "classic" else "techno_mix",
                "style": s,
                "effect": "pulse",
                "color": "#39FF14",
                "fps": 30,
                "frameIndices": [9],
                "outDir": str(out_dir),
                "prefix": f"pres_{s}_f",
            })

        det = h.run_browser_batch({"detTasks": det_tasks})["detResults"]
        for s in sample_styles:
            web_by_c = {}
            mp4_by_c = {}
            for c in colors:
                with self.subTest(style=s, color=c):
                    self.assertTrue(det[f"{s}_{c}"]["ok"], det[f"{s}_{c}"])
                    w_m = compute_frame_metrics(load_rgb_image(Path(det[f"{s}_{c}"]["files"]["9"]["path"])))
                    _, mp4_path, _ = h.export_mp4(
                        "cover_black", "wav_beat",
                        {"visualizer_mode": "techno_mix", "techno_beat_style": s, "techno_color": c, "render_preset": "fast"},
                    )
                    m_m = compute_frame_metrics(h.extract_mp4_frame(mp4_path, 9))
                    web_by_c[c] = w_m
                    mp4_by_c[c] = m_m
                    ok, fails, details = compare_web_mp4(w_m, m_m, min_corr=0.82)
                    self.assertTrue(ok, f"{s} {c} parity failed: {fails} {details}")
            for i in range(len(colors)):
                for j in range(i + 1, len(colors)):
                    c1, c2 = colors[i], colors[j]
                    if c1 in web_by_c and c2 in web_by_c:
                        self.assertGreaterEqual(color_separation_l2(web_by_c[c1], web_by_c[c2]), 0.20)
                    if c1 in mp4_by_c and c2 in mp4_by_c:
                        self.assertGreaterEqual(color_separation_l2(mp4_by_c[c1], mp4_by_c[c2]), 0.20)

        # Scenario 5: Preserved styles end-to-end export + parity
        for s in PRESERVED_STYLES:
            with self.subTest(preserved_style=s):
                self.assertTrue(det[f"pres_{s}"]["ok"], det[f"pres_{s}"])
                mode = "techno" if s == "classic" else "techno_mix"
                _, mp4_path, probe = h.export_mp4(
                    "cover_black", "wav_beat",
                    {"visualizer_mode": mode, "techno_beat_style": s, "techno_effect": "pulse", "techno_color": "#39FF14", "render_preset": "fast"},
                )
                _assert_valid_mp4_probe(self, probe, 1920, 1080, 30)
                hud_cut = 0.45 if s == "classic" else 0.0
                w_m = compute_frame_metrics(load_rgb_image(Path(det[f"pres_{s}"]["files"]["9"]["path"])), hud_y_min_frac=hud_cut)
                m_m = compute_frame_metrics(h.extract_mp4_frame(mp4_path, 9), hud_y_min_frac=hud_cut)
                if s != "classic":
                    ok, fails, details = compare_web_mp4(w_m, m_m, min_corr=0.82)
                    self.assertTrue(ok, f"Preserved {s} parity failed: {fails} {details}")


if __name__ == "__main__":
    unittest.main()
