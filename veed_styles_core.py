"""Canonical 15 VEED.io Sound Wave registry, geometry, color derivation, and math helpers."""
from __future__ import annotations

from config import VIZZY

from dataclasses import dataclass
import math
from typing import Any

import numpy as np

LEGACY_STYLE_IDS: tuple[str, ...] = ("classic", "bars", "blocks", "wave", "mirror", "cyber_wave")

VEED_BAR_STYLE_IDS: tuple[str, ...] = (
    "veed_formation",
    "veed_formation_circle",
    "veed_formation_thin_aligned",
    "veed_frequency_lines",
    "veed_formation_rounded",
    "veed_formation_aligned",
    "veed_formation_thin",
    "veed_static",
)

VEED_WAVE_STYLE_IDS: tuple[str, ...] = (
    "veed_trio_wave",
    "veed_simi",
    "veed_echo_lines",
    "veed_harmony",
    "veed_waves",
    "veed_ripple_wave",
    "veed_beam",
)

VEED_CIRCULAR_STYLE_IDS: tuple[str, ...] = (
    "veed_formation_circle",
    "veed_ripple_wave",
)

# Exact grid order matching the 15 VEED.io Sound Wave cards (R1C1..R8C1).
VEED_STYLE_IDS: tuple[str, ...] = (
    "veed_formation",
    "veed_trio_wave",
    "veed_formation_circle",
    "veed_simi",
    "veed_formation_thin_aligned",
    "veed_frequency_lines",
    "veed_formation_rounded",
    "veed_echo_lines",
    "veed_formation_aligned",
    "veed_formation_thin",
    "veed_harmony",
    "veed_waves",
    "veed_ripple_wave",
    "veed_beam",
    "veed_static",
)

ALL_BEAT_STYLE_IDS: tuple[str, ...] = LEGACY_STYLE_IDS + VEED_STYLE_IDS

LEGACY_STYLE_MIGRATION: dict[str, str] = {
    "veed_bars": "veed_formation_thin_aligned",
}

STYLE_REGISTRY: dict[str, dict[str, Any]] = {
    "classic": {"id": "classic", "label": "Classic Neon", "grid": None, "family": "legacy", "layout": "classic", "is_veed": False, "is_circular": False},
    "bars": {"id": "bars", "label": "Bars", "grid": None, "family": "legacy", "layout": "strip", "is_veed": False, "is_circular": False},
    "blocks": {"id": "blocks", "label": "Blocks", "grid": None, "family": "legacy", "layout": "strip", "is_veed": False, "is_circular": False},
    "wave": {"id": "wave", "label": "Wave", "grid": None, "family": "legacy", "layout": "strip", "is_veed": False, "is_circular": False},
    "mirror": {"id": "mirror", "label": "Mirror", "grid": None, "family": "legacy", "layout": "strip", "is_veed": False, "is_circular": False},
    "cyber_wave": {"id": "cyber_wave", "label": "Cyber Dual Wave", "grid": None, "family": "legacy", "layout": "strip", "is_veed": False, "is_circular": False},
    "veed_formation": {"id": "veed_formation", "label": "VEED · Formation", "grid": "R1C1", "family": "bar", "layout": "strip", "is_veed": True, "is_circular": False},
    "veed_trio_wave": {"id": "veed_trio_wave", "label": "VEED · Trio Wave", "grid": "R1C2", "family": "wave", "layout": "strip", "is_veed": True, "is_circular": False},
    "veed_formation_circle": {"id": "veed_formation_circle", "label": "VEED · Formation Circle", "grid": "R2C1", "family": "bar", "layout": "circle", "is_veed": True, "is_circular": True},
    "veed_simi": {"id": "veed_simi", "label": "VEED · Simi", "grid": "R2C2", "family": "wave", "layout": "strip", "is_veed": True, "is_circular": False},
    "veed_formation_thin_aligned": {"id": "veed_formation_thin_aligned", "label": "VEED · Formation Thin Aligned", "grid": "R3C1", "family": "bar", "layout": "strip", "is_veed": True, "is_circular": False},
    "veed_frequency_lines": {"id": "veed_frequency_lines", "label": "VEED · Frequency Lines", "grid": "R3C2", "family": "bar", "layout": "strip", "is_veed": True, "is_circular": False},
    "veed_formation_rounded": {"id": "veed_formation_rounded", "label": "VEED · Formation Rounded", "grid": "R4C1", "family": "bar", "layout": "strip", "is_veed": True, "is_circular": False},
    "veed_echo_lines": {"id": "veed_echo_lines", "label": "VEED · Echo Lines", "grid": "R4C2", "family": "wave", "layout": "strip", "is_veed": True, "is_circular": False},
    "veed_formation_aligned": {"id": "veed_formation_aligned", "label": "VEED · Formation Aligned", "grid": "R5C1", "family": "bar", "layout": "strip", "is_veed": True, "is_circular": False},
    "veed_formation_thin": {"id": "veed_formation_thin", "label": "VEED · Formation Thin", "grid": "R5C2", "family": "bar", "layout": "strip", "is_veed": True, "is_circular": False},
    "veed_harmony": {"id": "veed_harmony", "label": "VEED · Harmony", "grid": "R6C1", "family": "wave", "layout": "strip", "is_veed": True, "is_circular": False},
    "veed_waves": {"id": "veed_waves", "label": "VEED · Waves", "grid": "R6C2", "family": "wave", "layout": "strip", "is_veed": True, "is_circular": False},
    "veed_ripple_wave": {"id": "veed_ripple_wave", "label": "VEED · Ripple Wave", "grid": "R7C1", "family": "wave", "layout": "circle", "is_veed": True, "is_circular": True},
    "veed_beam": {"id": "veed_beam", "label": "VEED · Beam", "grid": "R7C2", "family": "wave", "layout": "strip", "is_veed": True, "is_circular": False},
    "veed_static": {"id": "veed_static", "label": "VEED · Static", "grid": "R8C1", "family": "bar", "layout": "strip", "is_veed": True, "is_circular": False},
}


