import unittest
from unittest.mock import patch

from video_renderer import check_encoder


class EncoderSelectionTests(unittest.TestCase):
    def test_auto_uses_cpu_when_hardware_probes_fail(self):
        with patch("video_renderer.run_tool", side_effect=[RuntimeError("AMD driver"),
                                                          RuntimeError("NVIDIA driver"), ""]) as probe:
            self.assertEqual(check_encoder("ffmpeg", encoder="auto"), "libx264")
            self.assertEqual(probe.call_count, 3)

    def test_explicit_amd_failure_is_reported_without_silent_fallback(self):
        with patch("video_renderer.run_tool", side_effect=RuntimeError("AMD driver")):
            with self.assertRaisesRegex(ValueError, "h264_amf"):
                check_encoder("ffmpeg", encoder="amd")
