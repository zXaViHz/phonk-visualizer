"""Regression coverage for shared phonk AURA media, analysis and preset imports."""
import json
import math
import os
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from phonk_aura import (
    AuraRenderer,
    REVISION,
    analyze_chunk,
    background_motion,
    gpu_scene,
    layer_key,
    prepare_layers,
)
from phonk_aura_settings import DEFAULTS, PhonkAuraSettings


class PhonkAuraTests(unittest.TestCase):
    def test_shipped_preset_matches_validated_defaults(self):
        config = Path(__file__).resolve().parents[1] / "phonk-aura.defaults.json"
        preset = json.loads(config.read_text(encoding="utf8"))
        self.assertEqual(preset["id"], "phonk-aura")
        self.assertEqual(preset["settings"], DEFAULTS)
        self.assertEqual(PhonkAuraSettings.model_validate(preset["settings"]).model_dump(), DEFAULTS)
        for overlay_key in ("bottom_mist", "overlay_particles", "edge_aura"):
            self.assertIn(overlay_key, DEFAULTS)
            self.assertEqual(DEFAULTS[overlay_key], 0)
        self.assertGreaterEqual(REVISION, 5)

    def test_replacing_thumbnail_updates_both_layers(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            frames = []
            for index, brightness in enumerate((70, 220)):
                source = root / f"{index}.png"
                Image.new("RGB", (320, 160), (brightness,)*3).save(source)
                key = layer_key(source, source, DEFAULTS)
                work = root / key
                prepare_layers(source, source, False, work, DEFAULTS, None)
                renderer = AuraRenderer(work, DEFAULTS, 320, 180)
                frames.append(np.array(renderer.frame(np.zeros(DEFAULTS["spectrum_points"] + 1))))
            self.assertGreater(int(frames[1][90,160,0]) - int(frames[0][90,160,0]), 140)
            self.assertGreater(int(frames[1][10,10,0]) - int(frames[0][10,10,0]), 25)

    def test_source_color_and_monochrome_reach_both_layers(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "cover.png"
            Image.new("RGB", (320, 180), (225, 65, 30)).save(source)
            for mono in (False, True):
                settings = DEFAULTS if not mono else dict(DEFAULTS, saturation=0, artwork_saturation=0)
                work = root / str(mono)
                prepare_layers(source, source, False, work, settings, None)
                frame = AuraRenderer(work, settings, 320, 180).frame(np.zeros(settings["spectrum_points"]+1))
                for point in ((160, 90), (10, 10)):
                    red, _, blue = frame.getpixel(point)
                    if mono:
                        self.assertEqual(red, blue)
                    else:
                        self.assertGreater(red - blue, 20)

    @unittest.skipUnless(os.environ.get("FFMPEG_BINARY"), "FFmpeg required")
    def test_short_kicks_rise_separately_and_fall_back_to_silence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "kicks.wav"
            pcm = np.zeros(44100)
            t = np.arange(4410)/44100
            kick = np.sin(2*np.pi*(54*t+2*(1-np.exp(-t/.02))))*np.exp(-t/.038)
            for start, amplitude in ((8820,.1),(22050,.65)):
                pcm[start:start+len(kick)] = amplitude*kick
            with wave.open(str(path),"wb") as audio:
                audio.setparams((1,2,44100,0,"NONE",""))
                audio.writeframes((pcm*32767).astype("<i2").tobytes())
            frames = analyze_chunk(path,1,0,DEFAULTS,os.environ["FFMPEG_BINARY"],root)
            trace = frames[:,:-1].max(axis=1)
            self.assertEqual(trace[:12].max(),0)
            self.assertLessEqual(np.argmax(trace[30:48]),4)
            self.assertGreater(trace[30:48].max(),trace[12:28].max()*1.35)
            self.assertLess(trace[29],trace[12:28].max()*.25)
            self.assertLess(trace[-1],.03)

    @unittest.skipUnless(os.environ.get("FFMPEG_BINARY"), "FFmpeg required")
    def test_sustained_bass_thins_out_after_attack(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "sustained.wav"
            t = np.arange(44100)/44100
            pcm = .35*np.sin(2*np.pi*70*t)
            with wave.open(str(path),"wb") as audio:
                audio.setparams((1,2,44100,0,"NONE",""))
                audio.writeframes((pcm*32767).astype("<i2").tobytes())
            frames = analyze_chunk(path,1,0,DEFAULTS,os.environ["FFMPEG_BINARY"],root)
            crest = frames[:12,:-1].max()
            held = frames[40:55,:-1].max()
            self.assertGreater(crest,.4)
            self.assertGreater(held,.01)
            self.assertLess(held,crest*.3)

    @unittest.skipUnless(os.environ.get("FFMPEG_BINARY"), "FFmpeg required")
    def test_seek_across_chunk_and_repeat_from_cache(self):
        ffmpeg = os.environ["FFMPEG_BINARY"]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            audio = root / "tone.wav"
            subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i",
                            "sine=frequency=90:duration=11", str(audio)], check=True, timeout=15)
            first, second = [analyze_chunk(audio, 11, i, DEFAULTS, ffmpeg, root) for i in (0,1)]
            self.assertAlmostEqual(float(first[0].max()), 0)
            self.assertGreater(float(second[0].max()), .3)
            np.testing.assert_allclose(first[600], second[0], atol=.005)
            np.testing.assert_array_equal(second, analyze_chunk(audio, 11, 1, DEFAULTS, ffmpeg, root))

    @unittest.skipUnless(os.environ.get("FFMPEG_BINARY"), "FFmpeg required")
    def test_gpu_still_export_keeps_frame_timing_and_matches_cpu(self):
        from video_renderer import render_video
        from config import find_font

        ffmpeg = os.environ["FFMPEG_BINARY"]
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            source, audio = work / "source.png", work / "beat.wav"
            Image.new("RGB",(320,160),(170,40,85)).save(source)
            settings = {**DEFAULTS,"output_height":720,"spectrum_gradient":True}
            prepare_layers(source,source,False,work,settings,ffmpeg)
            subprocess.run([ffmpeg,"-v","error","-f","lavfi","-i",
                            "aevalsrc=0.8*sin(2*PI*85*t)*(sin(2*PI*3*t)^8):d=1",
                            str(audio)],check=True,timeout=10)
            clips = []
            for accelerated in (True,False):
                output = work / f"clip-{accelerated}.mp4"
                progress = work / "progress.txt"
                render_video(source,audio,work,output,find_font(),1,1,(255,255,255),ffmpeg,
                             visualizer_mode="techno",techno_effect="phonk-aura",render_preset="fast",
                             phonk_aura=settings,aura_accelerated=accelerated,progress_file=progress)
                if accelerated and "program_opencl" not in (work/"render.ffgraph").read_text():
                    self.skipTest("GPU OpenCL unavailable")
                stats = dict(line.split("=",1) for line in progress.read_text().splitlines())
                self.assertEqual((stats["frame"],stats["dup_frames"],stats["drop_frames"]),("30","0","0"))
                raw = subprocess.check_output([ffmpeg,"-v","error","-i",str(output),"-an","-vf",
                                               "scale=160:90","-pix_fmt","rgb24","-f","rawvideo","-"],timeout=10)
                clips.append(np.frombuffer(raw,np.uint8).reshape(30,90,160,3).astype(np.int16))
            self.assertLess(np.abs(clips[0]-clips[1]).mean(),2)

    def test_background_pulse_and_shake_zoom_without_black_edges(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            source = work / "pattern.png"
            yy, xx = np.mgrid[0:180, 0:320]
            pattern = np.stack([
                ((xx * 7 + yy * 3) % 255).astype(np.uint8),
                ((np.hypot(xx - 160, yy - 90) > 35) * 180 + 40).astype(np.uint8),
                ((yy * 5) % 255).astype(np.uint8),
            ], axis=-1)
            Image.fromarray(pattern).save(source)
            settings = {**DEFAULTS, "artwork_enabled": False, "spectrum_enabled": False,
                        "brightness": 1.0, "contrast": 1.0,
                        "background_pulse": 0.08, "background_shake": 0.015}
            prepare_layers(source, source, False, work, settings, None)
            renderer = AuraRenderer(work, settings, 320, 180)
            silent = np.zeros(settings["spectrum_points"] + 1)
            beat = np.full(settings["spectrum_points"] + 1, 0.9)
            base_frame = np.asarray(renderer.frame(silent, None, 0.25), dtype=np.int16)
            beat_frame = np.asarray(renderer.frame(beat, None, 0.25), dtype=np.int16)
            self.assertGreater(np.abs(beat_frame - base_frame).mean(), 10)
            # Edges stay populated (no black bars introduced by shake).
            for border in (beat_frame[0, :, 1], beat_frame[-1, :, 1], beat_frame[:, 0, 1], beat_frame[:, -1, 1]):
                self.assertGreater(border.min(), 100)
            disabled = {**settings, "motion_enabled": False}
            prepare_layers(source, source, False, work, disabled, None)
            still = AuraRenderer(work, disabled, 320, 180)
            np.testing.assert_array_equal(np.asarray(still.frame(beat, None, 0.25)),
                                          np.asarray(still.frame(silent, None, 0.25)))

    @unittest.skipUnless(os.environ.get("FFMPEG_BINARY"), "FFmpeg required")
    def test_gpu_ribbon_with_background_motion_matches_cpu(self):
        from video_renderer import render_video
        from config import find_font

        ffmpeg = os.environ["FFMPEG_BINARY"]
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            source, audio = work / "source.png", work / "beat.wav"
            yy, xx = np.mgrid[0:180, 0:320]
            art = np.stack([
                (120 + 80 * np.sin(xx / 12)).astype(np.uint8),
                (100 + 70 * np.cos(yy / 10)).astype(np.uint8),
                np.full_like(xx, 160, dtype=np.uint8),
            ], axis=-1)
            Image.fromarray(art).save(source)
            settings = {**DEFAULTS, "output_height": 720, "ribbon_wave": True,
                        "artwork_enabled": False, "brightness": 0.92, "contrast": 1.05,
                        "spectrum_y": 1.0, "spectrum_glow": 0, "spectrum_color_end": "#E8BC69",
                        "background_pulse": 0.06, "background_shake": 0.008}
            prepare_layers(source, source, False, work, settings, ffmpeg)
            subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i",
                            "aevalsrc=0.8*sin(2*PI*85*t)*(sin(2*PI*3*t)^8):d=1",
                            str(audio)], check=True, timeout=10)
            clips = []
            for accelerated in (True, False):
                output = work / f"ribbon-{accelerated}.mp4"
                progress = work / "progress.txt"
                render_video(source, audio, work, output, find_font(), 1, 1, (255, 255, 255), ffmpeg,
                             visualizer_mode="techno", techno_effect="phonk-aura", render_preset="fast",
                             phonk_aura=settings, aura_accelerated=accelerated, progress_file=progress)
                if accelerated and "program_opencl" not in (work / "render.ffgraph").read_text():
                    self.skipTest("GPU OpenCL unavailable")
                stats = dict(line.split("=", 1) for line in progress.read_text().splitlines())
                self.assertEqual((stats["frame"], stats["dup_frames"], stats["drop_frames"]), ("30", "0", "0"))
                raw = subprocess.check_output([ffmpeg, "-v", "error", "-i", str(output), "-an", "-vf",
                                               "scale=160:90", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], timeout=10)
                clips.append(np.frombuffer(raw, np.uint8).reshape(30, 90, 160, 3).astype(np.int16))
            self.assertLess(np.abs(clips[0] - clips[1]).mean(), 2)
            self.assertGreater(np.abs(clips[1][5] - clips[1][0]).mean(), 2)

    def test_powerful_mix_shake_reduction_measurable(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            source = work / "textured_marker.png"
            w, h = 1920, 1080
            yy, xx = np.mgrid[0:h, 0:w]
            bg = np.stack([
                (26 + 24 * np.sin(xx / 45.0) * np.cos(yy / 45.0) + 18 * (xx / w)).astype(np.uint8),
                (30 + 20 * np.cos(xx / 60.0) + 16 * (yy / h)).astype(np.uint8),
                (44 + 28 * np.sin(yy / 50.0)).astype(np.uint8),
            ], axis=-1)
            img = Image.fromarray(bg, mode="RGB")
            draw = ImageDraw.Draw(img)
            # Symmetric centered high-contrast marker so zoom preserves centroid while shake shifts it.
            draw.ellipse((w // 2 - 44, h // 2 - 44, w // 2 + 44, h // 2 + 44), fill=(240, 240, 240))
            img.save(source)

            base_cfg = {
                **DEFAULTS,
                "artwork_enabled": False,
                "spectrum_enabled": False,
                "vignette": 0,
                "brightness": 1.0,
                "contrast": 1.0,
                "saturation": 1.0,
                "motion_enabled": True,
                "motion_intensity": 1.0,
                "bottom_mist": 0,
                "overlay_particles": 0,
                "edge_aura": 0,
            }
            light_cfg = {**base_cfg, "background_shake": 0.0015, "background_pulse": 0.035}
            heavy_cfg = {**base_cfg, "background_shake": 0.005, "background_pulse": 0.06}

            prepare_layers(source, source, False, work, light_cfg, None)
            light_renderer = AuraRenderer(work, light_cfg, w, h)
            heavy_renderer = AuraRenderer(work, heavy_cfg, w, h)

            silent = np.zeros(DEFAULTS["spectrum_points"] + 1)
            beat = np.full(DEFAULTS["spectrum_points"] + 1, 0.9)
            t = 0.35

            z_l, dx_l, dy_l = background_motion(beat, t, light_cfg)
            z_h, dx_h, dy_h = background_motion(beat, t, heavy_cfg)
            amp_l = math.hypot(dx_l, dy_l)
            amp_h = math.hypot(dx_h, dy_h)
            self.assertGreater(amp_l, 0.0)
            self.assertLessEqual(amp_l, amp_h * 0.5)
            self.assertLess(z_l - 1.0, (z_h - 1.0) * 0.7)

            def rect_center_shift(renderer):
                rx0, ry0, rw0, rh0 = renderer.background_rect(silent, t)
                rx1, ry1, rw1, rh1 = renderer.background_rect(beat, t)
                return math.hypot((rx1 + rw1 / 2.0) - (rx0 + rw0 / 2.0),
                                  (ry1 + rh1 / 2.0) - (ry0 + rh0 / 2.0))

            rect_shift_l = rect_center_shift(light_renderer)
            rect_shift_h = rect_center_shift(heavy_renderer)
            self.assertGreater(rect_shift_l, 0.0)
            self.assertLessEqual(rect_shift_l, rect_shift_h * 0.5)

            def marker_centroid(frame_rgb):
                roi_y0, roi_y1 = h // 2 - 120, h // 2 + 120
                roi_x0, roi_x1 = w // 2 - 120, w // 2 + 120
                patch = frame_rgb[roi_y0:roi_y1, roi_x0:roi_x1].mean(axis=2)
                ys, xs = np.where(patch > 170)
                self.assertGreater(len(xs), 100)
                return float(xs.mean() + roi_x0), float(ys.mean() + roi_y0)

            base_arr = np.asarray(light_renderer.frame(silent, None, t), dtype=np.uint8)
            light_arr = np.asarray(light_renderer.frame(beat, None, t), dtype=np.uint8)
            heavy_arr = np.asarray(heavy_renderer.frame(beat, None, t), dtype=np.uint8)

            bx, by = marker_centroid(base_arr)
            lx, ly = marker_centroid(light_arr)
            hx, hy = marker_centroid(heavy_arr)
            px_shift_l = math.hypot(lx - bx, ly - by)
            px_shift_h = math.hypot(hx - bx, hy - by)
            self.assertGreater(px_shift_l, 0.5)
            self.assertLessEqual(px_shift_l, px_shift_h * 0.5)

            # Frame-to-frame shift across consecutive timestamps is also measurably lighter.
            light_next = np.asarray(light_renderer.frame(beat, None, 0.45), dtype=np.uint8)
            heavy_next = np.asarray(heavy_renderer.frame(beat, None, 0.45), dtype=np.uint8)
            lnx, lny = marker_centroid(light_next)
            hnx, hny = marker_centroid(heavy_next)
            f2f_l = math.hypot(lnx - lx, lny - ly)
            f2f_h = math.hypot(hnx - hx, hny - hy)
            self.assertGreater(f2f_l, 0.5)
            self.assertLessEqual(f2f_l, f2f_h * 0.5)

            # Borders remain populated without black bars.
            for border in (light_arr[0, :, :], light_arr[-1, :, :], light_arr[:, 0, :], light_arr[:, -1, :]):
                self.assertGreater(int(border.min()), 0)

    def test_overlays_and_ribbon_glow_rendering(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            source = work / "cover.png"
            w, h = 640, 360
            yy, xx = np.mgrid[0:h, 0:w]
            cover = np.stack([
                np.full_like(xx, 24, dtype=np.uint8),
                np.full_like(xx, 28, dtype=np.uint8),
                np.full_like(xx, 38, dtype=np.uint8),
            ], axis=-1)
            Image.fromarray(cover, mode="RGB").save(source)

            base_cfg = {
                **DEFAULTS,
                "artwork_enabled": False,
                "spectrum_enabled": False,
                "vignette": 0,
                "brightness": 1.0,
                "contrast": 1.0,
                "saturation": 1.0,
                "spectrum_color": "#FFFFFF",
                "spectrum_color_end": "#E8BC69",
                "background_pulse": 0,
                "background_shake": 0,
                "bottom_mist": 0,
                "overlay_particles": 0,
                "edge_aura": 0,
            }
            prepare_layers(source, source, False, work, base_cfg, None)

            silent = np.zeros(DEFAULTS["spectrum_points"] + 1)
            beat = np.full(DEFAULTS["spectrum_points"] + 1, 0.85)
            plain = np.asarray(AuraRenderer(work, base_cfg, w, h).frame(beat, None, 0.5), dtype=np.int16)

            # 1. bottom_mist: lifts bottom region (energy-reactive) without affecting top region.
            mist_renderer = AuraRenderer(work, {**base_cfg, "bottom_mist": 0.55}, w, h)
            mist_silent = np.asarray(mist_renderer.frame(silent, None, 0.5), dtype=np.int16)
            mist_beat = np.asarray(mist_renderer.frame(beat, None, 0.5), dtype=np.int16)
            self.assertGreater(float(mist_beat[int(h * 0.72):, :].mean() - plain[int(h * 0.72):, :].mean()), 10.0)
            self.assertLess(float(np.abs(mist_beat[:int(h * 0.35), :] - plain[:int(h * 0.35), :]).mean()), 1.0)
            self.assertGreater(float(mist_beat[int(h * 0.72):, :].mean()),
                               float(mist_silent[int(h * 0.72):, :].mean()) + 5.0)

            # 2. edge_aura: lifts peripheral border toward spectrum_color_end without dark fringing.
            aura_renderer = AuraRenderer(work, {**base_cfg, "edge_aura": 0.35}, w, h)
            aura_silent = np.asarray(aura_renderer.frame(silent, None, 0.5), dtype=np.int16)
            aura_beat = np.asarray(aura_renderer.frame(beat, None, 0.5), dtype=np.int16)
            border_mask = np.zeros((h, w), dtype=bool)
            border_mask[:16, :] = True
            border_mask[-16:, :] = True
            border_mask[:, :16] = True
            border_mask[:, -16:] = True
            self.assertGreater(float(aura_beat[border_mask].mean() - plain[border_mask].mean()), 8.0)
            self.assertLess(float(np.abs(aura_beat[h // 3:2 * h // 3, w // 3:2 * w // 3]
                                         - plain[h // 3:2 * h // 3, w // 3:2 * w // 3]).mean()), 1.0)
            self.assertGreater(float(aura_beat[border_mask].mean()), float(aura_silent[border_mask].mean()) + 4.0)
            self.assertGreaterEqual(int(aura_beat[border_mask].min()), int(plain[border_mask].min()) - 1)

            # 3. overlay_particles: visible particles that drift deterministically between t=0.2s and t=1.2s.
            part_renderer = AuraRenderer(work, {**base_cfg, "overlay_particles": 0.75}, w, h)
            p_t0 = np.asarray(part_renderer.frame(beat, None, 0.2), dtype=np.int16)
            p_t1 = np.asarray(part_renderer.frame(beat, None, 1.2), dtype=np.int16)
            self.assertGreater(int(((p_t0 - plain).max(axis=2) > 25).sum()), 80)
            self.assertGreater(float(np.abs(p_t1 - p_t0).mean()), 0.2)
            self.assertGreater(int((np.abs(p_t1 - p_t0).max(axis=2) > 20).sum()), 100)

            # 4. vignette: darkens corners while preserving center.
            vig_frame = np.asarray(
                AuraRenderer(work, {**base_cfg, "vignette": 0.42}, w, h).frame(beat, None, 0.5),
                dtype=np.int16,
            )
            self.assertLess(float(vig_frame[:24, :24].mean()), float(plain[:24, :24].mean()) - 4.0)
            self.assertLess(float(np.abs(vig_frame[h // 2 - 20:h // 2 + 20, w // 2 - 20:w // 2 + 20]
                                         - plain[h // 2 - 20:h // 2 + 20, w // 2 - 20:w // 2 + 20]).mean()), 1.0)

            # 5. ribbon_wave + spectrum_glow > 0: renders visible halo without dark fringing.
            ribbon_base = {
                **base_cfg,
                "spectrum_enabled": True,
                "ribbon_wave": True,
                "spectrum_y": 1.0,
                "spectrum_height": 0.11,
                "spectrum_min": 2,
            }
            no_glow = np.asarray(
                AuraRenderer(work, {**ribbon_base, "spectrum_glow": 0}, w, h).frame(beat, None, 0.8),
                dtype=np.int16,
            )
            with_glow = np.asarray(
                AuraRenderer(work, {**ribbon_base, "spectrum_glow": 10}, w, h).frame(beat, None, 0.8),
                dtype=np.int16,
            )
            ribbon_band_diff = with_glow[int(h * 0.72):, :] - no_glow[int(h * 0.72):, :]
            self.assertGreater(int((ribbon_band_diff.max(axis=2) >= 4).sum()), 500)
            self.assertGreaterEqual(int(ribbon_band_diff.min()), -3)

            # 6. Combined Powerful Mix configuration renders cleanly at 1080p across timestamps.
            pmix_cfg = {
                **DEFAULTS,
                "ribbon_wave": True,
                "artwork_enabled": False,
                "brightness": 0.92,
                "contrast": 1.05,
                "vignette": 0.42,
                "spectrum_y": 1.0,
                "spectrum_color": "#FFFFFF",
                "spectrum_color_end": "#E8BC69",
                "spectrum_glow": 10,
                "bottom_mist": 0.55,
                "overlay_particles": 0.75,
                "edge_aura": 0.35,
                "background_pulse": 0.035,
                "background_shake": 0.0015,
            }
            prepare_layers(source, source, False, work, pmix_cfg, None)
            pmix_renderer = AuraRenderer(work, pmix_cfg, 1920, 1080)
            f_a = np.asarray(pmix_renderer.frame(beat, None, 0.2), dtype=np.uint8)
            f_b = np.asarray(pmix_renderer.frame(beat, None, 1.2), dtype=np.uint8)
            self.assertEqual(f_a.shape, (1080, 1920, 3))
            self.assertGreater(float(f_a.mean()), 15.0)
            self.assertGreater(float(np.abs(f_b.astype(np.int16) - f_a.astype(np.int16)).mean()), 0.5)

    def test_gpu_scene_returns_none_for_overlays_and_ribbon_glow(self):
        ffmpeg = os.environ.get("FFMPEG_BINARY") or "ffmpeg"
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            source = work / "cover.png"
            Image.new("RGB", (320, 180), (40, 60, 80)).save(source)
            prepare_layers(source, source, False, work, DEFAULTS, None)
            cases = [
                {**DEFAULTS, "bottom_mist": 0.55},
                {**DEFAULTS, "overlay_particles": 0.75},
                {**DEFAULTS, "edge_aura": 0.35},
                {**DEFAULTS, "ribbon_wave": True, "spectrum_glow": 10},
                {
                    **DEFAULTS,
                    "ribbon_wave": True,
                    "artwork_enabled": False,
                    "vignette": 0.42,
                    "spectrum_glow": 10,
                    "bottom_mist": 0.55,
                    "overlay_particles": 0.75,
                    "edge_aura": 0.35,
                    "background_pulse": 0.035,
                    "background_shake": 0.0015,
                },
            ]
            for settings in cases:
                validated = PhonkAuraSettings.model_validate(settings).model_dump()
                self.assertIsNone(gpu_scene(work, validated, ffmpeg), f"Expected gpu_scene=None for {settings}")

    @unittest.skipUnless(os.environ.get("FFMPEG_BINARY"), "FFmpeg required")
    def test_aura_mix_direct_path_matches_renderer_without_fallback(self):
        import av
        from config import find_font
        from phonk_aura import sample_analysis
        from tests.e2e_parity_rubric import _pearson
        from video_renderer import render_video

        ffmpeg = os.environ["FFMPEG_BINARY"]
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            source = work / "bg.png"
            audio = work / "beat.wav"
            yy, xx = np.mgrid[0:180, 0:320]
            bg = np.stack([
                (30 + 60 * np.sin(xx / 24.0)).astype(np.uint8),
                (20 + 40 * np.cos(yy / 18.0)).astype(np.uint8),
                (55 + 85 * np.sin((xx + yy) / 30.0)).astype(np.uint8),
            ], axis=-1)
            Image.fromarray(bg).save(source)
            subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i",
                            "aevalsrc=0.8*sin(2*PI*80*t)*(sin(2*PI*3*t)^8):d=1",
                            str(audio)], check=True, timeout=10)
            pmix_cfg = {
                **DEFAULTS,
                "ribbon_wave": True,
                "artwork_enabled": False,
                "brightness": 0.92,
                "contrast": 1.05,
                "vignette": 0.42,
                "spectrum_y": 1.0,
                "spectrum_color": "#FFFFFF",
                "spectrum_color_end": "#E8BC69",
                "spectrum_glow": 10,
                "bottom_mist": 0.55,
                "overlay_particles": 0.75,
                "edge_aura": 0.35,
                "background_pulse": 0.035,
                "background_shake": 0.0015,
            }
            prepare_layers(source, source, False, work, pmix_cfg, ffmpeg)
            progress = work / "progress.txt"
            output = work / "aura-direct.mp4"
            render_video(source, audio, work, output, find_font(), 1, 1, (255, 255, 255), ffmpeg,
                         visualizer_mode="techno", techno_effect="phonk-aura", render_preset="fast",
                         phonk_aura=pmix_cfg, aura_accelerated=True, progress_file=progress)
            self.assertFalse((work / "aura-fallback.log").exists())
            stats = dict(line.split("=", 1) for line in progress.read_text().splitlines())
            self.assertEqual((stats["frame"], stats["dup_frames"], stats["drop_frames"]), ("30", "0", "0"))
            chunk = analyze_chunk(audio, 1.0, 0, pmix_cfg, ffmpeg, work / "cache")
            ref = np.asarray(AuraRenderer(work, pmix_cfg, 1920, 1080).frame(sample_analysis(chunk, 0.5), None, 0.5), dtype=np.int16)
            with av.open(str(output)) as container:
                decoded = [fr.to_ndarray(format="rgb24") for fr in container.decode(video=0)]
            self.assertEqual(len(decoded), 30)
            got = decoded[15].astype(np.int16)
            self.assertLess(float(np.abs(got - ref).mean()), 5.0)
            self.assertGreater(_pearson(got, ref), 0.99)