@dataclass(frozen=True)
class OverlayGeometry:
    style: str
    hud_x: int
    hud_y: int
    hud_w: int
    hud_h: int
    pipe_w: int
    pipe_h: int
    overlay_x: int
    overlay_y: int
    compact_bottom: bool
    pixel_format: str
    is_circular: bool


def round_half_up(value: float) -> int:
    return int(math.floor(float(value) + 0.5))


def round_u8(value: float) -> int:
    return max(0, min(255, round_half_up(value)))


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def bottom_strip_height(height: int) -> int:
    """Keep legacy bars and their caps, omitting only transparent upper rows.

    Heights are bounded by 0.25 * HUD height. Mirror is centered at 0.85,
    while blocks may extend by one 0.022-height unit. A 0.32 strip plus
    four pixels covers both, including line widths at 720p and 1080p.
    Even boundaries preserve chroma alignment in the YUV420 compositor.
    """
    return min(height, max(2, math.ceil((height * 0.32 + 4) / 2) * 2))


def is_veed_style(style: str) -> bool:
    return style in VEED_STYLE_IDS


def is_circular_style(style: str) -> bool:
    return style in VEED_CIRCULAR_STYLE_IDS


def normalize_beat_style(style: str | None, effect: str = "pulse") -> str:
    candidate = str(style or "").strip()
    candidate = LEGACY_STYLE_MIGRATION.get(candidate, candidate)
    if candidate == "classic" and effect == "mix":
        return "blocks"
    if candidate in ALL_BEAT_STYLE_IDS:
        return candidate
    return "blocks" if effect == "mix" else "classic"


