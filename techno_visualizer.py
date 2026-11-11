"""Streaming Techno HUD frames for the MP4 renderer."""
from __future__ import annotations

import math
import random
import subprocess
from pathlib import Path
from typing import BinaryIO

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from reactive_spectrum import BeatSpectrum, SAMPLE_RATE, _stop


def _tinted(mask: Image.Image, color: tuple[int, int, int], strength: float = 1.0) -> Image.Image:
    alpha = mask.point(lambda value: round(value * strength))
    layer = Image.new("RGBA", mask.size, (*color, 0))
    layer.putalpha(alpha)
    return layer


def _gradient_color(amount: float, accent: tuple[int, int, int]) -> tuple[int, int, int]:
    amount = min(1.0, max(0.0, amount))
    return tuple(round(channel + (255 - channel) * amount * .48) for channel in accent)


def stream_techno_overlay(pipe: BinaryIO, audio: Path, ffmpeg: str, duration: float,
                          width: int, height: int, canvas_width: int, font_path: Path,
                          text: str = "TECHNO MIX", accent: tuple[int, int, int] = (57, 255, 20),
                          bounce: float = 1.0, sensitivity: float = 1.0,
                          fps: int = 30, log: Path | None = None,
                          effect: str = "pulse", shake: float = .65,
                          beat_style: str = "classic") -> None:
    """Decode one audio hop at a time and emit a transparent, compact HUD frame."""
    import tempfile

    text = " ".join(text.split()).upper()[:40] or "TECHNO MIX"
    profiles = {"pulse": {"shake": 1.0, "hud_scale": .065, "release": .78},
                "glitch": {"shake": 1.35, "hud_scale": .08, "release": .76},
                "dream": {"shake": .45, "hud_scale": .035, "release": .84},
                "strobe": {"shake": .85, "hud_scale": .075, "release": .75}}
    profile = profiles.get(effect, profiles["pulse"])
    width += width % 2
    height += height % 2
    font_size = max(16, round(canvas_width * .052))
    font = ImageFont.truetype(str(font_path), font_size)
    tracking = max(1, round(font_size * .08))
    glyph_width = sum(font.getlength(char) for char in text) + tracking * max(0, len(text) - 1)
    while glyph_width > width * .84 and font_size > 18:
        font_size -= 2
        font = ImageFont.truetype(str(font_path), font_size)
        tracking = max(1, round(font_size * .08))
        glyph_width = sum(font.getlength(char) for char in text) + tracking * max(0, len(text) - 1)
    text_width = min(width * .92, glyph_width)
    spectrum_width = min(width * .78, text_width * 1.12)
    step = spectrum_width / 56
    bar_width = max(2.5, step * .52)
    max_height = font_size * .86
    center_x, center_y = width / 2, height * .76
    top_y, bottom_y = center_y - font_size * .72, center_y + font_size * .72

    text_mask = Image.new("L", (width, height))
    text_draw = ImageDraw.Draw(text_mask)
    x = center_x - glyph_width / 2
    for char in text:
        text_draw.text((round(x), round(center_y - font_size * .52)), char, font=font, fill=255)
        x += font.getlength(char) + tracking
    outer_glow = _tinted(text_mask.filter(ImageFilter.GaussianBlur(28)), accent, .78)
    pulse_glow = _tinted(text_mask.filter(ImageFilter.GaussianBlur(54)), accent, .88)
    rim_glow = _tinted(text_mask.filter(ImageFilter.GaussianBlur(12)), accent, .8)
    highlight = tuple(round(channel + (255 - channel) * .48) for channel in accent)
    core_color = tuple(round(channel + (255 - channel) * .25) for channel in accent)
    rim = _tinted(text_mask.filter(ImageFilter.MaxFilter(3)), highlight, .9)
    core = _tinted(text_mask, core_color, 1)
    gradient_top = Image.new("RGBA", (width, height))
    gradient_bottom = Image.new("RGBA", (width, height))
    gradient_top_draw, gradient_bottom_draw = ImageDraw.Draw(gradient_top), ImageDraw.Draw(gradient_bottom)
    for row in range(height):
        gradient_top_draw.line((0, row, width, row), fill=(*_gradient_color((top_y-row)/max_height, accent), 255))
        gradient_bottom_draw.line((0, row, width, row), fill=(*_gradient_color((row-bottom_y)/max_height, accent), 255))

    rng = random.Random(613)
    particles = [{"x": rng.random(), "y": rng.random(), "r": 1.5 + rng.random() * 4.5,
                  "vx": (rng.random() - .5) * .0006,
                  "vy": .0004 + rng.random() * .0012,
                  "alpha": .2 + rng.random() * .55}
                 for _ in range(40)]
    smooth_bars = np.zeros(28, dtype=np.float32)
    spectrum = BeatSpectrum(sample_rate=SAMPLE_RATE, fps=fps, transient=False)
    previous_kick = pulse = kick_average = 0.0
    bottom_smooth = np.zeros(32, dtype=np.float32)
    last_beat_frame = -fps
    frame_count = math.ceil(duration * fps)
    position = 0
    with (log.open("w+b") if log else tempfile.TemporaryFile()) as errors:
        decoder = subprocess.Popen([ffmpeg, "-v", "error", "-nostdin", "-i", str(audio),
                                    "-t", f"{duration:.9f}", "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE),
                                    "-af", "asetpts=N/SR/TB", "-f", "f32le", "pipe:1"],
                                   stdout=subprocess.PIPE, stderr=errors)
        try:
            for frame_index in range(frame_count):
                next_position = round((frame_index + 1) * SAMPLE_RATE / fps)
                expected = (next_position - position) * 4
                chunks = bytearray()
                while len(chunks) < expected:
                    chunk = decoder.stdout.read(expected - len(chunks))
                    if not chunk:
                        break
                    chunks.extend(chunk)
                if len(chunks) < expected:
                    chunks.extend(b"\0" * (expected - len(chunks)))
                samples = np.frombuffer(chunks, dtype="<f4")
                values = spectrum.update(samples, 1.0)
                position = next_position

                magnitudes = np.abs(np.fft.rfft(spectrum.history * spectrum.window)) * spectrum.window_scale
                # Linear bass energy preserves kick transients even in loud,
                # compressed masters where log-frequency values saturate.
                kick = min(1.0, float(np.sqrt(np.sum(magnitudes[2:9] ** 2))) * 3)
                rise = kick - previous_kick
                onset = (kick > .025 and frame_index-last_beat_frame > fps*.17
                         and (rise > max(.025, kick_average*.12)
                              or kick > max(.06, kick_average*1.45)))
                pulse *= math.exp(-1/(fps*(.16 if effect == "dream" else .095)))
                if onset:
                    last_beat_frame = frame_index
                    pulse = min(1.0, (.65 + kick * .8) * bounce)
                kick_average += (kick-kick_average)*(1-math.exp(-1/(fps*.35)))
                previous_kick = kick

                if effect == "mix" or beat_style != "classic":
                    # Full-width beat strip leaves the supplied artwork unobscured.
                    style = "blocks" if beat_style == "classic" else beat_style
                    # Match the center-out frequency order used by the browser.
                    raw_bars = np.array([values[min(len(values)-1, round((i/31)**1.7*(len(values)-1)))]
                                         for i in range(32)])
                    raw_bars = np.clip(raw_bars*sensitivity,0,1)
                    target = np.clip(raw_bars**1.45*(.30+pulse*1.1)+pulse*.12,0,1)
                    coefficients = 1-np.where(target>bottom_smooth,.1,.45)**(30/fps)
                    bottom_smooth += (target-bottom_smooth)*coefficients
                    frame = Image.new("RGBA", (width, height))
                    draw = ImageDraw.Draw(frame)
                    heights = np.maximum(3, np.concatenate((bottom_smooth[::-1], bottom_smooth)) * height * .25)
                    step, baseline = width / 64, height - 3
                    if style == "wave":
                        draw.line([((i+.5)*step, baseline-float(h)) for i, h in enumerate(heights)],
                                  fill=(*accent, 255), width=3)
                    else:
                        for i, extent in enumerate(heights):
                            x, bar_w = i*step+2, max(2, step-4)
                            if style == "blocks":
                                unit = max(5, height*.022)
                                for row in range(max(1, math.ceil(extent/unit))):
                                    top = baseline-(row+1)*unit
                                    draw.rectangle((x, top, x+bar_w, top+unit-3), fill=(*accent, 240))
                            else:
                                top = height*.85-extent/2 if style == "mirror" else baseline-extent
                                draw.rectangle((x, top, x+bar_w, top+extent), fill=(*accent, 240))
                    frame.putpixel((0, 0), (0, round(pulse * 255), 0, 0))
                    pipe.write(frame.tobytes())
                    continue

                frame = Image.new("RGBA", (width, height), (0, 0, 0, 0))
                draw = ImageDraw.Draw(frame, "RGBA")
                top_mask, bottom_mask = Image.new("L", (width, height)), Image.new("L", (width, height))
                top_draw, bottom_draw = ImageDraw.Draw(top_mask), ImageDraw.Draw(bottom_mask)
                speed = 1 + pulse * 3.5
                for particle in particles:
                    particle["y"] -= particle["vy"] * speed * (height / canvas_width * 1.78)
                    particle["x"] += particle["vx"] * speed * (height / canvas_width * 1.78)
                    if particle["y"] < -.05:
                        particle["y"] = 1.05
                    if particle["x"] < -.05:
                        particle["x"] = 1.05
                    if particle["x"] > 1.05:
                        particle["x"] = -.05
                    radius = max(1, round(particle["r"] * (1 + pulse * .3)))
                    alpha = round(255 * min(.9, particle["alpha"] * (.7 + pulse * .5)))
                    px, py = round(particle["x"] * width), round(particle["y"] * height)
                    draw.ellipse((px-radius, py-radius, px+radius, py+radius),
                                 fill=(*accent, alpha))

                for i in range(28):
                    bin_index = min(len(values) - 1, round(((27 - i) / 27) ** 1.7 * (len(values) - 1)))
                    raw = min(1.0, float(values[bin_index]) * sensitivity * 1.4)
                    smooth_bars[i] = smooth_bars[i] * .56 + raw * .44
                    bar_height = max(6.0, min(max_height,
                                              float(smooth_bars[i]) ** .88 * (1 + pulse * .24) * max_height))
                    for bar_index in (i, 55 - i):
                        bx = center_x - spectrum_width / 2 + bar_index * step
                        for baseline, direction, mask_draw in ((top_y, -1, top_draw),
                                                               (bottom_y, 1, bottom_draw)):
                            top = baseline - bar_height if direction < 0 else baseline - bar_height * .18
                            bottom = top + bar_height * 1.18
                            mask_draw.rounded_rectangle((round(bx), round(top), round(bx + bar_width), round(bottom)),
                                                        radius=max(1, round(bar_width / 2)), fill=240)

                if effect in {"glitch", "strobe"}:
                    scan_y = round((frame_index * 9) % height)
                    scan_color = (255, 255, 255) if effect == "strobe" else accent
                    draw.line((0, scan_y, width, scan_y), fill=(*scan_color, round(100 * pulse)),
                              width=max(1, round(height * .004)))

                top_layer, bottom_layer = gradient_top.copy(), gradient_bottom.copy()
                top_layer.putalpha(top_mask)
                bottom_layer.putalpha(bottom_mask)
                frame.alpha_composite(top_layer)
                frame.alpha_composite(bottom_layer)

                frame.alpha_composite(outer_glow)
                if pulse > .01:
                    frame.alpha_composite(_tinted(pulse_glow.getchannel("A"), accent, pulse * .55))
                frame.alpha_composite(rim_glow)
                frame.alpha_composite(rim)
                frame.alpha_composite(core)
                scale = 1 + pulse * profile["hud_scale"]
                if scale > 1.001:
                    scaled = frame.resize((round(width * scale), round(height * scale)), Image.Resampling.BICUBIC)
                    output = Image.new("RGBA", (width, height), (0, 0, 0, 0))
                    shake_x = round(math.sin(frame_index * .85) * pulse * shake * profile["shake"] * width * .018)
                    shake_y = round(math.cos(frame_index * 1.03) * pulse * shake * profile["shake"] * height * .018)
                    output.alpha_composite(scaled, ((width-scaled.width)//2 + shake_x,
                                                    (height-scaled.height)//2 + shake_y))
                    frame = output
                # Alpha-zero marker doubles as an audio-driven mask for FFmpeg's
                # full-frame radial zoom; it is invisible in the HUD overlay.
                frame.putpixel((0, 0), (0, round(pulse * 255), 0, 0))
                pipe.write(frame.tobytes())
            decoder.stdout.close()
            code = decoder.wait(timeout=15)
            if code:
                errors.seek(0)
                raise RuntimeError("Cannot decode Techno spectrum audio: " +
                                   errors.read().decode("utf-8", errors="replace"))
        finally:
            decoder.stdout.close()
            _stop(decoder)
