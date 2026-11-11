from pathlib import Path
import json
import os
import tempfile
import unittest
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from config import ROOT, YOUTUBE_LAYOUT, find_font, run_tool
from layout_builder import aura_heading_layer, build_layout
from reactive_spectrum import BeatSpectrum, SAMPLE_RATE, spectrum_frame
from video_renderer import render_video


def tone(amplitude, frequency=80, length=1470):
    return (amplitude * np.sin(2 * np.pi * frequency * np.arange(length) / SAMPLE_RATE)).astype(np.float32)


class SpectrumDecoderTests(unittest.TestCase):
    def test_raw_decoder_regenerates_pts_from_samples(self):
        import io
        from unittest.mock import Mock, patch
        from reactive_spectrum import stream_spectrum
        decoder = Mock()
        decoder.stdout = io.BytesIO(np.zeros(1470, dtype='<f4').tobytes())
        decoder.wait.return_value = 0
        decoder.poll.return_value = 0
        output = io.BytesIO()
        with patch('reactive_spectrum.subprocess.Popen', return_value=decoder) as launch:
            stream_spectrum(output, Path('audio.m4a'), 'ffmpeg', 1 / 30,
                            50, 30, (0, 255, 0), alpha_only=True)
        command = launch.call_args.args[0]
        self.assertEqual(command[command.index('-af') + 1], 'asetpts=N/SR/TB')
        self.assertEqual(len(output.getvalue()), 50 * 30)
        decoder.wait.assert_called_once_with(timeout=15)

class BeatTests(unittest.TestCase):
    def test_optimized_bands_match_original_reductions(self):
        from unittest.mock import patch
        def legacy_sum(power, dtype=None, out=None):
            for index in range(len(power)):
                out[index] = np.sum(power[:index + 1])
            return out
        optimized, reference = BeatSpectrum(), BeatSpectrum()
        rng = np.random.default_rng(7)
        for amplitude in (0, .0001, .04, .7, 0):
            samples = rng.normal(0, amplitude, 1470).astype(np.float32)
            actual = optimized.update(samples)
            with patch('reactive_spectrum.np.cumsum', side_effect=legacy_sum):
                expected = reference.update(samples)
            np.testing.assert_allclose(actual, expected, atol=1e-6, rtol=1e-5)

    def test_optimized_glow_preserves_every_pixel(self):
        from reactive_spectrum import spectrum_alpha
        rng = np.random.default_rng(4)
        for width, height in ((750, 120), (1500, 120), (500, 80)):
            for values in (np.zeros(48), rng.random(48), np.ones(48)):
                x = np.arange(width)
                levels = np.interp(x, np.linspace(0, width - 1, len(values)), values)
                bottom = height - 3
                points = list(zip(x.tolist(), (bottom - levels * (height - 15)).round().astype(int).tolist()))
                mask = Image.new('L', (width, height))
                draw = ImageDraw.Draw(mask)
                draw.polygon([(0, bottom), *points, (width - 1, bottom)], fill=42)
                draw.line(points, fill=255, width=3, joint='curve')
                glow = mask.filter(ImageFilter.GaussianBlur(4))
                expected = np.maximum(np.asarray(mask), np.minimum(180, np.asarray(glow, dtype=np.uint16) * 2)).astype(np.uint8)
                np.testing.assert_array_equal(np.asarray(spectrum_alpha(values, width, height)), expected)

    def test_loud_kick_jumps_more_than_quiet_note_and_decays_in_gap(self):
        quiet, loud = BeatSpectrum(), BeatSpectrum()
        for _ in range(4):
            low = quiet.update(tone(.04))
            high = loud.update(tone(.7))
        self.assertGreater(high.max(), .7)
        self.assertGreater(high.max(), low.max() * 3)
        self.assertLess(low.max(), .25)
        first = high.max()
        for _ in range(10):
            gap = loud.update(np.zeros(1470, dtype=np.float32))
        self.assertLess(gap.max(), first * .03)

    def test_silence_has_no_fabricated_motion(self):
        spectrum = BeatSpectrum()
        for _ in range(60):
            self.assertEqual(float(spectrum.update(np.zeros(1470)).max()), 0)
        rgba = np.frombuffer(spectrum_frame(spectrum.values, 1500, 120, (0, 255, 0)), dtype=np.uint8).reshape(120, 1500, 4)
        self.assertEqual(int(rgba[:90, :, 3].max()), 0)

    def test_frequency_peaks_do_not_travel_and_strength_is_effective(self):
        spectrum, stronger = BeatSpectrum(), BeatSpectrum()
        positions = []
        for _ in range(25):
            value = spectrum.update(tone(.15, 440))
            strong = stronger.update(tone(.15, 440), 2)
            positions.append(int(np.argmax(value)))
        self.assertEqual(len(set(positions[3:])), 1)
        self.assertGreater(strong.max(), value.max() * 1.4)

    def test_heading_is_oversized_translucent_and_opacity_is_adjustable(self):
        layer = aura_heading_layer((1500, 840), "AURA", find_font())
        alpha = np.array(layer.getchannel("A"))
        bounds = layer.getbbox()
        self.assertEqual(int(alpha.max()), round(255 * .50))
        self.assertLess(bounds[0], 700)
        self.assertEqual(bounds[2], 1500)  # Reference intentionally clips the right A.
        self.assertGreater(bounds[3] - bounds[1], 250)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            Image.new("RGB", (1920, 1080), (12, 18, 22)).save(source)
            low, high = root / "low", root / "high"
            low.mkdir(); high.mkdir()
            a = build_layout(source, low, find_font(), (0, 255, 0), overlay_text=True,
                             style="youtube", title="", subtitle="", heading_opacity=.2, composition_side="left")
            b = build_layout(source, high, find_font(), (0, 255, 0), overlay_text=True,
                             style="youtube", title="", subtitle="", heading_opacity=.78, composition_side="left")
            with Image.open(a) as image:
                dim = np.array(image.convert("RGB"))
            with Image.open(b) as image:
                bright = np.array(image.convert("RGB"))
            self.assertGreater(float(bright[200:470, 960:1690].mean()), float(dim[200:470, 960:1690].mean()) + 30)


