"""Streaming FFmpeg graph, animated progress, and atomic MP4 publication."""
from __future__ import annotations

from pathlib import Path
from dataclasses import replace
import os
import shutil

from config import get_layout, run_tool, timestamp
from reactive_spectrum import stream_spectrum


def render_layout(style: str, fps: int, output_height: int = 1080):
    layout = get_layout(style)
    if output_height == 720:
        # Even geometry keeps YUV420 crops and overlay positions aligned.
        geometry = {name: max(2, round(getattr(layout, name) / 3) * 2)
                    for name in layout.__dataclass_fields__ if name != "fps"}
        return replace(layout, **geometry, fps=fps)
    return replace(layout, fps=fps)


def elapsed_expression(hours: bool) -> str:
    # eif avoids gmtime's 24-hour wrap. Colon needs two levels of filter escaping.
    h = r"%{eif\:floor(t/3600)\:d\:2}"
    m = r"%{eif\:mod(floor(t/60),60)\:d\:2}"
    s = r"%{eif\:mod(floor(t),60)\:d\:2}"
    return (h + r"\:" if hours else "") + m + r"\:" + s


def build_filter(total: float, color: tuple[int, int, int], particles: bool = False,
                 style: str = "classic", fps: int = 30, output_height: int = 1080,
                 compact_wave: bool = False, alpha_wave: bool = False) -> str:
    L = render_layout(style, fps, output_height)
    reference = style == "youtube"
    dot_size = 26 if output_height == 720 else 40
    dot_half = dot_size // 2
    # Animate only the lower strip, then composite onto the still once per frame.
    # Particle backgrounds move over the full frame and keep the original path.
    strip_x = L.wave_x if not particles else 0
    strip_y = min(L.timer_y, L.bar_y - dot_half) // 2 * 2 if not particles else 0
    strip_w = max(L.wave_w, L.bar_x + L.bar_w + dot_half - strip_x)
    strip_h = (max(L.wave_y + L.wave_h, L.bar_y + dot_half + L.bar_h) - strip_y + 1) // 2 * 2
    x_bar, y_bar = L.bar_x - strip_x, L.bar_y - strip_y
    x_wave, y_wave = L.wave_x - strip_x, L.wave_y - strip_y
    theme = "0x" + "".join(f"{c:02X}" for c in color)
    duration = f"{total:.9f}"
    # Decode/convert still images once. Keep full-frame composition in YUV;
    # only the small transparent overlays need alpha and RGB conversion.
    base = (f"[0:v]scale={L.width}:{L.height}:flags=lanczos," if output_height == 720 else "[0:v]")
    base += f"format={'rgba' if particles else 'yuv420p'},setsar=1"
    loop = f"loop=loop=-1:size=1:start=0,setpts=N/({L.fps}*TB)"
    parts = [base + (f",{loop}[base]" if particles else ",split[still][section]"),
             f"[2:v]scale={dot_size}:{dot_size},format=yuva420p,{loop}[dot]",
             f"[3:v]scale={L.bar_w}:{L.bar_h},format=gray,{loop}[roundmask]"]
    if particles:
        parts += [
            f"[5:v]fps={L.fps},scale={L.width}:{L.height}:force_original_aspect_ratio=increase,"
            f"crop={L.width}:{L.height},setsar=1,format=rgba,"
            # Mask particles inside the card; blend only on the outer background.
            f"drawbox=x={L.card_x}:y={L.card_y}:w={L.card_w}:h={L.card_h}:color=black:t=fill[particles]",
            "[base][particles]blend=all_mode=screen:all_opacity=0.35[background]",
        ]
    else:
        parts += [f"[still]{loop}[canvas]",
                  f"[section]crop={strip_w}:{strip_h}:{strip_x}:{strip_y},{loop}[background]"]
    elapsed_color = "0xD0D7D0" if reference else theme
    timer_options = (f"fontfile=timer-font.ttf:x={x_bar + (4 if reference else 0)}:"
                     f"y={L.timer_y - strip_y}:fontsize={L.timer_size}:fontcolor={elapsed_color}")
    if reference and total >= 3600:
        elapsed_filters = (
            f"drawtext={timer_options}:text='{elapsed_expression(False)}':enable='lt(t,3600)',"
            f"drawtext={timer_options}:text='{elapsed_expression(True)}':enable='gte(t,3600)'"
        )
    else:
        elapsed_filters = f"drawtext={timer_options}:text='{elapsed_expression(total >= 3600)}'"
    if alpha_wave:
        width = L.wave_w // 2 if compact_wave else L.wave_w
        parts += [f"color=c={theme}:s={width}x{L.wave_h}:r={L.fps},format=yuv420p[wavecolor]",
                  "[wavecolor][4:v]alphamerge[waveinput]"]
    wave_input = "[waveinput]" if alpha_wave else "[4:v]"
    parts += [
        "[1:a]anull[aout]",
        (f"{wave_input}scale={L.wave_w}:{L.wave_h}:flags=bilinear,format=yuva420p[wave]"
         if compact_wave else f"{wave_input}format=yuva420p[wave]"),
        f"[background][wave]overlay={x_wave}:{y_wave}:format=yuv420[withwave]",
        # drawbox width is not evaluated per video frame. Slide a solid bar across
        # a transparent, bar-sized viewport, then composite that clipped viewport.
        f"color=c=black@0:s={L.bar_w}x{L.bar_h}:r={L.fps},format=rgba[viewport]",
        f"color=c={theme}:s={L.bar_w}x{L.bar_h}:r={L.fps},format=rgba[fill]",
        f"[viewport][fill]overlay=x='-{L.bar_w}+{L.bar_w}*min(t/{duration},1)':"
        "y=0:eval=frame:format=auto[rectprogress]",
        "[rectprogress]split=2[progressrgb][progressalpha]",
        "[progressalpha]alphaextract[alpha]",
        "[alpha][roundmask]blend=all_mode=multiply[roundalpha]",
        "[progressrgb][roundalpha]alphamerge[progress]",
        f"[withwave][progress]overlay={x_bar}:{y_bar}:format=yuv420[withbar]",
        f"[withbar][dot]overlay=x='{x_bar}-{dot_half}+{L.bar_w}*min(t/{duration},1)':"
        f"y={y_bar + L.bar_h // 2 - dot_half}:eval=frame:format=yuv420[withdot]",
        f"[withdot]{elapsed_filters},"
        f"drawtext=fontfile=timer-font.ttf:textfile=total-time.txt:expansion=none:"
        f"x={x_bar + L.bar_w - (10 if reference else 0)}-text_w:"
        f"y={L.timer_y - strip_y}:fontsize={L.timer_size}:fontcolor={elapsed_color},"
        "format=yuv420p[animated]",
    ]
    parts += ["[animated]null[vout]" if particles else
              f"[canvas][animated]overlay={strip_x}:{strip_y}:format=yuv420[vout]"]
    return ";\n".join(parts)


