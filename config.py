"""Shared geometry and safe external-tool helpers (Python 3.11+)."""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
import math
import os
import re
import shutil
import subprocess
from typing import BinaryIO, Callable

ROOT = Path(__file__).resolve().parent
AUDIO_EXTENSIONS = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus"}


@dataclass(frozen=True)
class Layout:
    width: int = 1920
    height: int = 1080
    fps: int = 30
    card_x: int = 240
    card_y: int = 135
    card_w: int = 1440
    card_h: int = 810
    bar_x: int = 980
    bar_y: int = 745
    bar_w: int = 620
    bar_h: int = 10
    wave_x: int = 240
    wave_y: int = 825
    wave_w: int = 1440
    wave_h: int = 120
    timer_y: int = 715
    timer_size: int = 24


LAYOUT = Layout()
YOUTUBE_LAYOUT = Layout(
    card_x=240, card_y=135, card_w=1440, card_h=810,
    bar_x=340, bar_y=785, bar_w=660, bar_h=8,
    wave_x=240, wave_y=825, wave_w=1440, wave_h=120,
    timer_y=755, timer_size=20,
)


def get_layout(style: str) -> Layout:
    if style == "youtube":
        return YOUTUBE_LAYOUT
    if style == "classic":
        return LAYOUT
    raise ValueError(f"Unknown visual style: {style}")


def customize_timeline(style: str, width_percent: int = 100, vertical_offset: int = 0,
                       composition_side: str = "right") -> Layout:
    """Place the right-aligned progress bar and its labels within the artwork card."""
    layout = get_layout(style)
    width = round(layout.bar_w * width_percent / 100 / 2) * 2
    width = max(240, min(layout.bar_w, width))
    if style == "youtube":
        center = layout.card_x + round(layout.card_w * (.25 if composition_side == "right" else .75))
        x = center - width // 2
    else:
        x = layout.bar_x + layout.bar_w - width
    y = max(layout.card_y + 40, min(layout.card_y + layout.card_h - 65,
                                    layout.bar_y + vertical_offset))
    return replace(layout, bar_x=x, bar_y=y, bar_w=width,
                   timer_y=y - (layout.bar_y - layout.timer_y))


def parse_color(value: str) -> tuple[int, int, int]:
    if not re.fullmatch(r"#?[0-9a-fA-F]{6}", value):
        raise ValueError("Color must be six hex digits, e.g. #00FF55")
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def timestamp(seconds: float, hours: bool = False) -> str:
    whole = max(0, math.floor(seconds + 1e-7))
    h, rest = divmod(whole, 3600)
    m, s = divmod(rest, 60)
    return f"{h:02}:{m:02}:{s:02}" if hours or h else f"{m:02}:{s:02}"


def find_binary(name: str, explicit: str | None = None) -> str:
    bundled = ROOT / ".tools/ffmpeg" / (name + (".exe" if os.name == "nt" else ""))
    candidate = explicit or os.environ.get(name.upper() + "_BINARY") or (str(bundled) if bundled.is_file() else name)
    found = shutil.which(candidate)
    if not found:
        raise ValueError(f"Cannot find {name}: {candidate}. Install it in PATH or use --{name}.")
    return str(Path(found).resolve())


def find_font(explicit: Path | None = None) -> Path:
    if explicit:
        if not explicit.is_file():
            raise ValueError(f"Font not found: {explicit}")
        return explicit.resolve()
    candidates = [
        ROOT / "assets/fonts/Montserrat-Black.ttf",
        ROOT / "assets/fonts/Impact.ttf",
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/arialbd.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
    ]
    candidates.extend(sorted((ROOT / "assets/fonts").glob("*.ttf")))
    for path in candidates:
        if path.is_file():
            return path.resolve()
    raise ValueError("No bold TrueType font found. Supply --font or add one to assets/fonts/.")


def run_tool(command: list[str], *, cwd: Path | None = None, log: Path | None = None,
             input_writer: Callable[[BinaryIO], None] | None = None) -> str:
    """Never invoke a shell; logs stay on disk even for multi-hour renders."""
    import tempfile
    with tempfile.TemporaryFile() as capture:
        with (log.open("w+b") if log else tempfile.TemporaryFile()) as errors:
            process = subprocess.Popen(command, cwd=cwd, stdout=capture, stderr=errors,
                                       stdin=subprocess.PIPE if input_writer else subprocess.DEVNULL)
            try:
                if input_writer:
                    try:
                        input_writer(process.stdin)
                    except BrokenPipeError:
                        # Let FFmpeg's diagnostic below explain an early exit.
                        pass
                    finally:
                        try:
                            process.stdin.close()
                        except BrokenPipeError:
                            pass
                code = process.wait()
            except BaseException:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                raise
            if code:
                errors.seek(0, 2)
                size = errors.tell()
                errors.seek(max(0, size - 12000))
                detail = errors.read().decode("utf-8", errors="replace")
                raise RuntimeError(f"{Path(command[0]).name} failed ({code}):\n{detail}")
        capture.seek(0)
        return capture.read().decode("utf-8", errors="replace")


# Geometry uses the 1920x1080 design canvas. Each segment is a bank of
# rounded strokes: first/last anchor, direction, thickness and colour.
VIZZY = {
    "phonk-aura": (20,350,64,[(0,540,633,540,0,-.5,2,"#ffffff"),(0,540,633,540,0,.5,2,"#ffffff"),(1920,540,1287,540,0,-.5,2,"#ffffff"),(1920,540,1287,540,0,.5,2,"#ffffff")]),
    "record_label": (20,350,36,[(892,768,1641,768,0,-1,13,"#ffffff")]),
    "white_visualizer": (20,120,64,[(664,773,664,463,-.52,0,4,"#ffffff"),(1256,182,1256,493,.52,0,4,"#ffffff")]),
    "syrex": (2,300,150,[(0,925,1920,925,0,-.40,24,"#240235")]),
    "neon_drink": (1,400,64,[(548,128,1372,128,0,-.48,2,"#ffffff"),(548,128,1372,128,0,-.456,2,"#fe71e8")]),
    "aria_edge": (20,130,128,[(0,0,1920,1080,0,0,1,"#ffffff")]),
    "anime_dubstep": (20,120,64,[(296,1039,1108,1039,0,-.62,4,"#000000"),(1920,1039,1108,1039,0,-.62,4,"#000000")]),
}

# Each bank describes the trailing audio window in milliseconds and its taper.
VIZZY_WINDOWS = {
    "phonk-aura": [(200,"gaussian")],
    "record_label": [(172,"gaussian")],
    "white_visualizer": [(250,"gaussian")],
    "syrex": [(200,"hamming")],
    "neon_drink": [(250,"gaussian"),(275,"gaussian")],
    "aria_edge": [(200,"hann")],
    "anime_dubstep": [(250,"gaussian")],
}