FFMPEG, FFPROBE = os.environ.get("FFMPEG_BINARY"), os.environ.get("FFPROBE_BINARY")


@unittest.skipUnless(FFMPEG and FFPROBE, "Set FFMPEG_BINARY and FFPROBE_BINARY")
class EncodedBeatTests(unittest.TestCase):
    def test_export_bounces_with_kicks_and_falls_on_silence(self):
        for preset in ('balanced', 'fast', 'draft'):
            with self.subTest(preset=preset):
                self.verify_export(preset)

    def verify_export(self, preset):
        from video_renderer import render_layout
        L = render_layout('youtube', 24 if preset == 'draft' else 30, 720 if preset == 'draft' else 1080)
        root = ROOT / ".validation/beat-upgrade" / preset
        root.mkdir(parents=True, exist_ok=True)
        image = root / "source.png"
        Image.new("RGB", (1920, 1080), (9, 12, 17)).save(image)
        base = build_layout(image, root, find_font(), (0, 255, 0), style="youtube", overlay_text=True)
        seconds = 4
        samples = np.zeros(seconds * SAMPLE_RATE, dtype=np.float32)
        for start, amplitude in ((.2, .04), (1.2, .25), (2.2, .8), (3.2, .8)):
            begin, length = round(start * SAMPLE_RATE), round(.16 * SAMPLE_RATE)
            t = np.arange(length) / SAMPLE_RATE
            # A damped bass drum, followed by a silent interval.
            samples[begin:begin + length] = amplitude * np.sin(2 * np.pi * 80 * t) * np.exp(-t * 6)
        audio = root / "kicks.wav"
        with wave.open(str(audio), "wb") as sound:
            sound.setnchannels(1); sound.setsampwidth(2); sound.setframerate(SAMPLE_RATE)
            sound.writeframes((samples * 32767).astype("<i2").tobytes())
        output = root / "beat-preview.mp4"
        render_video(base, audio, root, output, find_font(), seconds, seconds, (0, 255, 0),
                     FFMPEG, overwrite=True, style="youtube", render_preset=preset, intro_animation=False)
        heights = []
        for label, second in (("quiet", .27), ("medium", 1.27), ("loud", 2.27), ("gap", 2.85)):
            path = root / (label + ".png")
            run_tool([FFMPEG, "-v", "error", "-y", "-ss", str(second), "-i", str(output), "-frames:v", "1", str(path)])
            with Image.open(path) as opened:
                frame = np.asarray(opened.convert("RGB"))
            pixels = frame[L.wave_y:L.wave_y + L.wave_h - 6, L.wave_x + 10:L.wave_x + L.wave_w - 10].astype(float)
            mask = (pixels[:, :, 1] > 160) & (pixels[:, :, 1] > pixels[:, :, 0] * 2 + 40)
            ys = np.where(mask)[0]
            heights.append(int(L.wave_h - 3 - ys.min()) if len(ys) else 0)
        quiet, medium, loud, gap = heights
        self.assertGreater(loud, L.wave_h * .54, heights)
        self.assertGreater(loud, quiet + L.wave_h * .375, heights)
        self.assertGreater(medium, quiet + L.wave_h * .125, heights)
        self.assertLess(gap, 8, heights)
        (root / "measurements.json").write_text(json.dumps(dict(zip(("quiet", "medium", "loud", "gap"), heights)), indent=2))
        info = json.loads(run_tool([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(output)]))
        self.assertAlmostEqual(float(info["format"]["duration"]), 4, delta=.05)


if __name__ == "__main__":
    unittest.main()