def overlay_geometry_for_style(style: str, width: int, height: int, effect: str | None = None) -> OverlayGeometry:
    norm = LEGACY_STYLE_MIGRATION.get(str(style or "").strip(), str(style or "").strip())
    if norm not in ALL_BEAT_STYLE_IDS:
        norm = "classic"
    w = int(width)
    h = int(height)

    if effect in VIZZY:
        # A small strip at the right of the cover includes the 180px maximum excursion.
        segments = VIZZY[effect][3]
        xs, ys = [], []
        for x0,y0,x1,y1,dx,dy,thickness,_ in segments:
            for a,b in ((x0,y0),(x1,y1)):
                for level in (0,245):
                    xs.extend((a+dx*level-thickness,a+dx*level+thickness))
                    ys.extend((b+dy*level-thickness,b+dy*level+thickness))
        x = max(0,2*math.floor(min(xs)*w/1920/2))
        y = max(0,2*math.floor(min(ys)*h/1080/2))
        sw = min(w,2*math.ceil(max(xs)*w/1920/2))-x
        sh = min(h,2*math.ceil(max(ys)*h/1080/2))-y
        return OverlayGeometry(norm,x,y,sw,sh,sw,sh,x,y,False,"rgba",False)
    if effect == "aura_wave":
        strip = min(h, 2 * math.ceil((h * .44 + 4) / 2))
        return OverlayGeometry(norm, 0, h-strip, w, strip, w, strip, 0, h-strip, False, "rgba", False)

    # Aligned VEED bars draw only primary@95%, between 0.53 and 0.92 of
    # their original HUD. Keep the drawing canvas intact; transport the
    # lower part losslessly as palette indices, including the pulse marker.
    indexed_aligned = norm in {"veed_formation_thin_aligned", "veed_formation_aligned"}

    if effect == "cyber":
        hud_w = w + (w % 2)
        hud_h = h + (h % 2)
        return OverlayGeometry(
            style=norm,
            hud_x=0,
            hud_y=0,
            hud_w=hud_w,
            hud_h=hud_h,
            pipe_w=hud_w,
            pipe_h=hud_h,
            overlay_x=0,
            overlay_y=0,
            compact_bottom=False,
            pixel_format="pal8" if indexed_aligned else "rgba",
            is_circular=False,
        )

    if norm == "classic":
        hud_w = max(2, round_half_up(w * 0.60 / 2.0) * 2)
        hud_h = max(2, round_half_up(h * 0.40 / 2.0) * 2)
        hud_x = (w - hud_w) // 2
        hud_y = round_half_up((h * 0.76 - hud_h * 0.76) / 2.0) * 2
        return OverlayGeometry(
            style=norm,
            hud_x=hud_x,
            hud_y=hud_y,
            hud_w=hud_w,
            hud_h=hud_h,
            pipe_w=hud_w,
            pipe_h=hud_h,
            overlay_x=hud_x,
            overlay_y=hud_y,
            compact_bottom=False,
            pixel_format="rgba",
            is_circular=False,
        )

    if norm in VEED_CIRCULAR_STYLE_IDS:
        side = max(2, round_half_up(h * 0.56 / 2.0) * 2)
        hud_x = round_half_up((w - side) / 2.0)
        hud_y = round_half_up((h - side) / 2.0)
        return OverlayGeometry(
            style=norm,
            hud_x=hud_x,
            hud_y=hud_y,
            hud_w=side,
            hud_h=side,
            pipe_w=side,
            pipe_h=side,
            overlay_x=hud_x,
            overlay_y=hud_y,
            compact_bottom=False,
            pixel_format="rgba",
            is_circular=True,
        )

    if norm in VEED_STYLE_IDS or norm == "cyber_wave":
        hud_w = w + (w % 2)
        hud_h = max(2, round_half_up(h * 0.40 / 2.0) * 2)
        hud_x = 0
        hud_y = h - hud_h
        return OverlayGeometry(
            style=norm,
            hud_x=hud_x,
            hud_y=hud_y,
            hud_w=hud_w,
            hud_h=hud_h,
            pipe_w=hud_w,
            pipe_h=hud_h - (math.floor(hud_h * .52 / 2) * 2) if indexed_aligned else hud_h,
            overlay_x=hud_x,
            overlay_y=hud_y + (math.floor(hud_h * .52 / 2) * 2) if indexed_aligned else hud_y,
            compact_bottom=False,
            pixel_format="pal8" if indexed_aligned else "rgba",
            is_circular=False,
        )

    # Legacy bottom styles: bars, blocks, wave, mirror
    hud_w = w + (w % 2)
    hud_h = max(2, round_half_up(h * 0.40 / 2.0) * 2)
    pipe_h = bottom_strip_height(hud_h)
    hud_x = 0
    hud_y = h - hud_h
    overlay_y = h - pipe_h
    return OverlayGeometry(
        style=norm,
        hud_x=hud_x,
        hud_y=hud_y,
        hud_w=hud_w,
        hud_h=hud_h,
        pipe_w=hud_w,
        pipe_h=pipe_h,
        overlay_x=0,
        overlay_y=overlay_y,
        compact_bottom=True,
        pixel_format="pal8",
        is_circular=False,
    )


