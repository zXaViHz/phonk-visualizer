"""Isolated worker used by the local web app. No user-supplied commands."""
from __future__ import annotations

import argparse
from pathlib import Path
import random
import shutil
import time

from audio_processor import Track, process_audio
from config import find_font, parse_color
from layout_builder import build_layout
from video_renderer import check_encoder, render_video
from web_store import StudioStore, read_json, write_json


def run(job_dir: Path, ffmpeg: str, ffprobe: str) -> int:
    request = read_json(job_dir / "request.json")
    store = StudioStore(job_dir.parent.parent)
    settings = request["settings"]

    def status(stage: str, message: str, progress: float, **extra) -> None:
        write_json(job_dir / "state.json", {"status": "running", "stage": stage,
                                            "message": message, "progress": progress,
                                            "updated": time.time(), **extra})

    try:
        status("prepare", "Đang kiểm tra bộ dựng video…", .02)
        encoder = check_encoder(ffmpeg, encoder="nvidia" if settings.get("gpu") else settings.get("encoder", "cpu"))
        work = job_dir / "work"
        work.mkdir(exist_ok=True)
        color = parse_color(settings["color"])
        status("layout", "Đang dựng ảnh và chữ…" if settings["image_mode"] != "raw"
               else "Đang tách nhân vật và dựng chữ…", .08)
        cached_subject = store.subjects / (request["image_id"] + ".png")
        base = build_layout(store.upload_path(request["image_id"], "image"), work, find_font(), color,
                            raw=settings["image_mode"] == "raw", title=settings["title"],
                            subtitle=settings["subtitle"], style=settings["style"], heading=settings["heading"],
                            overlay_text=settings["image_mode"] == "overlay",
                            foreground_image=cached_subject if cached_subject.is_file() else None,
                            heading_opacity=settings.get("heading_opacity", .50))
        tracks = []
        for upload_id in request["audio_ids"]:
            metadata = store.upload(upload_id, "audio")
            tracks.append(Track(store.upload_path(upload_id), metadata["duration"], Path(metadata["name"]).stem))
        if settings["shuffle"]:
            random.Random(settings["seed"]).shuffle(tracks)

        def on_track(index: int, count: int, name: str) -> None:
            status("audio", f"Đang xử lý nhạc {index + 1}/{count}: {name}", .20 + .24 * index / count)

        audio = process_audio(tracks, work, ffmpeg, ffprobe,
                              request["preview_seconds"] if request["mode"] == "preview" else None,
                              on_track=on_track)
        status("render", "Đang dựng hình và sóng theo nhạc…", .45,
               total_duration=audio.total_duration, render_duration=audio.render_duration,
               encoder=encoder, render_preset=settings.get("render_preset", "fast"))
        render_video(base, audio.path, work, job_dir / "video.mp4", find_font(), audio.total_duration,
                     audio.render_duration, color, ffmpeg, gpu=settings["gpu"], style=settings["style"],
                     progress_file=job_dir / "render-progress.txt", wave_strength=settings.get("wave_strength", 1.25),
                     encoder=encoder, render_preset=settings.get("render_preset", "fast"))
        shutil.copyfile(audio.tracklist, job_dir / "tracklist.txt")
        write_json(job_dir / "state.json", {"status": "completed", "stage": "completed", "progress": 1,
                                            "message": "Video đã sẵn sàng!", "updated": time.time(),
                                            "total_duration": audio.total_duration,
                                            "render_duration": audio.render_duration,
                                            "encoder": encoder, "render_preset": settings.get("render_preset", "fast"),
                                            "bytes": (job_dir / "video.mp4").stat().st_size})
        # Retain the layout and diagnostics, reclaim the temporary merged audio.
        if audio.temporary:
            for path in (audio.path, *audio.intermediates):
                path.unlink(missing_ok=True)
        return 0
    except Exception as exc:
        write_json(job_dir / "state.json", {"status": "failed", "stage": "failed", "progress": 0,
                                            "message": "Không dựng được video. Xem chi tiết lỗi hoặc thử lại.",
                                            "error": str(exc), "updated": time.time()})
        return 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--job-dir", type=Path, required=True)
    parser.add_argument("--ffmpeg", required=True)
    parser.add_argument("--ffprobe", required=True)
    args = parser.parse_args()
    raise SystemExit(run(args.job_dir.resolve(), args.ffmpeg, args.ffprobe))
