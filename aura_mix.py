"""Optional direct YUV compositor for Phonk AURA (1080p/720p CPU fast path)."""
from collections import OrderedDict, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import ctypes
from fractions import Fraction
import math
import os

import numpy as np
from PIL import Image, ImageFilter

from config import ROOT
from cyber_mix import can_copy_audio


class AuraFrameParams(ctypes.Structure):
    _fields_ = [
        ("width", ctypes.c_int),
        ("height", ctypes.c_int),
        ("src_r", ctypes.c_void_p),
        ("src_g", ctypes.c_void_p),
        ("src_b", ctypes.c_void_p),
        ("vig", ctypes.c_void_p),
        ("edge_falloff", ctypes.c_void_p),
        ("mist_lin_u16", ctypes.c_void_p),
        ("mist_top_y", ctypes.c_int),
        ("mist_rad_u16", ctypes.c_void_p),
        ("mist_rad_top", ctypes.c_int),
        ("work_r", ctypes.c_void_p),
        ("work_g", ctypes.c_void_p),
        ("work_b", ctypes.c_void_p),
        ("ribbon_scratch", ctypes.c_void_p),
        ("bg_enabled", ctypes.c_int),
        ("bg_motion", ctypes.c_int),
        ("bx", ctypes.c_int),
        ("by", ctypes.c_int),
        ("bw", ctypes.c_int),
        ("bh", ctypes.c_int),
        ("seconds", ctypes.c_double),
        ("energy", ctypes.c_double),
        ("edge_alpha_peak", ctypes.c_double),
        ("mist_peak", ctypes.c_double),
        ("particles_amt", ctypes.c_double),
        ("mr", ctypes.c_int),
        ("mg", ctypes.c_int),
        ("mb", ctypes.c_int),
        ("er", ctypes.c_int),
        ("eg", ctypes.c_int),
        ("eb", ctypes.c_int),
        ("mist_r", ctypes.c_int),
        ("mist_g", ctypes.c_int),
        ("mist_b", ctypes.c_int),
        ("has_ribbon", ctypes.c_int),
        ("ribbon_y0", ctypes.c_void_p),
        ("ribbon_y1", ctypes.c_void_p),
        ("rx_start", ctypes.c_int),
        ("rx_end", ctypes.c_int),
        ("r_base_y", ctypes.c_int),
        ("r_a0", ctypes.c_int),
        ("r_a1", ctypes.c_int),
        ("r_glow_sigma", ctypes.c_float),
        ("has_mask", ctypes.c_int),
        ("wave_mask", ctypes.c_void_p),
        ("mask_top", ctypes.c_int),
        ("mask_h", ctypes.c_int),
        ("grad_cols", ctypes.c_int),
        ("wave_col_r", ctypes.c_void_p),
        ("wave_col_g", ctypes.c_void_p),
        ("wave_col_b", ctypes.c_void_p),
        ("art_rgba", ctypes.c_void_p),
        ("art_w", ctypes.c_int),
        ("art_h", ctypes.c_int),
        ("art_x", ctypes.c_int),
        ("art_y", ctypes.c_int),
        ("text_rgba", ctypes.c_void_p),
        ("text_w", ctypes.c_int),
        ("text_h", ctypes.c_int),
        ("text_x", ctypes.c_int),
        ("text_y", ctypes.c_int),
        ("out_y", ctypes.c_void_p),
        ("out_u", ctypes.c_void_p),
        ("out_v", ctypes.c_void_p),
        ("stride_y", ctypes.c_int),
        ("stride_u", ctypes.c_int),
        ("stride_v", ctypes.c_int),
    ]


def _load_dll():
    dll = ROOT / ".runtime/aura_mix_v1.dll"
    if os.name != "nt" or not dll.exists():
        return None
    from numpy._core._multiarray_umath import __cpu_features__ as features
    if not all(features.get(key) for key in ("AVX2", "FMA3", "BMI2")):
        return None
    lib = ctypes.CDLL(str(dll))
    lib.compose_aura.argtypes = [ctypes.POINTER(AuraFrameParams)]
    lib.compose_aura.restype = None
    return lib


def _split_planar_rgb(image):
    arr = np.ascontiguousarray(np.asarray(image.convert("RGB"), dtype=np.uint8))
    h, w, _ = arr.shape
    out = []
    for ch in range(3):
        buf = np.zeros(h * w + 16, dtype=np.uint8)
        buf[: h * w] = arr[:, :, ch].ravel()
        out.append(buf)
    return tuple(out)


