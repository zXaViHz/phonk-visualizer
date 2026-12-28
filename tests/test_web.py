from __future__ import annotations

from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from config import ROOT, run_tool
from web_server import create_app
from web_store import ChildProcessGroup, JobManager, StudioStore, clean_name, read_json, write_json

FFMPEG = os.environ.get("FFMPEG_BINARY")
FFPROBE = os.environ.get("FFPROBE_BINARY")


class StoreTests(unittest.TestCase):
    def test_path_and_name_boundaries(self):
        with tempfile.TemporaryDirectory() as directory:
            store = StudioStore(Path(directory))
            for value in ("../config.py", "a" * 31, "C:\\Windows", "f" * 32 + "/x"):
                with self.assertRaises(ValueError):
                    store.upload_path(value)
            path = Path(directory) / "state.json"
            write_json(path, {"name": "Nhạc riêng", "status": "queued"})
            self.assertEqual(read_json(path)["name"], "Nhạc riêng")
            self.assertEqual(clean_name(r"..\bad:name.wav"), "bad_name.wav")

    @unittest.skipUnless(os.name == "nt", "Windows process ownership")
    def test_closing_server_process_group_stops_owned_child(self):
        children = ChildProcessGroup()
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"],
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            children.add(process)
            children.close()
            process.wait(timeout=5)
            self.assertIsNotNone(process.returncode)
        finally:
            children.close()
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)

    def test_restart_marks_incomplete_render_interrupted(self):
        with tempfile.TemporaryDirectory() as directory:
            store = StudioStore(Path(directory))
            job_id = "a" * 32
            job = store.jobs / job_id
            job.mkdir()
            write_json(job / "request.json", {"id": job_id, "created": 1, "mode": "full",
                                               "image_id": "b" * 32, "audio_ids": ["c" * 32],
                                               "settings": {"video_name": "Restored mix"}})
            write_json(job / "state.json", {"status": "running", "stage": "render", "progress": .7})
            manager = JobManager(store, "unused", "unused")
            manager.start()
            try:
                restored = manager.snapshot(job_id)
                self.assertEqual(restored["status"], "interrupted")
                self.assertEqual(restored["settings"]["video_name"], "Restored mix")
                self.assertNotIn("video_url", restored)
            finally:
                manager.close()


