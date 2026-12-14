"""8 VEED.io Bar and Radial Bar Sound Wave styles for MP4 export (M2)."""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Any

import numpy as np

from veed_styles_core import (
    VEED_BAR_STYLE_IDS,
    clamp,
    create_veed_buffers,
    derive_veed_palette,
    inclusive_rect,
    normalize_beat_style,
    rgba_tuple,
    round_half_up,
    smooth_factor,
    soft_knee_compress,
)


def _ensure_style_smoothed(buffers: dict[str, Any], style_id: str, count: int) -> np.ndarray:
    by_style = buffers.get("by_style")
    if not isinstance(by_style, dict):
        by_style = {}
        buffers["by_style"] = by_style
    arr = by_style.get(style_id)
    if arr is None or len(arr) < count:
        arr = np.zeros(max(96, count), dtype=np.float32)
        by_style[style_id] = arr
    return arr


def _sync_tail_buffer(buffers: dict[str, Any], active_arr: np.ndarray, count: int) -> None:
    smoothed = buffers.get("smoothed")
    if smoothed is None or len(smoothed) < 96:
        smoothed = np.zeros(96, dtype=np.float32)
        buffers["smoothed"] = smoothed
    n = min(96, count, len(active_arr))
    smoothed[:n] = active_arr[:n]
    if n < 96:
        smoothed[n:] = 0.0


@lru_cache(maxsize=8)
def _aligned_bands(count):
    positions = [i / max(1, count - 1) for i in range(count)]
    return (np.array([round_half_up((p ** 1.22) * 47) for p in positions]),
            np.array([math.exp(-2.2 * p) for p in positions]))


def compute_bar_amplitudes(
    values48: Any,
    count: int,
    kick_pulse: float,
    rms: float,
    bounce: float,
    sensitivity: float,
    fps: float,
    buffers: dict[str, Any],
    style_id: str,
    gamma: float = 0.95,
    mirror_freq: bool = False,
) -> list[float]:
    arr = _ensure_style_smoothed(buffers, style_id, count)
    attack_c = smooth_factor(0.03, fps)
    decay_c = smooth_factor(0.60, fps)
    max_v = float(np.max(values48)) if len(values48) else 0.0
    is_silent = (rms < 0.002) and (max_v < 0.002) and (kick_pulse < 0.002)

    if style_id in {"veed_formation_aligned", "veed_formation_thin_aligned"} and not mirror_freq:
        # Keep intermediate arithmetic in float64, just like the scalar path.
        indices, kicks = _aligned_bands(count)
        raw = np.clip(np.asarray(values48, dtype=np.float64)[indices] * sensitivity, 0, 1)
        energy = min(.35, rms * 1.35 * sensitivity)
        mult = .56 + kick_pulse * (.42 * kicks + .12) * bounce
        val = (raw ** gamma + energy * .45) * mult + kick_pulse * (.16 * kicks * bounce)
        target = 0. if is_silent else soft_knee_compress(val, .75, bounce)
        previous = arr[:count].astype(np.float64)
        current = previous + (target - previous) * np.where(target > previous, attack_c, decay_c)
        current[current < .0005] = 0
        arr[:count] = current
        _sync_tail_buffer(buffers, arr, count)
        return current.tolist()

    out: list[float] = []
    half = max(1, (count - 1) / 2.0)
    for i in range(count):
        if mirror_freq:
            pos = abs(i - half) / half
        else:
            pos = i / max(1, count - 1)
        band_idx = min(47, round_half_up((pos ** 1.22) * 47.0))
        if is_silent:
            target = 0.0
        else:
            raw = clamp(float(values48[band_idx]) * sensitivity, 0.0, 1.0)
            kick_curve = math.exp(-2.2 * pos)
            perceptual = raw ** gamma
            beat_mult = 0.56 + kick_pulse * (0.42 * kick_curve + 0.12) * bounce
            transient_kick = kick_pulse * (0.16 * kick_curve * bounce)
            base_energy = min(0.35, rms * 1.35 * sensitivity)
            val = (perceptual + base_energy * 0.45) * beat_mult + transient_kick
            target = float(soft_knee_compress(val, 0.75, bounce))
        prev = float(arr[i])
        coeff = attack_c if target > prev else decay_c
        nxt = prev + (target - prev) * coeff
        if nxt < 0.0005:
            nxt = 0.0
        arr[i] = nxt
        out.append(nxt)

    _sync_tail_buffer(buffers, arr, count)
    return out


