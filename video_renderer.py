"""Streaming FFmpeg graph, animated progress, and atomic MP4 publication."""
from __future__ import annotations

from config import VIZZY

from pathlib import Path
from dataclasses import replace
import os
import subprocess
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
    peak = {"aura_wave": 1.05, "pulse": 1.14, "glitch": 1.12, "dream": 1.075, "strobe": 1.12, "mix": 1.16, "cyber": 1.18}.get(effect, 1.14)
    zoom = 1.025 + (peak - 1.025) * max(0, shake)
    peak_w, peak_h = round(width * zoom / 2) * 2, round(height * zoom / 2) * 2
    factor = {"aura_wave": .3, "pulse": 1., "glitch": 1.35, "dream": .45, "strobe": .85, "mix": 1.0, "cyber": 1.25}.get(effect, 1.)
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
                 techno_beat_style: str = "classic", vizzy_motion: bool = False) -> str:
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
    if techno and techno_effect in VIZZY:
        show_timeline_bar = show_timeline_times = False
        parts = [base + "," + loop + "[background]", "[4:v]format=rgba[techsrc]"]
        if vizzy_motion:
            parts[0:1] = [f"[0:v]fps={L.fps},scale={L.width}:{L.height},setsar=1[moving]",
                          f"[2:v]scale={L.width}:{L.height},format=rgba[fg]",
                          "[moving][fg]overlay[background]"]
    elif techno:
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
                 title_offset_y: int = 0, subtitle_offset_y: int = 0,
                 phonk_aura: dict | None = None, aura_tracks: list | None = None,
                 aura_cache: Path | None = None, aura_accelerated: bool = False) -> None:
    neon24 = render_preset == "neon24"
    if neon24:
        if visualizer_mode != "techno" or techno_effect not in {"cyber", "dream"} or techno_beat_style != "classic":
            raise ValueError("Neon 24 fps requires Cyber or Dream classic")
        render_preset = "fast"
    if render_preset not in {"balanced", "fast", "draft"}:
        raise ValueError("Unknown render preset: " + render_preset)
    L = render_layout(style, 24 if neon24 or render_preset == "draft" else 30,
                      720 if render_preset == "draft" else 1080, timeline_width, timeline_offset,
                      composition_side)
    aura = visualizer_mode == "techno" and techno_effect == "phonk-aura"
    if aura:
        from phonk_aura import options, stream_frames
        aura_settings = options(phonk_aura)
        L = replace(L, width=aura_settings["output_height"]*16//9, height=aura_settings["output_height"],
                    fps=aura_settings["fps"])
    encoder = encoder or ("h264_nvenc" if gpu else "libx264")
    if encoder not in {"libx264", "h264_amf", "h264_nvenc"}:
        raise ValueError("Unknown video encoder: " + encoder)
    filter_threads = min(6, max(2, (os.cpu_count() or 4) // 2)) if visualizer_mode == "techno" else 2
    intro_frames = None
    scene = None
    if aura and aura_accelerated and render_preset == "fast":
        from phonk_aura import gpu_scene
        try:
            scene = gpu_scene(work, aura_settings, ffmpeg)
        except subprocess.TimeoutExpired:
            pass
    if aura:
        graph = "[0:v]format=yuv420p[vout];[1:a]anull[aout]"
        command = [ffmpeg, "-hide_banner", "-loglevel", "info", "-nostdin", "-y",
                   "-filter_complex_threads", str(filter_threads), "-f", "rawvideo", "-pixel_format", "rgb24",
                   "-video_size", f"{L.width}x{L.height}", "-framerate", str(L.fps), "-i", "pipe:0", "-i", str(audio)]
        if scene:
            packet_size, graph, scene_writer = scene
            command[1:1] = ["-init_hw_device", "opencl=gpu:,device_type=gpu", "-filter_hw_device", "gpu"]
            command[command.index("rgb24")] = "yuv420p"
            command[command.index("-video_size")+1] = packet_size
            command += ["-framerate", str(L.fps), "-i", str(work / "aura-backdrop.bmp"),
                        "-framerate", str(L.fps), "-i", str(work / "artwork.png"),
                        "-framerate", str(L.fps), "-i", str(work / "aura-ramp.bmp")]
    else:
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
        clip = Path(__file__).parent / "assets" / "vizzy" / (techno_effect + ".mp4")
        foreground = work / "vizzy-foreground.png"
        motion = visualizer_mode == "techno" and techno_effect in VIZZY and clip.is_file() and foreground.is_file()
        graph = build_filter(total, color, particles is not None, style, L.fps,
                             720 if render_preset == "draft" else 1080, render_preset != "balanced", True,
                             timeline_width, timeline_offset, show_timeline_times, show_timeline_bar,
                             visualizer_mode, techno_effect, techno_shake, intro_animation, composition_side,
                             intro_frames is not None, techno_beat_style, motion)
        wave_width = L.wave_w if render_preset == "balanced" else L.wave_w // 2
        effective_style = normalize_beat_style(techno_beat_style, techno_effect)
        geom = overlay_geometry_for_style(effective_style, L.width, L.height, techno_effect)
        static_inputs = visualizer_mode == "techno" and techno_effect in VIZZY
        command = [ffmpeg, "-hide_banner", "-loglevel", "info", "-nostdin", "-y",
                   "-filter_complex_threads", str(filter_threads), *(["-stream_loop", "-1"] if motion else ["-framerate", str(L.fps)]),
                   "-i", str(clip if motion else base), "-i", str(audio), "-framerate", str(L.fps),
                   "-i", str(foreground if motion else base if static_inputs else work / "playhead.png"), "-framerate", str(L.fps),
                   "-i", str(base if static_inputs else work / "progress-mask.png"),
                   "-f", "rawvideo", "-pixel_format", geom.pixel_format if visualizer_mode == "techno" else "gray",
                   "-video_size", f"{geom.pipe_w}x{geom.pipe_h}" if visualizer_mode == "techno" else f"{wave_width}x{L.wave_h}",
                   "-framerate", str(L.fps), "-i", "pipe:0"]
    (work / "render.ffgraph").write_text(graph, encoding="utf8")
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
    cyber_hd = bounded_mix and techno_effect == "cyber"
    if cyber_hd:
        # Cap Cyber bitrate so 1-hour mixes stay compact (~3.5-4.5 GB) while
        # retaining detail via CABAC/8x8dct/deblock/bframes tuning.
        mix_maxrate, mix_buffer = ("16M", "32M") if render_preset == "balanced" else ("10M", "20M")
        mix_target = "12M" if render_preset == "balanced" else "8M"
    techno_fast_x264 = "cabac=1:deblock=1:8x8dct=1:bframes=0"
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
        # Fast Techno uses ultrafast with CABAC/deblock/8x8dct/2 bframes enabled
        # to preserve sharpness at compact 8-10 Mbps VBV ceilings.
        # Draft: ultrafast with CRF 23
        preset_map = {"balanced": "veryfast", "fast": "superfast", "draft": "ultrafast"}
        if visualizer_mode == "techno":
            preset_map["fast"] = "ultrafast"
        crf_map = {"balanced": "20", "fast": "21", "draft": "23"}
        if cyber_hd and render_preset == "fast":
            crf_map["fast"] = "23"
        threads_count = min(16, max(4, os.cpu_count() or 4))
        command += ["-c:v", "libx264", "-preset", preset_map.get(render_preset, "superfast"),
                    "-threads", str(threads_count),
                    "-crf", crf_map.get(render_preset, "21")]
        if cyber_hd and render_preset == "fast":
            command += ["-x264-params", techno_fast_x264]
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
    if aura:
        writer = lambda pipe: stream_frames(pipe, work, aura_settings, aura_tracks or [(audio,total)],
                                           render_duration, ffmpeg, aura_cache or work / "aura-analysis")
        if scene:
            writer = lambda pipe: scene_writer(pipe, aura_tracks or [(audio,total)], render_duration,
                                               aura_cache or work / "aura-analysis")
    elif visualizer_mode == "techno":
        writer = lambda pipe: stream_techno_overlay(pipe, audio, ffmpeg, render_duration,
                                                     geom.hud_w, geom.hud_h, L.width, font,
                                                     techno_text, techno_color, techno_bounce,
                                                     techno_sensitivity, L.fps, work / "spectrum.log",
                                                     techno_effect, techno_shake, techno_beat_style,
                                                     compact_bottom=geom.compact_bottom,
                                                     palette_bottom=(geom.pixel_format == "pal8"),
                                                     canvas_height=L.height,
                                                     transport_height=geom.pipe_h, wave_strength=wave_strength)
    else:
        writer = lambda pipe: stream_spectrum(pipe, audio, ffmpeg, render_duration,
                                               wave_width, L.wave_h, color, L.fps,
                                               wave_strength, work / "spectrum.log", alpha_only=True)
    direct_writer = None
    copy_audio = None
    neon = techno_beat_style == "classic" and techno_effect in {"cyber", "dream"}
    if aura and not scene and encoder == "libx264" and render_preset in {"fast", "balanced", "draft"}:
        try:
            from aura_mix import can_copy_audio, prepare as prepare_aura
            if render_preset == "balanced":
                aura_args = ("16M", "32M", "20", "veryfast", None)
            elif render_preset == "draft":
                aura_args = ("6M", "12M", "23", "ultrafast", "bframes=0")
            else:
                aura_args = ("10M", "20M", "23", "ultrafast", techno_fast_x264)
            aura_direct = prepare_aura(work, aura_settings, *aura_args)
            if aura_direct is not None:
                tracks = aura_tracks or [(audio, total)]
                cache_dir = aura_cache or work / "aura-analysis"
                copy_audio = can_copy_audio
                def encode_aura(pipe):
                    with aura_direct(pipe, tracks, render_duration, cache_dir, ffmpeg) as drive:
                        drive()
                direct_writer = encode_aura
        except (ImportError, OSError, RuntimeError, ValueError, AttributeError) as exc:
            print(f"Aura CPU fallback: {exc}", flush=True)
    elif (visualizer_mode == "techno"
            and (neon or techno_effect == "cyber" and techno_beat_style in {"cyber_wave", "veed_formation_aligned", "veed_formation_thin_aligned"})
            and render_preset == "fast" and encoder == "libx264" and not particles and (neon or not show_timeline_bar)):
        try:
            from cyber_mix import can_copy_audio, prepare
            cyber_direct = prepare(work, base, ffmpeg, techno_shake, "16M" if neon else mix_maxrate,
                                   "32M" if neon else mix_buffer, crf_map["fast"], fps=L.fps, effect=techno_effect,
                                   thin_aligned=techno_beat_style == "veed_formation_thin_aligned",
                                   x264_params="merange=4" if neon else techno_fast_x264)
            if cyber_direct is not None:
                copy_audio = can_copy_audio
                def encode_cyber(pipe):
                    with cyber_direct(pipe) as submit:
                        stream_techno_overlay(pipe, audio, ffmpeg, render_duration, L.width, L.height,
                                              L.width, font, techno_text, techno_color, techno_bounce,
                                              techno_sensitivity, L.fps, work / "spectrum.log", techno_effect,
                                              techno_shake, techno_beat_style, palette_bottom=True,
                                              canvas_height=L.height, submit_cyber=submit,
                                              timeline=(L,total,style=="youtube",show_timeline_times) if show_timeline_bar else None)
                direct_writer = encode_cyber
        except (ImportError, OSError, RuntimeError, ValueError, AttributeError) as exc:
            print(f"Cyber CPU fallback: {exc}", flush=True)
    if direct_writer:
        audio_args = (["-c:a", "copy"] if copy_audio(audio, render_duration) else
                      ["-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2"])
        # Reserve the sample tables up front instead of relocating gigabytes
        # of media after encoding. Fall back to faststart for very long files.
        tables = (["-moov_size", str(65536 + int(2048 * render_duration))]
                  if render_duration <= 14400 else ["-movflags", "+faststart"])
        mux = [ffmpeg, "-hide_banner", "-nostdin", "-y", "-f", "mpegts", "-analyzeduration", "800000", "-probesize", "6M",
               "-i", "pipe:0", "-i", str(audio), "-map", "0:v", "-map", "1:a:0", "-c:v", "copy",
               *audio_args, "-t", f"{render_duration:.9f}", *tables]
        if progress_file:
            mux += ["-progress", str(progress_file), "-stats_period", "1"]
        try:
            run_tool(mux + [str(partial)], cwd=work, log=work / "ffmpeg.log", input_writer=direct_writer)
        except (OSError, RuntimeError, ValueError, AttributeError) as exc:
            # Preserve diagnostics if the optional library/driver fails mid-stream.
            (work / ("aura-fallback.log" if aura else "cyber-fallback.log")).write_text(str(exc), encoding="utf8")
            direct_writer = None
    if not direct_writer:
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