def prepare(work, settings, maxrate, buffer, crf, preset="ultrafast", x264_params=None):
    from phonk_aura import AuraRenderer, _parse_hex, frame_signals, options, overlay_drive

    s = options(settings)
    if (not s["enabled"] or s["scale"] != 1 or s["opacity"] != 1
            or (s["background_enabled"] and (work / "background.mp4").exists())):
        return None
    lib = _load_dll()
    if lib is None:
        return None
    import av

    height = s["output_height"]
    width = height * 16 // 9
    if width % 2 or height % 2:
        return None

    renderer = AuraRenderer(work, s, width, height)
    bg_motion = renderer._has_bg_motion()
    src_img = (renderer.bg_source if (bg_motion and renderer.bg_source is not None) else renderer.still)
    src_r, src_g, src_b = _split_planar_rgb(src_img)
    vig_arr = np.ascontiguousarray(np.asarray(renderer.vignette, dtype=np.uint8)) if (bg_motion and renderer.vignette is not None) else None

    edge_u16 = (np.ascontiguousarray(np.rint(renderer._edge_falloff * 65535.0).astype(np.uint16))
                if renderer._edge_falloff is not None else None)
    mist_lin_u16 = (np.ascontiguousarray(np.rint(renderer._mist_linear[:, 0] * 65535.0).astype(np.uint16))
                    if renderer._mist_linear is not None else None)
    mist_rad_u16 = (np.ascontiguousarray(np.rint(renderer._mist_radial * 65535.0).astype(np.uint16))
                    if renderer._mist_radial is not None else None)

    text_rgba = None
    text_box = renderer.text_box
    if text_box and renderer.text is not None:
        text_rgba = np.ascontiguousarray(np.asarray(renderer.text.convert("RGBA"), dtype=np.uint8))

    rgb_main = _parse_hex(s["spectrum_color"])
    rgb_end = _parse_hex(s["spectrum_color_end"])
    mist_rgb = tuple(round(0.75 * e + 0.25 * m) for e, m in zip(rgb_end, rgb_main))

    ribbon = bool(s["spectrum_enabled"] and s["ribbon_wave"])
    wave_col_r = wave_col_g = wave_col_b = None
    grad_cols = 0
    if s["spectrum_enabled"] and not ribbon:
        if s["spectrum_gradient"]:
            grad_cols = 1
            first = np.array(rgb_main, dtype=np.float32)
            last = np.array(rgb_end, dtype=np.float32)
            grad = np.linspace(first, last, width).astype(np.uint8)
            wave_col_r = np.ascontiguousarray(grad[:, 0])
            wave_col_g = np.ascontiguousarray(grad[:, 1])
            wave_col_b = np.ascontiguousarray(grad[:, 2])
        else:
            wave_col_r = np.array([rgb_main[0]], dtype=np.uint8)
            wave_col_g = np.array([rgb_main[1]], dtype=np.uint8)
            wave_col_b = np.array([rgb_main[2]], dtype=np.uint8)

    # Ribbon geometry constants reused every frame.
    rx_coords = np.linspace(0.0, 1.0, 257, dtype=np.float64)
    xpos = width * (s["spectrum_x"] + (rx_coords - 0.5) * s["spectrum_width"])
    px_centers = np.arange(width, dtype=np.float64) + 0.5
    rx_start = max(0, math.floor(float(xpos[0])))
    rx_end = min(width, math.ceil(float(xpos[-1])))
    r_base = height * s["spectrum_y"]
    r_base_y = min(height, math.ceil(r_base))
    r_a0 = round(255 * s["spectrum_opacity"] * 0.78)
    r_a1 = round(255 * s["spectrum_opacity"] * 0.94)
    r_glow_sigma = float(s["spectrum_glow"] * renderer.scale) if (ribbon and s["spectrum_glow"] > 0) else 0.0
    max_ribbon_h = 0
    if ribbon and r_glow_sigma > 0.0:
        max_ribbon_h = min(height, math.ceil(height * s["spectrum_height"] + s["spectrum_min"] * renderer.scale + r_glow_sigma * 8.0 + 16))

    slot_count = 6
    work_r_pool = [np.empty((height, width), dtype=np.uint8) for _ in range(slot_count)]
    work_g_pool = [np.empty((height, width), dtype=np.uint8) for _ in range(slot_count)]
    work_b_pool = [np.empty((height, width), dtype=np.uint8) for _ in range(slot_count)]
    ribbon_y0_pool = [np.zeros(width, dtype=np.float32) for _ in range(slot_count)]
    ribbon_y1_pool = [np.zeros(width, dtype=np.float32) for _ in range(slot_count)]
    scratch_pool = [
        np.empty(width * max(1, max_ribbon_h) * 9 + width * 2, dtype=np.uint16) if max_ribbon_h else np.empty(1, dtype=np.uint16)
        for _ in range(slot_count)
    ]
    frame_pool = [av.VideoFrame(width, height, "yuv420p") for _ in range(slot_count)]
    plane_ptrs = [[(pl.buffer_ptr, pl.line_size) for pl in fr.planes] for fr in frame_pool]

    art_rgba_cache = OrderedDict()
    art_cache_bytes = 0
    import threading
    art_lock = threading.Lock()

    def get_art_sprite(aw, ah):
        nonlocal art_cache_bytes
        size = (aw, ah)
        with art_lock:
            if size not in art_rgba_cache:
                sprite = renderer.artwork.resize(size, Image.Resampling.BILINEAR)
                if s["artwork_opacity"] != 1:
                    alpha = sprite.getchannel("A").point(lambda v: round(v * s["artwork_opacity"]))
                    sprite.putalpha(alpha)
                bounds = sprite.getchannel("A").getbbox()
                entry = None
                if bounds:
                    cropped = np.ascontiguousarray(np.asarray(sprite.crop(bounds), dtype=np.uint8))
                    entry = (bounds[0], bounds[1], cropped.shape[1], cropped.shape[0], cropped)
                    art_cache_bytes += cropped.nbytes
                art_rgba_cache[size] = entry
                while art_cache_bytes > 96 * 1024 * 1024 and len(art_rgba_cache) > 1:
                    _, evicted = art_rgba_cache.popitem(last=False)
                    if evicted is not None:
                        art_cache_bytes -= evicted[4].nbytes
            art_rgba_cache.move_to_end(size)
            return art_rgba_cache[size]

    need_overlay = bool(s["edge_aura"] > 0 or s["bottom_mist"] > 0 or s["overlay_particles"] > 0)
    fps = int(s["fps"])

    def build_and_compose(index, signal, slot):
        seconds = index / fps
        frame = frame_pool[slot]
        frame.pts = index

        p = AuraFrameParams()
        p.width = width
        p.height = height
        p.src_r = src_r.ctypes.data
        p.src_g = src_g.ctypes.data
        p.src_b = src_b.ctypes.data
        p.vig = vig_arr.ctypes.data if vig_arr is not None else 0
        p.edge_falloff = edge_u16.ctypes.data if edge_u16 is not None else 0
        p.mist_lin_u16 = mist_lin_u16.ctypes.data if mist_lin_u16 is not None else 0
        p.mist_top_y = renderer._mist_top_y
        p.mist_rad_u16 = mist_rad_u16.ctypes.data if mist_rad_u16 is not None else 0
        p.mist_rad_top = renderer._mist_radial_top
        p.work_r = work_r_pool[slot].ctypes.data
        p.work_g = work_g_pool[slot].ctypes.data
        p.work_b = work_b_pool[slot].ctypes.data
        p.ribbon_scratch = scratch_pool[slot].ctypes.data

        p.bg_enabled = 1 if s["background_enabled"] else 0
        p.bg_motion = 1 if bg_motion else 0
        if bg_motion:
            bx, by, bw, bh = renderer.background_rect(signal, seconds)
            p.bx, p.by, p.bw, p.bh = bx, by, bw, bh
        else:
            p.bx, p.by, p.bw, p.bh = 0, 0, width, height

        energy = overlay_drive(signal, s) if need_overlay else 0.0
        p.seconds = seconds
        p.energy = energy
        p.edge_alpha_peak = min(0.55, s["edge_aura"] * (0.14 + 0.86 * energy) * 0.42) if s["edge_aura"] > 0 else 0.0
        p.mist_peak = min(0.85, s["bottom_mist"] * (0.42 + 0.58 * energy) * 0.62) if s["bottom_mist"] > 0 else 0.0
        p.particles_amt = float(s["overlay_particles"])
        p.mr, p.mg, p.mb = rgb_main
        p.er, p.eg, p.eb = rgb_end
        p.mist_r, p.mist_g, p.mist_b = mist_rgb

        keep_refs = []
        if ribbon:
            p.has_ribbon = 1
            bands = signal[:-1]
            bass = float(signal[-1])
            hit = min(1.0, float(np.max(bands)) * 2.0) if len(bands) else 0.0
            for pass_i, target in enumerate((ribbon_y0_pool[slot], ribbon_y1_pool[slot])):
                phase = 2.0 * math.pi * ((1.55 + 0.35 * pass_i) * rx_coords + seconds * (0.17 if pass_i else -0.12) + 0.27 * pass_i)
                crest = (0.5 + 0.5 * np.sin(phase + 0.55 * np.sin(2.0 * math.pi * rx_coords + seconds * 0.5))) ** 1.6
                amp = (0.06 + 0.40 * bass + 0.54 * hit) * (1.0 - 0.13 * pass_i)
                y_pts = r_base - s["spectrum_min"] * renderer.scale - height * s["spectrum_height"] * amp * crest
                target[:] = np.interp(px_centers, xpos, y_pts).astype(np.float32)
            p.ribbon_y0 = ribbon_y0_pool[slot].ctypes.data
            p.ribbon_y1 = ribbon_y1_pool[slot].ctypes.data
            p.rx_start = rx_start
            p.rx_end = rx_end
            p.r_base_y = r_base_y
            p.r_a0 = r_a0
            p.r_a1 = r_a1
            p.r_glow_sigma = r_glow_sigma
        elif s["spectrum_enabled"]:
            top, mask = renderer.wave_mask(signal)
            if mask is not None:
                if s["spectrum_glow"]:
                    glow = mask.filter(ImageFilter.GaussianBlur(s["spectrum_glow"] * renderer.scale))
                    mask = Image.composite(Image.new("L", mask.size, round(255 * s["spectrum_opacity"])), glow, mask)
                mask_arr = np.ascontiguousarray(np.asarray(mask, dtype=np.uint8))
                keep_refs.append(mask_arr)
                p.has_mask = 1
                p.wave_mask = mask_arr.ctypes.data
                p.mask_top = top
                p.mask_h = mask_arr.shape[0]
                p.grad_cols = grad_cols
                p.wave_col_r = wave_col_r.ctypes.data
                p.wave_col_g = wave_col_g.ctypes.data
                p.wave_col_b = wave_col_b.ctypes.data

        if s["artwork_enabled"]:
            ax, ay, aw, ah = renderer.artwork_rect(signal)
            sprite_entry = get_art_sprite(aw, ah)
            if sprite_entry is not None:
                bx0, by0, cw, ch, c_arr = sprite_entry
                keep_refs.append(c_arr)
                p.art_rgba = c_arr.ctypes.data
                p.art_w = cw
                p.art_h = ch
                p.art_x = ax + bx0
                p.art_y = ay + by0

        if text_rgba is not None and text_box is not None:
            p.text_rgba = text_rgba.ctypes.data
            p.text_w = text_rgba.shape[1]
            p.text_h = text_rgba.shape[0]
            p.text_x = text_box[0]
            p.text_y = text_box[1]

        ptrs = plane_ptrs[slot]
        p.out_y, p.stride_y = ptrs[0]
        p.out_u, p.stride_u = ptrs[1]
        p.out_v, p.stride_v = ptrs[2]

        lib.compose_aura(ctypes.byref(p))
        return frame

    @contextmanager
    def run_direct(pipe, tracks, duration, cache, ffmpeg):
        with av.open(pipe, "w", format="mpegts", options={"mpegts_copyts": "1"}) as container:
            stream = container.add_stream("libx264", rate=fps)
            codec = stream.codec_context
            codec.width, codec.height, codec.pix_fmt = width, height, "yuv420p"
            codec.time_base, codec.framerate = Fraction(1, fps), Fraction(fps, 1)
            codec.thread_count = min(16, max(4, (os.cpu_count() or 4) - 2))
            codec.colorspace, codec.color_primaries, codec.color_trc, codec.color_range = 6, 1, 1, 1
            options_map = {"preset": preset, "crf": str(crf), "maxrate": maxrate, "bufsize": buffer}
            if x264_params:
                options_map["x264-params"] = x264_params
            codec.options = options_map
            codec.open()

            def encode_task(comp_future):
                frame = comp_future.result()
                for packet in stream.encode(frame):
                    container.mux(packet)

            def drive():
                pending = deque()
                with ThreadPoolExecutor(max_workers=4) as compose_pool, ThreadPoolExecutor(max_workers=1) as encode_pool:
                    for index, signal in enumerate(frame_signals(tracks, duration, s, ffmpeg, cache)):
                        if len(pending) >= slot_count:
                            pending.popleft().result()
                        slot = index % slot_count
                        comp = compose_pool.submit(build_and_compose, index, signal, slot)
                        pending.append(encode_pool.submit(encode_task, comp))
                    for task in pending:
                        task.result()
                    for packet in stream.encode(None):
                        container.mux(packet)

            yield drive

    return run_direct
