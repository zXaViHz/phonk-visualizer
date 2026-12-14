"""Regression coverage for shared phonk AURA media, analysis and preset imports."""
import json
import os
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np
from PIL import Image

from phonk_aura import AuraRenderer, analyze_chunk, layer_key, prepare_layers
from phonk_aura_settings import DEFAULTS, PhonkAuraSettings


class PhonkAuraTests(unittest.TestCase):
    def test_shipped_preset_matches_validated_defaults(self):
        config = Path(__file__).resolve().parents[1] / "phonk-aura.defaults.json"
        preset = json.loads(config.read_text(encoding="utf8"))
        self.assertEqual(preset["id"], "phonk-aura")
        self.assertEqual(preset["settings"], DEFAULTS)
        self.assertEqual(PhonkAuraSettings.model_validate(preset["settings"]).model_dump(), DEFAULTS)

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