@lru_cache(maxsize=1024)
def _envelope_for_bar_style(style_id: str, u: float, i: int) -> float:
    if style_id == "veed_formation":
        # #01 (R1C1): Twin-lobe symmetric green bar profile with center valley
        lobe1 = math.exp(-(((u - 0.23) / 0.13) ** 2))
        lobe2 = 0.88 * math.exp(-(((u - 0.79) / 0.13) ** 2))
        mid_ripple = 0.28 * (0.5 + 0.5 * math.sin(u * math.pi * 6.0)) * math.sin(u * math.pi)
        return clamp(0.18 + 0.82 * (lobe1 + lobe2 + mid_ripple), 0.16, 1.0)

    if style_id == "veed_formation_thin_aligned":
        # #05 (R3C1): 96 bottom-aligned thin bars with multi-peak bass-to-treble EQ contour
        p1 = 0.96 * math.exp(-(((u - 0.14) / 0.14) ** 2))
        p2 = 0.84 * math.exp(-(((u - 0.38) / 0.11) ** 2))
        p3 = 0.62 * math.exp(-(((u - 0.68) / 0.12) ** 2))
        p4 = 0.74 * math.exp(-(((u - 0.89) / 0.10) ** 2))
        fine = 0.82 + 0.18 * math.sin(i * 1.35)
        return clamp((0.12 + 0.88 * max(p1, p2, p3, p4)) * fine, 0.10, 1.0)

    if style_id == "veed_frequency_lines":
        # #06 (R3C2): Sharp 90-degree rectangular bars with spiky 4-burst comb profile
        b1 = 0.82 * math.exp(-(((u - 0.09) / 0.08) ** 2))
        b2 = 1.00 * math.exp(-(((u - 0.33) / 0.09) ** 2))
        b3 = 0.72 * math.exp(-(((u - 0.63) / 0.08) ** 2))
        b4 = 0.88 * math.exp(-(((u - 0.86) / 0.08) ** 2))
        comb = 0.55 + 0.45 * abs(math.cos(i * 1.15))
        return clamp((0.10 + 0.90 * max(b1, b2, b3, b4)) * comb, 0.08, 1.0)

    if style_id == "veed_formation_rounded":
        # #07 (R4C1): Thicker full-capsule pill bars with 4 rounded wave packets
        c1 = 0.92 * math.exp(-(((u - 0.16) / 0.09) ** 2))
        c2 = 0.58 * math.exp(-(((u - 0.38) / 0.08) ** 2))
        c3 = 0.98 * math.exp(-(((u - 0.64) / 0.11) ** 2))
        c4 = 0.78 * math.exp(-(((u - 0.89) / 0.09) ** 2))
        return clamp(0.16 + 0.84 * max(c1, c2, c3, c4), 0.15, 1.0)

    if style_id == "veed_formation_aligned":
        # #09 (R5C1): Medium-thick bottom-aligned green bars with 3 distinct peaks
        a1 = 0.86 * math.exp(-(((u - 0.12) / 0.08) ** 2))
        a2 = 0.56 * math.exp(-(((u - 0.32) / 0.07) ** 2))
        a3 = 1.00 * math.exp(-(((u - 0.63) / 0.10) ** 2))
        a4 = 0.64 * math.exp(-(((u - 0.90) / 0.09) ** 2))
        tooth = 0.75 + 0.25 * math.cos(i * 1.4)
        return clamp((0.12 + 0.88 * max(a1, a2, a3, a4)) * tooth, 0.10, 1.0)

    if style_id == "veed_formation_thin":
        # #10 (R5C2): Center-mirrored thin hairline bars with airy spacing and quiet gap at u=0.66
        t1 = 0.94 * math.exp(-(((u - 0.16) / 0.11) ** 2))
        t2 = 0.88 * math.exp(-(((u - 0.46) / 0.11) ** 2))
        t3 = 0.90 * math.exp(-(((u - 0.86) / 0.11) ** 2))
        spire = 0.65 + 0.35 * abs(math.sin(i * 1.25))
        return clamp((0.08 + 0.92 * max(t1, t2, t3)) * spire, 0.07, 1.0)

    if style_id == "veed_static":
        # #15 (R8C1): Packed zero-gap stepped block silhouette with 4 lobes
        s1 = 0.95 * math.exp(-(((u - 0.22) / 0.14) ** 2))
        s2 = 0.86 * math.exp(-(((u - 0.50) / 0.11) ** 2))
        s3 = 0.90 * math.exp(-(((u - 0.74) / 0.12) ** 2))
        s4 = 0.62 * math.exp(-(((u - 0.94) / 0.09) ** 2))
        return clamp(0.32 + 0.68 * max(s1, s2, s3, s4), 0.30, 1.0)

    return 0.5 + 0.5 * math.sin(u * math.pi)


