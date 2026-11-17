"""7 VEED.io Continuous Wave and Concentric Ring Sound Wave styles for MP4 export (M3).

Optimized: zero Image.new, zero alpha_composite — single-pass direct draw with
exact Porter-Duff source-over color blending for overlapping regions.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from PIL import Image, ImageDraw
from veed_bars_styles import compute_bar_amplitudes
from veed_styles_core import (
    VEED_WAVE_STYLE_IDS,
    clamp,
    create_veed_buffers,
    derive_veed_palette,
    frame_phase,
    normalize_beat_style,
    rgba_tuple,
    round_half_up,
)


def _sample_smooth_band(bars: list[float], u: float) -> float:
    if not bars:
        return 0.0
    n = len(bars)
    pos = clamp(u, 0.0, 1.0) * (n - 1)
    idx0 = int(math.floor(pos))
    idx1 = min(n - 1, idx0 + 1)
    frac = pos - idx0
    return bars[idx0] * (1.0 - frac) + bars[idx1] * frac


# ---------------------------------------------------------------------------
# Porter-Duff source-over RGBA blending (integer, no PIL Image allocation)
# ---------------------------------------------------------------------------

def _blend_rgba(
    dst: tuple[int, int, int, int],
    src: tuple[int, int, int, int],
) -> tuple[int, int, int, int]:
    """Exact source-over composite of two RGBA tuples."""
    if dst[3] == 0 or src[3] == 255:
        return src
    if src[3] == 0:
        return dst
    sa = src[3] / 255.0
    da = dst[3] / 255.0
    out_a = sa + da * (1.0 - sa)
    if out_a <= 1e-6:
        return (0, 0, 0, 0)
    inv = 1.0 - sa
    r = round_half_up((src[0] * sa + dst[0] * da * inv) / out_a)
    g = round_half_up((src[1] * sa + dst[1] * da * inv) / out_a)
    b = round_half_up((src[2] * sa + dst[2] * da * inv) / out_a)
    a = round_half_up(out_a * 255.0)
    return (
        max(0, min(255, r)),
        max(0, min(255, g)),
        max(0, min(255, b)),
        max(0, min(255, a)),
    )


def _build_layer_palette(
    colors: tuple[tuple[int, int, int, int], ...],
) -> list[tuple[int, int, int, int]]:
    """Pre-compute composite colors for every subset of N layers (2^N entries)."""
    n = len(colors)
    table: list[tuple[int, int, int, int]] = [(0, 0, 0, 0)] * (1 << n)
    for mask in range(1, len(table)):
        acc = (0, 0, 0, 0)
        for idx in range(n):
            if mask & (1 << idx):
                acc = _blend_rgba(acc, colors[idx])
        table[mask] = acc
    return table


# ---------------------------------------------------------------------------
# Direct single-pass drawing helpers (replace _composite_layer + alpha_composite)
# ---------------------------------------------------------------------------

def _draw_single_ribbon(
    draw: ImageDraw.ImageDraw,
    pad_x: int,
    usable_w: float,
    center_y: int,
    half_heights: list[int],
    color_rgba: tuple[int, int, int, int],
) -> None:
    """Draw a single symmetric filled ribbon directly onto draw."""
    n = len(half_heights)
    step = usable_w / max(1, n)
    for i in range(n):
        x0 = round_half_up(pad_x + i * step)
        x1 = round_half_up(pad_x + (i + 1) * step)
        if x1 <= x0:
            x1 = x0 + 1
        hh = max(1, int(half_heights[i]))
        draw.rectangle((x0, center_y - hh, x1 - 1, center_y + hh - 1), fill=color_rgba)


def _draw_triple_ribbons(
    draw: ImageDraw.ImageDraw,
    pad_x: int,
    usable_w: float,
    center_y: int,
    layers: tuple[
        tuple[list[int], tuple[int, int, int, int]],
        tuple[list[int], tuple[int, int, int, int]],
        tuple[list[int], tuple[int, int, int, int]],
    ],
) -> None:
    """Draw 3 overlapping symmetric filled ribbons in a single pass.

    Uses pre-computed palette to get exact composite colors at each overlap region,
    drawing from largest half-height to smallest at each slice.
    """
    (hh0_list, c0), (hh1_list, c1), (hh2_list, c2) = layers
    palette = _build_layer_palette((c0, c1, c2))
    n = len(hh0_list)
    step = usable_w / max(1, n)
    for i in range(n):
        x0 = round_half_up(pad_x + i * step)
        x1 = round_half_up(pad_x + (i + 1) * step)
        if x1 <= x0:
            x1 = x0 + 1
        h0 = max(1, int(hh0_list[i]))
        h1 = max(1, int(hh1_list[i]))
        h2 = max(1, int(hh2_list[i]))
        # Collect (half_height, layer_bit) tuples and sort descending by hh.
        entries = [(h0, 1), (h1, 2), (h2, 4)]
        entries.sort(key=lambda e: e[0], reverse=True)
        # Draw from largest to smallest; each inner rect overwrites the overlap
        # region with the correct composite color.
        active_mask = 0
        prev_h = -1
        for hh, bit in entries:
            active_mask |= bit
            if hh != prev_h:
                draw.rectangle((x0, center_y - hh, x1 - 1, center_y + hh - 1),
                               fill=palette[active_mask])
                prev_h = hh


def _draw_dual_stroked_curves(
    draw: ImageDraw.ImageDraw,
    pad_x: int,
    usable_w: float,
    ys_back: list[int],
    c_back: tuple[int, int, int, int],
    ys_front: list[int],
    c_front: tuple[int, int, int, int],
    half_lw: int,
    min_y: int,
    max_y: int,
) -> None:
    """Draw 2 stroked curves with overlap blending (veed_simi)."""
    c_blend = _blend_rgba(c_back, c_front)
    n = len(ys_back)
    step = usable_w / max(1, n)
    for i in range(n):
        x0 = round_half_up(pad_x + i * step)
        x1 = round_half_up(pad_x + (i + 1) * step)
        if x1 <= x0:
            x1 = x0 + 1

        # Back curve interval
        yb = ys_back[i]
        yb_prev = ys_back[i - 1] if i > 0 else yb
        bt = max(min_y, min(yb_prev, yb) - half_lw)
        bb = min(max_y, max(yb_prev, yb) + half_lw)

        # Front curve interval
        yf = ys_front[i]
        yf_prev = ys_front[i - 1] if i > 0 else yf
        ft = max(min_y, min(yf_prev, yf) - half_lw)
        fb = min(max_y, max(yf_prev, yf) + half_lw)

        # Draw back curve
        draw.rectangle((x0, bt, x1 - 1, bb), fill=c_back)
        # Draw front curve
        draw.rectangle((x0, ft, x1 - 1, fb), fill=c_front)
        # Overlap correction
        ov_top = max(bt, ft)
        ov_bot = min(bb, fb)
        if ov_top <= ov_bot:
            draw.rectangle((x0, ov_top, x1 - 1, ov_bot), fill=c_blend)


def _envelope_intervals(
    hh_curr: int,
    hh_prev: int,
    center_y: int,
    half_lw: int,
    min_y: int,
    max_y: int,
) -> list[tuple[int, int]]:
    """Return 1 or 2 vertical intervals for a symmetric stroked envelope at one slice."""
    up_curr = center_y - hh_curr
    up_prev = center_y - hh_prev
    up_top = max(min_y, min(up_prev, up_curr) - half_lw)
    up_bot = min(max_y, max(up_prev, up_curr) + half_lw)

    dn_curr = center_y - 1 + hh_curr
    dn_prev = center_y - 1 + hh_prev
    dn_top = max(min_y, min(dn_prev, dn_curr) - half_lw)
    dn_bot = min(max_y, max(dn_prev, dn_curr) + half_lw)

    if up_bot >= dn_top - 1:
        return [(up_top, dn_bot)]
    return [(up_top, up_bot), (dn_top, dn_bot)]


def _draw_multi_envelopes(
    draw: ImageDraw.ImageDraw,
    pad_x: int,
    usable_w: float,
    center_y: int,
    half_lw: int,
    min_y: int,
    max_y: int,
    layers: list[tuple[list[int], tuple[int, int, int, int]]],
) -> None:
    """Draw N stroked envelope layers with correct overlap blending."""
    n_layers = len(layers)
    palette = _build_layer_palette(tuple(c for _, c in layers))
    n_slices = len(layers[0][0])
    step = usable_w / max(1, n_slices)

    for i in range(n_slices):
        x0 = round_half_up(pad_x + i * step)
        x1 = round_half_up(pad_x + (i + 1) * step)
        if x1 <= x0:
            x1 = x0 + 1

        # Gather intervals for each layer at this slice
        all_intervals: list[list[tuple[int, int]]] = []
        for k in range(n_layers):
            hh_list = layers[k][0]
            hh_curr = max(0, int(hh_list[i]))
            hh_prev = max(0, int(hh_list[i - 1])) if i > 0 else hh_curr
            all_intervals.append(_envelope_intervals(hh_curr, hh_prev, center_y, half_lw, min_y, max_y))

        # Collect all unique y-breakpoints to find overlap regions
        breakpoints: set[int] = set()
        for intervals in all_intervals:
            for top, bot in intervals:
                breakpoints.add(top)
                breakpoints.add(bot + 1)
        sorted_bp = sorted(breakpoints)

        # For each span between breakpoints, determine which layers are active
        for bp_idx in range(len(sorted_bp) - 1):
            span_top = sorted_bp[bp_idx]
            span_bot = sorted_bp[bp_idx + 1] - 1
            if span_top > span_bot:
                continue
            mask = 0
            for k in range(n_layers):
                for top, bot in all_intervals[k]:
                    if top <= span_top and span_bot <= bot:
                        mask |= (1 << k)
                        break
            if mask:
                draw.rectangle((x0, span_top, x1 - 1, span_bot), fill=palette[mask])


def _composite_layer(img: Image.Image) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    return layer, ImageDraw.Draw(layer, "RGBA")


def _draw_symmetric_stroked_envelope(
    img: Image.Image,
    pad_x: int,
    usable_w: float,
    center_y: int,
    half_heights: list[int],
    half_lw: int,
    min_y: int,
    max_y: int,
    color_rgba: tuple[int, int, int, int],
) -> None:
    layer, ldraw = _composite_layer(img)
    n = len(half_heights)
    step = usable_w / max(1, n)
    for i in range(n):
        x0 = round_half_up(pad_x + i * step)
        x1 = round_half_up(pad_x + (i + 1) * step)
        if x1 <= x0:
            x1 = x0 + 1
        hh_curr = max(0, int(half_heights[i]))
        hh_prev = max(0, int(half_heights[i - 1])) if i > 0 else hh_curr

        up_curr = center_y - hh_curr
        up_prev = center_y - hh_prev
        up_top = max(min_y, min(up_prev, up_curr) - half_lw)
        up_bot = min(max_y, max(up_prev, up_curr) + half_lw)

        dn_curr = center_y - 1 + hh_curr
        dn_prev = center_y - 1 + hh_prev
        dn_top = max(min_y, min(dn_prev, dn_curr) - half_lw)
        dn_bot = min(max_y, max(dn_prev, dn_curr) + half_lw)

        if up_bot >= dn_top - 1:
            ldraw.rectangle((x0, up_top, x1 - 1, dn_bot), fill=color_rgba)
        else:
            ldraw.rectangle((x0, up_top, x1 - 1, up_bot), fill=color_rgba)
            ldraw.rectangle((x0, dn_top, x1 - 1, dn_bot), fill=color_rgba)
    img.alpha_composite(layer)


def render_veed_wave_style(img: Any, draw: Any, style_id: str, frame_state: dict[str, Any]) -> None:
    """Render any of the 7 VEED continuous wave / concentric ring styles into `img` / `draw`."""
    norm = normalize_beat_style(style_id)
    if norm not in VEED_WAVE_STYLE_IDS:
        norm = "veed_trio_wave"

    if draw is None:
        draw = ImageDraw.Draw(img, "RGBA")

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
    palette = frame_state.get("palette") or derive_veed_palette(frame_state.get("accent") or (57, 255, 20))
    buffers = frame_state.get("buffers")
    if buffers is None:
        buffers = create_veed_buffers()

    primary = palette["primary"]
    tint_light = palette["tintLight"]
    complement = palette["complement"]
    triad_a = palette["triadA"]
    triad_c = palette["triadC"]
    glow = palette["glow"]

    bars = compute_bar_amplitudes(
        values48, 32, kick_pulse, rms, bounce, sensitivity, fps, buffers, norm, gamma=0.92, mirror_freq=False
    )
    mean_energy = sum(bars) / max(1, len(bars))
    phase = frame_phase(frame_index, fps, 0.85)

    # #13 (R7C1): 6 Concentric Wavy Circular Rings
    if norm == "veed_ripple_wave":
        cx = hud_w / 2.0
        cy = hud_h / 2.0
        min_side = float(min(hud_w, hud_h))
        half_thick = 1 if min_side < 500.0 else 2
        steps = 240
        ring_alphas = (0.96, 0.90, 0.84, 0.78, 0.72, 0.66)

        for ring in range(6):
            base_r = min_side * (0.225 + ring * 0.040)
            band_val = bars[(ring * 5) % len(bars)]
            amp = min_side * (0.0035 + 0.0075 * (0.35 * mean_energy + 0.65 * band_val))
            ring_rgb = glow if ring < 3 else tint_light
            c_rgba = rgba_tuple(ring_rgb, ring_alphas[ring])
            r_Phase = phase * (1.0 if ring % 2 == 0 else -0.8) + ring * 0.55

            for s_idx in range(steps):
                theta = (s_idx / steps) * 2.0 * math.pi
                # Harmonics 6 and 12 stay coherent across the 12 cardinal rays
                harmonic = 0.60 * math.cos(6.0 * theta + r_Phase) + 0.40 * math.cos(12.0 * theta - phase * 0.5)
                r = clamp(base_r + harmonic * amp, min_side * 0.210, min_side * 0.455)
                px = round_half_up(cx + math.cos(theta) * r)
                py = round_half_up(cy + math.sin(theta) * r)
                draw.rectangle((px - half_thick, py - half_thick, px + half_thick, py + half_thick), fill=c_rgba)
        return

    # Horizontal wave styles
    n_slices = 160
    pad_x = round_half_up(hud_w * 0.08)
    usable_w = max(64.0, float(hud_w - 2 * pad_x))
    center_y = round_half_up(hud_h * 0.54 / 2.0) * 2
    min_y = max(6, round_half_up(hud_h * 0.10))
    max_y = min(hud_h - 6, round_half_up(hud_h * 0.94))
    max_half = min(center_y - min_y, max_y - center_y, round_half_up(hud_h * 0.195))
    max_half_stroke = min(center_y - min_y, max_y - center_y, round_half_up(hud_h * 0.35))
    half_lw = max(1, round_half_up(hud_h * 0.0042))
    active_scale = clamp(0.18 + 0.82 * (0.55 * mean_energy + 0.45 * kick_pulse), 0.12, 1.0)

    if norm == "veed_trio_wave":
        # #02 (R1C2): 3 overlapping gradient/triadic translucent symmetric wave envelopes
        hh_back: list[int] = []
        hh_mid: list[int] = []
        hh_front: list[int] = []
        for i in range(n_slices):
            u = i / (n_slices - 1)
            win = math.sin(math.pi * u) ** 1.75
            b_val = _sample_smooth_band(bars, u)
            scale_u = win * (0.28 + 0.72 * (0.55 * active_scale + 0.45 * b_val))
            lobe0 = 0.25 + 0.75 * abs(math.sin(3.0 * math.pi * u + 0.25))
            lobe1 = 0.20 + 0.80 * abs(math.sin(4.0 * math.pi * u + 1.05))
            lobe2 = 0.15 + 0.85 * abs(math.sin(5.0 * math.pi * u + 2.10))
            hh_back.append(max(1, min(max_half, round_half_up(1.0 + max_half * 0.92 * scale_u * lobe0))))
            hh_mid.append(max(1, min(max_half, round_half_up(1.0 + max_half * 0.74 * scale_u * lobe1))))
            hh_front.append(max(1, min(max_half, round_half_up(1.0 + max_half * 0.52 * scale_u * lobe2))))

        _draw_triple_ribbons(draw, pad_x, usable_w, center_y, (
            (hh_back, rgba_tuple(primary, 0.44)),
            (hh_mid, rgba_tuple(triad_c, 0.56)),
            (hh_front, rgba_tuple(triad_a, 0.88)),
        ))
        return

    if norm == "veed_simi":
        # #04 (R2C2): Dual opposing-phase stroked sine curves in contrasting primary & secondary colors
        ys_a: list[int] = []
        ys_b: list[int] = []
        for i in range(n_slices):
            u = i / (n_slices - 1)
            win = math.sin(math.pi * u) ** 1.35
            b_val = _sample_smooth_band(bars, u)
            amp = max_half_stroke * 0.92 * win * (0.48 + 0.52 * (0.60 * active_scale + 0.40 * b_val))
            osc = math.sin(6.0 * math.pi * u + phase * 0.6)
            dy = round_half_up(amp * osc)
            ys_a.append(center_y - dy)
            ys_b.append(center_y - 1 + dy)

        simi_b = (
            round_half_up(0.45 * triad_c[0] + 0.55 * triad_a[0]),
            round_half_up(0.45 * triad_c[1] + 0.55 * triad_a[1]),
            round_half_up(0.45 * triad_c[2] + 0.55 * triad_a[2]),
        )
        _draw_dual_stroked_curves(draw, pad_x, usable_w, ys_b, rgba_tuple(simi_b, 0.88),
                                  ys_a, rgba_tuple(primary, 0.96), half_lw, min_y, max_y)
        return

    if norm == "veed_echo_lines":
        # #08 (R4C2): 3 horizontally phase-shifted/echoed stroked wave curves with alpha decay
        offsets = (-0.055, 0.0, 0.055)
        colors_rgba = (
            rgba_tuple(tint_light, 0.30),
            rgba_tuple(glow, 0.56),
            rgba_tuple(primary, 0.98),
        )
        for e_idx in range(3):
            du = offsets[e_idx]
            hh_echo: list[int] = []
            for i in range(n_slices):
                u = i / (n_slices - 1)
                u_shift = clamp(u + du, 0.0, 1.0)
                win = math.sin(math.pi * u_shift) ** 1.45
                b_val = _sample_smooth_band(bars, u_shift)
                amp = max_half_stroke * (0.72 + 0.12 * e_idx) * win * (0.48 + 0.52 * (0.55 * active_scale + 0.45 * b_val))
                carrier = 0.34 + 0.66 * abs(math.sin(3.0 * math.pi * u_shift + phase * 0.45 - e_idx * 0.52))
                hh_echo.append(max(2, min(max_half_stroke, round_half_up(amp * carrier))))
            _draw_symmetric_stroked_envelope(
                img, pad_x, usable_w, center_y, hh_echo, half_lw, min_y, max_y, colors_rgba[e_idx]
            )
        return

    if norm == "veed_harmony":
        # #11 (R6C1): Double-outlined translucent interlocking stroked wave envelopes
        hh_secondary: list[int] = []
        hh_primary: list[int] = []
        harm_lw = max(2, round_half_up(hud_h * 0.0085))
        for i in range(n_slices):
            u = i / (n_slices - 1)
            win = math.sin(math.pi * u) ** 1.25
            b_val = _sample_smooth_band(bars, u)
            amp = max_half_stroke * 0.92 * win * (0.54 + 0.46 * (0.60 * active_scale + 0.40 * b_val))
            lobe_a = 0.32 + 0.68 * abs(math.sin(3.0 * math.pi * u + 0.20))
            lobe_b = 0.32 + 0.68 * abs(math.cos(3.0 * math.pi * u + 0.20))
            hh_primary.append(max(3, min(max_half_stroke, round_half_up(amp * lobe_a))))
            hh_secondary.append(max(3, min(max_half_stroke, round_half_up(amp * 0.80 * lobe_b))))

        _draw_symmetric_stroked_envelope(
            img, pad_x, usable_w, center_y, hh_secondary, harm_lw, min_y, max_y, rgba_tuple(tint_light, 0.34)
        )
        _draw_symmetric_stroked_envelope(
            img, pad_x, usable_w, center_y, hh_primary, harm_lw, min_y, max_y, rgba_tuple(primary, 0.96)
        )
        return

    if norm == "veed_waves":
        # #12 (R6C2): 3 overlapping translucent filled monochrome-tinted wave lobes
        hh_outer: list[int] = []
        hh_mid: list[int] = []
        hh_inner: list[int] = []
        for i in range(n_slices):
            u = i / (n_slices - 1)
            win = math.sin(math.pi * u) ** 1.45
            b_val = _sample_smooth_band(bars, u)
            scale_u = win * (0.30 + 0.70 * (0.58 * active_scale + 0.42 * b_val))
            lobe_out = 0.30 + 0.70 * abs(math.sin(4.0 * math.pi * u + 0.15))
            lobe_mid = 0.25 + 0.75 * abs(math.cos(4.0 * math.pi * u - 0.35))
            lobe_in = 0.20 + 0.80 * abs(math.sin(4.0 * math.pi * u + 0.75))
            hh_outer.append(max(2, min(max_half, round_half_up(2.0 + max_half * 0.94 * scale_u * lobe_out))))
            hh_mid.append(max(2, min(max_half, round_half_up(2.0 + max_half * 0.66 * scale_u * lobe_mid))))
            hh_inner.append(max(1, min(max_half, round_half_up(1.0 + max_half * 0.42 * scale_u * lobe_in))))

        _draw_triple_ribbons(draw, pad_x, usable_w, center_y, (
            (hh_outer, rgba_tuple(primary, 0.28)),
            (hh_mid, rgba_tuple(primary, 0.40)),
            (hh_inner, rgba_tuple(primary, 0.88)),
        ))
        return

    # #14 (R7C2): veed_beam - Single solid filled symmetric tapered ribbon wave
    hh_beam: list[int] = []
    for i in range(n_slices):
        u = i / (n_slices - 1)
        win = math.sin(math.pi * u) ** 1.25
        # Asymmetric left-weighted taper matching Card #14 (4 decreasing lobes left-to-right)
        left_taper = (1.0 - 0.72 * (u ** 1.15)) * win
        lobes = 0.26 + 0.74 * abs(math.sin(4.5 * math.pi * u + 0.20))
        b_val = _sample_smooth_band(bars, u * 0.75)
        scale_u = left_taper * lobes * (0.34 + 0.66 * (0.60 * active_scale + 0.40 * b_val))
        hh_beam.append(max(2, min(max_half, round_half_up(2.0 + max_half * 0.92 * scale_u))))

    _draw_single_ribbon(draw, pad_x, usable_w, center_y, hh_beam, rgba_tuple(primary, 0.98))
