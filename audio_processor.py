"""Normalize tracks individually before concatenation; RAM usage is bounded."""
from __future__ import annotations

import concurrent.futures
from dataclasses import dataclass
from pathlib import Path
from fractions import Fraction
from typing import Callable
import json
import math
import os
import random

from config import AUDIO_EXTENSIONS, run_tool, timestamp


@dataclass
class Track:
    path: Path
    duration: float
    name: str | None = None


@dataclass
class AudioResult:
    path: Path
    total_duration: float
    render_duration: float
    tracks: list[Track]
    tracklist: Path
    temporary: bool = True
    intermediates: tuple[Path, ...] = ()


def probe_duration(path: Path, ffprobe: str) -> float:
    data = json.loads(run_tool([
        ffprobe, "-v", "error", "-select_streams", "a:0", "-show_entries",
        "stream=duration,duration_ts,time_base:format=duration", "-of", "json", str(path),
    ]))
    streams = data.get("streams", [])
    if not streams:
        raise ValueError(f"No audio stream in {path}")
    stream = streams[0]
    try:
        if "duration_ts" in stream and "time_base" in stream:
            duration = float(int(stream["duration_ts"]) * Fraction(stream["time_base"]))
        else:
            duration = float(stream.get("duration", data.get("format", {}).get("duration", 0)))
    except (ValueError, TypeError, ZeroDivisionError) as exc:
        raise ValueError(f"Cannot read audio duration: {path}") from exc
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError(f"Invalid audio duration: {path}")
    return duration


def scan_tracks(directory: Path, ffprobe: str, shuffle: bool = False,
                seed: int | None = None) -> list[Track]:
    if not directory.is_dir():
        raise ValueError(f"Music folder not found: {directory}")
    paths = sorted((p.resolve() for p in directory.iterdir()
                    if p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS),
                   key=lambda p: (p.name.casefold(), p.name))
    if not paths:
        raise ValueError(f"No supported audio files in {directory}")
    if shuffle:
        random.Random(seed).shuffle(paths)
    return [Track(p, probe_duration(p, ffprobe)) for p in paths]


def write_tracklist(tracks: list[Track], output: Path) -> None:
    total = sum(t.duration for t in tracks)
    elapsed = 0.0
    lines = []
    for track in tracks:
        name = " ".join((track.name or track.path.stem).replace("_", " ").split())
        lines.append(f"{timestamp(elapsed, total >= 3600)} - {name}")
        elapsed += track.duration
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")


def process_audio(tracks: list[Track], work: Path, ffmpeg: str, ffprobe: str,
                  preview_seconds: float | None = None,
                  on_track: Callable[[int, int, str], None] | None = None) -> AudioResult:
    # A single mix is already a complete timeline. Decode it directly during
    # export instead of writing FLAC and then encoding another full-length MP3.
    if len(tracks) == 1:
        track = tracks[0]
        tracklist = work / "tracklist.txt"
        write_tracklist(tracks, tracklist)
        if on_track:
            on_track(0, 1, track.name or track.path.name)
        return AudioResult(track.path.resolve(), track.duration,
                           min(track.duration, preview_seconds or track.duration), tracks, tracklist,
                           temporary=False)
    normalized = []
    durations = []
    decoded = 0.0

    # Parallel normalization for full renders with multiple tracks.
    if preview_seconds is None and len(tracks) > 1:
        paths_by_index: dict[int, Path] = {}
        def _normalize_one(index: int, track: Track) -> tuple[int, Path, float, str]:
            path = work / f"audio_{index:06}.flac"
            command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                       "-i", str(track.path), "-map", "0:a:0", "-vn",
                       "-ar", "44100", "-ac", "2", "-sample_fmt", "s16",
                       "-c:a", "flac", "-compression_level", "1", str(path)]
            name = track.name or track.path.name
            print(f"Normalizing {index + 1}/{len(tracks)}: {name}", flush=True)
            run_tool(command)
            duration = probe_duration(path, ffprobe)
            return index, path, duration, name

        max_workers = min(4, os.cpu_count() or 2)
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(_normalize_one, idx, trk): idx
                       for idx, trk in enumerate(tracks)}
            results_map: dict[int, tuple[Path, float, str]] = {}
            for future in concurrent.futures.as_completed(futures):
                idx, path, duration, name = future.result()
                results_map[idx] = (path, duration, name)
                if on_track:
                    on_track(idx, len(tracks), name)
        # Preserve original track order.
        for index in range(len(tracks)):
            path, duration, name = results_map[index]
            tracks[index].duration = duration
            decoded += duration
            normalized.append(path)
            durations.append(duration)
    else:
        # Sequential for preview (limits decoding to preview_seconds).
        for index, track in enumerate(tracks):
            if preview_seconds is not None and decoded >= preview_seconds - 1e-7:
                break
            path = work / f"audio_{index:06}.flac"
            command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                       "-i", str(track.path), "-map", "0:a:0", "-vn"]
            remaining = None if preview_seconds is None else preview_seconds - decoded
            if remaining is not None:
                command += ["-t", f"{remaining:.9f}"]
            command += ["-ar", "44100", "-ac", "2", "-sample_fmt", "s16",
                        "-c:a", "flac", "-compression_level", "1", str(path)]
            name = track.name or track.path.name
            if on_track:
                on_track(index, len(tracks), name)
            print(f"Normalizing {index + 1}/{len(tracks)}: {name}", flush=True)
            run_tool(command)
            duration = probe_duration(path, ffprobe)
            # Full renders use decoded sample counts, avoiding MP3 padding drift.
            if preview_seconds is None or duration < remaining - 1 / 44100:
                track.duration = duration
            decoded += duration
            normalized.append(path)
            durations.append(duration)
    manifest = work / "audio_concat.ffconcat"
    # Only generated ASCII basenames enter concat syntax, never user filenames.
    # FFmpeg reads this timeline directly in both the renderer and beat decoder.
    # Keep packet timestamps in the concat demuxer; concatenating raw FLAC bytes
    # would reset its internal sample numbers at every track boundary.
    manifest.write_text("ffconcat version 1.0\n" + "".join(
        f"file '{path.name}'\nduration {duration:.9f}\n"
        for path, duration in zip(normalized, durations)), encoding="ascii")
    total = sum(t.duration for t in tracks)
    tracklist = work / "tracklist.txt"
    write_tracklist(tracks, tracklist)
    return AudioResult(manifest, total, min(decoded, preview_seconds or decoded), tracks, tracklist,
                       intermediates=tuple(normalized))
