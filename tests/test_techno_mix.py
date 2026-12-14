from io import BytesIO
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
import wave

import numpy as np

from config import find_font
from pydantic import ValidationError
from techno_visualizer import stream_techno_overlay, bottom_strip_height, overlay_geometry_for_style
from veed_styles_core import (
    ALL_BEAT_STYLE_IDS,
    LEGACY_STYLE_IDS,
    VEED_CIRCULAR_STYLE_IDS,
    VEED_STYLE_IDS,
    derive_veed_palette,
    frame_phase,
    smooth_factor,
    soft_knee_compress,
)
from web_server import Settings, create_app


@unittest.skipUnless(os.environ.get("FFMPEG_BINARY"), "FFmpeg required")
class TechnoMixTests(unittest.TestCase):
    def test_repeated_kicks_make_distinct_pulses_and_release_between_beats(self):
        with tempfile.TemporaryDirectory() as directory:
            audio=Path(directory)/'kicks.wav'
            t=np.arange(44100*3)/44100
            envelope=np.exp(-(t % .5)/.045)
            samples=.8*np.sin(2*np.pi*90*t)*envelope+.03*np.sin(2*np.pi*650*t)
            with wave.open(str(audio),'wb') as out:
                out.setparams((1,2,44100,0,'NONE','not compressed'))
                out.writeframes((samples*32767).astype('<i2').tobytes())
            pipe=BytesIO()
            stream_techno_overlay(pipe,audio,os.environ['FFMPEG_BINARY'],3,320,120,320,
                                  find_font(),fps=30,effect='mix',beat_style='blocks')
            frames=np.frombuffer(pipe.getvalue(),np.uint8).reshape(90,120,320,4)
            pulse=frames[:,0,0,1]
            for beat in range(6):
                start=beat*15
                peak=int(pulse[start:start+4].max())
                rest=int(pulse[start+10:start+14].max())
                self.assertGreater(peak,150,(beat,peak))
                self.assertLess(rest,peak*.25,(beat,peak,rest))
                peak_height=np.count_nonzero(frames[start:start+4,:,:,3].max(axis=(0,2)))
                rest_height=np.count_nonzero(frames[start+10:start+14,:,:,3].max(axis=(0,2)))
                self.assertGreater(peak_height,rest_height+3)

    def test_audio_drives_marker_and_four_distinct_bottom_styles(self):
        with tempfile.TemporaryDirectory() as directory:
            audio = Path(directory) / "beat.wav"
            t = np.arange(44100) / 44100
            samples = .8 * np.sin(2*np.pi*90*t) * ((t > .25) & (t < .65))
            with wave.open(str(audio), "wb") as out:
                out.setparams((1, 2, 44100, 0, "NONE", "not compressed"))
                out.writeframes((samples*32767).astype("<i2").tobytes())
            outputs = []
            for style in ("bars", "blocks", "wave", "mirror"):
                settings = Settings(visualizer_mode="techno", techno_effect="mix", techno_beat_style=style,
                                    techno_shake=0)
                pipe = BytesIO()
                stream_techno_overlay(pipe, audio, os.environ["FFMPEG_BINARY"], 1, 320, 120, 320,
                                      find_font(), fps=12, effect=settings.techno_effect,
                                      shake=settings.techno_shake, beat_style=settings.techno_beat_style)
                frames = np.frombuffer(pipe.getvalue(), np.uint8).reshape(12, 120, 320, 4)
                marker = frames[:, 0, 0, 1]
                self.assertEqual(int(marker[0]), 0)
                self.assertGreater(int(marker.max()), 0)
                self.assertFalse(np.array_equal(frames[0], frames[6]))
                self.assertTrue(np.all(frames[:, 1:80, :, 3] == 0), "Beat must stay at the bottom")
                outputs.append(pipe.getvalue())
                compact = BytesIO()
                stream_techno_overlay(compact, audio, os.environ["FFMPEG_BINARY"], 1,
                                      320, 120, 320, find_font(), fps=12, effect="mix",
                                      shake=0, beat_style=style, compact_bottom=True)
                packed = np.frombuffer(compact.getvalue(), np.uint8).reshape(
                    12, bottom_strip_height(120), 320, 4)
                restored = np.zeros_like(frames)
                restored[:, -packed.shape[1]:] = packed
                restored[:, 0, 0] = packed[:, 0, 0]
                restored[:, -packed.shape[1], 0] = 0
                np.testing.assert_array_equal(restored, frames,
                                              err_msg=f"Lossless transport: {style}")
                self.assertLess(len(compact.getvalue()), len(pipe.getvalue()) * .4)
                indexed = BytesIO()
                stream_techno_overlay(indexed, audio, os.environ["FFMPEG_BINARY"], 1,
                                      320, 120, 320, find_font(), fps=12, effect="mix",
                                      shake=0, beat_style=style, compact_bottom=True,
                                      palette_bottom=True)
                decoded = subprocess.run([
                    os.environ["FFMPEG_BINARY"], "-v", "error", "-f", "rawvideo",
                    "-pixel_format", "pal8", "-video_size", f"320x{bottom_strip_height(120)}",
                    "-framerate", "12", "-i", "pipe:0", "-frames:v", "12",
                    "-pix_fmt", "rgba", "-f", "rawvideo", "pipe:1"],
                    input=indexed.getvalue(), capture_output=True, check=True)
                self.assertEqual(decoded.stdout, compact.getvalue(),
                                 f"Palette must preserve colors, alpha and beat marker: {style}")
                self.assertLess(len(indexed.getvalue()), len(compact.getvalue()) * .3)
            self.assertEqual(len(set(outputs)), 4)

    def test_compact_hd_transport_preserves_every_pixel_at_maximum_controls(self):
        # Exercise real output geometry, not just the small 120px fixture.
        # Loud broadband transients drive the soft knee and highest bars.
        with tempfile.TemporaryDirectory() as directory:
            audio = Path(directory) / "max-controls.wav"
            rng = np.random.default_rng(97)
            t = np.arange(44100 // 2) / 44100
            samples = np.clip((.9 * np.sin(2 * np.pi * 90 * t)
                               + .6 * rng.standard_normal(t.size))
                              * np.exp(-(t % .15) / .08), -1, 1)
            with wave.open(str(audio), "wb") as out:
                out.setparams((1, 2, 44100, 0, "NONE", "not compressed"))
                out.writeframes((samples * 32767).astype("<i2").tobytes())
            for canvas_width, canvas_height, fps in ((1280, 720, 24), (1920, 1080, 30)):
                for style in ("bars", "blocks", "wave", "mirror"):
                    with self.subTest(resolution=canvas_height, style=style):
                        geom = overlay_geometry_for_style(style, canvas_width, canvas_height, "mix")
                        frames = []
                        for compact in (False, True):
                            pipe = BytesIO()
                            stream_techno_overlay(
                                pipe, audio, os.environ["FFMPEG_BINARY"], .5,
                                geom.hud_w, geom.hud_h, canvas_width, find_font(),
                                fps=fps, effect="mix", beat_style=style,
                                bounce=2, sensitivity=2, shake=1.5,
                                compact_bottom=compact, canvas_height=canvas_height)
                            frame_h = geom.pipe_h if compact else geom.hud_h
                            frames.append(np.frombuffer(pipe.getvalue(), np.uint8).reshape(
                                fps // 2, frame_h, geom.hud_w, 4))
                        full, compact = frames
                        restored = np.zeros_like(full)
                        restored[:, -geom.pipe_h:] = compact
                        restored[:, 0, 0] = compact[:, 0, 0]
                        restored[:, -geom.pipe_h, 0] = 0
                        np.testing.assert_array_equal(restored, full)
                        self.assertLess(geom.pipe_h, geom.hud_h * .35)
                        self.assertGreater(int(full[:, 0, 0, 1].max()), 150)

    def test_aligned_veed_palette_transport_is_lossless_including_cyber(self):
        with tempfile.TemporaryDirectory() as directory:
            audio = Path(directory) / "aligned.wav"
            t = np.arange(44100 // 2) / 44100
            samples = .85 * np.sin(2 * np.pi * 90 * t) * np.exp(-(t % .15) / .07)
            with wave.open(str(audio), "wb") as out:
                out.setparams((1, 2, 44100, 0, "NONE", "not compressed"))
                out.writeframes((samples * 32767).astype("<i2").tobytes())
            for width, height in ((1280, 720), (1920, 1080)):
                for style in ("veed_formation_thin_aligned", "veed_formation_aligned"):
                    for effect in ("mix", "cyber"):
                        for accent in ((255, 255, 255), (255, 51, 102)):
                            with self.subTest(size=height, style=style, effect=effect, accent=accent):
                                geom = overlay_geometry_for_style(style, width, height, effect)
                                outputs = []
                                for indexed in (False, True):
                                    pipe = BytesIO()
                                    stream_techno_overlay(
                                        pipe, audio, os.environ["FFMPEG_BINARY"], .2,
                                        geom.hud_w, geom.hud_h, width, find_font(),
                                        fps=30, effect=effect, beat_style=style, accent=accent,
                                        bounce=2, sensitivity=2, shake=1.5, canvas_height=height,
                                        palette_bottom=indexed,
                                        transport_height=geom.pipe_h if indexed else None)
                                    outputs.append(pipe.getvalue())
                                full = np.frombuffer(outputs[0], np.uint8).reshape(6, geom.hud_h, width, 4)
                                decoded = subprocess.run([
                                    os.environ["FFMPEG_BINARY"], "-v", "error", "-f", "rawvideo",
                                    "-pixel_format", "pal8", "-video_size", f"{width}x{geom.pipe_h}",
                                    "-framerate", "30", "-i", "pipe:0", "-frames:v", "6",
                                    "-pix_fmt", "rgba", "-f", "rawvideo", "pipe:1"],
                                    input=outputs[1], capture_output=True, check=True)
                                packed = np.frombuffer(decoded.stdout, np.uint8).reshape(6, geom.pipe_h, width, 4)
                                restored = np.zeros_like(full)
                                restored[:, -geom.pipe_h:] = packed
                                restored[:, 0, 0] = packed[:, 0, 0]
                                if effect == "mix":
                                    restored[:, -geom.pipe_h, 0] = 0
                                else:
                                    self.assertTrue(full[:, :height//3, 1:, 3].any())
                                np.testing.assert_array_equal(restored, full)
                                self.assertEqual(len(outputs[1]), 6 * (width * geom.pipe_h + 1024))
                                self.assertLess(len(outputs[1]), len(outputs[0]) * (.251 if effect == "cyber" else .13))

    def test_mirror_preset_strict_symmetry_and_bounce_dynamics(self):
        with tempfile.TemporaryDirectory() as directory:
            audio = Path(directory) / "kick_decay.wav"
            sr = 44100
            fps = 30
            t = np.arange(sr) / sr
            samples = np.zeros(sr, dtype=np.float32)
            # Transient kick starting at frame 5 (t = 5/30 s)
            kick_start = int(5 / fps * sr)
            kick_len = int(0.04 * sr)
            t_kick = np.arange(kick_len) / sr
            samples[kick_start:kick_start + kick_len] = 0.9 * np.sin(2 * np.pi * 90 * t_kick) * np.exp(-t_kick / 0.02)
            with wave.open(str(audio), "wb") as out:
                out.setparams((1, 2, sr, 0, "NONE", "not compressed"))
                out.writeframes((samples * 32767).astype("<i2").tobytes())

            pipe = BytesIO()
            stream_techno_overlay(pipe, audio, os.environ["FFMPEG_BINARY"], 1, 320, 120, 320,
                                  find_font(), fps=fps, effect="mix", beat_style="mirror", bounce=1.25)
            frames = np.frombuffer(pipe.getvalue(), np.uint8).reshape(fps, 120, 320, 4)

            # 1. Strict bilateral symmetry across all frames (excluding row 0, col 0 beat marker)
            left_half = frames[:, 1:, :160, :]
            right_flipped = np.flip(frames[:, 1:, 160:, :], axis=2)
            diff = np.max(np.abs(left_half.astype(int) - right_flipped.astype(int)))
            self.assertEqual(diff, 0, f"Mirror visualizer must maintain strict bilateral symmetry: diff={diff}")

            # 2. Fast attack: resting height at frame 4 vs sharp peak at frame 5
            h_rest = np.count_nonzero(frames[4, :, 156:164, 3].max(axis=1))
            h_peak = np.count_nonzero(frames[5, :, 156:164, 3].max(axis=1))
            self.assertGreater(h_peak, h_rest + 15, "Immediate sharp bounce peak on transient kick")

            # 3. Smooth controlled decay: heights decrease monotonically over several frames
            decay_heights = [
                int(np.count_nonzero(frames[f, :, 156:164, 3].max(axis=1)))
                for f in range(7, 14)
            ]
            for i in range(len(decay_heights) - 1):
                self.assertGreaterEqual(
                    decay_heights[i], decay_heights[i + 1],
                    f"Decay must be smooth and monotonic: {decay_heights}"
                )
            self.assertLess(decay_heights[-1], h_peak * 0.4, "Decay returns towards resting baseline")

            # 4. Wave crest shaping: avoids wide flat-ceiling clipping across the center crest
            step = 320 / 64
            bar_w = int(max(2, step - 8))
            peak_frame_heights = [
                int(np.count_nonzero(frames[5, :, int(round(i * step + (step - bar_w) / 2)), 3]))
                for i in range(32)
            ]
            max_h = max(peak_frame_heights)
            clipped_bars = sum(1 for h in peak_frame_heights if h == max_h)
            self.assertLessEqual(clipped_bars, 4,
                                 f"Wave crest must be curved, not a flat plateau: clipped={clipped_bars}")

            # 4b. Verify crest curvature at maximum bounce (2.0x)
            pipe_max = BytesIO()
            stream_techno_overlay(pipe_max, audio, os.environ["FFMPEG_BINARY"], 1, 320, 120, 320,
                                  find_font(), fps=fps, effect="mix", beat_style="mirror", bounce=2.0)
            frames_max = np.frombuffer(pipe_max.getvalue(), np.uint8).reshape(fps, 120, 320, 4)
            peak_h_max = [
                int(np.count_nonzero(frames_max[5, :, int(round(i * step + (step - bar_w) / 2)), 3]))
                for i in range(32)
            ]
            max_h2 = max(peak_h_max)
            clipped_max = sum(1 for h in peak_h_max if h == max_h2)
            self.assertLessEqual(clipped_max, 5,
                                 f"Wave crest at bounce=2.0 must avoid wide clipping: clipped={clipped_max}")

            # 5. Strict symmetry at non-standard canvas width
            pipe_1000 = BytesIO()
            stream_techno_overlay(pipe_1000, audio, os.environ["FFMPEG_BINARY"], 1, 1000, 120, 1000,
                                  find_font(), fps=fps, effect="mix", beat_style="mirror", bounce=1.25)
            frames_1000 = np.frombuffer(pipe_1000.getvalue(), np.uint8).reshape(fps, 120, 1000, 4)
            left_1000 = frames_1000[:, 1:, :500, :]
            right_1000 = np.flip(frames_1000[:, 1:, 500:, :], axis=2)
            diff_1000 = np.max(np.abs(left_1000.astype(int) - right_1000.astype(int)))
            self.assertEqual(diff_1000, 0, f"Non-standard width symmetry failed: diff={diff_1000}")

    def test_wave_bounce_dynamics_across_styles_and_bounce_intensities(self):
        with tempfile.TemporaryDirectory() as directory:
            audio = Path(directory) / "bounce_test.wav"
            sr = 44100
            fps = 30
            samples = np.zeros(sr, dtype=np.float32)
            kick_start = int(5 / fps * sr)
            kick_len = int(0.04 * sr)
            t_kick = np.arange(kick_len) / sr
            samples[kick_start:kick_start + kick_len] = 0.9 * np.sin(2 * np.pi * 90 * t_kick) * np.exp(-t_kick / 0.02)
            with wave.open(str(audio), "wb") as out:
                out.setparams((1, 2, sr, 0, "NONE", "not compressed"))
                out.writeframes((samples * 32767).astype("<i2").tobytes())

            # 1. Wave bounce response scales with bounce intensity
            peaks = []
            for b in (0.5, 1.0, 2.0):
                pipe = BytesIO()
                stream_techno_overlay(pipe, audio, os.environ["FFMPEG_BINARY"], 1, 320, 120, 320,
                                      find_font(), fps=fps, effect="mix", beat_style="wave", bounce=b)
                frames = np.frombuffer(pipe.getvalue(), np.uint8).reshape(fps, 120, 320, 4)
                center_y = np.where(frames[5, :, 155:165, 3] > 0)[0]
                peak_lift = (117 - center_y.min()) if len(center_y) > 0 else 0
                peaks.append(peak_lift)
            self.assertLess(peaks[0], peaks[1])
            self.assertLess(peaks[1], peaks[2])

            # 2. Smooth monotonic decay in blocks style
            pipe_blocks = BytesIO()
            stream_techno_overlay(pipe_blocks, audio, os.environ["FFMPEG_BINARY"], 1, 320, 120, 320,
                                  find_font(), fps=fps, effect="mix", beat_style="blocks", bounce=1.25)
            frames_blocks = np.frombuffer(pipe_blocks.getvalue(), np.uint8).reshape(fps, 120, 320, 4)
            decay_blocks = [int(np.count_nonzero(frames_blocks[f, :, 155:165, 3].max(axis=1))) for f in range(7, 14)]
            for i in range(len(decay_blocks) - 1):
                self.assertGreaterEqual(decay_blocks[i], decay_blocks[i + 1])

            # 3. Smooth monotonic decay in bars style
            pipe_bars = BytesIO()
            stream_techno_overlay(pipe_bars, audio, os.environ["FFMPEG_BINARY"], 1, 320, 120, 320,
                                  find_font(), fps=fps, effect="mix", beat_style="bars", bounce=1.25)
            frames_bars = np.frombuffer(pipe_bars.getvalue(), np.uint8).reshape(fps, 120, 320, 4)
            decay_bars = [int(np.count_nonzero(frames_bars[f, :, 155:165, 3].max(axis=1))) for f in range(7, 14)]
            for i in range(len(decay_bars) - 1):
                self.assertGreaterEqual(decay_bars[i], decay_bars[i + 1])

    def test_full_hd_export_dimensions_and_bottom_boundary_preservation(self):
        with tempfile.TemporaryDirectory() as directory:
            audio = Path(directory) / "fhd_test.wav"
            sr, fps = 44100, 30
            samples = np.zeros(sr, dtype=np.float32)
            kick_start = int(5 / fps * sr)
            kick_len = int(0.04 * sr)
            t_kick = np.arange(kick_len) / sr
            samples[kick_start:kick_start + kick_len] = 1.0 * np.sin(2 * np.pi * 90 * t_kick)
            with wave.open(str(audio), "wb") as out:
                out.setparams((1, 2, sr, 0, "NONE", "not compressed"))
                out.writeframes((samples * 32767).astype("<i2").tobytes())

            # Full HD export dimensions (hud_width=1920, hud_height=432) at maximum bounce
            pipe = BytesIO()
            stream_techno_overlay(pipe, audio, os.environ["FFMPEG_BINARY"], 1, 1920, 432, 1920,
                                  find_font(), fps=fps, effect="mix", beat_style="mirror", bounce=2.0)
            frames = np.frombuffer(pipe.getvalue(), np.uint8).reshape(fps, 432, 1920, 4)

            # 1. No bottom-row clipping: row 431 must be clear so rounded caps are intact
            self.assertEqual(int(np.count_nonzero(frames[5, 431, :, 3])), 0,
                             "Mirror visualizer bottom rounded caps must not clip against canvas edge")

            # 2. Peak height calibrated to reference video (~10% of 1080p, i.e. ~90-115px)
            peak_y = np.where(frames[5, :, :, 3] > 0)[0]
            peak_h = peak_y.max() - peak_y.min() + 1
            self.assertGreaterEqual(peak_h, 85, f"Peak height too small: {peak_h}")
            self.assertLessEqual(peak_h, 115, f"Peak height exceeds reference scale: {peak_h}")

    def test_veed_formation_thin_aligned_dynamics_and_boundary_preservation(self):
        with tempfile.TemporaryDirectory() as directory:
            audio = Path(directory) / "veed_test.wav"
            sr, fps = 44100, 30
            samples = np.zeros(sr, dtype=np.float32)
            kick_start = int(5 / fps * sr)
            kick_len = int(0.04 * sr)
            t_kick = np.arange(kick_len) / sr
            samples[kick_start:kick_start + kick_len] = 1.0 * np.sin(2 * np.pi * 90 * t_kick)
            with wave.open(str(audio), "wb") as out:
                out.setparams((1, 2, sr, 0, "NONE", "not compressed"))
                out.writeframes((samples * 32767).astype("<i2").tobytes())

            pipe = BytesIO()
            stream_techno_overlay(pipe, audio, os.environ["FFMPEG_BINARY"], 1, 1920, 432, 1920,
                                  find_font(), fps=fps, effect="mix",
                                  beat_style="veed_formation_thin_aligned", bounce=2.0,
                                  canvas_height=1080)
            frames = np.frombuffer(pipe.getvalue(), np.uint8).reshape(fps, 432, 1920, 4)

            # 1. Zero bottom-boundary clipping on row 431 and transparent pulse marker at (0,0)
            self.assertEqual(int(np.count_nonzero(frames[:, 431, :, 3])), 0,
                             "VEED style must not clip bottom canvas edge on row 431")
            self.assertTrue(np.all(frames[:, 0, 0, 3] == 0), "Pixel (0,0) alpha must stay 0")
            self.assertGreater(int(frames[5, 0, 0, 1]), 150, "Kick frame must encode green pulse at (0,0)")

            # 2. Peak height stays well-proportioned within HUD (0.16 * 1080 = 172.8 max)
            active_y = np.where(frames[5, :, :, 3] > 0)[0]
            self.assertGreater(len(active_y), 0)
            peak_h = active_y.max() - active_y.min() + 1
            self.assertGreaterEqual(peak_h, 60, f"VEED peak height too small: {peak_h}")
            self.assertLessEqual(peak_h, 190, f"VEED peak height exceeds headroom: {peak_h}")

    def test_veed_styles_registry_and_rgba_transport(self):
        self.assertEqual(len(LEGACY_STYLE_IDS), 6)
        self.assertEqual(len(VEED_STYLE_IDS), 15)
        self.assertEqual(len(ALL_BEAT_STYLE_IDS), 21)
        for style in ALL_BEAT_STYLE_IDS:
            s = Settings(visualizer_mode="techno_mix", techno_beat_style=style)
            self.assertEqual(s.techno_beat_style, style)
        with self.assertRaises(ValidationError):
            Settings(visualizer_mode="techno_mix", techno_beat_style="veed_bars")

        # Verify 1080p and 720p overlay geometry contracts
        g_cyber_wave = overlay_geometry_for_style("cyber_wave", 1920, 1080)
        self.assertEqual((g_cyber_wave.hud_w, g_cyber_wave.hud_h, g_cyber_wave.compact_bottom, g_cyber_wave.pixel_format),
                         (1920, 432, False, "rgba"))
        g_cyber = overlay_geometry_for_style("cyber_wave", 1920, 1080, effect="cyber")
        self.assertEqual((g_cyber.hud_w, g_cyber.hud_h, g_cyber.hud_x, g_cyber.hud_y, g_cyber.pixel_format),
                         (1920, 1080, 0, 0, "rgba"))
        g_classic = overlay_geometry_for_style("classic", 1920, 1080)
        self.assertEqual((g_classic.hud_w, g_classic.hud_h, g_classic.compact_bottom, g_classic.pixel_format),
                         (1152, 432, False, "rgba"))
        g_bars = overlay_geometry_for_style("bars", 1920, 1080)
        self.assertEqual((g_bars.hud_w, g_bars.hud_h, g_bars.compact_bottom, g_bars.pixel_format),
                         (1920, 432, True, "pal8"))
        g_strip_1080 = overlay_geometry_for_style("veed_formation", 1920, 1080)
        self.assertEqual((g_strip_1080.hud_x, g_strip_1080.hud_y, g_strip_1080.hud_w, g_strip_1080.hud_h,
                          g_strip_1080.compact_bottom, g_strip_1080.pixel_format),
                         (0, 648, 1920, 432, False, "rgba"))
        g_strip_720 = overlay_geometry_for_style("veed_formation", 1280, 720)
        self.assertEqual((g_strip_720.hud_x, g_strip_720.hud_y, g_strip_720.hud_w, g_strip_720.hud_h,
                          g_strip_720.compact_bottom, g_strip_720.pixel_format),
                         (0, 432, 1280, 288, False, "rgba"))
        for circ in VEED_CIRCULAR_STYLE_IDS:
            g_c1080 = overlay_geometry_for_style(circ, 1920, 1080)
            self.assertEqual((g_c1080.hud_x, g_c1080.hud_y, g_c1080.hud_w, g_c1080.hud_h,
                              g_c1080.compact_bottom, g_c1080.pixel_format),
                             (658, 238, 604, 604, False, "rgba"))
            g_c720 = overlay_geometry_for_style(circ, 1280, 720)
            self.assertEqual((g_c720.hud_x, g_c720.hud_y, g_c720.hud_w, g_c720.hud_h,
                              g_c720.compact_bottom, g_c720.pixel_format),
                             (438, 158, 404, 404, False, "rgba"))

        with tempfile.TemporaryDirectory() as directory:
            audio = Path(directory) / "beat15.wav"
            t = np.arange(44100) / 44100
            samples = .85 * np.sin(2 * np.pi * 90 * t) * ((t > .2) & (t < .6))
            with wave.open(str(audio), "wb") as out:
                out.setparams((1, 2, 44100, 0, "NONE", "not compressed"))
                out.writeframes((samples * 32767).astype("<i2").tobytes())

            outputs = []
            for style in VEED_STYLE_IDS:
                pipe = BytesIO()
                stream_techno_overlay(pipe, audio, os.environ["FFMPEG_BINARY"], 1, 320, 120, 320,
                                      find_font(), fps=12, effect="mix", beat_style=style,
                                      accent=(255, 64, 128))
                frames = np.frombuffer(pipe.getvalue(), np.uint8).reshape(12, 120, 320, 4)
                marker = frames[:, 0, 0, 1]
                self.assertEqual(int(marker[0]), 0, style)
                self.assertGreater(int(marker.max()), 0, style)
                self.assertTrue(np.all(frames[:, 0, 0, 3] == 0), style)
                self.assertGreater(int(np.count_nonzero(frames[4, :, :, 3])), 0, style)
                outputs.append(pipe.getvalue())
            self.assertEqual(len(set(outputs)), 15)

    def test_veed_palette_derivation_and_core_math(self):
        pal_green = derive_veed_palette((57, 255, 20))
        self.assertEqual(pal_green["primary"], (57, 255, 20))
        self.assertNotEqual(pal_green["complement"], pal_green["primary"])
        self.assertNotEqual(pal_green["triadA"], pal_green["triadB"])

        for mono in ((0, 0, 0), (255, 255, 255), (128, 128, 128)):
            pal_mono = derive_veed_palette(mono)
            for key in ("primary", "tintLight", "complement", "triadA", "triadB", "triadC", "glow"):
                r, g, b = pal_mono[key]
                self.assertEqual((r, g), (g, b), f"Achromatic {mono} stop {key} must stay gray: {(r, g, b)}")

        self.assertLess(soft_knee_compress(2.0, knee=0.75, bounce=2.0), 1.0)
        self.assertAlmostEqual(smooth_factor(0.62, 30.0), 0.38, places=6)
        self.assertAlmostEqual(smooth_factor(0.62, 24.0), 1.0 - 0.62 ** (30.0 / 24.0), places=6)
        self.assertAlmostEqual(frame_phase(15, 30.0, 1.0), np.pi, places=6)

    @unittest.skipUnless(os.environ.get("FFPROBE_BINARY"), "FFprobe required")
    def test_techno_preview_omits_missing_intro_url_and_validates_beat_styles(self):
        from fastapi.testclient import TestClient
        from PIL import Image
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(Path(directory) / "data",
                             os.environ["FFMPEG_BINARY"],
                             os.environ["FFPROBE_BINARY"])
            with TestClient(app) as client:
                buf = BytesIO()
                Image.new("RGB", (640, 360), (20, 40, 60)).save(buf, format="PNG")
                up = client.put("/api/uploads?name=cover.png", content=buf.getvalue())
                self.assertEqual(up.status_code, 201, up.text)
                img_id = up.json()["id"]

                res = client.post("/api/preview", json={
                    "image_id": img_id,
                    "settings": {"visualizer_mode": "techno_mix", "techno_beat_style": "veed_formation_circle"},
                })
                self.assertEqual(res.status_code, 200, res.text)
                data = res.json()
                self.assertIsNone(data["intro_url"])
                self.assertEqual(client.get(data["techno_layers"]["rest_url"]).status_code, 200)
                self.assertEqual(client.get(data["techno_layers"]["peak_url"]).status_code, 200)

                bad = client.post("/api/preview", json={
                    "image_id": img_id,
                    "settings": {"visualizer_mode": "techno_mix", "techno_beat_style": "veed_bars"},
                })
                self.assertEqual(bad.status_code, 422)

    @unittest.skipUnless(os.environ.get("FFPROBE_BINARY"), "FFprobe required")
    def test_cyber_effect_and_cyber_wave_overlay(self):
        from techno_visualizer import stream_techno_overlay
        with tempfile.TemporaryDirectory() as directory:
            audio = Path(directory) / "test.wav"
            sr = 44100
            t = np.arange(sr) / sr
            samples = (np.sin(2 * np.pi * 100 * t) * 32767).astype("<i2")
            with wave.open(str(audio), "wb") as out:
                out.setparams((1, 2, sr, 0, "NONE", "not compressed"))
                out.writeframes(samples.tobytes())

            pipe = BytesIO()
            stream_techno_overlay(pipe, audio, os.environ["FFMPEG_BINARY"], 0.5,
                                  320, 180, 320, find_font(), fps=10, effect="cyber",
                                  shake=0.65, beat_style="cyber_wave", compact_bottom=False)
            data = pipe.getvalue()
            self.assertEqual(len(data), 5 * 320 * 180 * 4)
            frames = np.frombuffer(data, dtype=np.uint8).reshape(5, 180, 320, 4)
            self.assertTrue(np.any(frames[:, 100:, :, 3] > 0))
            self.assertTrue(np.any(frames[:, :50, :50, 3] > 0))


if __name__ == "__main__":
    unittest.main()
