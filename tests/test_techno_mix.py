from io import BytesIO
from pathlib import Path
import os
import tempfile
import unittest
import wave

import numpy as np

from config import find_font
from techno_visualizer import stream_techno_overlay
from web_server import Settings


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
            self.assertEqual(len(set(outputs)), 4)


if __name__ == "__main__":
    unittest.main()
