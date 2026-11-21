"""Opaque-box parity metrics, deterministic fixture generators, and 15-style VEED rubric."""
from __future__ import annotations

import math
from pathlib import Path
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


PRESERVED_STYLES: tuple[str, ...] = ("classic", "bars", "blocks", "wave", "mirror")

VEED_STYLES: tuple[str, ...] = (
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

ALL_STYLES: tuple[str, ...] = PRESERVED_STYLES + VEED_STYLES

VEED_RADIAL_STYLES: tuple[str, ...] = ("veed_formation_circle", "veed_ripple_wave")
VEED_BOTTOM_ALIGNED_STYLES: tuple[str, ...] = ("veed_formation_thin_aligned", "veed_formation_aligned")
VEED_SYMMETRIC_HORIZONTAL_STYLES: tuple[str, ...] = (
    "veed_formation",
    "veed_trio_wave",
    "veed_frequency_lines",
    "veed_formation_rounded",
    "veed_formation_thin",
    "veed_harmony",
    "veed_waves",
    "veed_beam",
    "veed_static",
)
VEED_HORIZONTAL_STYLES: tuple[str, ...] = tuple(
    s for s in VEED_STYLES if s not in VEED_RADIAL_STYLES
)


def make_black_cover_png(path: Path, width: int = 1280, height: int = 720) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (width, height), (0, 0, 0))
    img.save(path, format="PNG")
    return path


def make_textured_cover_png(path: Path, width: int = 1280, height: int = 720) -> Path:
    """Create a dark textured cover image with a crisp silhouette for Phonk self-check."""
    path.parent.mkdir(parents=True, exist_ok=True)
    y = np.linspace(0, 1, height, dtype=np.float32)[:, None]
    x = np.linspace(0, 1, width, dtype=np.float32)[None, :]
    r = np.clip(18 + 38 * (1.0 - y) + 20 * np.sin(x * math.pi), 0, 255).astype(np.uint8)
    g = np.clip(22 + 28 * y + 18 * np.cos(x * math.pi * 2), 0, 255).astype(np.uint8)
    b = np.clip(45 + 75 * (1.0 - y * 0.7) + 0.0 * x, 0, 255).astype(np.uint8)
    rgb = np.stack([r, g, b], axis=-1)
    img = Image.fromarray(rgb, mode="RGB")
    draw = ImageDraw.Draw(img)
    cx, cy = int(width * 0.72), int(height * 0.48)
    draw.ellipse((cx - 180, cy - 180, cx + 180, cy + 180), fill=(40, 140, 220), outline=(140, 220, 255), width=6)
    draw.polygon([(cx - 90, cy + 140), (cx, cy - 120), (cx + 90, cy + 140)], fill=(255, 255, 255))
    img.save(path, format="PNG")
    return path


def _write_mono_wav(path: Path, samples_f32: np.ndarray, sample_rate: int = 44100) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(samples_f32, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, sample_rate, 0, "NONE", "not compressed"))
        out.writeframes(pcm.tobytes())
    return path


def make_beat_wav(path: Path, duration: float = 2.0, sample_rate: int = 44100) -> Path:
    """Silent lead-in [0..0.15s], then 90 Hz kick + 650 Hz mid + 3200 Hz hat bursts every 0.5s."""
    n = int(round(duration * sample_rate))
    t = np.arange(n, dtype=np.float64) / sample_rate
    signal = np.zeros(n, dtype=np.float64)
    for onset_t in (0.25, 0.75, 1.25, 1.75):
        mask = t >= onset_t
        dt = t[mask] - onset_t
        kick = 0.72 * np.sin(2.0 * math.pi * 90.0 * dt) * np.exp(-dt / 0.055)
        mid = 0.22 * np.sin(2.0 * math.pi * 650.0 * dt) * np.exp(-dt / 0.08)
        hat = 0.14 * np.sin(2.0 * math.pi * 3200.0 * dt) * np.exp(-dt / 0.03)
        signal[mask] += kick + mid + hat
    return _write_mono_wav(path, signal, sample_rate)


def make_silence_wav(path: Path, duration: float = 1.5, sample_rate: int = 44100) -> Path:
    n = int(round(duration * sample_rate))
    return _write_mono_wav(path, np.zeros(n, dtype=np.float64), sample_rate)


