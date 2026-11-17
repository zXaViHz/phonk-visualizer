from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from config import parse_color, timestamp, find_font, run_tool, YOUTUBE_LAYOUT, customize_timeline
from audio_processor import Track, scan_tracks, process_audio, write_tracklist
from video_renderer import build_filter, render_video
from layout_builder import build_layout
from PIL import Image, ImageDraw
import numpy as np


class LogicTests(unittest.TestCase):
    def test_timestamp_boundaries(self):
        self.assertEqual(timestamp(59.99), "00:59")
        self.assertEqual(timestamp(3600, True), "01:00:00")
        self.assertEqual(timestamp(90061, True), "25:01:01")

    def test_color_validation(self):
        self.assertEqual(parse_color("#A020f0"), (160, 32, 240))
        for value in ("red", "#000", "#123456;bad", "#GG0000"):
            with self.assertRaises(ValueError):
                parse_color(value)

    def test_tracklist_hour_format_and_names(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tracklist.txt"
            write_tracklist([Track(Path("01_First_song.mp3"), 3601.25),
                             Track(Path("02_Second.flac"), 5)], path)
            self.assertEqual(path.read_text(encoding="utf-8"),
                             "00:00:00 - 01 First song\n01:00:01 - 02 Second\n")

    def test_shuffle_is_reproducible(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            for name in ("B.wav", "a.MP3", "c.flac", "ignore.txt"):
                (Path(directory) / name).touch()
            with patch("audio_processor.probe_duration", return_value=1):
                a = scan_tracks(Path(directory), "ffprobe", True, 42)
                b = scan_tracks(Path(directory), "ffprobe", True, 42)
                self.assertEqual([t.path for t in a], [t.path for t in b])
                self.assertEqual(len(a), 3)

    def test_failed_tool_keeps_readable_log(self):
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "error.log"
            with self.assertRaisesRegex(RuntimeError, "intentional failure"):
                run_tool([sys.executable, "-c", "import sys; sys.stderr.write('intentional failure'); sys.exit(2)"],
                         log=log)
            self.assertEqual(log.read_text(), "intentional failure")


FFMPEG = os.environ.get("FFMPEG_BINARY")
FFPROBE = os.environ.get("FFPROBE_BINARY")


@unittest.skipUnless(FFMPEG and FFPROBE, "Set FFMPEG_BINARY and FFPROBE_BINARY for real render tests")
class RenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = ROOT / ".validation" / "windows paths ' tiếng Việt"
        cls.work.mkdir(parents=True, exist_ok=True)
        cls.music = cls.work / "fixtures-music"
        cls.music.mkdir(exist_ok=True)
        source = Image.new("RGB", (1920, 1080), (17, 25, 45))
        draw = ImageDraw.Draw(source)
        for x in range(0, 1920, 20):
            draw.rectangle((x, 0, x + 19, 1080), fill=(20 + x // 25, 30, 55))
        draw.ellipse((220, 110, 850, 950), fill=(120, 155, 175))
        draw.polygon([(270, 950), (510, 300), (800, 950)], fill=(30, 50, 80))
        cls.image = cls.work / "thumbnail ' ảnh.png"
        source.save(cls.image)
        for name, rate, channels, freq in (("01_First ' bài.wav", 22050, 1, 90),
                                            ("02_Second.flac", 48000, 2, 360),
                                            ("03_Third.mp3", 44100, 2, 880)):
            run_tool([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i",
                      f"sine=frequency={freq}:sample_rate={rate}:duration=1.2", "-ac", str(channels),
                      str(cls.music / name)])
        cls.font = find_font()
        cls.base = build_layout(cls.image, cls.work, cls.font, (0, 255, 85))

    def probe(self, output):
        return json.loads(run_tool([FFPROBE, "-v", "error", "-show_streams",
                                   "-show_format", "-of", "json", str(output)]))

    def frame(self, video, seconds):
        target = self.work / f"frame-{seconds}.png"
        run_tool([FFMPEG, "-v", "error", "-y", "-ss", str(seconds), "-i", str(video),
                  "-frames:v", "1", str(target)])
        with Image.open(target) as frame:
            return np.array(frame.convert("RGB"))

    def test_full_render_progress_and_audio(self):
        tracks = scan_tracks(self.music, FFPROBE)
        audio = process_audio(tracks, self.work, FFMPEG, FFPROBE)
        self.assertAlmostEqual(audio.total_duration, 3.6, places=3)
        # The timeline decodes every track without MP3 padding or a merge encode.
        sound_info = self.probe(audio.path)
        sound_stream = next(s for s in sound_info["streams"] if s["codec_type"] == "audio")
        self.assertEqual(sound_stream["codec_name"], "flac")
        self.assertAlmostEqual(float(sound_info["format"]["duration"]), 3.6, places=3)
        decoded = self.work / 'timeline-samples.s16'
        run_tool([FFMPEG, '-v', 'error', '-y', '-i', str(audio.path), '-f', 's16le', str(decoded)])
        self.assertEqual(decoded.stat().st_size, round(3.6 * 44100) * 2 * 2)
        output = self.work / "full.mp4"
        render_video(self.base, audio.path, self.work, output, self.font,
                     audio.total_duration, audio.render_duration, (0, 255, 85), FFMPEG, overwrite=True)
        info = self.probe(output)
        video = next(s for s in info["streams"] if s["codec_type"] == "video")
        sound = next(s for s in info["streams"] if s["codec_type"] == "audio")
        self.assertEqual((video["width"], video["height"], video["r_frame_rate"], video["pix_fmt"]),
                         (1920, 1080, "30/1", "yuv420p"))
        self.assertEqual((sound["codec_name"], sound["sample_rate"], sound["channels"]),
                         ("aac", "44100", 2))
        self.assertAlmostEqual(float(info["format"]["duration"]), 3.6, delta=.1)
        early, late = self.frame(output, .3), self.frame(output, 3.2)
        # The center of the bar must change from grey to green over time.
        self.assertLess(int(early[749, 1290, 1]), 150)
        self.assertGreater(int(late[749, 1290, 1]), 210)
        # Right edge remains grey at 3.2/3.6; no leaking fill outside the viewport.
        self.assertLess(int(late[749, 1595, 1]), 150)
        self.assertGreater(np.abs(early[715:740, 980:1080].astype(int)
                                 - late[715:740, 980:1080]).sum(), 1000)
        self.assertGreater(np.abs(early[825:945, 240:1680].astype(int)
                                 - late[825:945, 240:1680]).sum(), 1000)

    def test_preview_limits_decoding(self):
        work = self.work / "preview"
        work.mkdir(exist_ok=True)
        tracks = scan_tracks(self.music, FFPROBE)
        audio = process_audio(tracks, work, FFMPEG, FFPROBE, 1.5)
        self.assertAlmostEqual(audio.render_duration, 1.5, places=3)
        self.assertGreater(audio.total_duration, 3.5)
        self.assertEqual(sum(line.startswith('file ') for line in audio.path.read_text().splitlines()), 2)

    def test_youtube_layout_preserves_empty_track_and_animates(self):
        work = self.work / "youtube"
        work.mkdir(exist_ok=True)
        base = build_layout(self.image, work, self.font, (0, 255, 0), style="youtube")
        output = work / "youtube.mp4"
        render_video(base, self.music / "02_Second.flac", work, output, self.font,
                     1.2, 1.2, (0, 255, 0), FFMPEG, overwrite=True, style="youtube")
        early, late = self.frame(output, .1), self.frame(output, .9)
        L = customize_timeline("youtube")
        y = L.bar_y + L.bar_h // 2
        self.assertGreater(int(early[y, L.bar_x + 620, 1]), 100)
        self.assertLess(int(early[y, L.bar_x + 333, 1]), 180)
        self.assertGreater(int(late[y, L.bar_x + 333, 1]), 190)
        with Image.open(base) as image:
            static = np.array(image.convert("RGB"))
        # Unfilled track must keep the base artwork/grey color, including alpha.
        self.assertLess(np.abs(early[y, L.bar_x + 620].astype(int)
                               - static[y, L.bar_x + 620]).max(), 80)
        # Frequency contour stays near the bottom; no black viewport rectangle.
        self.assertLess(np.abs(early[L.wave_y:L.wave_y + 70, L.wave_x:L.wave_x + L.wave_w].astype(int)
                               - static[L.wave_y:L.wave_y + 70, L.wave_x:L.wave_x + L.wave_w]).mean(), 20)

    def test_hours_timer_and_particles_render(self):
        work = self.work / "hours"
        work.mkdir(exist_ok=True)
        base = build_layout(self.image, work, self.font, (160, 32, 240))
        particles = work / "particles.mp4"
        run_tool([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i",
                  "color=black:s=320x180:r=30:d=0.3,drawbox=x=10:y=10:w=20:h=20:color=white:t=fill",
                  "-c:v", "libx264", str(particles)])
        output = work / "hours.mp4"
        render_video(base, self.music / "01_First ' bài.wav", work, output,
                     self.font, 4500, .5, (160, 32, 240), FFMPEG,
                     particles=particles, overwrite=True)
        self.assertEqual((work / "total-time.txt").read_text(), "01:15:00")
        self.assertAlmostEqual(float(self.probe(output)["format"]["duration"]), .5, delta=.1)


if __name__ == "__main__":
    unittest.main()
