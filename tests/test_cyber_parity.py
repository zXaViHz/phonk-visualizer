from tests.test_e2e_veed_styles import IsolatedStudioServer, _assert_valid_mp4_probe
import unittest
import os
import subprocess
import tempfile
from pathlib import Path
from config import ROOT, find_font
import wave
from techno_visualizer import stream_techno_overlay
from PIL import Image
import numpy as np


class CyberParity(unittest.TestCase):
    def test_nocturn_cyber_classic_neon_rates(self):
        self.check_neon_rates("cyber")

    def test_nocturn_dream_classic_neon_rates(self):
        self.check_neon_rates("dream")

    def check_neon_rates(self, effect):
        studio = IsolatedStudioServer()
        self.addCleanup(studio.close)
        studio.start()
        audio_id = studio.upload_id("wav_beat")
        for fps, preset in ((24, "neon24"), (30, "fast")):
            status, body = studio.http_json("POST", "/api/cyber/analysis",
                dict(audio_id=audio_id, style="classic", effect=effect, chunk=0, bounce=1, sensitivity=1, fps=fps))
            self.assertEqual(status, 200)
            levels = np.asarray(body["frames"])
            self.assertEqual(levels.shape, (fps*2, 29))
            self.assertGreater(levels[:, 0].max(), .5)
            self.assertGreater(levels[:, 1:].max(), .5)
            self.assertTrue(np.all((levels >= 0) & (levels <= 1)))
            job, path, probe = studio.export_mp4("cover_textured", "wav_beat",
                dict(visualizer_mode="techno", techno_effect=effect, techno_beat_style="classic",
                     techno_color="#FFFFFF", render_preset=preset, show_timeline_bar=fps==24,
                     show_timeline_times=True), preview_seconds=1.5)
            _assert_valid_mp4_probe(self, probe, 1920, 1080, fps)
            self.assertEqual(int(probe["streams"][0]["nb_frames"]), int(fps*1.5))
            work = studio.data_dir / "jobs" / job["id"] / "work"
            self.assertFalse((work / "cyber-fallback.log").exists())
            if (ROOT / ".runtime/cyber_mix_v3.dll").exists() and os.name == "nt":
                from numpy._core._multiarray_umath import __cpu_features__ as cpu
                if all(cpu.get(k) for k in ("AVX2","FMA3","BMI2")):
                    self.assertIn("mpegts", (work / "ffmpeg.log").read_text(errors="replace"))
            frame = studio.extract_mp4_frame(path, fps//2)
            self.assertGreater((frame[775:865,550:1370].min(axis=2)>225).sum(), 9000)
        code, _ = studio.http_json("POST", "/api/jobs", dict(
            image_id=studio.upload_id("cover_textured"), audio_ids=[audio_id],
            settings=dict(visualizer_mode="techno_mix", render_preset="neon24")))
        self.assertEqual(code, 422)

    def test_thin_columns_match_reference_mask(self):
        from PIL import ImageDraw
        from veed_bars_styles import render_veed_bar_style
        from veed_styles_core import create_veed_buffers
        rng = np.random.default_rng(924)
        fast, reference = create_veed_buffers(), create_veed_buffers()
        for index in range(32):
            state = dict(values48=rng.random(48), rms=.15, sensitivity=2,
                         bounce=1.35, kick_pulse=(index % 8) / 7, fps=30)
            masks = []
            for mode, buffers in (("L", fast), ("RGBA", reference)):
                image = Image.new(mode, (1920, 1080))
                render_veed_bar_style(image, ImageDraw.Draw(image), "veed_formation_thin_aligned",
                                      dict(state, buffers=buffers))
                mask = image if mode == "L" else image.getchannel("A")
                masks.append(np.asarray(mask) != 0)
            self.assertTrue(np.array_equal(*masks), index)

    @unittest.skipUnless(os.name == "nt" and (ROOT / ".runtime/cyber_mix_v3.dll").exists(),
                         "Native Cyber runtime required")
    def test_thin_blend_exact_for_all_byte_values(self):
        import ctypes
        from numpy._core._multiarray_umath import __cpu_features__ as cpu
        if not all(cpu.get(key) for key in ("AVX2", "FMA3", "BMI2")):
            self.skipTest("Requires AVX2")
        dll = ctypes.CDLL(str(ROOT / ".runtime/cyber_mix_v3.dll"))
        ptr, num = ctypes.c_void_p, ctypes.c_int
        dll.compose.argtypes = [ptr,num,ptr,ptr,num,num,ptr,ptr,num,ptr,ptr,num]
        dll.compose.restype = None
        # First 65536 luma samples cover every pair of input byte values.
        a, b = [np.resize(v, (1080, 1920)) for v in np.indices((256, 256), dtype=np.uint8)]
        mask = np.zeros_like(a)
        mask[600:960, 120:1800:18] = 1
        palette = np.arange(512, dtype=np.uint8)
        original, optimized = np.empty_like(a), np.empty_like(a)
        for pulse in range(256):
            for mode, target in ((1, original), (2, optimized)):
                dll.compose(target.ctypes.data, 1920, a.ctypes.data, b.ctypes.data, 1920,
                            pulse, mask.ctypes.data, palette.ctypes.data, 1, None, None, mode)
            self.assertTrue(np.array_equal(original, optimized), pulse)

    def test_playlist_crosses_frame_and_chunk(self):
        from audio_processor import Track, process_audio
        studio = IsolatedStudioServer()
        self.addCleanup(studio.close)
        studio.start()
        tracks, ids = [], []
        for i, length in enumerate((9.95, 1.25)):
            path = studio.work_dir / f"beat{i}.wav"
            t = np.arange(round(44100 * length)) / 44100
            samples = np.sin(2*np.pi*(90+60*i)*t)*np.exp(-((t+.06) % .5)/.07)
            with wave.open(str(path), "wb") as out:
                out.setparams((1, 2, 44100, 0, "NONE", "not compressed"))
                out.writeframes((samples*30000).astype("<i2").tobytes())
            tracks.append(Track(path, length))
            ids.append(studio.upload_file(path))
        mix = process_audio(tracks, studio.work_dir, studio.ffmpeg, studio.ffprobe)
        expected, actual = [], []
        style = "veed_formation_thin_aligned"
        stream_techno_overlay(None, mix.path, studio.ffmpeg, mix.render_duration,
                              320, 180, 320, find_font(), effect="cyber", beat_style=style,
                              analysis_frames=expected, palette_bottom=True, bounce=1, sensitivity=1)
        for chunk in (0, 1):
            status, data = studio.http_json("POST", "/api/cyber/analysis",
                dict(audio_id=ids[0], following_ids=ids[1:], chunk=chunk, style=style,
                     bounce=1, sensitivity=1))
            self.assertEqual(status, 200, data)
            actual.extend(data["frames"])
        np.testing.assert_allclose(actual, expected, atol=1e-5)

    @unittest.skipUnless((ROOT / ".runtime/cyber_mix_v3.dll").exists(), "Native Cyber runtime required")
    def test_complete_aac_and_trim(self):
        from cyber_mix import can_copy_audio
        studio = IsolatedStudioServer()
        self.addCleanup(studio.close)
        studio.start()
        source = studio.work_dir / "original.m4a"
        subprocess.run([studio.ffmpeg, "-v", "error", "-i", str(studio.fixture_path("wav_beat")),
                        "-ar", "48000", "-ac", "2", "-c:a", "aac", str(source)], timeout=15, check=True)
        self.assertTrue(can_copy_audio(source, 2))
        self.assertFalse(can_copy_audio(source, 1.4))
        studio._upload_ids["original"] = studio.upload_file(source)
        settings = dict(techno_effect="cyber", techno_beat_style="veed_formation_thin_aligned", render_preset="fast")
        job, path, probe = studio.export_mp4("cover_textured", "original", settings, preview_seconds=2)
        folder = studio.data_dir / "jobs" / job["id"]
        self.assertIn("mpegts", (folder / "work/ffmpeg.log").read_text())
        self.assertIn("progress=end", (folder / "render-progress.txt").read_text())
        self.assertEqual(int(probe["streams"][0]["nb_frames"]), 60)
        def digest(file):
            return subprocess.check_output([studio.ffmpeg, "-v", "error", "-i", str(file),
                "-map", "0:a:0", "-c:a", "copy", "-f", "hash", "-"], timeout=15)
        self.assertEqual(digest(source), digest(path))
        with path.open("rb") as video:
            self.assertIn(b"moov", video.read(100))
        _, _, trimmed = studio.export_mp4("cover_textured", "original", settings, preview_seconds=1.4)
        for stream in trimmed["streams"]:
            self.assertAlmostEqual(float(stream["duration"]), 1.4, delta=.03)

    def test_seek_does_not_restart_kick_or_bars(self):
        with tempfile.TemporaryDirectory() as directory:
            wav = Path(directory) / "seek.wav"
            t = np.arange(44100 * 11) / 44100
            pcm = .8 * np.sin(2 * np.pi * 90 * t) * np.exp(-((t + .03) % .5) / .07)
            with wave.open(str(wav), "wb") as output:
                output.setparams((1, 2, 44100, 0, "NONE", "not compressed"))
                output.writeframes((pcm * 32767).astype("<i2").tobytes())
            for style in ("cyber_wave", "veed_formation_thin_aligned", "veed_formation_aligned"):
                def analyze(start):
                    frames = []
                    stream_techno_overlay(None, wav, os.environ["FFMPEG_BINARY"], 11 - start,
                                          320, 180, 320, find_font(), effect="cyber", beat_style=style,
                                          start_seconds=start, analysis_frames=frames, palette_bottom=True)
                    return np.asarray(frames)
                reference = analyze(0)[300:]
                self.assertGreater(reference[:, 0].max(), .5)
                np.testing.assert_allclose(reference, analyze(5)[150:], atol=1e-5)

    def test_browser_and_download(self):
        studio = IsolatedStudioServer()
        self.addCleanup(studio.close)
        studio.start()
        styles = ("cyber_wave", "veed_formation_thin_aligned", "veed_formation_aligned")
        frames = [0, 2, 7, 15, 22, 34, 43]
        tasks = [dict(id=style, image=str(studio.fixture_path("cover_textured")),
                      wav=str(studio.fixture_path("wav_beat")), visualizerMode="techno_mix",
                      style=style, effect="cyber", fps=30, frameIndices=frames,
                      outDir=str(studio.work_dir / "captures")) for style in styles]
        for task in tasks:
            code, data = studio.http_json("POST", "/api/cyber/analysis",
                dict(audio_id=studio.upload_id("wav_beat"), chunk=0, style=task["style"],
                     bounce=1, sensitivity=1))
            self.assertEqual(code, 200, data)
            self.assertEqual(len(data["frames"]), 60)
            self.assertGreater(max(row[0] for row in data["frames"]), .5)
            task["cyberFrames"] = data["frames"]
        results = studio.run_browser_batch({"detTasks": tasks}, timeout=75)["detResults"]
        for style in styles:
            with self.subTest(style=style):
                browser = results[style]
                self.assertTrue(browser["ok"], browser)
                self.assertEqual(browser["pageErrors"], [])
                job, path, probe = studio.export_mp4("cover_textured", "wav_beat",
                    dict(techno_effect="cyber", techno_beat_style=style, render_preset="fast"))
                _assert_valid_mp4_probe(self, probe, 1920, 1080, 30)
                work = studio.data_dir / "jobs" / job["id"] / "work"
                self.assertFalse((work / "cyber-fallback.log").exists())
                if (ROOT / ".runtime/cyber_mix_v3.dll").exists() and os.name == "nt":
                    from numpy._core._multiarray_umath import __cpu_features__ as cpu
                    if all(cpu.get(key) for key in ("AVX2", "FMA3", "BMI2")):
                        import av
                        self.assertIn("mpegts", (work / "ffmpeg.log").read_text(errors="replace"))
                code, part = studio.http_raw("GET", job["download_url"], headers={"Range": "bytes=100-199"})
                self.assertEqual(code, 206)
                self.assertEqual(part, path.read_bytes()[100:200])
                video = next(s for s in probe["streams"] if s["codec_type"] == "video")
                self.assertEqual(int(video["nb_frames"]), 48)
                for i in frames:
                    with Image.open(browser["files"][str(i)]["path"]) as im:
                        preview = np.asarray(im.convert("RGB"), dtype=np.int16)
                    decoded = studio.extract_mp4_frame(path, i)
                    error = np.abs(decoded - preview)
                    self.assertLess(error[:320,:400].mean(), 4)
                    self.assertLess(error.mean(), 4)
                    self.assertLess(error[650:].mean(), 5)

    def test_thin_aligned_omits_lightning_arcs_and_keeps_hud(self):
        from PIL import ImageDraw
        from techno_visualizer import _draw_cyber_hud
        for style, expect_lightning in (("veed_formation_thin_aligned", False),
                                        ("veed_formation_aligned", True)):
            img = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
            _draw_cyber_hud(ImageDraw.Draw(img, "RGBA"), 1920, 1080, 0.9, 10, 30,
                            lightning=(style != "veed_formation_thin_aligned"))
            alpha = np.asarray(img)[:, :, 3]
            # Top corner HUD brackets (y=48..98) remain present in both styles.
            self.assertTrue(alpha[45:100, 50:220].any(), style)
            # Lightning bolts below top HUD (y=112..300) are omitted only in thin_aligned.
            self.assertEqual(bool(alpha[112:300, 60:320].any()), expect_lightning, style)
            self.assertEqual(bool(alpha[112:300, 1600:1860].any()), expect_lightning, style)

    def test_cyber_fast_export_stays_within_compact_bitrate(self):
        studio = IsolatedStudioServer()
        self.addCleanup(studio.close)
        studio.start()
        job, path, probe = studio.export_mp4(
            "cover_textured", "wav_beat",
            dict(techno_effect="cyber", techno_beat_style="veed_formation_thin_aligned",
                 render_preset="fast", techno_shake=0.65),
        )
        _assert_valid_mp4_probe(self, probe, 1920, 1080, 30)
        duration = float(probe["format"]["duration"])
        mbps = path.stat().st_size * 8 / duration / 1e6
        self.assertLess(mbps, 14.0)