def make_heavy_bass_wav(path: Path, duration: float = 1.5, sample_rate: int = 44100) -> Path:
    n = int(round(duration * sample_rate))
    t = np.arange(n, dtype=np.float64) / sample_rate
    signal = (
        0.70 * np.sin(2.0 * math.pi * 75.0 * t)
        + 0.25 * np.sin(2.0 * math.pi * 240.0 * t)
        + 0.15 * np.sin(2.0 * math.pi * 1600.0 * t)
    )
    signal = np.clip(signal, -0.98, 0.98)
    return _write_mono_wav(path, signal, sample_rate)


def load_rgb_image(path: Path) -> np.ndarray:
    with Image.open(path) as img:
        return np.asarray(img.convert("RGB"), dtype=np.uint8)


def _pearson(a: np.ndarray, b: np.ndarray) -> float:
    a_f = a.astype(np.float64).ravel()
    b_f = b.astype(np.float64).ravel()
    if a_f.size == 0 or b_f.size == 0 or a_f.size != b_f.size:
        return 0.0
    a_c = a_f - a_f.mean()
    b_c = b_f - b_f.mean()
    denom = float(np.linalg.norm(a_c) * np.linalg.norm(b_c))
    if denom < 1e-9:
        return 0.0
    return float(np.dot(a_c, b_c) / denom)


def _count_transitions(mask_1d: np.ndarray) -> int:
    if mask_1d.size == 0:
        return 0
    return int(np.sum((~mask_1d[:-1]) & mask_1d[1:]) + (1 if bool(mask_1d[0]) else 0))


def _circular_hue_std_deg(pixels_rgb: np.ndarray) -> float:
    if len(pixels_rgb) < 4:
        return 0.0
    mx = pixels_rgb.max(axis=1)
    mn = pixels_rgb.min(axis=1)
    diff = mx - mn
    sat_mask = (diff > 25.0) & (mx > 35.0)
    if int(sat_mask.sum()) < 4:
        return 0.0
    p = pixels_rgb[sat_mask]
    mx = mx[sat_mask]
    diff = diff[sat_mask]
    r, g, b = p[:, 0], p[:, 1], p[:, 2]
    hue = np.zeros(len(p), dtype=np.float64)
    is_r = mx == r
    is_g = (~is_r) & (mx == g)
    is_b = (~is_r) & (~is_g)
    hue[is_r] = ((g[is_r] - b[is_r]) / diff[is_r]) % 6.0
    hue[is_g] = ((b[is_g] - r[is_g]) / diff[is_g]) + 2.0
    hue[is_b] = ((r[is_b] - g[is_b]) / diff[is_b]) + 4.0
    rad = hue * (math.pi / 3.0)
    mean_cos = float(np.mean(np.cos(rad)))
    mean_sin = float(np.mean(np.sin(rad)))
    r_len = min(1.0, max(1e-9, math.hypot(mean_cos, mean_sin)))
    std_rad = math.sqrt(max(0.0, -2.0 * math.log(r_len)))
    return min(180.0, std_rad * 180.0 / math.pi)


