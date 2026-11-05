from pathlib import Path
import json
import tempfile
import unittest
import zipfile

from zip_portable import package_files, repack


class PortableZipTests(unittest.TestCase):
    def test_repack_includes_runtime_and_excludes_user_media(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "AuraStudio"
            required = (".runtime/python/python.exe", ".tools/ffmpeg/ffmpeg.exe", ".tools/ffmpeg/ffprobe.exe",
                        "START.cmd", "web_server.py", "web/index.html", "zip_portable.py", "ZIP_LAI.cmd")
            for name in required:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"test fixture")
            for name in ("output/web/uploads/personal.mp3", "input/my-photo.png", "private.env",
                         ".runtime/python/__pycache__/cache.pyc"):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"private test fixture")
            output = root.parent / "portable.zip"
            result = repack(root, output)
            self.assertEqual(result["release"], "aura-speed-v5")
            with zipfile.ZipFile(output) as bundle:
                names = bundle.namelist()
                for name in required:
                    self.assertIn("AuraStudio/" + name, names)
                self.assertFalse(any("personal.mp3" in name or "my-photo.png" in name or "cache.pyc" in name for name in names))
                self.assertNotIn("AuraStudio/private.env", names)
                manifest = json.loads(bundle.read("AuraStudio/MANIFEST.json"))
                self.assertFalse(manifest["user_data_included"])
                self.assertEqual(manifest["entry_point"], "START.cmd")
            self.assertTrue(output.with_suffix(".zip.sha256.txt").is_file())
            with self.assertRaises(ValueError):
                repack(root, output)

    def test_incomplete_source_folder_is_not_mislabelled_portable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(ValueError, "portable"):
                repack(root, root / "invalid.zip")


if __name__ == "__main__":
    unittest.main()
