import os
import subprocess
import unittest

import numpy as np


@unittest.skipUnless(os.environ.get('FFMPEG_BINARY'), 'FFmpeg required')
class TechnoBlendTests(unittest.TestCase):
    def test_beat_mask_preserves_all_three_color_planes(self):
        # A gray mask auto-converted to YUV puts 128 in U/V, causing a
        # permanent half-blend of colors regardless of the musical beat.
        for pulse in (0, 64, 128, 255):
            graph = (
                '[0:v]split=3[y][u][v];'
                '[y]scale=8:8:flags=neighbor[ym];'
                '[u]scale=4:4:flags=neighbor[um];'
                '[v]scale=4:4:flags=neighbor[vm];'
                '[ym][um][vm]mergeplanes=0x001020:yuv420p[out]')
            result = subprocess.run([
                os.environ['FFMPEG_BINARY'], '-v', 'error', '-f', 'rawvideo',
                '-pixel_format', 'gray', '-video_size', '1x1', '-i', 'pipe:0',
                '-filter_complex', graph, '-map', '[out]', '-frames:v', '1',
                '-f', 'rawvideo', '-pix_fmt', 'yuv420p', 'pipe:1'],
                input=bytes([pulse]), capture_output=True, check=True)
            np.testing.assert_array_equal(np.frombuffer(result.stdout,np.uint8),
                                          np.full(96,pulse,np.uint8))