def compute_frame_metrics(rgb: np.ndarray, hud_y_min_frac: float = 0.0) -> dict:
    """Compute opaque-box foreground geometry, symmetry, and color metrics on an RGB frame."""
    h, w, _ = rgb.shape
    y12 = int(0.12 * h)
    patches = [
        rgb[4:44, 4:44],
        rgb[4:44, max(4, w - 44):w - 4],
        rgb[y12:min(h, y12 + 40), 4:44],
        rgb[y12:min(h, y12 + 40), max(4, w - 44):w - 4],
    ]
    border = np.concatenate([p.reshape(-1, 3) for p in patches if p.size > 0], axis=0)
    bg = np.median(border, axis=0)

    diff = np.max(np.abs(rgb.astype(np.int16) - bg.astype(np.int16)), axis=2)
    mask = diff > 18
    energy = np.clip((diff.astype(np.float32) - 10.0) / 245.0, 0.0, 1.0)
    mask[0, 0] = False
    energy[0, 0] = 0.0

    if hud_y_min_frac > 0.0:
        cut_y = int(round(hud_y_min_frac * h))
        mask[:cut_y, :] = False
        energy[:cut_y, :] = 0.0

    # Suppress isolated single-pixel video compression artifacts from distorting bounding metrics
    mask[mask.sum(axis=1) < 2, :] = False

    active_count = int(mask.sum())
    if active_count == 0:
        return {
            "width": w,
            "height": h,
            "bg": bg.tolist(),
            "active_count": 0,
            "cov": 0.0,
            "x_min": 0.0,
            "x_max": 0.0,
            "y_min": 0.0,
            "y_max": 0.0,
            "box_w": 0.0,
            "box_h": 0.0,
            "cx": 0.0,
            "cy": 0.0,
            "aspect": 0.0,
            "sym_tb": 0.0,
            "sym_lr": 0.0,
            "center_hole_cov": 0.0,
            "quadrant_balance": 0.0,
            "octants_active": 0,
            "radial_peaks": 0,
            "col_duty": 0.0,
            "col_transitions": 0,
            "fill_solidity": 0.0,
            "bottom_std": 0.0,
            "edge_taper_ratio": 1.0,
            "rgb_ratio": [0.0, 0.0, 0.0],
            "hue_std_deg": 0.0,
            "p90_p25_ratio": 1.0,
            "proj_x_320": np.zeros(320, dtype=np.float64),
            "proj_y_180": np.zeros(180, dtype=np.float64),
            "energy_160x90": np.zeros((90, 160), dtype=np.float64),
            "energy_160x90_blur": np.zeros((90, 160), dtype=np.float64),
        }

    ys, xs = np.where(mask)
    x_min_px, x_max_px = int(xs.min()), int(xs.max())
    y_min_px, y_max_px = int(ys.min()), int(ys.max())
    x_min = x_min_px / w
    x_max = x_max_px / w
    y_min = y_min_px / h
    y_max = y_max_px / h
    box_w = x_max - x_min
    box_h = y_max - y_min
    aspect = (box_w * w) / max(1.0, box_h * h)

    weights = energy[ys, xs].astype(np.float64)
    w_sum = float(weights.sum())
    if w_sum > 1e-9:
        cx = float(np.sum(xs * weights) / (w * w_sum))
        cy = float(np.sum(ys * weights) / (h * w_sum))
    else:
        cx = float(xs.mean() / w)
        cy = float(ys.mean() / h)

    # Top/bottom bilateral symmetry around bounding midline
    y0 = round(0.5 * (y_min_px + y_max_px))
    d_tb = min(y0 - y_min_px, y_max_px - y0)
    if d_tb >= 2:
        top_half = energy[y0 - d_tb:y0, x_min_px:x_max_px + 1]
        bot_half = np.flipud(energy[y0:y0 + d_tb, x_min_px:x_max_px + 1])
        sym_tb = _pearson(top_half, bot_half)
    else:
        sym_tb = 0.0

    # Left/right bilateral symmetry around frame center
    half_w = w // 2
    left_e = energy[:, :half_w]
    right_e = np.fliplr(energy[:, w - half_w:])
    sym_lr = float(1.0 - np.sum(np.abs(left_e - right_e)) / (float(np.sum(energy)) + 1e-6))

    # Radial invariants around (W/2, H/2)
    yy, xx = np.ogrid[:h, :w]
    dx = xx - (w / 2.0)
    dy = yy - (h / 2.0)
    rad_norm = np.hypot(dx, dy) / h
    center_hole_cov = float(mask[rad_norm < 0.11].mean())

    cy_px, cx_px = h // 2, w // 2
    q_counts = [
        int(mask[:cy_px, :cx_px].sum()),
        int(mask[:cy_px, cx_px:].sum()),
        int(mask[cy_px:, :cx_px].sum()),
        int(mask[cy_px:, cx_px:].sum()),
    ]
    quadrant_balance = float(min(q_counts) / max(1, max(q_counts)))

    angles = np.arctan2(ys - (h / 2.0), xs - (w / 2.0)) + math.pi
    oct_idx = np.clip((angles / (2.0 * math.pi) * 8.0).astype(int), 0, 7)
    octants_active = int(len(np.unique(oct_idx)))

    # Radial ring peaks along 12 rays from center
    max_r_px = max(10, int(0.30 * h))
    r_steps = np.arange(0, max_r_px, dtype=np.float64)
    ray_profiles = []
    for k_ray in range(12):
        ang = k_ray * (2.0 * math.pi / 12.0)
        rx = np.clip(np.round(w / 2.0 + r_steps * math.cos(ang)).astype(int), 0, w - 1)
        ry = np.clip(np.round(h / 2.0 + r_steps * math.sin(ang)).astype(int), 0, h - 1)
        ray_profiles.append(energy[ry, rx])
    med_ray = np.mean(np.stack(ray_profiles, axis=0), axis=0)
    radial_peaks = 0
    if med_ray.size >= 5 and med_ray.max() > 0.05:
        thresh = 0.15 * float(med_ray.max())
        last_peak = -10
        for idx in range(1, len(med_ray) - 1):
            if (
                med_ray[idx] >= thresh
                and med_ray[idx] >= med_ray[idx - 1]
                and med_ray[idx] > med_ray[idx + 1]
                and (idx - last_peak) >= 3
            ):
                radial_peaks += 1
                last_peak = idx

    # Column structure metrics
    sub_mask = mask[y_min_px:y_max_px + 1, x_min_px:x_max_px + 1]
    col_active = sub_mask.any(axis=0)
    col_duty = float(col_active.mean())
    mid_band_top = max(0, (sub_mask.shape[0] // 2) - 4)
    mid_band_bot = min(sub_mask.shape[0], (sub_mask.shape[0] // 2) + 5)
    col_mid = sub_mask[mid_band_top:mid_band_bot, :].any(axis=0)
    col_transitions = max(_count_transitions(col_active), _count_transitions(col_mid))

    col_fills = []
    col_bots = []
    col_heights = []
    for c_idx in np.where(col_active)[0]:
        col_ys = np.where(sub_mask[:, c_idx])[0]
        span = int(col_ys.max() - col_ys.min() + 1)
        col_fills.append(len(col_ys) / max(1, span))
        col_bots.append((y_min_px + int(col_ys.max())) / h)
        col_heights.append(span / h)
    fill_solidity = float(np.median(col_fills)) if col_fills else 0.0
    bottom_std = float(np.std(col_bots)) if col_bots else 0.0

    # Edge taper check across active columns
    n_cols = sub_mask.shape[1]
    if n_cols >= 20:
        edge_len = max(2, int(round(n_cols * 0.08)))
        mid_start = int(round(n_cols * 0.25))
        mid_end = int(round(n_cols * 0.75))
        heights_all = np.zeros(n_cols, dtype=np.float64)
        for c_idx in np.where(col_active)[0]:
            col_ys = np.where(sub_mask[:, c_idx])[0]
            heights_all[c_idx] = float(col_ys.max() - col_ys.min() + 1)
        peak_mid = float(heights_all[mid_start:mid_end].max()) if mid_end > mid_start else 1.0
        edge_mean = float(
            0.5 * (heights_all[:edge_len].mean() + heights_all[-edge_len:].mean())
        )
        edge_taper_ratio = edge_mean / max(1.0, peak_mid)
    else:
        edge_taper_ratio = 1.0

    # Color & luminance distribution
    fg_rgb = np.maximum(0.0, rgb[mask].astype(np.float64) - bg.astype(np.float64))
    mean_rgb = fg_rgb.mean(axis=0)
    rgb_ratio = (mean_rgb / (float(mean_rgb.sum()) + 1e-6)).tolist()
    hue_std_deg = _circular_hue_std_deg(fg_rgb)
    fg_diff = diff[mask].astype(np.float64)
    p90_p25_ratio = float(np.percentile(fg_diff, 90) / max(1.0, float(np.percentile(fg_diff, 25))))

    # Canonical resampled energy projections for scale-invariant Web vs MP4 parity & distinctness
    e_u8 = np.clip(energy * 255.0, 0, 255).astype(np.uint8)
    e_img = Image.fromarray(e_u8, mode="L")
    arr_320 = np.asarray(e_img.resize((320, 180), Image.Resampling.BILINEAR), dtype=np.float64)
    img_160 = e_img.resize((160, 90), Image.Resampling.BILINEAR)
    arr_160 = np.asarray(img_160, dtype=np.float64)
    arr_160_blur = np.asarray(img_160.filter(ImageFilter.GaussianBlur(2)), dtype=np.float64)
    arr_160_sum = float(arr_160.sum())
    if arr_160_sum > 1e-9:
        arr_160 = arr_160 / arr_160_sum

    return {
        "width": w,
        "height": h,
        "bg": bg.tolist(),
        "active_count": active_count,
        "cov": float(mask.mean()),
        "x_min": float(x_min),
        "x_max": float(x_max),
        "y_min": float(y_min),
        "y_max": float(y_max),
        "box_w": float(box_w),
        "box_h": float(box_h),
        "cx": float(cx),
        "cy": float(cy),
        "aspect": float(aspect),
        "sym_tb": float(sym_tb),
        "sym_lr": float(sym_lr),
        "center_hole_cov": float(center_hole_cov),
        "quadrant_balance": float(quadrant_balance),
        "octants_active": octants_active,
        "radial_peaks": radial_peaks,
        "col_duty": float(col_duty),
        "col_transitions": col_transitions,
        "fill_solidity": float(fill_solidity),
        "bottom_std": float(bottom_std),
        "edge_taper_ratio": float(edge_taper_ratio),
        "rgb_ratio": rgb_ratio,
        "hue_std_deg": float(hue_std_deg),
        "p90_p25_ratio": float(p90_p25_ratio),
        "proj_x_320": arr_320.mean(axis=0),
        "proj_y_180": arr_320.mean(axis=1),
        "energy_160x90": arr_160,
        "energy_160x90_blur": arr_160_blur,
    }


def compare_web_mp4(
    web_m: dict,
    mp4_m: dict,
    min_corr: float = 0.82,
    check_sym_tb: bool = False,
) -> tuple[bool, list[str], dict]:
    """Compare Web Canvas metrics vs MP4 frame metrics using scale-invariant tolerances."""
    failures: list[str] = []
    if web_m["active_count"] == 0:
        failures.append("Web frame has 0 foreground pixels")
    if mp4_m["active_count"] == 0:
        failures.append("MP4 frame has 0 foreground pixels")
    if failures:
        return False, failures, {}

    dx_min = abs(web_m["x_min"] - mp4_m["x_min"])
    dx_max = abs(web_m["x_max"] - mp4_m["x_max"])
    dy_min = abs(web_m["y_min"] - mp4_m["y_min"])
    dy_max = abs(web_m["y_max"] - mp4_m["y_max"])
    dcx = abs(web_m["cx"] - mp4_m["cx"])
    dcy = abs(web_m["cy"] - mp4_m["cy"])
    cov_ratio = mp4_m["cov"] / max(web_m["cov"], 1e-6)
    corr_x = _pearson(web_m["proj_x_320"], mp4_m["proj_x_320"])
    corr_y = _pearson(web_m["proj_y_180"], mp4_m["proj_y_180"])
    corr_2d = _pearson(web_m["energy_160x90_blur"], mp4_m["energy_160x90_blur"])
    cv_x = float(web_m["proj_x_320"].std() / max(1e-9, web_m["proj_x_320"].mean()))
    rgb_l2 = float(np.linalg.norm(np.array(web_m["rgb_ratio"]) - np.array(mp4_m["rgb_ratio"])))
    dsym_tb = abs(web_m["sym_tb"] - mp4_m["sym_tb"])

    if dx_min > 0.03:
        failures.append(f"|x_min_w - x_min_m|={dx_min:.4f} > 0.03")
    if dx_max > 0.03:
        failures.append(f"|x_max_w - x_max_m|={dx_max:.4f} > 0.03")
    if dy_min > 0.03:
        failures.append(f"|y_min_w - y_min_m|={dy_min:.4f} > 0.03")
    if dy_max > 0.03:
        failures.append(f"|y_max_w - y_max_m|={dy_max:.4f} > 0.03")
    if dcx > 0.025:
        failures.append(f"|cx_w - cx_m|={dcx:.4f} > 0.025")
    if dcy > 0.025:
        failures.append(f"|cy_w - cy_m|={dcy:.4f} > 0.025")
    if not (0.60 <= cov_ratio <= 1.50):
        failures.append(f"cov_m/cov_w={cov_ratio:.3f} outside [0.60, 1.50]")
    if corr_2d < min_corr:
        failures.append(f"corr_2d={corr_2d:.3f} < {min_corr:.2f}")
    if cv_x >= 0.25 and corr_x < min_corr:
        failures.append(f"corr_x={corr_x:.3f} < {min_corr:.2f}")
    if corr_y < min_corr:
        failures.append(f"corr_y={corr_y:.3f} < {min_corr:.2f}")
    thin_stroke = min(web_m["cov"], mp4_m["cov"]) < 0.008
    rgb_tol = 0.38 if thin_stroke else 0.16
    if rgb_l2 > rgb_tol:
        failures.append(f"rgb_l2={rgb_l2:.4f} > {rgb_tol:.2f}")
    if int(np.argmax(web_m["rgb_ratio"])) != int(np.argmax(mp4_m["rgb_ratio"])):
        failures.append(f"dominant RGB channel mismatch: web={web_m['rgb_ratio']} mp4={mp4_m['rgb_ratio']}")
    if check_sym_tb and dsym_tb > 0.10:
        failures.append(f"|sym_tb_w - sym_tb_m|={dsym_tb:.4f} > 0.10")

    details = {
        "dx_min": dx_min,
        "dx_max": dx_max,
        "dy_min": dy_min,
        "dy_max": dy_max,
        "dcx": dcx,
        "dcy": dcy,
        "cov_ratio": cov_ratio,
        "corr_x": corr_x,
        "corr_y": corr_y,
        "corr_2d": corr_2d,
        "rgb_l2": rgb_l2,
        "dsym_tb": dsym_tb,
    }
    return len(failures) == 0, failures, details


def check_color_dominance(rgb_ratio: list[float], color_hex: str) -> tuple[bool, str]:
    r, g, b = rgb_ratio
    c = color_hex.strip().upper()
    if c == "#39FF14":
        ok = g > r and g > b and g >= 0.42
        return ok, f"Expected green dominance for #39FF14, got rgb_ratio={rgb_ratio}"
    if c == "#FF3366":
        ok = r > g and r >= 0.42
        return ok, f"Expected red dominance for #FF3366, got rgb_ratio={rgb_ratio}"
    if c == "#3CADFF":
        ok = b > r and b >= 0.40
        return ok, f"Expected blue dominance for #3CADFF, got rgb_ratio={rgb_ratio}"
    return True, ""


def color_separation_l2(metrics_a: dict, metrics_b: dict) -> float:
    return float(np.linalg.norm(np.array(metrics_a["rgb_ratio"]) - np.array(metrics_b["rgb_ratio"])))


def style_feature_vector(m: dict) -> np.ndarray:
    return np.array(
        [
            m["cx"],
            m["cy"],
            m["box_w"],
            m["box_h"],
            min(1.0, m["cov"] * 5.0),
            max(-1.0, min(1.0, m["sym_tb"])),
            max(0.0, min(1.0, m["sym_lr"])),
            min(1.0, m["center_hole_cov"] * 5.0),
            min(1.0, m["col_transitions"] / 100.0),
            m["col_duty"],
            m["fill_solidity"],
            min(1.0, m["hue_std_deg"] / 90.0),
        ],
        dtype=np.float64,
    )


def check_pairwise_distinctness(metrics_by_style: dict[str, dict]) -> list[str]:
    styles = list(metrics_by_style.keys())
    collisions: list[str] = []
    for i in range(len(styles)):
        for j in range(i + 1, len(styles)):
            s1, s2 = styles[i], styles[j]
            m1, m2 = metrics_by_style[s1], metrics_by_style[s2]
            l1 = float(np.sum(np.abs(m1["energy_160x90"] - m2["energy_160x90"])))
            feat_l2 = float(np.linalg.norm(style_feature_vector(m1) - style_feature_vector(m2)))
            if l1 < 0.08 and feat_l2 < 0.08:
                collisions.append(f"({s1}, {s2}): L1={l1:.4f}, feat_L2={feat_l2:.4f}")
    return collisions


def check_veed_rubric(style_id: str, m: dict, accent_hex: str = "#39FF14") -> list[str]:
    """Verify explicit Tier 4 visual rubric invariants against media_1794882384629_be7e5918.png."""
    errs: list[str] = []
    if m["active_count"] == 0:
        return [f"{style_id}: frame has 0 active foreground pixels"]

    r, g, b = m["rgb_ratio"]
    if accent_hex.upper() == "#39FF14" and style_id not in ("veed_trio_wave", "veed_simi"):
        if not (g > r and g > b and g >= 0.42):
            errs.append(f"{style_id}: expected green dominance on #39FF14, got rgb={m['rgb_ratio']}")

    if style_id in VEED_RADIAL_STYLES:
        if abs(m["cx"] - 0.50) > 0.03:
            errs.append(f"{style_id}: cx={m['cx']:.3f} not centered near 0.50")
        if abs(m["cy"] - 0.50) > 0.03:
            errs.append(f"{style_id}: cy={m['cy']:.3f} not centered near 0.50")
        if not (0.20 <= m["y_min"] and m["y_max"] <= 0.80):
            errs.append(f"{style_id}: y=[{m['y_min']:.3f},{m['y_max']:.3f}] outside [0.20,0.80]")
        if not (0.32 <= m["x_min"] and m["x_max"] <= 0.68):
            errs.append(f"{style_id}: x=[{m['x_min']:.3f},{m['x_max']:.3f}] outside [0.32,0.68]")
        if not (0.85 <= m["aspect"] <= 1.18):
            errs.append(f"{style_id}: aspect={m['aspect']:.3f} outside [0.85,1.18]")
        if m["center_hole_cov"] >= 0.05:
            errs.append(f"{style_id}: center_hole_cov={m['center_hole_cov']:.3f} >= 0.05")
        if m["octants_active"] != 8:
            errs.append(f"{style_id}: octants_active={m['octants_active']} != 8")
        if m["quadrant_balance"] < 0.25:
            errs.append(f"{style_id}: quadrant_balance={m['quadrant_balance']:.3f} < 0.25")
        if style_id == "veed_ripple_wave" and m["radial_peaks"] < 4:
            errs.append(f"{style_id}: radial_peaks={m['radial_peaks']} < 4 concentric rings")
        return errs

    # Horizontal VEED strip containment
    if m["y_min"] < 0.58 or m["y_max"] > 0.998:
        errs.append(f"{style_id}: y=[{m['y_min']:.3f},{m['y_max']:.3f}] outside [0.58,0.998]")
    if m["box_w"] < 0.55:
        errs.append(f"{style_id}: box_w={m['box_w']:.3f} < 0.55")

    if style_id in VEED_BOTTOM_ALIGNED_STYLES:
        if m["bottom_std"] > 0.012:
            errs.append(f"{style_id}: bottom_std={m['bottom_std']:.4f} > 0.012 (not flat-bottomed)")
        if m["y_max"] < 0.94:
            errs.append(f"{style_id}: y_max={m['y_max']:.3f} < 0.94")
        if m["sym_tb"] >= 0.70:
            errs.append(f"{style_id}: sym_tb={m['sym_tb']:.3f} >= 0.70 (bottom-aligned should not mirror)")
        if style_id == "veed_formation_thin_aligned":
            if m["col_transitions"] < 60:
                errs.append(f"{style_id}: col_transitions={m['col_transitions']} < 60 thin bars")
            if m["col_duty"] > 0.58:
                errs.append(f"{style_id}: col_duty={m['col_duty']:.3f} > 0.58")
        else:
            # veed_formation_aligned: medium-thick bottom-aligned bars
            if m["col_transitions"] < 24:
                errs.append(f"{style_id}: col_transitions={m['col_transitions']} < 24 bars")
        return errs

    # Center-mirrored horizontal styles
    y_mid = 0.5 * (m["y_min"] + m["y_max"])
    if abs(m["cy"] - y_mid) > 0.05:
        errs.append(f"{style_id}: |cy - y_mid|={abs(m['cy'] - y_mid):.3f} > 0.05")

    if style_id == "veed_formation":
        if m["sym_tb"] < 0.85:
            errs.append(f"{style_id}: sym_tb={m['sym_tb']:.3f} < 0.85")
        if not (0.35 <= m["col_duty"] <= 0.72):
            errs.append(f"{style_id}: col_duty={m['col_duty']:.3f} outside [0.35,0.72]")
    elif style_id == "veed_trio_wave":
        if m["sym_tb"] < 0.82:
            errs.append(f"{style_id}: sym_tb={m['sym_tb']:.3f} < 0.82")
        if m["col_duty"] < 0.88:
            errs.append(f"{style_id}: col_duty={m['col_duty']:.3f} < 0.88")
        if m["edge_taper_ratio"] >= 0.45:
            errs.append(f"{style_id}: edge_taper_ratio={m['edge_taper_ratio']:.3f} >= 0.45")
        if m["hue_std_deg"] < 15.0:
            errs.append(f"{style_id}: hue_std_deg={m['hue_std_deg']:.1f} < 15 (expected multi-hue)")
        if m["p90_p25_ratio"] < 1.35:
            errs.append(f"{style_id}: p90/p25={m['p90_p25_ratio']:.2f} < 1.35 (expected translucent overlap)")
    elif style_id == "veed_simi":
        if m["sym_tb"] < 0.75:
            errs.append(f"{style_id}: sym_tb={m['sym_tb']:.3f} < 0.75")
        if m["fill_solidity"] > 0.45:
            errs.append(f"{style_id}: fill_solidity={m['fill_solidity']:.3f} > 0.45 (expected stroked curves)")
        if m["hue_std_deg"] < 20.0:
            errs.append(f"{style_id}: hue_std_deg={m['hue_std_deg']:.1f} < 20 (expected complementary dual-hue)")
    elif style_id == "veed_frequency_lines":
        if m["sym_tb"] < 0.85:
            errs.append(f"{style_id}: sym_tb={m['sym_tb']:.3f} < 0.85")
        if not (0.35 <= m["col_duty"] <= 0.72):
            errs.append(f"{style_id}: col_duty={m['col_duty']:.3f} outside [0.35,0.72]")
    elif style_id == "veed_formation_rounded":
        if m["sym_tb"] < 0.85:
            errs.append(f"{style_id}: sym_tb={m['sym_tb']:.3f} < 0.85")
        if not (0.40 <= m["col_duty"] <= 0.78):
            errs.append(f"{style_id}: col_duty={m['col_duty']:.3f} outside [0.40,0.78]")
        if m["col_transitions"] > 68:
            errs.append(f"{style_id}: col_transitions={m['col_transitions']} > 68 (expected thicker pill bars)")
    elif style_id == "veed_echo_lines":
        if m["fill_solidity"] > 0.55:
            errs.append(f"{style_id}: fill_solidity={m['fill_solidity']:.3f} > 0.55 (expected stroked echoes)")
        if m["col_duty"] < 0.85:
            errs.append(f"{style_id}: col_duty={m['col_duty']:.3f} < 0.85")
        if m["p90_p25_ratio"] < 1.30:
            errs.append(f"{style_id}: p90/p25={m['p90_p25_ratio']:.2f} < 1.30 (expected echo alpha decay)")
    elif style_id == "veed_formation_thin":
        if m["sym_tb"] < 0.82:
            errs.append(f"{style_id}: sym_tb={m['sym_tb']:.3f} < 0.82")
        if m["col_transitions"] < 65:
            errs.append(f"{style_id}: col_transitions={m['col_transitions']} < 65 thin hairline bars")
        if m["col_duty"] > 0.55:
            errs.append(f"{style_id}: col_duty={m['col_duty']:.3f} > 0.55")
    elif style_id == "veed_harmony":
        if m["sym_tb"] < 0.82:
            errs.append(f"{style_id}: sym_tb={m['sym_tb']:.3f} < 0.82")
        if m["fill_solidity"] > 0.55:
            errs.append(f"{style_id}: fill_solidity={m['fill_solidity']:.3f} > 0.55 (expected hollow stroked envelope)")
        if m["p90_p25_ratio"] < 1.35:
            errs.append(f"{style_id}: p90/p25={m['p90_p25_ratio']:.2f} < 1.35")
    elif style_id == "veed_waves":
        if m["sym_tb"] < 0.82:
            errs.append(f"{style_id}: sym_tb={m['sym_tb']:.3f} < 0.82")
        if m["fill_solidity"] < 0.65:
            errs.append(f"{style_id}: fill_solidity={m['fill_solidity']:.3f} < 0.65 (expected filled ribbons)")
        if m["col_duty"] < 0.88:
            errs.append(f"{style_id}: col_duty={m['col_duty']:.3f} < 0.88")
        if m["hue_std_deg"] >= 18.0:
            errs.append(f"{style_id}: hue_std_deg={m['hue_std_deg']:.1f} >= 18 (expected monochrome tints)")
        if m["p90_p25_ratio"] < 1.35:
            errs.append(f"{style_id}: p90/p25={m['p90_p25_ratio']:.2f} < 1.35")
    elif style_id == "veed_beam":
        if m["sym_tb"] < 0.85:
            errs.append(f"{style_id}: sym_tb={m['sym_tb']:.3f} < 0.85")
        if m["fill_solidity"] < 0.72:
            errs.append(f"{style_id}: fill_solidity={m['fill_solidity']:.3f} < 0.72 (expected single solid ribbon)")
        if m["col_duty"] < 0.88:
            errs.append(f"{style_id}: col_duty={m['col_duty']:.3f} < 0.88")
        if m["p90_p25_ratio"] > 1.30:
            errs.append(f"{style_id}: p90/p25={m['p90_p25_ratio']:.2f} > 1.30 (expected single solid fill)")
    elif style_id == "veed_static":
        if m["sym_tb"] < 0.85:
            errs.append(f"{style_id}: sym_tb={m['sym_tb']:.3f} < 0.85")
        if m["col_duty"] < 0.85:
            errs.append(f"{style_id}: col_duty={m['col_duty']:.3f} < 0.85 (expected packed blocks)")
        if m["fill_solidity"] < 0.75:
            errs.append(f"{style_id}: fill_solidity={m['fill_solidity']:.3f} < 0.75")

    return errs