def hex_to_rgb(color: str | tuple[int, int, int] | list[int]) -> tuple[int, int, int]:
    if isinstance(color, (tuple, list)) and len(color) >= 3:
        return (round_u8(color[0]), round_u8(color[1]), round_u8(color[2]))
    raw = str(color or "").strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) == 6:
        try:
            return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))
        except ValueError:
            pass
    return (57, 255, 20)


def rgb_to_hex(rgb: tuple[int, int, int] | list[int]) -> str:
    r, g, b = (round_u8(rgb[0]), round_u8(rgb[1]), round_u8(rgb[2]))
    return f"#{r:02X}{g:02X}{b:02X}"


def rgba_tuple(rgb: tuple[int, int, int], alpha: float) -> tuple[int, int, int, int]:
    r, g, b = rgb
    return (round_u8(r), round_u8(g), round_u8(b), round_u8(clamp(alpha, 0.0, 1.0) * 255.0))


def rgb_to_hsl(r: int, g: int, b: int) -> tuple[float, float, float]:
    rn, gn, bn = r / 255.0, g / 255.0, b / 255.0
    cmax = max(rn, gn, bn)
    cmin = min(rn, gn, bn)
    delta = cmax - cmin
    l = (cmax + cmin) / 2.0
    if delta < 1e-9:
        return (0.0, 0.0, l)
    s = delta / (1.0 - abs(2.0 * l - 1.0))
    if cmax == rn:
        h = 60.0 * (((gn - bn) / delta) % 6.0)
    elif cmax == gn:
        h = 60.0 * (((bn - rn) / delta) + 2.0)
    else:
        h = 60.0 * (((rn - gn) / delta) + 4.0)
    h = ((h % 360.0) + 360.0) % 360.0
    return (h, s, l)


def hsl_to_rgb(h: float, s: float, l: float) -> tuple[int, int, int]:
    hn = ((float(h) % 360.0) + 360.0) % 360.0
    sn = clamp(float(s), 0.0, 1.0)
    ln = clamp(float(l), 0.0, 1.0)
    c = (1.0 - abs(2.0 * ln - 1.0)) * sn
    x = c * (1.0 - abs(((hn / 60.0) % 2.0) - 1.0))
    m = ln - c / 2.0
    if hn < 60.0:
        rp, gp, bp = c, x, 0.0
    elif hn < 120.0:
        rp, gp, bp = x, c, 0.0
    elif hn < 180.0:
        rp, gp, bp = 0.0, c, x
    elif hn < 240.0:
        rp, gp, bp = 0.0, x, c
    elif hn < 300.0:
        rp, gp, bp = x, 0.0, c
    else:
        rp, gp, bp = c, 0.0, x
    return (round_u8((rp + m) * 255.0), round_u8((gp + m) * 255.0), round_u8((bp + m) * 255.0))