@unittest.skipUnless(FFMPEG and FFPROBE, "Set FFMPEG_BINARY and FFPROBE_BINARY for web render tests")
class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="aura-web-tests-")
        cls.root = Path(cls.temp.name)
        cls.app = create_app(cls.root / "data", FFMPEG, FFPROBE)
        cls.context = TestClient(cls.app)
        cls.client = cls.context.__enter__()
        source = Image.new("RGB", (1280, 720), (15, 45, 29))
        draw = ImageDraw.Draw(source)
        draw.ellipse((70, 50, 550, 670), fill=(95, 135, 100))
        image = BytesIO()
        source.save(image, format="PNG")
        response = cls.client.put("/api/uploads", params={"name": "Ảnh riêng ' test.png"}, content=image.getvalue())
        assert response.status_code == 201, response.text
        cls.image = response.json()
        cls.tracks = []
        for index, extension in enumerate(("wav", "m4a")):
            path = cls.root / ("audio." + extension)
            run_tool([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i",
                      f"sine=frequency={90 + index * 200}:sample_rate={22050 + index * 25950}:duration=1.2",
                      "-ac", str(index + 1), str(path)])
            response = cls.client.put("/api/uploads", params={"name": f"0{index+1}_Bài nhạc.{extension}"}, content=path.read_bytes())
            assert response.status_code == 201, response.text
            cls.tracks.append(response.json())

    @classmethod
    def tearDownClass(cls):
        cls.context.__exit__(None, None, None)
        cls.temp.cleanup()

    def project(self):
        return {"image_id": self.image["id"], "audio_ids": [t["id"] for t in self.tracks],
                "settings": {"video_name": "Mix riêng của tôi", "heading": "MY VIBE",
                             "title": "CHILL PHONK", "subtitle": "NIGHT DRIVE", "color": "#A020F0",
                             "image_mode": "overlay", "style": "youtube"}, "mode": "preview", "preview_seconds": 2}

    def await_terminal(self, job_id, maximum=30):
        deadline = time.monotonic() + maximum
        while time.monotonic() < deadline:
            response = self.client.get("/api/jobs/" + job_id)
            self.assertEqual(response.status_code, 200, response.text)
            job = response.json()
            if job["status"] in {"completed", "failed", "cancelled", "interrupted"}:
                return job
            time.sleep(.1)
        self.fail("Render job did not finish in time")

    def test_cyber_waves_blank_hidden_title(self):
        project = self.project()
        settings = project["settings"]
        settings.update(visualizer_mode="techno_mix", techno_effect="cyber",
                        techno_beat_style="veed_waves", techno_text="", encoder="cpu",
                        show_timeline_bar=False, show_timeline_times=False)
        preview = {"image_id": self.image["id"], "settings": settings}
        response = self.client.post("/api/preview", json=preview)
        self.assertEqual(response.status_code, 200, response.text)
        settings["techno_text"] = "   "
        response = self.client.post("/api/jobs", json=project)
        self.assertEqual(response.status_code, 202, response.text)
        job = self.await_terminal(response.json()["id"])
        self.assertEqual(job["status"], "completed", job)
        self.assertEqual(job["settings"]["techno_text"], "TECHNO MIX")
        self.assertEqual(job["settings"]["techno_beat_style"], "veed_waves")
        settings["techno_text"] = "a" * 41
        self.assertEqual(self.client.post("/api/preview", json=preview).status_code, 422)

    def test_upload_metadata_and_validation(self):
        self.assertEqual(self.image["width"], 1280)
        self.assertAlmostEqual(self.tracks[0]["duration"], 1.2, places=2)
        self.assertGreater(self.tracks[1]["duration"], 1)
        self.assertEqual(self.client.put("/api/uploads?name=bad.png", content=b"not an image").status_code, 422)
        self.assertEqual(self.client.put("/api/uploads?name=bad.mp3", content=b"not audio").status_code, 422)
        self.assertEqual(self.client.put("/api/uploads?name=bad.html", content=b"<script>").status_code, 415)
        self.assertEqual(self.client.put("/api/uploads?name=big.png", content=b"", headers={"Content-Length": str(31 * 1024**2)}).status_code, 413)
        self.assertEqual(self.client.get("/api/uploads/not-a-valid-id").status_code, 422)

    def test_local_origin_and_static_assets(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertIn("<h1>Studio dựng video</h1>", self.client.get("/").text)
        self.assertEqual(self.client.get("/static/app.js").status_code, 200)
        self.assertEqual(self.client.get("/fonts/Montserrat-Black.ttf").status_code, 200)
        self.assertEqual(self.client.get("/api/health", headers={"Host": "example.com"}).status_code, 400)
        self.assertEqual(self.client.post("/api/jobs", json=self.project(), headers={"Origin": "https://example.com"}).status_code, 403)
        self.assertEqual(self.client.post("/api/preview", json={"image_id": "a" * 32, "settings": {"color": "bad"}}).status_code, 422)

    def test_preview_uses_custom_text(self):
        payload = {key: self.project()[key] for key in ("image_id", "settings")}
        a = self.client.post("/api/preview", json=payload)
        self.assertEqual(a.status_code, 200, a.text)
        payload["settings"]["title"] = "A DIFFERENT TITLE"
        b = self.client.post("/api/preview", json=payload)
        self.assertEqual(b.status_code, 200, b.text)
        self.assertNotEqual(a.json()["image_url"], b.json()["image_url"])
        first = self.client.get(a.json()["image_url"])
        second = self.client.get(b.json()["image_url"])
        self.assertNotEqual(first.content, second.content)
        self.assertEqual(a.json()["layout"]["card_w"], 1440)

    def test_preview_job_output_tracklist_and_range(self):
        response = self.client.post("/api/jobs", json=self.project())
        self.assertEqual(response.status_code, 202, response.text)
        job = self.await_terminal(response.json()["id"])
        self.assertEqual(job["status"], "completed", job)
        self.assertAlmostEqual(job["render_duration"], 2, places=2)
        video = self.client.get(job["video_url"], headers={"Range": "bytes=0-127"})
        self.assertEqual(video.status_code, 206)
        self.assertEqual(len(video.content), 128)
        self.assertIn("video/mp4", video.headers["Content-Type"])
        tracklist = self.client.get(job["tracklist_url"])
        self.assertIn("01 Bài nhạc", tracklist.text)
        self.assertNotIn(self.tracks[0]["id"], tracklist.text)
        output = self.app.state.store.job_dir(job["id"]) / "video.mp4"
        info = json.loads(run_tool([FFPROBE, "-v", "error", "-show_entries",
                                   "stream=codec_name,width,height,r_frame_rate:format=duration", "-of", "json", str(output)]))
        self.assertAlmostEqual(float(info["format"]["duration"]), 2, delta=.1)
        self.assertEqual(info["streams"][0]["width"], 1920)
        self.assertEqual(info["streams"][0]["height"], 1080)
        self.assertTrue((output.parent / "render-progress.txt").is_file())
        self.assertTrue(any(j["id"] == job["id"] for j in self.client.get("/api/jobs").json()["jobs"]))

    def test_running_job_can_cancel_without_publishing(self):
        path = self.root / "long.flac"
        run_tool([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i",
                  "sine=frequency=90:duration=120", "-c:a", "flac", str(path)])
        upload = self.client.put("/api/uploads?name=long.flac", content=path.read_bytes()).json()
        project = self.project()
        project.update(mode="full", audio_ids=[upload["id"]])
        job = self.client.post("/api/jobs", json=project).json()
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            current = self.client.get("/api/jobs/" + job["id"]).json()
            if current["stage"] == "render":
                break
            if current["status"] in {"failed", "completed"}:
                self.fail(str(current))
            time.sleep(.05)
        else:
            self.fail("Job never reached the actual render stage")
        queued = self.client.post("/api/jobs", json=self.project()).json()
        self.assertEqual(queued["status"], "queued")
        self.assertEqual(self.client.post("/api/jobs/" + queued["id"] + "/cancel").json()["status"], "cancelled")
        cancelled = self.client.post("/api/jobs/" + job["id"] + "/cancel").json()
        self.assertEqual(cancelled["status"], "cancelled")
        time.sleep(.2)
        self.assertEqual(self.client.get("/api/jobs/" + job["id"]).json()["status"], "cancelled")
        self.assertEqual(self.client.get("/api/jobs/" + job["id"] + "/files/video").status_code, 409)
        self.assertFalse((self.app.state.store.job_dir(job["id"]) / "video.mp4").exists())
        self.assertEqual(self.client.get("/api/jobs/" + queued["id"]).json()["status"], "cancelled")
        self.assertFalse((self.app.state.store.job_dir(queued["id"]) / "pipeline.log").exists())

    def test_fast_720_single_audio_preserves_original_upload(self):
        asset = self.tracks[0]
        original = self.app.state.store.upload_path(asset["id"])
        before = original.read_bytes()
        project = self.project()
        project.update(audio_ids=[asset["id"]], preview_seconds=1)
        project["settings"].update(encoder="cpu", render_preset="draft")
        response = self.client.post("/api/jobs", json=project)
        self.assertEqual(response.status_code, 202, response.text)
        job = self.await_terminal(response.json()["id"])
        self.assertEqual(job["status"], "completed", job)
        self.assertEqual(original.read_bytes(), before)
        output = self.app.state.store.job_dir(job["id"]) / "video.mp4"
        info = json.loads(run_tool([FFPROBE, "-v", "error", "-show_entries",
                                   "stream=codec_name,width,height,r_frame_rate:format=duration", "-of", "json", str(output)]))
        video = next(s for s in info["streams"] if s["codec_name"] == "h264")
        self.assertEqual((video["width"], video["height"], video["r_frame_rate"]), (1280, 720, "24/1"))
        self.assertAlmostEqual(float(info["format"]["duration"]), 1, delta=.1)
        self.assertFalse((output.parent / "work/audio_concat.txt").exists())


if __name__ == "__main__":
    unittest.main()
