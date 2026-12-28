"""Local Vietnamese web studio. Start with start-web.cmd or python web_server.py."""
from __future__ import annotations

from config import VIZZY, VIZZY_WINDOWS

import argparse
from contextlib import asynccontextmanager
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from typing import Literal
from urllib.parse import urlsplit
import uuid
import webbrowser
import wave

import anyio
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import MutableHeaders
from starlette.middleware.trustedhost import TrustedHostMiddleware

from audio_processor import probe_duration
from config import AUDIO_EXTENSIONS, ROOT, customize_timeline, find_binary, find_font, get_layout, parse_color
from layout_builder import build_layout, load_source
from web_store import ID_PATTERN, JobManager, StudioStore, clean_name, read_json, write_json
from web_resources import Resources, ResourceBusy, ResourceFailure
from phonk_aura_settings import PhonkAuraSettings, DEFAULTS as AURA_DEFAULTS, ANALYSIS_KEYS
from phonk_aura import ANALYSIS_CACHE_ID, LAYER_KEYS, layer_key, media_paths, prepare_layers, analyze_chunk, REVISION as AURA_REVISION


class LocalRequestMiddleware:
    """Apply local-origin checks and headers without relaying MP4 body chunks."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request = Request(scope)
        origin = request.headers.get("origin")
        if request.method not in {"GET", "HEAD", "OPTIONS"} and origin and origin.rstrip("/") != str(request.base_url).rstrip("/"):
            response = JSONResponse({"detail": "Chỉ nhận thao tác từ trang studio đang mở."}, status_code=403)
            return await response(scope, receive, send)

        async def send_response(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["Referrer-Policy"] = "same-origin"
                headers["X-Frame-Options"] = "DENY"
                if scope["path"].startswith("/api/"):
                    headers["Cache-Control"] = "no-store"
            await send(message)

        await self.app(scope, receive, send_response)


class VideoFileResponse(FileResponse):
    # Fewer thread-pool reads for multi-GB local downloads. Range support and
    # bounded memory are retained by Starlette's standard FileResponse.
    chunk_size = 8 * 1024 * 1024

MAX_IMAGE_BYTES = 30 * 1024**2
MAX_AUDIO_BYTES = 20 * 1024**3
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXTENSIONS = {".mp4", ".webm", ".mov", ".mkv"}
APP_ID = "aura-studio-" + hashlib.sha256(str(ROOT).encode()).hexdigest()[:12]


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    video_name: str = Field(default="Aura Mix", min_length=1, max_length=100)
    heading: str = Field(default="AURA", max_length=32)
    title: str = Field(default="Empire Phonk", max_length=80)
    subtitle: str = Field(default="AURA BOOSTER", max_length=80)
    title_scale: int = Field(default=100, ge=50, le=150)
    subtitle_scale: int = Field(default=100, ge=50, le=150)
    title_position_x: int = Field(default=0, ge=-30, le=30)
    title_position_y: int = Field(default=0, ge=-150, le=150)
    title_offset_y: int = Field(default=0, ge=-250, le=250)
    subtitle_offset_y: int = Field(default=0, ge=-250, le=250)
    color: str = "#0066FF"
    style: Literal["youtube", "classic"] = "youtube"
    visualizer_mode: Literal["phonk", "techno", "techno_mix"] = "phonk"
    composition_side: Literal["left", "right", "center"] = "right"
    char_zoom: float = Field(default=1.35, ge=1.0, le=2.0, allow_inf_nan=False)
    intro_animation: bool = True
    techno_text: str = Field(default="TECHNO MIX", min_length=1, max_length=40)
    techno_color: str = "#39FF14"
    record_artist: str = Field(default="Artist", max_length=80)
    record_song: str = Field(default="Song", max_length=80)
    techno_effect: Literal["pulse", "glitch", "dream", "strobe", "mix", "cyber", "aura_wave", "record_label", "white_visualizer", "syrex", "neon_drink", "aria_edge", "anime_dubstep", "phonk-aura"] = "pulse"
    techno_beat_style: Literal[
        "classic", "bars", "blocks", "wave", "mirror", "cyber_wave",
        "veed_formation", "veed_trio_wave", "veed_formation_circle", "veed_simi",
        "veed_formation_thin_aligned", "veed_frequency_lines", "veed_formation_rounded",
        "veed_echo_lines", "veed_formation_aligned", "veed_formation_thin",
        "veed_harmony", "veed_waves", "veed_ripple_wave", "veed_beam", "veed_static",
    ] = "classic"
    techno_bounce: float = Field(default=1, ge=.5, le=2, allow_inf_nan=False)
    techno_sensitivity: float = Field(default=1, ge=.5, le=2, allow_inf_nan=False)
    techno_shake: float = Field(default=.65, ge=0, le=1.5, allow_inf_nan=False)
    image_mode: Literal["overlay", "raw", "ready", "clear"] = "overlay"
    shuffle: bool = False
    seed: int = Field(default=42, ge=0, le=2**32 - 1)
    gpu: bool = False
    encoder: Literal["auto", "cpu", "amd", "nvidia"] = "auto"
    render_preset: Literal["balanced", "fast", "draft", "neon24"] = "fast"
    wave_strength: float = Field(default=1.25, ge=.5, le=2.5, allow_inf_nan=False)
    heading_opacity: float = Field(default=.30, ge=.1, le=1, allow_inf_nan=False)
    timeline_width: int = Field(default=100, ge=40, le=100)
    timeline_offset: int = Field(default=0, ge=-100, le=100)
    show_timeline_times: bool = True
    show_timeline_bar: bool = True
    phonk_aura: PhonkAuraSettings = Field(default_factory=PhonkAuraSettings)

    @field_validator("color")
    @classmethod
    def valid_color(cls, value: str) -> str:
        parse_color(value)
        return "#" + value.lstrip("#").upper()

    @field_validator("techno_color")
    @classmethod
    def valid_techno_color(cls, value: str) -> str:
        parse_color(value)
        return "#" + value.lstrip("#").upper()

    @field_validator("techno_text", mode="before")
    @classmethod
    def default_empty_techno_title(cls, value):
        if isinstance(value, str) and not value.strip():
            return cls.model_fields["techno_text"].default
        return value

    @field_validator("heading", "title", "subtitle", "video_name", "techno_text")
    @classmethod
    def single_line(cls, value: str) -> str:
        return " ".join(value.split())


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    image_id: str = Field(pattern="^" + ID_PATTERN + "$")
    settings: Settings = Field(default_factory=Settings)


class RenderRequest(PreviewRequest):
    @field_validator("settings")
    @classmethod
    def validate_neon(cls, s: Settings) -> Settings:
        if s.render_preset == "neon24" and (s.visualizer_mode != "techno" or s.techno_effect not in {"cyber", "dream"}
                or s.techno_beat_style != "classic" or s.encoder not in ("auto", "cpu") or s.gpu):
            raise ValueError("Neon nhanh cần Techno, Hard Techno Cyber hoặc Dream Bloom, Hai dải neon và CPU hoặc Tự động.")
        return s

    audio_ids: list[str] = Field(min_length=1, max_length=300)
    mode: Literal["preview", "full"] = "preview"
    preview_seconds: float = Field(default=15, gt=0, le=60, allow_inf_nan=False)

    @field_validator("audio_ids")
    @classmethod
    def valid_uploads(cls, values: list[str]) -> list[str]:
        if any(not re.fullmatch(ID_PATTERN, value) for value in values):
            raise ValueError("Mã tệp nhạc không hợp lệ.")
        return values


class CyberAnalysisRequest(BaseModel):
    effect: Literal["cyber", "dream"] = "cyber"
    fps: Literal[24, 30] = 30
    model_config = ConfigDict(extra="forbid")
    audio_id: str = Field(pattern="^" + ID_PATTERN + "$")
    following_ids: list[str] = Field(default_factory=list, max_length=299)
    chunk: int = Field(ge=0)
    style: Literal["classic", "cyber_wave", "veed_formation_aligned", "veed_formation_thin_aligned"]
    bounce: float = Field(ge=.5, le=2, allow_inf_nan=False)
    sensitivity: float = Field(ge=.5, le=2, allow_inf_nan=False)


def cyber_window(store, ffmpeg, tracks, start, end, target):
    """Decode only the overlapping playlist samples in the exporter's PCM format."""
    cursor = 0
    deadline = time.monotonic() + 15
    with wave.open(str(target), "wb") as out:
        out.setparams((2, 2, 44100, 0, "NONE", "not compressed"))
        for track_id, duration in tracks:
            limit = cursor + round(duration * 44100)
            first = max(cursor, round(start * 44100))
            count = min(limit, round(end * 44100)) - first
            if count > 0:
                # Seek on whole seconds to preserve the resampling phase.
                offset, skip = divmod(first - cursor, 44100)
                command = [ffmpeg, "-v", "error", "-nostdin", "-ss", str(offset),
                           "-i", str(store.upload_path(track_id, "audio")), "-map", "0:a:0",
                           "-ar", "44100", "-ac", "2", "-t", f"{(skip + count)/44100:.9f}",
                           "-f", "s16le", "pipe:1"]
                try:
                    pcm = subprocess.check_output(command, timeout=max(.01, deadline - time.monotonic()))
                except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
                    raise HTTPException(422, "Cannot decode playlist window") from exc
                out.writeframesraw(pcm[4*skip:4*(skip + count)].ljust(4*count, b"\0"))
            cursor = limit
            if cursor >= round(end * 44100):
                break


class AuraAnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    audio_id: str = Field(pattern="^" + ID_PATTERN + "$")
    chunk: int = Field(default=0, ge=0)
    settings: PhonkAuraSettings = Field(default_factory=PhonkAuraSettings)


def create_app(data_dir: Path | None = None, ffmpeg: str | None = None,
               ffprobe: str | None = None) -> FastAPI:
    store = StudioStore(data_dir or ROOT / "output/web")
    tool_error = None
    try:
        ffmpeg = find_binary("ffmpeg", ffmpeg)
        ffprobe = find_binary("ffprobe", ffprobe)
        find_font()
    except ValueError as exc:
        tool_error = str(exc)
    manager = JobManager(store, ffmpeg or "", ffprobe or "")
    preview_lock = threading.Lock()

    @asynccontextmanager
    async def lifespan(app):
        manager.start()
        yield
        await run_in_threadpool(manager.close)

    app = FastAPI(title="Aura Studio", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.store, app.state.manager = store, manager
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    app.add_middleware(LocalRequestMiddleware)

    @app.exception_handler(ValueError)
    async def value_error(request: Request, exc: ValueError):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    def require_tools() -> None:
        if tool_error:
            raise HTTPException(503, "Chưa tìm thấy bộ dựng video. Mở ứng dụng bằng start-web.cmd. " + tool_error)

    resources = Resources(manager)

    @app.get("/api/resources")
    def resource_list():
        try:
            with manager.lock, preview_lock:
                return {"resources": resources.inventory()}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise HTTPException(409, "Không thể đọc an toàn danh sách tài nguyên. Kiểm tra tệp và thử lại.") from exc

    @app.delete("/api/resources/{kind}/{resource_id}")
    def delete_resource(kind: Literal["job", "upload", "subject", "preview", "work"],
                        resource_id: str, confirm: bool = False):
        if not confirm:
            raise HTTPException(422, "Cần xác nhận trước khi xóa vĩnh viễn.")
        try:
            with manager.lock, preview_lock:
                return resources.delete(kind, resource_id)
        except FileNotFoundError as exc:
            raise HTTPException(404, "Tài nguyên không còn tồn tại. Hãy tải lại danh sách.") from exc
        except ResourceBusy as exc:
            raise HTTPException(409, str(exc)) from exc
        except ResourceFailure as exc:
            raise HTTPException(409, str(exc)) from exc
        except (OSError, KeyError, TypeError) as exc:
            raise HTTPException(409, "Không thể xóa an toàn. Hãy tải lại danh sách và thử lại.") from exc

    @app.post("/api/resources/cleanup")
    def cleanup_resources(confirm: bool = False):
        if not confirm:
            raise HTTPException(422, "Cáº§n xÃ¡c nháº­n trÆ°á»›c khi dọn tài nguyên vĩnh viễn.")
        try:
            with manager.lock, preview_lock:
                return resources.delete_all()
        except ResourceBusy as exc:
            raise HTTPException(409, str(exc)) from exc
        except ResourceFailure as exc:
            raise HTTPException(409, str(exc)) from exc
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise HTTPException(409, "Không thể dọn an toàn toàn bộ tài nguyên. Hãy tải lại danh sách rồi thử lại.") from exc

    @app.get("/api/health")
    def health():
        return {"app": APP_ID, "release": "aura-cyber-v11", "ready": tool_error is None, "error": tool_error,
                "audio_extensions": sorted(AUDIO_EXTENSIONS), "image_limit": MAX_IMAGE_BYTES,
                "audio_limit": MAX_AUDIO_BYTES, "neon24": True, "dream_neon": True}

    def validate_upload(path: Path, metadata: dict) -> dict:
        if metadata["kind"] == "video":
            require_tools()
            from config import run_tool
            probe = json.loads(run_tool([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                                         "stream=width,height:format=duration", "-of", "json", str(path)]))
            streams = probe.get("streams", [])
            if not streams or streams[0]["width"]*streams[0]["height"] > 34_000_000:
                raise ValueError("Video nền không hợp lệ hoặc vượt quá 34 megapixel.")
            duration = float(probe.get("format", {}).get("duration", 0))
            if not 0 < duration < 86400:
                raise ValueError("Không đọc được thời lượng video nền.")
            metadata.update(width=streams[0]["width"], height=streams[0]["height"], duration=duration)
            return metadata
        if metadata["kind"] == "image":
            try:
                with Image.open(path) as image:
                    if image.width * image.height > 20_000_000:
                        raise ValueError("Ảnh quá lớn. Hãy dùng ảnh tối đa 20 megapixel.")
                    image.verify()
                source = load_source(path)
                metadata.update(width=source.width, height=source.height)
            except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
                raise ValueError("Không đọc được ảnh. Hãy chọn ảnh JPG, PNG hoặc WebP hợp lệ.") from exc
        else:
            require_tools()
            try:
                metadata["duration"] = probe_duration(path, ffprobe)
            except (ValueError, RuntimeError) as exc:
                raise ValueError("Không đọc được nhạc trong tệp này. Hãy chọn tệp audio hợp lệ.") from exc
        return metadata

    @app.put("/api/uploads", status_code=201)
    async def upload(request: Request, name: str = Query(min_length=1, max_length=512)):
        filename = clean_name(name)
        extension = Path(filename).suffix.lower()
        kind = "image" if extension in IMAGE_EXTENSIONS else "audio" if extension in AUDIO_EXTENSIONS else "video" if extension in VIDEO_EXTENSIONS else None
        if not kind:
            raise HTTPException(415, "Định dạng chưa hỗ trợ. Ảnh: JPG/PNG/WebP. Nhạc: MP3/WAV/FLAC/M4A/AAC/OGG/OPUS.")
        maximum = MAX_IMAGE_BYTES if kind == "image" else MAX_AUDIO_BYTES
        length = request.headers.get("content-length")
        if length and (not length.isdecimal() or int(length) > maximum):
            raise HTTPException(413, "Tệp quá lớn: ảnh tối đa 30 MB, mỗi tệp nhạc tối đa 20 GB.")
        upload_id = uuid.uuid4().hex
        stored = upload_id + extension
        temporary = store.uploads / (stored + ".part")
        destination = store.uploads / stored
        size = 0
        try:
            async with await anyio.open_file(temporary, "wb") as output:
                buffer = bytearray()
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > maximum:
                        raise HTTPException(413, "Tệp vượt giới hạn dung lượng.")
                    buffer.extend(chunk)
                    if len(buffer) >= 1024 * 1024:
                        await output.write(buffer)
                        buffer.clear()
                if buffer:
                    await output.write(buffer)
            if not size:
                raise HTTPException(422, "Tệp trống. Vui lòng chọn lại.")
            metadata = {"id": upload_id, "name": filename, "stored": stored, "kind": kind,
                        "bytes": size, "created": time.time()}
            metadata = await run_in_threadpool(validate_upload, temporary, metadata)
            temporary.replace(destination)
            write_json(store.uploads / (upload_id + ".json"), metadata)
            return store.public_upload(upload_id)
        except BaseException:
            temporary.unlink(missing_ok=True)
            # A failed upload must never leave a partially validated asset.
            if not (store.uploads / (upload_id + ".json")).exists():
                destination.unlink(missing_ok=True)
            raise

    @app.get("/api/uploads/{upload_id}")
    def upload_info(upload_id: str):
        return store.public_upload(upload_id)

    @app.get("/api/uploads/{upload_id}/file")
    def upload_file(upload_id: str):
        metadata = store.upload(upload_id)
        return FileResponse(store.upload_path(upload_id), filename=metadata["name"],
                            content_disposition_type="inline")

    def make_preview(payload: PreviewRequest) -> dict:
        settings = payload.settings
        image = store.upload_path(payload.image_id, "image")
        if settings.visualizer_mode == "techno" and settings.techno_effect == "phonk-aura":
            require_tools()
            aura = settings.phonk_aura.model_dump()
            artwork, background, is_video = media_paths(store, payload.image_id, aura)
            # Only settings baked into PNG/video layers invalidate those layers.
            key = layer_key(artwork, background, aura)
            work = store.previews / key
            with preview_lock:
                if not (work / "temp_base_layout.png").is_file():
                    prepare_layers(artwork, background, is_video, work, aura, ffmpeg)
            prefix = f"/api/phonk-aura/layers/{key}/"
            return {"id": key, "image_url": f"/api/previews/{key}", "layout": asdict(get_layout(settings.style)),
                    "aura": {"background": prefix+"background.png", "artwork": prefix+"artwork.png",
                             "text": prefix+"text.png", "video": prefix+"background.mp4" if is_video else None}}
        # Exclude render/audio-only settings that do not affect layout or background layers.
        NON_PREVIEW_KEYS = {
            "phonk_aura", "techno_beat_style", "techno_bounce", "techno_sensitivity", "techno_text",
            "video_name", "shuffle", "seed", "gpu", "encoder", "render_preset", "wave_strength",
        }
        preview_settings = {k: v for k, v in payload.settings.model_dump().items() if k not in NON_PREVIEW_KEYS}
        key = hashlib.sha256(json.dumps({"version": 28, "image_id": payload.image_id, "settings": preview_settings},
                                       sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:32]
        work = store.previews / key
        with preview_lock:
            if not (work / "temp_base_layout.png").is_file():
                work.mkdir(exist_ok=True)
                mode_techno = settings.visualizer_mode in {"techno", "techno_mix"}
                foreground = None
                if settings.image_mode == "raw" and not mode_techno:
                    foreground = store.subjects / (payload.image_id + ".png")
                    if not foreground.is_file():
                        from rembg import new_session, remove
                        subject = remove(load_source(image), session=new_session("u2netp", providers=["CPUExecutionProvider"]))
                        temporary = foreground.with_suffix(".part")
                        subject.save(temporary, format="PNG")
                        temporary.replace(foreground)
                accent = settings.techno_color if mode_techno else settings.color
                if settings.visualizer_mode == "techno" and settings.techno_effect in VIZZY:
                    from layout_builder import record_label_art
                    record_label_art(image, work, find_font(), settings.record_artist, settings.record_song, settings.techno_effect)
                else:
                    build_layout(image, work, find_font(), parse_color(accent), raw=settings.image_mode == "raw",
                                 title="" if mode_techno else settings.title,
                                 subtitle="" if mode_techno else settings.subtitle, style=settings.style,
                                 heading="" if mode_techno else settings.heading,
                                 overlay_text=settings.image_mode == "overlay" and not mode_techno,
                                 foreground_image=foreground, heading_opacity=settings.heading_opacity,
                                 timeline_width=settings.timeline_width, timeline_offset=settings.timeline_offset,
                                 show_timeline_bar=settings.show_timeline_bar and not mode_techno,
                                 title_scale=settings.title_scale, subtitle_scale=settings.subtitle_scale,
                                 title_position_x=settings.title_position_x, title_position_y=settings.title_position_y,
                                 title_offset_y=settings.title_offset_y, subtitle_offset_y=settings.subtitle_offset_y,
                                 composition_side=settings.composition_side,
                                 char_zoom=settings.char_zoom, brand=settings.title,
                                 full_frame=mode_techno, ready_image=settings.image_mode == "ready" and not mode_techno,
                                 clear_image=settings.image_mode == "clear" and not mode_techno)
            mode_techno = settings.visualizer_mode in {"techno", "techno_mix"}
            motion = None
            if mode_techno and not (settings.visualizer_mode == "techno" and settings.techno_effect in VIZZY):
                effect = "cyber" if (settings.visualizer_mode == "techno_mix" and settings.techno_effect == "cyber") else ("mix" if settings.visualizer_mode == "techno_mix" else settings.techno_effect)
                from video_renderer import techno_background
                from config import run_tool
                rest, peak, offset = techno_background(1920, 1080, effect, settings.techno_shake)
                rest_target = work / "techno-rest.png"
                peak_target = work / "techno-peak.png"
                if not rest_target.is_file() and not peak_target.is_file():
                    rest_part = work / "techno-rest.part.png"
                    peak_part = work / "techno-peak.part.png"
                    run_tool([
                        ffmpeg, "-v", "error", "-y", "-i", str(work / "temp_base_layout.png"),
                        "-filter_complex", f"format=yuv420p,setsar=1,split[r][p];[r]{rest}[rout];[p]{peak}[pout]",
                        "-map", "[rout]", "-frames:v", "1", str(rest_part),
                        "-map", "[pout]", "-frames:v", "1", str(peak_part),
                    ])
                    rest_part.replace(rest_target)
                    peak_part.replace(peak_target)
                else:
                    for name, filters in (("rest", rest), ("peak", peak)):
                        target = work / f"techno-{name}.png"
                        if not target.is_file():
                            temporary = work / f"techno-{name}.part.png"
                            run_tool([ffmpeg, "-v", "error", "-y", "-i", str(work / "temp_base_layout.png"),
                                      "-vf", "format=yuv420p,setsar=1," + filters,
                                      "-frames:v", "1", str(temporary)])
                            temporary.replace(target)
                motion = {"rest_url": f"/api/previews/{key}/techno/rest",
                          "peak_url": f"/api/previews/{key}/techno/peak", "shake_px": offset}
        clip = f"/vizzy-media/{settings.techno_effect}.mp4" if (work / "vizzy-foreground.png").is_file() else None
        return {"vizzy_windows": VIZZY_WINDOWS.get(settings.techno_effect), "vizzy_clip":clip, "vizzy": VIZZY.get(settings.techno_effect) if settings.visualizer_mode == "techno" else None, "id": key, "image_url": f"/api/previews/{key}", "techno_layers": motion,
                "intro_url": f"/api/previews/{key}/intro-card" if (work / "intro_card_clean.png").is_file() else None,
                "layout": asdict(customize_timeline(settings.style, settings.timeline_width, settings.timeline_offset,
                                                     settings.composition_side))}

    @app.post("/api/preview")
    def preview(payload: PreviewRequest):
        if not manager.lock.acquire(timeout=3):
            raise HTTPException(503, "Studio đang bận xử lý tệp. Hãy thử lại sau ít giây.")
        try:
            return make_preview(payload)
        except (RuntimeError, ImportError, OSError) as exc:
            raise HTTPException(422, "Không dựng được ảnh xem trước. " + str(exc)) from exc
        finally:
            manager.lock.release()

    @app.get("/api/previews/{preview_id}")
    def preview_image(preview_id: str):
        from web_store import valid_id
        path = store.previews / valid_id(preview_id) / "temp_base_layout.png"
        if not path.is_file():
            raise HTTPException(404, "Chưa có ảnh xem trước.")
        return FileResponse(path, media_type="image/png")

    @app.get("/api/previews/{preview_id}/vizzy-foreground")
    def vizzy_foreground(preview_id: str):
        from web_store import valid_id
        return FileResponse(store.previews / valid_id(preview_id) / "vizzy-foreground.png")

    @app.get("/api/previews/{preview_id}/intro-card")
    def preview_intro_card(preview_id: str):
        from web_store import valid_id
        path = store.previews / valid_id(preview_id) / "intro_card_clean.png"
        if not path.is_file():
            raise HTTPException(404, "No animated card for this preview")
        return FileResponse(path, media_type="image/png")

    @app.get("/api/previews/{preview_id}/techno/{layer}")
    def preview_techno_layer(preview_id: str, layer: Literal["rest", "peak"]):
        from web_store import valid_id
        path = store.previews / valid_id(preview_id) / f"techno-{layer}.png"
        if not path.is_file():
            raise HTTPException(404, "Preview layer not found")
        return FileResponse(path, media_type="image/png")

    @app.post("/api/jobs", status_code=202)
    def create_job(payload: RenderRequest):
        require_tools()
        with manager.lock:
            store.upload_path(payload.image_id, "image")
            for upload_id in payload.audio_ids:
                store.upload_path(upload_id, "audio")
            if payload.settings.techno_effect == "phonk-aura":
                media_paths(store, payload.image_id, payload.settings.phonk_aura.model_dump())
            return manager.create(payload.model_dump())

    @app.get("/api/phonk-aura/config")
    def aura_config():
        return {"defaults": AURA_DEFAULTS, "schema": PhonkAuraSettings.model_json_schema(),
                "analysis_keys": ANALYSIS_KEYS, "layer_keys": LAYER_KEYS, "revision": AURA_REVISION}

    @app.post("/api/phonk-aura/config/validate")
    def validate_aura_config(settings: PhonkAuraSettings):
        return settings.model_dump()

    @app.post("/api/cyber/analysis")
    def cyber_analysis(payload: CyberAnalysisRequest):
        if payload.effect == "dream" and payload.style != "classic":
            raise HTTPException(422, "Dream analysis requires classic")
        from techno_visualizer import stream_techno_overlay
        require_tools()
        tracks = [(uid, store.upload(uid, "audio")["duration"])
                  for uid in [payload.audio_id, *payload.following_ids]]
        duration = sum(length for _, length in tracks)
        start = payload.chunk * 10
        if start >= duration:
            raise HTTPException(422, "Chunk outside audio")
        # Warm the FFT, onset detector and release envelopes before a seek.
        seek = max(0, start - 5)
        frames = []
        with preview_lock, tempfile.TemporaryDirectory() as directory:
            source = store.upload_path(payload.audio_id)
            if payload.following_ids:
                source = Path(directory) / "window.wav"
                cyber_window(store, ffmpeg, tracks, seek, min(duration, start + 10), source)
            stream_techno_overlay(None, source, ffmpeg,
                                  min(duration, start + 10) - seek, 320, 180, 320, find_font(),
                                  bounce=payload.bounce, sensitivity=payload.sensitivity, fps=payload.fps,
                                  effect=payload.effect, beat_style=payload.style, palette_bottom=True,
                                  analysis_frames=frames, start_seconds=0 if payload.following_ids else seek)
        return {"frames": frames[(start - seek) * payload.fps:]}

    @app.post("/api/phonk-aura/analysis")
    def aura_analysis(payload: AuraAnalysisRequest):
        require_tools()
        metadata = store.upload(payload.audio_id, "audio")
        with preview_lock:
            frames = analyze_chunk(store.upload_path(payload.audio_id), metadata["duration"], payload.chunk,
                                   payload.settings.model_dump(), ffmpeg, store.previews / ANALYSIS_CACHE_ID)
        return {"fps":60, "start":payload.chunk*10, "frames":frames.tolist()}

    @app.get("/api/phonk-aura/layers/{preview_id}/{filename}")
    def aura_layer(preview_id: str, filename: str):
        from web_store import valid_id
        if filename not in {"background.png", "artwork.png", "text.png", "background.mp4"}:
            raise HTTPException(404, "Không tìm thấy lớp hình.")
        path = store.previews / valid_id(preview_id) / filename
        if not path.is_file():
            raise HTTPException(404, "Lớp hình đã được dọn. Hãy cập nhật xem trước.")
        return FileResponse(path)

    @app.get("/api/jobs")
    def jobs():
        with manager.lock:
            manifests = sorted(store.jobs.glob("*/request.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:50]
            return {"jobs": [manager.snapshot(p.parent.name) for p in manifests]}

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str):
        return manager.snapshot(job_id)

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str):
        return manager.cancel(job_id)

    @app.api_route("/api/jobs/{job_id}/files/{kind}", methods=["GET", "HEAD"])
    def job_file(job_id: str, kind: Literal["video", "tracklist", "layout"], download: bool = False):
        path = store.job_dir(job_id)
        state = read_json(path / "state.json")
        if kind != "layout" and state["status"] != "completed":
            raise HTTPException(409, "Bản dựng chưa hoàn thành.")
        file = {"video": path / "video.mp4", "tracklist": path / "tracklist.txt",
                "layout": path / "work/temp_base_layout.png"}[kind]
        if not file.is_file():
            raise HTTPException(404, "Chưa có tệp này.")
        stat = file.stat()
        if kind == "video" and state.get("bytes", stat.st_size) != stat.st_size:
            raise HTTPException(409, "Kích thước MP4 đã thay đổi. Hãy dựng lại video.")
        manifest = read_json(path / "request.json")
        stem = clean_name(manifest["settings"]["video_name"])
        filename = stem + {"video": ".mp4", "tracklist": "-tracklist.txt", "layout": "-layout.png"}[kind]
        response_class = VideoFileResponse if kind == "video" else FileResponse
        return response_class(file, filename=filename, stat_result=stat, content_disposition_type="attachment" if download else "inline")

    @app.get("/thumbnail")
    def thumbnail_studio():
        return FileResponse(ROOT / "web/thumbnail.html", media_type="text/html")

    @app.get("/")
    def home():
        return FileResponse(ROOT / "web/index.html", media_type="text/html")

    app.mount("/static", StaticFiles(directory=ROOT / "web"), name="static")
    app.mount("/vizzy-media", StaticFiles(directory=ROOT / "assets/vizzy"), name="vizzy-media")
    app.mount("/fonts", StaticFiles(directory=ROOT / "assets/fonts"), name="fonts")
    return app


def main() -> int:
    import urllib.request
    import uvicorn
    parser = argparse.ArgumentParser(description="Mở Aura Studio trên máy này")
    parser.add_argument("--port", type=int, default=8877)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--data-dir", type=Path)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65515:
        parser.error("Port phải nằm trong khoảng 1024–65515")
    data = (args.data_dir or ROOT / "output/web").resolve()
    data.mkdir(parents=True, exist_ok=True)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    # Reopen this studio when already running; avoid starting a second render queue.
    for port in range(args.port, args.port + 20):
        url = f"http://127.0.0.1:{port}"
        try:
            with opener.open(url + "/api/health", timeout=.15) as response:
                if json.load(response).get("app") == APP_ID:
                    print(f"Aura Studio đang chạy: {url}", flush=True)
                    if not args.no_browser:
                        webbrowser.open(url)
                    return 0
        except (OSError, ValueError):
            continue
    lock = (data / ".server.lock").open("a+b")
    try:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            if not lock.read(1):
                lock.write(b"1")
                lock.flush()
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("Aura Studio đang khởi động. Hãy đợi vài giây rồi mở lại.", file=sys.stderr)
        lock.close()
        return 1
    listener = None
    try:
        for port in range(args.port, args.port + 20):
            candidate = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                candidate.bind(("127.0.0.1", port))
                candidate.listen(128)
                listener = candidate
                break
            except OSError:
                candidate.close()
        if listener is None:
            raise RuntimeError("Không tìm được cổng trống để mở studio.")
        url = f"http://127.0.0.1:{port}"
        print(f"\nAura Studio: {url}\nGiữ cửa sổ này mở khi dựng video. Nhấn Ctrl+C để dừng.\n", flush=True)
        if not args.no_browser:
            def open_when_ready():
                for _ in range(50):
                    try:
                        with opener.open(url + "/api/health", timeout=.3):
                            webbrowser.open(url)
                            return
                    except OSError:
                        time.sleep(.2)
            threading.Thread(target=open_when_ready, daemon=True).start()
        uvicorn.Server(uvicorn.Config(create_app(data), host="127.0.0.1", port=port, log_level="warning")).run(sockets=[listener])
        return 0
    finally:
        if listener:
            listener.close()
        lock.close()


if __name__ == "__main__":
    os.environ.setdefault("U2NET_HOME", str(ROOT / ".runtime/models"))
    raise SystemExit(main())