def derive_veed_palette(accent_rgb: tuple[int, int, int] | list[int] | str) -> dict[str, Any]:
    r, g, b = hex_to_rgb(accent_rgb)
    primary = (r, g, b)
    tint_light = (
        round_u8(r + (255 - r) * 0.48),
        round_u8(g + (255 - g) * 0.48),
        round_u8(b + (255 - b) * 0.48),
    )
    glow = (
        round_u8(r + (255 - r) * 0.25),
        round_u8(g + (255 - g) * 0.25),
        round_u8(b + (255 - b) * 0.25),
    )
    h, s, l = rgb_to_hsl(r, g, b)
    if s < 0.08:
        complement = hsl_to_rgb(0.0, 0.0, 0.28 if l > 0.5 else 0.78)
        triad_a = hsl_to_rgb(0.0, 0.0, clamp(l + (-0.22 if l > 0.5 else 0.28), 0.18, 0.88))
        triad_b = hsl_to_rgb(0.0, 0.0, clamp(l + (-0.38 if l > 0.5 else 0.45), 0.22, 0.92))
        triad_c = hsl_to_rgb(0.0, 0.0, clamp(l + (-0.12 if l > 0.5 else 0.60), 0.30, 0.95))
    else:
        eff_s = clamp(s, 0.65, 1.0)
        eff_l = clamp(l, 0.36, 0.68)
        complement = hsl_to_rgb((h + 180.0) % 360.0, eff_s, eff_l)
        triad_a = hsl_to_rgb((h + 120.0) % 360.0, eff_s, eff_l)
        triad_b = hsl_to_rgb((h + 240.0) % 360.0, eff_s, eff_l)
        triad_c = hsl_to_rgb((h + 30.0) % 360.0, eff_s, min(0.78, eff_l + 0.10))

    stops = {
        "primary": primary,
        "tintLight": tint_light,
        "complement": complement,
        "triadA": triad_a,
        "triadB": triad_b,
        "triadC": triad_c,
        "glow": glow,
    }
    return {
        **stops,
        "hex": {key: rgb_to_hex(val) for key, val in stops.items()},
    }


def soft_knee_compress(val: float | np.ndarray, knee: float = 0.75, bounce: float = 1.0) -> float | np.ndarray:
    denom = 0.35 + 0.25 * max(0.5, float(bounce))
    if isinstance(val, np.ndarray):
        arr = np.asarray(val, dtype=np.float64)
        excess = np.maximum(0.0, arr - knee)
        compressed = np.where(arr > knee, knee + (1.0 - knee) * np.tanh(excess / denom), arr)
        return np.clip(compressed, 0.0, 1.0)
    x = float(val)
    if x <= 0.0:
        return 0.0
    if x <= knee:
        return x
    return min(1.0, knee + (1.0 - knee) * math.tanh((x - knee) / denom))


def smooth_factor(base_factor: float, fps: float = 30.0) -> float:
    safe_fps = max(1.0, float(fps))
    f = clamp(float(base_factor), 0.0, 1.0)
    return 1.0 - (f ** (30.0 / safe_fps))


def smooth_step(prev: float, target: float, attack: float = 0.03, decay: float = 0.62, fps: float = 30.0) -> float:
    coeff = smooth_factor(attack if target > prev else decay, fps)
    nxt = prev + (target - prev) * coeff
    return 0.0 if nxt < 0.0005 else nxt


def frame_phase(frame_index: int | float, fps: float = 30.0, speed: float = 1.0) -> float:
    t = max(0.0, float(frame_index)) / max(1.0, float(fps))
    two_pi = 2.0 * math.pi
    return ((t * float(speed) * two_pi) % two_pi + two_pi) % two_pi


def inclusive_rect(x: float, y: float, w: float, h: float) -> tuple[int, int, int, int]:
    ix = round_half_up(x)
    iy = round_half_up(y)
    iw = max(1, round_half_up(w))
    ih = max(1, round_half_up(h))
    return (ix, iy, ix + iw - 1, iy + ih - 1)


def create_veed_buffers() -> dict[str, Any]:
    return {
        "smoothed": np.zeros(96, dtype=np.float32),
        "peaks": np.zeros(96, dtype=np.float32),
        "history": [],
        "phase": 0.0,
    }


def push_ring_buffer(history: list[Any], item: Any, max_len: int = 8) -> list[Any]:
    history.append(item)
    if len(history) > max_len:
        del history[:-max_len]
    return history


