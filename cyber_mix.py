"""Optional direct YUV compositor for the 1080p Cyber CPU presets."""
from concurrent.futures import ThreadPoolExecutor
from collections import deque
from contextlib import contextmanager
from fractions import Fraction
import ctypes
import math
import os
import numpy as np
from config import ROOT, run_tool


def can_copy_audio(path, duration):
    """Only remux complete, unshifted AAC tracks. Cuts need sample-accurate trimming."""
    if path.suffix.lower() != ".m4a":
        return False
    import av
    try:
        with av.open(str(path)) as source:
            if len(source.streams.audio) != 1:
                return False
            track = source.streams.audio[0]
            return (track.codec_context.name == "aac" and track.profile == "LC"
                    and track.layout.name == "stereo" and track.rate in (44100, 48000)
                    and track.start_time == 0 and track.duration is not None
                    and abs(float(track.duration * track.time_base) - duration) < .001)
    except (OSError, ValueError, AttributeError):
        return False


def yuv(rgb):
    return np.clip(np.rint(np.asarray(rgb) @ np.array([
        [.257, -.148, .439], [.504, -.291, -.368], [.098, .439, -.071]
    ]) + [16, 128, 128]), 0, 255).astype(np.uint8)


def prepare(work, base, ffmpeg, shake, maxrate, buffer, crf, thin_aligned=False, x264_params=None, fps=30, effect="cyber"):
    dll = ROOT / ".runtime/cyber_mix_v3.dll"
    if not dll.exists():
        dll = ROOT / ".runtime/cyber_mix_v2.dll"
    if os.name != "nt" or not dll.exists():
        return None
    from numpy._core._multiarray_umath import __cpu_features__ as features
    if not all(features.get(key) for key in ("AVX2", "FMA3", "BMI2")):
        return None
    import av
    from video_renderer import techno_background
    lib = ctypes.CDLL(str(dll))
    ptr, num = ctypes.c_void_p, ctypes.c_int
    lib.compose.argtypes = [ptr,num,ptr,ptr,num,num,ptr,ptr,num,ptr,ptr,num]
    lib.compose.restype = None
    rest, peak, offset = techno_background(1920, 1080, effect, shake)
    pw, ph = map(int, peak.split("=")[1].split(":")[:2])
    graph = (f"format=yuv420p,setsar=1,split[r][p];[r]{rest},format=rgb24,format=yuv420p[rout];"
             f"[p]{peak},format=rgb24,format=yuv420p[pout]")
    command = [ffmpeg, "-v", "error", "-y", "-i", str(base), "-filter_complex", graph]
    layers = []
    for name in ("rout", "pout"):
        path = work / (name + ".yuv")
        command += ["-map", f"[{name}]", "-frames:v", "1", "-f", "rawvideo", str(path)]
        layers.append(path)
    run_tool(command, cwd=work)
    try:
        still, zoom = (np.fromfile(f, np.uint8) for f in layers)
    finally:
        for layer in layers:
            layer.unlink(missing_ok=True)
    if pw < 1920 or ph < 1080 or pw % 2 or ph % 2 or still.size != 1920*1080*3//2 or zoom.size != pw*ph*3//2:
        raise ValueError("Unexpected Cyber background dimensions")
    x = np.arange(1920) + .5
    knots = np.linspace(0,1920,192)
    ramps = []
    for stops in ([(255,0,128),(180,50,220),(13,229,255)], [(255,160,210),(220,180,255),(160,245,255)]):
        ramps.append(yuv(np.column_stack([np.interp(x,[0,960,1920],c) for c in zip(*stops)])))
    gradients = np.ascontiguousarray(np.array(ramps).transpose(2,0,1))
    wave = np.zeros((2,1920), np.float32)

    slot_count = 4
    mask_pool = [np.zeros((1080, 1920), np.uint8) for _ in range(slot_count)]
    color_pool = [np.zeros((3, 256, 2), np.uint8) for _ in range(slot_count)]
    for c in color_pool:
        c[:, 11:13, 0] = yuv([[0, 229, 255], [120, 245, 255]]).T
    frame_pool = [av.VideoFrame(1920, 1080, "yuv420p") for _ in range(slot_count)]
    plane_ptrs = [
        [(plane.buffer_ptr, plane.line_size, 1 if i == 0 else 2, i)
         for i, plane in enumerate(frame.planes)]
        for frame in frame_pool
    ]

    def compose(index, pulse, slot_mask, rgba_bytes, curves, slot):
        slot_colors = color_pool[slot]
        slot_wave = wave
        if curves is not None:
            slot_wave = np.empty((2, 1920), np.float32)
            for target, values in zip(slot_wave, curves):
                target[:] = 1080 - np.interp(x, knots, values)
            if not np.isfinite(slot_wave).all() or slot_wave.min() < 4:
                raise ValueError("Invalid Cyber wave")
        rgba = np.frombuffer(rgba_bytes, np.uint8).reshape(256, 4)
        count = 11 if curves is not None else 16
        slot_colors[:, :count, 0] = yuv(rgba[:count, 2::-1]).T
        slot_colors[:, :count, 1] = rgba[:count, 3]
        frame = frame_pool[slot]
        frame.pts = index
        dx, dy = [min(size, max(0, round(size/2 + offset*math.sin(index/fps*rate)))) & ~1
                  for size, rate in ((pw-1920, 37), (ph-1080, 43))]
        a, b = still.ctypes.data, zoom.ctypes.data
        pulse_byte = round(pulse * 255)
        mask_ptr = slot_mask.ctypes.data
        mode = 2 if thin_aligned else int(curves is None)
        for ptr_buf, line_sz, scale, plane_idx in plane_ptrs[slot]:
            pitch = pw // scale
            lib.compose(ptr_buf, line_sz, a, b+(dy//scale)*pitch+dx//scale,
                        pitch, pulse_byte, mask_ptr, slot_colors[plane_idx].ctypes.data,
                        scale, slot_wave.ctypes.data, gradients[plane_idx].ctypes.data, mode)
            a += (1920*1080)//(scale*scale)
            b += (pw*ph)//(scale*scale)
        return frame

    @contextmanager
    def output(pipe):
        # Timestamp packets before forwarding to FFmpeg, so the audio encoder
        # can keep up and progress remains accurate on multi-hour mixes.
        with av.open(pipe, "w", format="mpegts", options={"mpegts_copyts":"1"}) as container:
            stream = container.add_stream("libx264", rate=fps)
            codec = stream.codec_context
            codec.width, codec.height, codec.pix_fmt = 1920, 1080, "yuv420p"
            codec.time_base, codec.framerate = Fraction(1,fps), Fraction(fps,1)
            # Leave 2 logical threads for Python FFT/Pillow drawing, AVX2 compose,
            # and FFmpeg muxing so libx264 threads are not preempted mid-macroblock.
            codec.thread_count = min(16, max(4, (os.cpu_count() or 4) - 2))
            codec.colorspace, codec.color_primaries, codec.color_trc, codec.color_range = 6,1,1,1
            options = {"preset":"ultrafast", "crf":crf, "maxrate":maxrate, "bufsize":buffer}
            if x264_params:
                options["x264-params"] = x264_params
            codec.options = options
            codec.open()

            def encode_task(composed_future):
                frame = composed_future.result()
                for packet in stream.encode(frame):
                    container.mux(packet)

            pending = deque()
            with ThreadPoolExecutor(max_workers=1) as compose_pool, ThreadPoolExecutor(max_workers=1) as encode_pool:
                def submit(pipe, index, pulse, mask, palette, curves=None):
                    if mask.shape != (1080, 1920) or mask.dtype != np.uint8 or not mask.flags.c_contiguous:
                        raise ValueError("Invalid Cyber mask")
                    if len(pending) >= slot_count:
                        pending.popleft().result()
                    slot = index % slot_count
                    slot_mask = mask_pool[slot]
                    if thin_aligned:
                        np.copyto(slot_mask[45:105], mask[45:105])
                        np.copyto(slot_mask[565:1000], mask[565:1000])
                    else:
                        np.copyto(slot_mask, mask)
                    if curves is not None:
                        curves = tuple(np.array(c, copy=True) for c in curves)
                    comp = compose_pool.submit(compose, index, pulse, slot_mask, bytes(palette), curves, slot)
                    pending.append(encode_pool.submit(encode_task, comp))
                yield submit
                for task in pending:
                    task.result()
                for packet in stream.encode(None):
                    container.mux(packet)
    return output