def _draw_capsule_bar(draw: Any, x: int, top: int, bar_w: int, h_px: int, radius: int, fill_rgba: tuple[int, int, int, int]) -> None:
    box = (x, top, x + bar_w - 1, top + h_px - 1)
    if radius <= 0 or bar_w <= 2 or h_px <= 2:
        draw.rectangle(box, fill=fill_rgba)
        return
    r = max(1, min(radius, bar_w // 2, h_px // 2))
    draw.rounded_rectangle(box, radius=r, fill=fill_rgba)


@lru_cache(maxsize=16)
def _thin_columns(pad_x, step, count, duty):
    """Only the top of each bottom-aligned column changes during playback."""
    width = max(2, min(round_half_up(step * duty), round_half_up(step * .44)))
    columns = []
    for i in range(count):
        left = round_half_up(pad_x + i * step + (step - width) / 2.)
        envelope = _envelope_for_bar_style("veed_formation_thin_aligned", i / (count - 1), i)
        columns.append((left, left + width - 1, envelope))
    return tuple(columns)


def render_veed_bar_style(img: Any, draw: Any, style_id: str, frame_state: dict[str, Any]) -> None:
    """Render any of the 8 VEED bar / radial bar styles into `img` / `draw`."""
    norm = normalize_beat_style(style_id)
    if norm not in VEED_BAR_STYLE_IDS:
        norm = "veed_formation"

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
    palette = frame_state.get("palette") or derive_veed_palette(frame_state.get("accent") or (57, 255, 20))
    buffers = frame_state.get("buffers")
    if buffers is None:
        buffers = create_veed_buffers()

    primary = palette["primary"]
    tint_light = palette["tintLight"]

    # #03 (R2C1): Circular radial bar style
    if norm == "veed_formation_circle":
        cx = hud_w / 2.0
        cy = hud_h / 2.0
        min_side = float(min(hud_w, hud_h))
        spoke_count = 64
        raw_bars = compute_bar_amplitudes(
            values48, 16, kick_pulse, rms, bounce, sensitivity, fps, buffers, norm, gamma=0.92, mirror_freq=False
        )
        base_r = min_side * 0.305
        max_span = min_side * 0.135
        min_span = min_side * 0.022
        half_thick = max(1, round_half_up(min_side * 0.0042))
        fill_main = rgba_tuple(primary, 0.95)
        fill_tip = rgba_tuple(tint_light, 0.90)

        for i in range(spoke_count):
            q_i = i % 16
            band_i = q_i if q_i < 8 else (15 - q_i)
            angle = (i / spoke_count) * 2.0 * math.pi - math.pi / 2.0
            lobe = 0.35 + 0.65 * (0.5 + 0.5 * math.cos(angle * 4.0 - 0.35))
            amp = raw_bars[band_i] * lobe
            span = min_span + amp * max_span
            r0 = max(min_side * 0.215, base_r - span * 0.40)
            r1 = min(min_side * 0.445, base_r + span * 0.60)
            length = max(1.0, r1 - r0)
            steps = max(2, round_half_up(length / 1.5))
            cos_a = math.cos(angle)
            sin_a = math.sin(angle)
            for s_idx in range(steps + 1):
                t = s_idx / steps
                r = r0 + t * length
                px = round_half_up(cx + cos_a * r)
                py = round_half_up(cy + sin_a * r)
                c_rgba = fill_tip if (t > 0.82 and amp > 0.25) else fill_main
                draw.rectangle((px - half_thick, py - half_thick, px + half_thick, py + half_thick), fill=c_rgba)
        return

    # Horizontal strip bar styles
    cfg = {
        "veed_formation": {"count": 52, "pad_x": 0.08, "duty": 0.54, "aligned": False, "round_mode": "subtle", "gamma": 0.92},
        "veed_formation_thin_aligned": {"count": 96, "pad_x": 0.06, "duty": 0.38, "aligned": True, "round_mode": "none", "gamma": 0.95},
        "veed_frequency_lines": {"count": 60, "pad_x": 0.07, "duty": 0.50, "aligned": False, "round_mode": "none", "gamma": 1.15},
        "veed_formation_rounded": {"count": 38, "pad_x": 0.09, "duty": 0.62, "aligned": False, "round_mode": "pill", "gamma": 0.90},
        "veed_formation_aligned": {"count": 44, "pad_x": 0.08, "duty": 0.62, "aligned": True, "round_mode": "none", "gamma": 0.95},
        "veed_formation_thin": {"count": 84, "pad_x": 0.06, "duty": 0.36, "aligned": False, "round_mode": "none", "gamma": 1.05},
        "veed_static": {"count": 36, "pad_x": 0.10, "duty": 1.00, "aligned": False, "round_mode": "none", "gamma": 0.88},
    }[norm]

    count = int(cfg["count"])
    bars = compute_bar_amplitudes(
        values48,
        count,
        kick_pulse,
        rms,
        bounce,
        sensitivity,
        fps,
        buffers,
        norm,
        gamma=float(cfg["gamma"]),
        mirror_freq=(norm in ("veed_formation", "veed_static")),
    )

    pad_x = round_half_up(hud_w * float(cfg["pad_x"]))
    usable_w = max(32.0, float(hud_w - 2 * pad_x))
    step = usable_w / count
    center_y = round_half_up(hud_h * 0.54)
    baseline = round_half_up(hud_h * 0.92)
    min_top_pad = max(6, round_half_up(hud_h * 0.08))
    max_bot_pad = min(hud_h - 4, round_half_up(hud_h * 0.95))

    fill_primary = rgba_tuple(primary, 0.95)
    fill_tint = rgba_tuple(tint_light, 0.92)
    if img.mode == "L" and norm in {"veed_formation_thin_aligned", "veed_formation_aligned"}:
        # Exact primary@95% is stored in the transport palette; no quantization.
        fill_primary = 1
        if norm == "veed_formation_thin_aligned":
            minimum = max(6, round_half_up(hud_h * .038))
            span = min(baseline - min_top_pad, round_half_up(hud_h * .39)) - minimum
            columns = _thin_columns(pad_x, step, count, cfg["duty"])
            for level, (left, right, envelope) in zip(bars, columns):
                height = max(minimum, round_half_up(minimum + level * envelope * span))
                draw.rectangle((left, max(min_top_pad, baseline - height), right, baseline - 1), fill=1)
            return

    for i in range(count):
        u = i / max(1, count - 1)
        env = _envelope_for_bar_style(norm, u, i)
        amp = bars[i] * env

        if norm == "veed_static":
            x0 = round_half_up(pad_x + i * step)
            x1 = round_half_up(pad_x + (i + 1) * step)
            bar_w = max(2, x1 - x0)
            ix = x0
        else:
            bar_w = max(2, round_half_up(step * float(cfg["duty"])))
            if norm == "veed_formation_rounded":
                bar_w = max(5, bar_w)
            elif norm in ("veed_formation_thin", "veed_formation_thin_aligned"):
                bar_w = max(2, min(bar_w, round_half_up(step * 0.44)))
            ix = round_half_up(pad_x + i * step + (step - bar_w) / 2.0)

        if cfg["aligned"]:
            min_h = max(6, round_half_up(hud_h * 0.038))
            max_h = min(float(baseline - min_top_pad), float(round_half_up(hud_h * 0.39)))
            h_px = max(min_h, round_half_up(min_h + amp * (max_h - min_h)))
            top = max(min_top_pad, baseline - h_px)
            actual_h = max(2, baseline - top)
            draw.rectangle((ix, top, ix + bar_w - 1, baseline - 1), fill=fill_primary)
        else:
            max_half = min(center_y - min_top_pad, max_bot_pad - center_y, round_half_up(hud_h * 0.195))
            min_half = max(2, round_half_up(hud_h * (0.032 if norm == "veed_static" else 0.014)))
            if norm == "veed_formation_rounded":
                min_half = max(bar_w // 2, min_half)
            raw_half = min_half + amp * max(2.0, float(max_half - min_half))
            if norm == "veed_static":
                q_step = max(2, round_half_up(hud_h * 0.018))
                half_h = max(min_half, min(max_half, round_half_up(raw_half / q_step) * q_step))
            else:
                half_h = max(min_half, min(max_half, round_half_up(raw_half)))

            top = center_y - half_h
            h_px = 2 * half_h
            color_rgba = fill_tint if (norm == "veed_formation_thin" and i % 5 == 2) else fill_primary
            if cfg["round_mode"] == "pill":
                _draw_capsule_bar(draw, ix, top, bar_w, h_px, bar_w // 2, color_rgba)
            elif cfg["round_mode"] == "subtle":
                _draw_capsule_bar(draw, ix, top, bar_w, h_px, max(1, bar_w // 4), color_rgba)
            else:
                draw.rectangle((ix, top, ix + bar_w - 1, top + h_px - 1), fill=color_rgba)
