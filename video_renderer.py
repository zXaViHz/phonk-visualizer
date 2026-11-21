"""Streaming FFmpeg graph, animated progress, and atomic MP4 publication."""
from __future__ import annotations

from pathlib import Path
from dataclasses import replace
import os
import shutil

from config import customize_timeline, run_tool, timestamp
from reactive_spectrum import stream_spectrum
from techno_visualizer import stream_techno_overlay, bottom_strip_height, overlay_geometry_for_style
from veed_styles_core import normalize_beat_style


def render_layout(style: str, fps: int, output_height: int = 1080,
                  timeline_width: int = 100, timeline_offset: int = 0,
                  composition_side: str = "right"):
    layout = customize_timeline(style, timeline_width, timeline_offset, composition_side)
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


def techno_background(width: int, height: int, effect: str, shake: float):
    """One source for the exported and live-preview background layers."""
    rest_w, rest_h = round(width * 1.025 / 2) * 2, round(height * 1.025 / 2) * 2
    peak = {"pulse": 1.14, "glitch": 1.12, "dream": 1.075, "strobe": 1.12, "mix": 1.16, "cyber": 1.18}.get(effect, 1.14)
    zoom = 1.025 + (peak - 1.025) * max(0, shake)
    peak_w, peak_h = round(width * zoom / 2) * 2, round(height * zoom / 2) * 2
    factor = {"pulse": 1., "glitch": 1.35, "dream": .45, "strobe": .85, "mix": 1.0, "cyber": 1.25}.get(effect, 1.)
    base_offset = 32 if effect in {"mix", "cyber"} else 16
    offset = round(base_offset * max(0, shake) * factor)
    rest = (f"scale={rest_w}:{rest_h}:flags=lanczos,crop={width}:{height}:(iw-ow)/2:(ih-oh)/2,"
            "eq=brightness=0:contrast=1.04")
    peak = f"scale={peak_w}:{peak_h}:flags=lanczos,eq=brightness=0.22:contrast=1.22:saturation=1.35"
    return rest, peak, offset