def _compute_fallback_bars(values48: Any, count: int, kick_pulse: float, bounce: float,
                           sensitivity: float, fps: float, buffers: dict[str, Any],
                           style_idx: int) -> list[float]:
    smoothed = buffers.get("smoothed")
    if smoothed is None or len(smoothed) < 96:
        smoothed = np.zeros(96, dtype=np.float32)
        buffers["smoothed"] = smoothed
    out: list[float] = []
    attack_c = smooth_factor(0.03, fps)
    decay_c = smooth_factor(0.62, fps)
    for i in range(count):
        pos = i / max(1, count - 1)
        band_idx = min(47, round_half_up((pos ** 1.25) * 47.0))
        raw = clamp(float(values48[band_idx]) * sensitivity, 0.0, 1.0)
        kick_curve = math.exp(-2.5 * pos)
        perceptual = raw ** 0.95
        beat_mult = 0.56 + kick_pulse * (0.42 * kick_curve + 0.12) * bounce
        transient_kick = kick_pulse * (0.16 * kick_curve * bounce)
        val = perceptual * beat_mult + transient_kick + 0.04 * style_idx * 0.05 * raw
        target = float(soft_knee_compress(val, 0.75, bounce))
        prev = float(smoothed[i])
        coeff = attack_c if target > prev else decay_c
        nxt = prev + (target - prev) * coeff
        if nxt < 0.0005:
            nxt = 0.0
        smoothed[i] = nxt
        out.append(nxt)
    return out