def check_encoder(ffmpeg: str, gpu: bool = False, encoder: str | None = None) -> str:
    encoder = encoder or ("nvidia" if gpu else "cpu")
    choices = {"cpu": "libx264", "amd": "h264_amf", "nvidia": "h264_nvenc"}
    if encoder == "auto":
        for candidate in ("amd", "nvidia"):
            try:
                return check_encoder(ffmpeg, encoder=candidate)
            except ValueError:
                pass
        return check_encoder(ffmpeg, encoder="cpu")
    encoder = choices.get(encoder, encoder)
    if encoder not in choices.values():
        raise ValueError("Unknown video encoder: " + encoder)
    # Exercise the encoder, including driver availability, before audio processing.
    try:
        run_tool([ffmpeg, "-v", "error", "-nostdin", "-f", "lavfi", "-i",
                  "color=s=1920x1080:r=30", "-frames:v", "1", "-c:v", encoder,
                  "-pix_fmt", "yuv420p", "-f", "null", "-"])
    except RuntimeError as exc:
        raise ValueError(f"Encoder {encoder} is unavailable. Choose Auto / CPU or update the graphics driver.\n"
                         + str(exc)) from exc
    return encoder


def render_video(base: Path, audio: Path, work: Path, output: Path, font: Path,
                 total: float, render_duration: float, color: tuple[int, int, int],
                 ffmpeg: str, gpu: bool = False, particles: Path | None = None,
                 overwrite: bool = False, style: str = "classic",
                 progress_file: Path | None = None, wave_strength: float = 1.25,
                 encoder: str | None = None, render_preset: str = "balanced") -> None:
    if render_preset not in {"balanced", "fast", "draft"}:
        raise ValueError("Unknown render preset: " + render_preset)
    L = render_layout(style, 24 if render_preset == "draft" else 30,
                      720 if render_preset == "draft" else 1080)
    encoder = encoder or ("h264_nvenc" if gpu else "libx264")
    if encoder not in {"libx264", "h264_amf", "h264_nvenc"}:
        raise ValueError("Unknown video encoder: " + encoder)
    # Copy the font to an ASCII relative name, eliminating drive-letter, quote,
    # comma and backslash escaping from drawtext entirely. All input paths are argv.
    shutil.copyfile(font, work / "timer-font.ttf")
    (work / "total-time.txt").write_text(timestamp(total, total >= 3600), encoding="ascii")
    graph = build_filter(total, color, particles is not None, style, L.fps,
                         720 if render_preset == "draft" else 1080, render_preset != "balanced", True)
    wave_width = L.wave_w if render_preset == "balanced" else L.wave_w // 2
    graph_path = work / "render.ffgraph"
    graph_path.write_text(graph, encoding="utf-8")
    command = [ffmpeg, "-hide_banner", "-loglevel", "info", "-nostdin", "-y",
               "-filter_complex_threads", "2", "-framerate", str(L.fps),
               "-i", str(base), "-i", str(audio), "-framerate", str(L.fps),
               "-i", str(work / "playhead.png"), "-framerate", str(L.fps),
               "-i", str(work / "progress-mask.png"),
               "-f", "rawvideo", "-pixel_format", "gray", "-video_size", f"{wave_width}x{L.wave_h}",
               "-framerate", str(L.fps), "-i", "pipe:0"]
    if particles:
        command += ["-stream_loop", "-1", "-i", str(particles)]
    # The bounded graph contains no user paths; pass as one argv item. FFmpeg 9
    # removed the older -filter_complex_script option. Keep a copy for diagnosis.
    command += ["-filter_complex", graph, "-map", "[vout]", "-map", "[aout]"]
    if encoder == "h264_amf":
        command += ["-c:v", encoder, "-quality", "balanced" if render_preset == "balanced" else "speed",
                    "-rc", "cqp", "-qp_i", "20", "-qp_p", "22"]
    elif encoder == "h264_nvenc":
        command += ["-c:v", encoder, "-preset", "p4" if render_preset == "balanced" else "p2",
                    "-b:v", "4M" if render_preset == "draft" else "6M"]
    else:
        command += ["-c:v", "libx264", "-preset", "veryfast" if render_preset == "balanced" else "ultrafast",
                    "-tune", "stillimage", "-crf", "20" if render_preset == "balanced" else "23"]
    partial = work / "render.mp4"
    if progress_file:
        command += ["-progress", str(progress_file), "-stats_period", "1"]
    command += ["-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
                "-pix_fmt", "yuv420p", "-r", str(L.fps), "-t", f"{render_duration:.9f}",
                "-shortest", "-movflags", "+faststart", str(partial)]
    print(f"Rendering {render_duration:.2f}s; FFmpeg log: {work / 'ffmpeg.log'}", flush=True)
    run_tool(command, cwd=work, log=work / "ffmpeg.log",
             input_writer=lambda pipe: stream_spectrum(pipe, audio, ffmpeg, render_duration,
                                                        wave_width, L.wave_h, color, L.fps,
                                                        wave_strength, work / "spectrum.log", alpha_only=True))
    if overwrite:
        partial.replace(output)
    else:
        # Same-volume hard link publishes atomically and fails if output now exists.
        if os.name == "nt":
            partial.rename(output)  # Windows rename refuses an existing destination.
        else:
            os.link(partial, output)
            partial.unlink()
