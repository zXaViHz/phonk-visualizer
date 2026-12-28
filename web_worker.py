"""Isolated worker used by the local web app. No user-supplied commands."""
from __future__ import annotations

from config import VIZZY

import argparse
import json
import math
import os
from pathlib import Path
import random
import shutil
import time

from audio_processor import Track, process_audio
from config import find_font, parse_color, run_tool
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
        requested_encoder = "nvidia" if settings.get("gpu") else settings.get("encoder", "cpu")
        if settings.get("render_preset") == "neon24":
            requested_encoder = "cpu"
        try:
            # If auto and system has high-thread CPU (>= 8 logical cores, e.g. 12th-Gen Core i5 12 threads),
            # prefer CPU libx264 which runs at 6x-8x realtime (2x-3x faster than AMD Polaris RX 580 VCE).
            if requested_encoder == "auto" and (os.cpu_count() or 1) >= 8:
                encoder = check_encoder(ffmpeg, encoder="cpu")
            else:
                encoder = check_encoder(ffmpeg, encoder=requested_encoder)
        except ValueError:
            # A driver may expose an encoder name but fail to initialize its runtime.
            # Try the other available GPU, then CPU, instead of failing the whole job.
            if requested_encoder in {"auto", "cpu"}:
                raise
            encoder = check_encoder(ffmpeg, encoder="auto")
        work = job_dir / "work"
        work.mkdir(exist_ok=True)
        mode_techno = settings.get("visualizer_mode", "phonk") in {"techno", "techno_mix"}
        color = parse_color(settings.get("techno_color", "#39FF14") if mode_techno else settings["color"])
        status("layout", "Đang dựng ảnh và chữ…" if settings["image_mode"] != "raw" or mode_techno
               else "Đang tách nhân vật và dựng chữ…", .08)
        cached_subject = store.subjects / (request["image_id"] + ".png")
        aura = settings.get("visualizer_mode") == "techno" and settings.get("techno_effect") == "phonk-aura"
        if aura:
            from phonk_aura import ANALYSIS_CACHE_ID, AuraRenderer, layer_key, media_paths, options, prepare_layers
            import numpy as np
            aura_settings = options(settings.get("phonk_aura"))
            artwork, background, is_video = media_paths(store, request["image_id"], aura_settings)
            cached = store.previews / layer_key(artwork, background, aura_settings)
            base = work / "temp_base_layout.png"
            if (cached / base.name).is_file():
                names = ["artwork.png", "background.png", "text.png"]
                if is_video:
                    names.append("background.mp4")
                try:
                    for name in names:
                        os.link(cached / name, work / name)
                except OSError:
                    # The preview cache can be cleared independently of a running job.
                    for name in names:
                        (work / name).unlink(missing_ok=True)
                    prepare_layers(artwork, background, is_video, work, aura_settings, ffmpeg)
                else:
                    renderer = AuraRenderer(work, aura_settings, 1920, 1080)
                    renderer.frame(np.zeros(aura_settings["spectrum_points"] + 1)).save(base)
            else:
                prepare_layers(artwork, background, is_video, work, aura_settings, ffmpeg)
        elif settings.get("visualizer_mode") == "techno" and settings.get("techno_effect") in VIZZY:
            from layout_builder import record_label_art
            base = record_label_art(store.upload_path(request["image_id"], "image"), work, find_font(), settings.get("record_artist","Artist"), settings.get("record_song","Song"), settings["techno_effect"])
        else:
            base = build_layout(store.upload_path(request["image_id"], "image"), work, find_font(), color,
                                raw=settings["image_mode"] == "raw" and not mode_techno,
                                title="" if mode_techno else settings["title"],
                                subtitle="" if mode_techno else settings["subtitle"], style=settings["style"],
                                heading="" if mode_techno else settings["heading"],
                                overlay_text=settings["image_mode"] == "overlay" and not mode_techno,
                                foreground_image=(cached_subject if cached_subject.is_file() and not mode_techno else None),
                                heading_opacity=settings.get("heading_opacity", .50),
                                timeline_width=settings.get("timeline_width", 100),
                                timeline_offset=settings.get("timeline_offset", 0),
                                show_timeline_bar=settings.get("show_timeline_bar", True) and not mode_techno,
                                title_scale=settings.get("title_scale", 100),
                                subtitle_scale=settings.get("subtitle_scale", 100),
                                title_position_x=settings.get("title_position_x", 0),
                                title_position_y=settings.get("title_position_y", 0),
                                title_offset_y=settings.get("title_offset_y", 0),
                                subtitle_offset_y=settings.get("subtitle_offset_y", 0),
                                composition_side=settings.get("composition_side", "right"),
                                char_zoom=settings.get("char_zoom", 1.35),
                                brand=settings.get("title", "Empire Phonk"),
                                full_frame=mode_techno,
                                ready_image=settings.get("image_mode") == "ready" and not mode_techno,
                                clear_image=settings.get("image_mode") == "clear" and not mode_techno)
        tracks = []
        for upload_id in request["audio_ids"]:
            metadata = store.upload(upload_id, "audio")
            tracks.append(Track(store.upload_path(upload_id), metadata["duration"], Path(metadata["name"]).stem))
        if settings["shuffle"]:
            random.Random(settings["seed"]).shuffle(tracks)
        aura_tracks = [(track.path, track.duration) for track in tracks]

        def on_track(index: int, count: int, name: str) -> None:
            status("audio", f"Đang xử lý nhạc {index + 1}/{count}: {name}", .20 + .24 * index / count)

        audio = process_audio(tracks, work, ffmpeg, ffprobe,
                              request["preview_seconds"] if request["mode"] == "preview" else None,
                              on_track=on_track)
        status("render", "Đang dựng hình và sóng theo nhạc…", .45,
               total_duration=audio.total_duration, render_duration=audio.render_duration,
               encoder=encoder, render_preset=settings.get("render_preset", "fast"))
        render_options = dict(
            gpu=settings["gpu"], style=settings["style"],
            progress_file=job_dir / "render-progress.txt",
            wave_strength=settings.get("wave_strength", 1.25), encoder=encoder,
            render_preset=settings.get("render_preset", "fast"),
            timeline_width=settings.get("timeline_width", 100),
            timeline_offset=settings.get("timeline_offset", 0),
            show_timeline_times=settings.get("show_timeline_times", True),
            show_timeline_bar=settings.get("show_timeline_bar", True),
            visualizer_mode="techno" if mode_techno else "phonk",
            intro_animation=settings.get("intro_animation", True) and settings.get("image_mode") not in {"ready", "clear"},
            composition_side=settings.get("composition_side", "right"),
            brand=settings.get("title", "Empire Phonk"),
            subtitle=settings.get("subtitle", "AURA BOOSTER"),
            heading=settings.get("heading", "AURA"),
            heading_opacity=settings.get("heading_opacity", .22),
            title_scale=settings.get("title_scale", 100),
            subtitle_scale=settings.get("subtitle_scale", 100),
            title_position_x=settings.get("title_position_x", 0),
            title_position_y=settings.get("title_position_y", 0),
            title_offset_y=settings.get("title_offset_y", 0),
            subtitle_offset_y=settings.get("subtitle_offset_y", 0),
            techno_text=settings.get("techno_text", "TECHNO MIX"), techno_color=color,
            techno_bounce=settings.get("techno_bounce", 1),
            techno_sensitivity=settings.get("techno_sensitivity", 1),
            techno_effect="cyber" if (settings.get("visualizer_mode") == "techno_mix" and settings.get("techno_effect") == "cyber") else ("mix" if settings.get("visualizer_mode") == "techno_mix" else settings.get("techno_effect", "pulse")),
            techno_shake=settings.get("techno_shake", .65),
            techno_beat_style=settings.get("techno_beat_style", "classic"))
        if aura:
            render_options.update(phonk_aura=settings.get("phonk_aura", {}), aura_tracks=aura_tracks,
                                  aura_cache=store.previews / ANALYSIS_CACHE_ID, aura_accelerated=True)

        def render() -> None:
            render_video(base, audio.path, work, job_dir / "video.mp4", find_font(),
                         audio.total_duration, audio.render_duration, color, ffmpeg, **render_options)

        while True:
            try:
                render()
                break
            except RuntimeError as exc:
                message = str(exc).lower()
                if render_options.get("aura_accelerated") and "opencl" in message:
                    render_options["aura_accelerated"] = False
                    continue
                if encoder not in {"h264_amf", "h264_nvenc"} or not any(
                    token in message for token in ("h264_amf", "h264_nvenc", "cuvid", "cuda", "amf", "gpu")
                ):
                    raise
                encoder = check_encoder(ffmpeg, encoder="cpu")
                render_options.update(encoder=encoder, aura_accelerated=False)
                status("render", "GPU không khởi tạo được. Đang tiếp tục bằng CPU…", .45,
                       total_duration=audio.total_duration, render_duration=audio.render_duration,
                       encoder=encoder, render_preset=settings.get("render_preset", "fast"))
        if aura:
            streams = json.loads(run_tool([ffprobe,"-v","error","-show_entries",
                "stream=codec_type,width,height,duration,nb_frames","-of","json",
                str(job_dir / "video.mp4")]))["streams"]
            video = next((v for v in streams if v.get("codec_type") == "video"), {})
            sound = next((v for v in streams if v.get("codec_type") == "audio"), {})
            fps = aura_settings["fps"]
            height = aura_settings["output_height"]
            expected = audio.render_duration
            if (video.get("width") != height*16//9 or video.get("height") != height
                    or not video or abs(int(video.get("nb_frames",0))-math.ceil(expected*fps)) > 1
                    or abs(float(video.get("duration",0))-expected) > 1/fps+.002
                    or not sound or abs(float(sound.get("duration",0))-expected) > .1):
                raise RuntimeError("MP4 không khớp kích thước hoặc thời lượng hình/tiếng của bản dựng.")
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