def render_veed_fallback(img: Any, draw: Any, style_id: str, frame_state: dict[str, Any]) -> None:
    """Deterministic fallback renderer producing distinct audio-reactive geometry per style."""
    norm = normalize_beat_style(style_id)
    if norm not in VEED_STYLE_IDS:
        norm = "veed_formation_thin_aligned"
    idx = VEED_STYLE_IDS.index(norm)
    meta = STYLE_REGISTRY[norm]

    hud_w = int(frame_state.get("width") or img.width)
    hud_h = int(frame_state.get("height") or img.height)
    values48 = frame_state.get("values48")
    if values48 is None:
        values48 = np.zeros(48, dtype=np.float32)
    kick_pulse = float(frame_state.get("kick_pulse", frame_state.get("kickPulse", 0.0)))
    rms = float(frame_state.get("rms", 0.0))
    bounce = float(frame_state.get("bounce", 1.0))
    sensitivity = float(frame_state.get("sensitivity", 1.0))
    fps = float(frame_state.get("fps", 30.0))
    frame_index = int(frame_state.get("frame_index", frame_state.get("frameIndex", 0)))
    palette = frame_state.get("palette") or derive_veed_palette((57, 255, 20))
    buffers = frame_state.get("buffers")
    if buffers is None:
        buffers = create_veed_buffers()

    primary = palette["primary"]
    tint_light = palette["tintLight"]
    complement = palette["complement"]
    triad_c = palette["triadC"]

    if meta["is_circular"]:
        cx = hud_w / 2.0
        cy = hud_h / 2.0
        min_side = float(min(hud_w, hud_h))
        if norm == "veed_formation_circle":
            count = 48
            bars = _compute_fallback_bars(values48, count, kick_pulse, bounce, sensitivity, fps, buffers, idx)
            inner_r = min_side * 0.20
            max_span = min_side * 0.20
            line_w = max(2, round_half_up(min_side * 0.012))
            for i in range(count):
                angle = (i / count) * 2.0 * math.pi - math.pi / 2.0
                ext = max(3.0, bars[i] * max_span)
                r0 = inner_r
                r1 = min(min_side * 0.44, inner_r + ext)
                x0 = cx + math.cos(angle) * r0
                y0 = cy + math.sin(angle) * r0
                x1 = cx + math.cos(angle) * r1
                y1 = cy + math.sin(angle) * r1
                color = primary if (i % 2 == 0) else tint_light
                draw.line((x0, y0, x1, y1), fill=(*color, 240), width=line_w)
        else:
            # veed_ripple_wave
            bars = _compute_fallback_bars(values48, 48, kick_pulse, bounce, sensitivity, fps, buffers, idx)
            phase = frame_phase(frame_index, fps, 1.2)
            ring_colors = (complement, triad_c, tint_light, primary)
            line_w = max(2, round_half_up(min_side * 0.008))
            for ring in range(4):
                base_r = min_side * (0.15 + ring * 0.065)
                amp = min_side * (0.012 + 0.03 * (rms + kick_pulse * 0.5))
                pts = []
                steps = 48
                for s_i in range(steps + 1):
                    ang = (s_i / steps) * 2.0 * math.pi
                    band = bars[s_i % 48]
                    r = min(min_side * 0.44, base_r + math.sin(ang * (3 + ring) + phase + ring) * amp * (0.4 + band))
                    pts.append((cx + math.cos(ang) * r, cy + math.sin(ang) * r))
                draw.line(pts, fill=(*ring_colors[ring], 220), width=line_w)
        return

    scale_h = hud_h / 432.0
    scale_w = hud_w / 1920.0
    pad_y = max(4, round_half_up(8.0 * scale_h))
    pad_x = max(4, round_half_up(8.0 * scale_w))

    if meta["family"] == "bar":
        bar_counts = {
            "veed_formation": 48,
            "veed_formation_circle": 48,
            "veed_formation_thin_aligned": 96,
            "veed_frequency_lines": 64,
            "veed_formation_rounded": 36,
            "veed_formation_aligned": 56,
            "veed_formation_thin": 72,
            "veed_static": 40,
        }
        count = bar_counts.get(norm, 48)
        bars = _compute_fallback_bars(values48, count, kick_pulse, bounce, sensitivity, fps, buffers, idx)
        usable_w = max(16.0, float(hud_w - 2 * pad_x))
        step = usable_w / count
        bar_w = max(2, round_half_up(step * (0.72 if norm == "veed_static" else 0.55)))
        max_bar_h = min(float(hud_h - 2 * pad_y), hud_h * 0.40)
        aligned_bottom = norm in ("veed_formation_thin_aligned", "veed_formation_aligned")
        baseline = hud_h - pad_y
        center_y = hud_h * 0.55

        for i in range(count):
            ext = max(4.0, bars[i] * max_bar_h)
            x = pad_x + i * step + (step - bar_w) / 2.0
            if aligned_bottom:
                top = max(float(pad_y), baseline - ext)
                h_px = max(2.0, baseline - top)
            else:
                top = max(float(pad_y), center_y - ext / 2.0)
                bottom = min(float(baseline), top + ext)
                h_px = max(2.0, bottom - top)
            color = primary if (i % 3 != 0) else tint_light
            box = inclusive_rect(x, top, bar_w, h_px)
            if norm in ("veed_formation", "veed_formation_rounded"):
                rad = max(1, min(bar_w // 2, round_half_up(h_px / 2.0)))
                draw.rounded_rectangle(box, radius=rad, fill=(*color, 240))
            else:
                draw.rectangle(box, fill=(*color, 240))
        return

    # Strip wave styles
    bars = _compute_fallback_bars(values48, 48, kick_pulse, bounce, sensitivity, fps, buffers, idx)
    phase = frame_phase(frame_index, fps, 1.0 + idx * 0.12)
    usable_w = max(16.0, float(hud_w - 2 * pad_x))
    center_y = hud_h * 0.55
    max_amp = min(hud_h * 0.32, (hud_h - 2 * pad_y) * 0.45)
    line_w = max(2, round_half_up(3.0 * scale_h))

    pts1 = []
    pts2 = []
    for i in range(48):
        t = i / 47.0
        px = pad_x + t * usable_w
        env = math.sin(t * math.pi)
        amp = max(3.0, bars[i] * max_amp * (0.4 + 0.6 * env))
        y1 = clamp(center_y - math.sin(t * 6.0 + phase + idx * 0.4) * amp, float(pad_y), float(hud_h - pad_y))
        y2 = clamp(center_y + math.cos(t * 5.0 - phase + idx * 0.3) * amp * 0.75, float(pad_y), float(hud_h - pad_y))
        pts1.append((px, y1))
        pts2.append((px, y2))
    draw.line(pts1, fill=(*primary, 240), width=line_w)
    draw.line(pts2, fill=(*tint_light, 200), width=max(1, line_w - 1))


render_veed_style = render_veed_fallback