def build_filter(total: float, color: tuple[int, int, int], particles: bool = False,
                 style: str = "classic", fps: int = 30, output_height: int = 1080,
                 compact_wave: bool = False, alpha_wave: bool = False,
                 timeline_width: int = 100, timeline_offset: int = 0,
                 show_timeline_times: bool = True, show_timeline_bar: bool = True,
                 visualizer_mode: str = "phonk", techno_effect: str = "pulse",
                 techno_shake: float = .65, intro_animation: bool = True,
                 composition_side: str = "right", intro_frames_input: bool = False,
                 techno_beat_style: str = "classic") -> str:
    L = render_layout(style, fps, output_height, timeline_width, timeline_offset, composition_side)
    techno = visualizer_mode == "techno"
    reference = style == "youtube"
    dot_size = 26 if output_height == 720 else 40
    dot_half = dot_size // 2
    # Animate only the lower strip, then composite onto the still once per frame.
    # Particle backgrounds move over the full frame and keep the original path.
    strip_x = 0 if particles or techno else L.wave_x
    strip_y = 0 if particles or techno else min(L.timer_y, L.bar_y - dot_half) // 2 * 2
    strip_w = max(L.wave_w, L.bar_x + L.bar_w + dot_half - strip_x)
    strip_h = (max(L.wave_y + L.wave_h, L.bar_y + dot_half + L.bar_h) - strip_y + 1) // 2 * 2
    x_bar, y_bar = L.bar_x - strip_x, L.bar_y - strip_y
    x_wave, y_wave = L.wave_x - strip_x, L.wave_y - strip_y
    theme = "0x" + "".join(f"{c:02X}" for c in color)
    duration = f"{total:.9f}"
    # Decode/convert still images once. Keep full-frame composition in YUV;
    # only the small transparent overlays need alpha and RGB conversion.
    base = (f"[0:v]scale={L.width}:{L.height}:flags=lanczos," if output_height == 720 else "[0:v]")
    base += f"format={'yuv420p' if techno else 'rgba' if particles else 'yuv420p'},setsar=1"
    loop = f"loop=loop=-1:size=1:start=0,setpts=N/({L.fps}*TB)"
    if techno:
        rest_filter, peak_filter, shake_px = techno_background(L.width, L.height, techno_effect, techno_shake)
        if shake_px == 0:
            parts = [base + ",split[reststill][peakstill]",
                     f"[reststill]{rest_filter},{loop}[restbg]",
                     f"[peakstill]{peak_filter},crop={L.width}:{L.height}:(iw-ow)/2:(ih-oh)/2,{loop}[peakbg]",
                     "[4:v]format=rgba,split[techsrc][pulsesrc]",
                     "[pulsesrc]crop=1:1:0:0,format=gbrap,extractplanes=g,split=3[py][pu][pv]",
                     f"[py]scale={L.width}:{L.height}:flags=neighbor[pym]",
                     f"[pu]scale={L.width//2}:{L.height//2}:flags=neighbor[pum]",
                     f"[pv]scale={L.width//2}:{L.height//2}:flags=neighbor[pvm]",
                     "[pym][pum][pvm]mergeplanes=0x001020:yuv420p[pulse]",
                     "[restbg][peakbg][pulse]maskedmerge[reactivebg]"]
        else:
            parts = [base + ",split[reststill][peakstill]",
                     f"[reststill]{rest_filter},{loop}[restbg]",
                     f"[peakstill]{peak_filter},{loop}[peakscaled]",
                     f"[peakscaled]crop={L.width}:{L.height}:(iw-ow)/2+{shake_px}*sin(t*37):(ih-oh)/2+{shake_px}*sin(t*43)[peakbg]",
                     "[4:v]format=rgba,split[techsrc][pulsesrc]",
                     "[pulsesrc]crop=1:1:0:0,format=gbrap,extractplanes=g,split=3[py][pu][pv]",
                     f"[py]scale={L.width}:{L.height}:flags=neighbor[pym]",
                     f"[pu]scale={L.width//2}:{L.height//2}:flags=neighbor[pum]",
                     f"[pv]scale={L.width//2}:{L.height//2}:flags=neighbor[pvm]",
                     "[pym][pum][pvm]mergeplanes=0x001020:yuv420p[pulse]",
                     "[restbg][peakbg][pulse]maskedmerge[reactivebg]"]
        if particles:
            parts += ["[reactivebg]format=rgba[base]",
                      f"[5:v]fps={L.fps},scale={L.width}:{L.height}:force_original_aspect_ratio=increase,"
                      f"crop={L.width}:{L.height},setsar=1,format=rgba,"
                      f"drawbox=x={L.card_x}:y={L.card_y}:w={L.card_w}:h={L.card_h}:color=black:t=fill[particles]",
                      "[base][particles]blend=all_mode=screen:all_opacity=0.35[background]"]
        else:
            parts += ["[reactivebg]format=yuv420p[background]"]
    else:
        background_chain = f",{loop}[base]" if particles else ",split[still][section]"
        parts = [base + background_chain]
    if show_timeline_bar:
        mask_tail = ",split[roundmask][railmask]" if techno else "[roundmask]"
        parts += [f"[2:v]scale={dot_size}:{dot_size},format=yuva420p,{loop}[dot]",
                  f"[3:v]scale={L.bar_w}:{L.bar_h},format=gray,{loop}{mask_tail}"]
    if particles and not techno:
        parts += [
            f"[5:v]fps={L.fps},scale={L.width}:{L.height}:force_original_aspect_ratio=increase,"
            f"crop={L.width}:{L.height},setsar=1,format=rgba,"
            # Mask particles inside the card; blend only on the outer background.
            f"drawbox=x={L.card_x}:y={L.card_y}:w={L.card_w}:h={L.card_h}:color=black:t=fill[particles]",
            "[base][particles]blend=all_mode=screen:all_opacity=0.35[background]",
        ]
    elif not techno:
        parts += [f"[still]{loop}[canvas]",
                  f"[section]crop={strip_w}:{strip_h}:{strip_x}:{strip_y},{loop}[background]"]
    elapsed_color = "0xD0D7D0" if reference else theme
    timer_options = (f"fontfile=timer-font.ttf:x={x_bar + (4 if reference else 0)}:"
                     f"y={L.timer_y - strip_y}:fontsize={L.timer_size}:fontcolor={elapsed_color}")
    time_filters = []
    if show_timeline_bar and show_timeline_times and reference and total >= 3600:
        time_filters = [
            f"drawtext={timer_options}:text='{elapsed_expression(False)}':enable='lt(t,3600)'",
            f"drawtext={timer_options}:text='{elapsed_expression(True)}':enable='gte(t,3600)'"
        ]
    elif show_timeline_bar and show_timeline_times:
        time_filters = [f"drawtext={timer_options}:text='{elapsed_expression(total >= 3600)}'"]
    if show_timeline_bar and show_timeline_times:
        time_filters.append(
            f"drawtext=fontfile=timer-font.ttf:textfile=total-time.txt:expansion=none:"
            f"x={x_bar + L.bar_w - (10 if reference else 0)}-text_w:"
            f"y={L.timer_y - strip_y}:fontsize={L.timer_size}:fontcolor={elapsed_color}"
        )
    if techno:
        effective_style = normalize_beat_style(techno_beat_style, techno_effect)
        geom = overlay_geometry_for_style(effective_style, L.width, L.height, techno_effect)
        parts += ["[1:a]anull[aout]", "[techsrc]format=yuva420p[techhud]",
                  f"[background][techhud]overlay={geom.overlay_x}:{geom.overlay_y}:format=yuv420[withwave]"]
    elif alpha_wave:
        width = L.wave_w // 2 if compact_wave else L.wave_w
        parts += [f"color=c={theme}:s={width}x{L.wave_h}:r={L.fps},format=yuv420p[wavecolor]",
                  "[wavecolor][4:v]alphamerge[waveinput]"]
    if not techno:
        wave_input = "[waveinput]" if alpha_wave else "[4:v]"
        parts += [
            "[1:a]anull[aout]",
            (f"{wave_input}scale={L.wave_w}:{L.wave_h}:flags=bilinear,format=yuva420p[wave]"
             if compact_wave else f"{wave_input}format=yuva420p[wave]"),
            f"[background][wave]overlay={x_wave}:{y_wave}:format=yuv420[withwave]",
        ]
    if show_timeline_bar:
        # Slide a clipped fill across the static rail and keep the same geometry
        # as preview. Skipping these filters removes the bar from new exports.
        timeline_source = "[withwave]"
        if techno:
            rail_color = "0xA0AFA0" if reference else theme
            rail_opacity = ".86" if reference else ".82"
            tl_box_w = L.bar_w + dot_size
            tl_box_h = max(dot_size, L.bar_h)
            bar_rel_x = dot_half
            bar_rel_y = (tl_box_h - L.bar_h) // 2
            dot_rel_y = (tl_box_h - dot_size) // 2
            box_x = L.bar_x - bar_rel_x
            box_y = L.bar_y - bar_rel_y
            parts += [
                f"color=c={rail_color}@{rail_opacity}:s={L.bar_w}x{L.bar_h}:r={L.fps},format=rgba[railrgb]",
                "[railrgb][railmask]alphamerge[staticrail]",
                f"color=c=black@0:s={L.bar_w}x{L.bar_h}:r={L.fps},format=rgba[viewport]",
                f"color=c={theme}:s={L.bar_w}x{L.bar_h}:r={L.fps},format=rgba[fill]",
                f"[viewport][fill]overlay=x='-{L.bar_w}+{L.bar_w}*min(t/{duration},1)':"
                "y=0:eval=frame:format=auto[rectprogress]",
                "[rectprogress]split=2[progressrgb][progressalpha]",
                "[progressalpha]alphaextract[alpha]",
                "[alpha][roundmask]blend=all_mode=multiply[roundalpha]",
                "[progressrgb][roundalpha]alphamerge[progress]",
                f"color=c=black@0:s={tl_box_w}x{tl_box_h}:r={L.fps},format=rgba[tlbox]",
                f"[tlbox][staticrail]overlay={bar_rel_x}:{bar_rel_y}[tlrail]",
                f"[tlrail][progress]overlay={bar_rel_x}:{bar_rel_y}[tlprogress]",
                f"[tlprogress][dot]overlay=x='{bar_rel_x}-{dot_half}+{L.bar_w}*min(t/{duration},1)':"
                f"y={dot_rel_y}:eval=frame[tlfinal]",
                f"[withwave][tlfinal]overlay={box_x}:{box_y}:format=yuv420[withdot]",
            ]
            timeline_source = "[withdot]"
        else:
            parts += [
                f"color=c=black@0:s={L.bar_w}x{L.bar_h}:r={L.fps},format=rgba[viewport]",
                f"color=c={theme}:s={L.bar_w}x{L.bar_h}:r={L.fps},format=rgba[fill]",
                f"[viewport][fill]overlay=x='-{L.bar_w}+{L.bar_w}*min(t/{duration},1)':"
                "y=0:eval=frame:format=auto[rectprogress]",
                "[rectprogress]split=2[progressrgb][progressalpha]",
                "[progressalpha]alphaextract[alpha]",
                "[alpha][roundmask]blend=all_mode=multiply[roundalpha]",
                "[progressrgb][roundalpha]alphamerge[progress]",
                f"{timeline_source}[progress]overlay={x_bar}:{y_bar}:format=yuv420[withbar]",
                f"[withbar][dot]overlay=x='{x_bar}-{dot_half}+{L.bar_w}*min(t/{duration},1)':"
                f"y={y_bar + L.bar_h // 2 - dot_half}:eval=frame:format=yuv420[withdot]",
            ]
            timeline_source = "[withdot]"
    else:
        timeline_source = "[withwave]"
    parts.append(f"{timeline_source}{','.join(time_filters + ['format=yuv420p'])}[animated]")
    parts += ["[animated]null[composite]" if particles or techno else
              f"[canvas][animated]overlay={strip_x}:{strip_y}:format=yuv420[composite]"]
    if intro_animation and intro_frames_input and total > 0:
        intro_idx = 6 if particles else 5
        parts += [f"[{intro_idx}:v]fps={L.fps},scale={L.card_w}:{L.card_h},format=rgba,"
                  f"trim=end_frame={round(L.fps * 2)},setpts=PTS-STARTPTS[introcard]",
                  f"[composite][introcard]overlay={L.card_x}:{L.card_y}:format=yuv420:"
                  "eof_action=pass:repeatlast=0:shortest=0:enable='lt(t,2)'[vout]"]
    else:
        parts.append("[composite]setsar=1[vout]")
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
                 encoder: str | None = None, render_preset: str = "balanced",
                 timeline_width: int = 100, timeline_offset: int = 0,
                 show_timeline_times: bool = True, show_timeline_bar: bool = True,
                 visualizer_mode: str = "phonk", techno_text: str = "TECHNO MIX",
                 techno_color: tuple[int, int, int] = (57, 255, 20),
                 techno_bounce: float = 1.0, techno_sensitivity: float = 1.0,
                 techno_effect: str = "pulse", techno_shake: float = .65,
                 techno_beat_style: str = "classic",
                 intro_animation: bool = True, composition_side: str = "right",
                 brand: str = "Empire Phonk", subtitle: str = "AURA BOOSTER",
                 heading: str = "AURA", heading_opacity: float = .22,
                 title_scale: int = 100, subtitle_scale: int = 100,
                 title_position_x: int = 0, title_position_y: int = 0,
                 title_offset_y: int = 0, subtitle_offset_y: int = 0) -> None:
    if render_preset not in {"balanced", "fast", "draft"}:
        raise ValueError("Unknown render preset: " + render_preset)
    L = render_layout(style, 24 if render_preset == "draft" else 30,
                      720 if render_preset == "draft" else 1080, timeline_width, timeline_offset,
                      composition_side)
    encoder = encoder or ("h264_nvenc" if gpu else "libx264")
    if encoder not in {"libx264", "h264_amf", "h264_nvenc"}:
        raise ValueError("Unknown video encoder: " + encoder)
    # Copy the font to an ASCII relative name, eliminating drive-letter, quote,
    # comma and backslash escaping from drawtext entirely. All input paths are argv.
    shutil.copyfile(font, work / "timer-font.ttf")
    (work / "total-time.txt").write_text(timestamp(total, total >= 3600), encoding="ascii")
    from intro_animator import generate_intro_frames
    intro_frames = generate_intro_frames(base.parent / "intro_card_clean.png", work, font,
                                         brand, subtitle, heading, color, composition_side,
                                         total, intro_animation and visualizer_mode != "techno",
                                         heading_opacity, title_scale, subtitle_scale,
                                         show_timeline_bar, show_timeline_times,
                                         title_position_x, title_position_y,
                                         timeline_width, timeline_offset, title_offset_y, subtitle_offset_y)
    graph = build_filter(total, color, particles is not None, style, L.fps,
                         720 if render_preset == "draft" else 1080, render_preset != "balanced", True,
                         timeline_width, timeline_offset, show_timeline_times, show_timeline_bar,
                         visualizer_mode, techno_effect, techno_shake, intro_animation, composition_side,
                         intro_frames is not None, techno_beat_style)
    wave_width = L.wave_w if render_preset == "balanced" else L.wave_w // 2
    effective_style = normalize_beat_style(techno_beat_style, techno_effect)
    geom = overlay_geometry_for_style(effective_style, L.width, L.height, techno_effect)
    graph_path = work / "render.ffgraph"
    graph_path.write_text(graph, encoding="utf-8")
    filter_threads = min(6, max(2, (os.cpu_count() or 4) // 2)) if visualizer_mode == "techno" else 2
    command = [ffmpeg, "-hide_banner", "-loglevel", "info", "-nostdin", "-y",
               "-filter_complex_threads", str(filter_threads), "-framerate", str(L.fps),
               "-i", str(base), "-i", str(audio), "-framerate", str(L.fps),
               "-i", str(work / "playhead.png"), "-framerate", str(L.fps),
               "-i", str(work / "progress-mask.png"),
               "-f", "rawvideo", "-pixel_format", geom.pixel_format if visualizer_mode == "techno" else "gray",
               "-video_size", f"{geom.pipe_w}x{geom.pipe_h}" if visualizer_mode == "techno" else f"{wave_width}x{L.wave_h}",
               "-framerate", str(L.fps), "-i", "pipe:0"]
    if particles:
        command += ["-stream_loop", "-1", "-i", str(particles)]
    if intro_frames:
        command += ["-framerate", str(L.fps), "-i", str(intro_frames / "frame_%03d.png")]
    # The bounded graph contains no user paths; pass as one argv item. FFmpeg 9
    # removed the older -filter_complex_script option. Keep a copy for diagnosis.
    command += ["-filter_complex", graph, "-map", "[vout]", "-map", "[aout]"]
    bounded_mix = visualizer_mode == "techno" and render_preset in {"fast", "balanced"}
    mix_target = "10M" if render_preset == "balanced" else "6M"
    mix_maxrate = "12M" if render_preset == "balanced" else "8M"
    mix_buffer = "24M" if render_preset == "balanced" else "16M"
    if encoder == "h264_amf" and bounded_mix:
        if render_preset == "fast":
            command += ["-c:v", encoder, "-usage", "ultralowlatency", "-quality", "speed",
                        "-rc", "cqp", "-qp_i", "21", "-qp_p", "23"]
        else:
            command += ["-c:v", encoder, "-quality", "balanced",
                        "-rc", "vbr_peak", "-b:v", mix_target, "-maxrate", mix_maxrate, "-bufsize", mix_buffer]
    elif encoder == "h264_amf":
        command += ["-c:v", encoder, "-usage", "ultralowlatency", "-quality", "speed",
                    "-rc", "cqp", "-qp_i", "20", "-qp_p", "22"]
    elif encoder == "h264_nvenc":
        command += ["-c:v", encoder, "-preset", "p4" if render_preset == "balanced" else "p2",
                    "-b:v", "4M" if render_preset == "draft" else "6M"]
        if bounded_mix:
            command[command.index("-b:v") + 1] = mix_target
            command += ["-maxrate", mix_maxrate, "-bufsize", mix_buffer]
    else:
        # Full-frame beat motion compression:
        # Balanced: veryfast with CRF 20 (archival quality)
        # Fast: superfast with CRF 21 (ultra-fast rendering preserving 100% 1080p sharpness)
        # Draft: ultrafast with CRF 23
        preset_map = {"balanced": "veryfast", "fast": "superfast", "draft": "ultrafast"}
        crf_map = {"balanced": "20", "fast": "21", "draft": "23"}
        threads_count = min(16, max(4, os.cpu_count() or 4))
        command += ["-c:v", "libx264", "-preset", preset_map.get(render_preset, "superfast"),
                    "-threads", str(threads_count),
                    "-crf", crf_map.get(render_preset, "21")]
        if bounded_mix:
            # Bound complex full-frame motion even when Auto falls back to CPU.
            command += ["-maxrate", mix_maxrate, "-bufsize", mix_buffer]
    partial = work / "render.mp4"
    if progress_file:
        command += ["-progress", str(progress_file), "-stats_period", "1"]
    command += ["-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
                "-colorspace", "smpte170m", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
                "-pix_fmt", "yuv420p", "-r", str(L.fps), "-t", f"{render_duration:.9f}",
                "-shortest", "-movflags", "+faststart", str(partial)]
    print(f"Rendering {render_duration:.2f}s; FFmpeg log: {work / 'ffmpeg.log'}", flush=True)
    if visualizer_mode == "techno":
        writer = lambda pipe: stream_techno_overlay(pipe, audio, ffmpeg, render_duration,
                                                     geom.hud_w, geom.hud_h, L.width, font,
                                                     techno_text, techno_color, techno_bounce,
                                                     techno_sensitivity, L.fps, work / "spectrum.log",
                                                     techno_effect, techno_shake, techno_beat_style,
                                                     compact_bottom=geom.compact_bottom,
                                                     palette_bottom=(geom.pixel_format == "pal8"),
                                                     canvas_height=L.height)
    else:
        writer = lambda pipe: stream_spectrum(pipe, audio, ffmpeg, render_duration,
                                               wave_width, L.wave_h, color, L.fps,
                                               wave_strength, work / "spectrum.log", alpha_only=True)
    run_tool(command, cwd=work, log=work / "ffmpeg.log", input_writer=writer)
    if overwrite:
        partial.replace(output)
    else:
        # Same-volume hard link publishes atomically and fails if output now exists.
        if os.name == "nt":
            partial.rename(output)  # Windows rename refuses an existing destination.
        else:
            os.link(partial, output)
            partial.unlink()
