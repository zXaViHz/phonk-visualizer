"""Streaming Techno HUD frames for the MP4 renderer."""
from __future__ import annotations

from config import VIZZY, VIZZY_WINDOWS

import math
import random
import subprocess
from pathlib import Path
from typing import BinaryIO

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from reactive_spectrum import BeatSpectrum, FFT_SIZE, SAMPLE_RATE, _stop
from veed_styles_core import (
    VEED_BAR_STYLE_IDS,
    VEED_WAVE_STYLE_IDS,
    bottom_strip_height,
    create_veed_buffers,
    derive_veed_palette,
    inclusive_rect,
    is_veed_style,
    normalize_beat_style,
    overlay_geometry_for_style,
    render_veed_style as _fallback_render_veed_style,
    round_half_up,
)

try:
    from veed_bars_styles import render_veed_bar_style
except ImportError:
    render_veed_bar_style = None

try:
    from veed_wave_styles import render_veed_wave_style
except ImportError:
    render_veed_wave_style = None


def dispatch_veed_style(img: Image.Image, draw: ImageDraw.ImageDraw, style_id: str, frame_state: dict) -> None:
    if style_id in VEED_BAR_STYLE_IDS and render_veed_bar_style is not None:
        render_veed_bar_style(img, draw, style_id, frame_state)
    elif style_id in VEED_WAVE_STYLE_IDS and render_veed_wave_style is not None:
        render_veed_wave_style(img, draw, style_id, frame_state)
    else:
        _fallback_render_veed_style(img, draw, style_id, frame_state)


def _tinted(mask: Image.Image, color: tuple[int, int, int], strength: float = 1.0) -> Image.Image:
    alpha = mask.point(lambda value: round(value * strength))
    layer = Image.new("RGBA", mask.size, (*color, 0))
    layer.putalpha(alpha)
    return layer


def _gradient_color(amount: float, accent: tuple[int, int, int]) -> tuple[int, int, int]:
    amount = min(1.0, max(0.0, amount))
    return tuple(round(channel + (255 - channel) * amount * .48) for channel in accent)


def _generate_lightning(p0: tuple[float, float], p1: tuple[float, float], seed: int, displace: float = 38.0) -> list[tuple[float, float]]:
    pts = [p0, p1]
    for level in range(3):
        new_pts = [pts[0]]
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            dx, dy = b[0] - a[0], b[1] - a[1]
            dist = math.hypot(dx, dy)
            if dist > 0:
                nx, ny = -dy / dist, dx / dist
                offset = ((math.sin(seed + level * 17 + i * 3) * 10000) % 1 - 0.5) * displace
                mid = ((a[0] + b[0]) / 2 + nx * offset, (a[1] + b[1]) / 2 + ny * offset)
            else:
                mid = a
            new_pts.extend([mid, b])
        pts = new_pts
        displace *= 0.55
    return pts


def _draw_cyber_hud(draw: ImageDraw.ImageDraw, width: int, height: int, pulse: float, frame_index: int, fps: int, palette=None, lightning: bool = True) -> None:
    s = min(width / 1920.0, height / 1080.0) if height > 200 else (width / 1920.0)
    w_line = max(1, round_half_up(2 * s))
    w_bold = max(2, round_half_up(3 * s))

    def ink(index, rgb, alpha):
        alpha = round_half_up(255 * alpha)
        if palette is None:
            return (*rgb, alpha)
        palette[index*4:index*4+4] = bytes((*rgb[::-1], alpha))
        return index

    cyan = ink(4, (0, 229, 255), .65 + pulse * .35)
    pink = ink(5, (255, 0, 128), .65 + pulse * .35)
    white = ink(6, (255, 255, 255), .75 + pulse * .25)

    # 1. Top-Left HUD Corner
    y_top = round(50 * s)
    draw.line([(round(55 * s), y_top), (round(145 * s), y_top)], fill=cyan, width=w_line)
    draw.line([(round(55 * s), y_top), (round(55 * s), y_top + round(45 * s))], fill=cyan, width=w_line)
    draw.line([(round(155 * s), y_top), (round(180 * s), y_top)], fill=white, width=w_bold)

    # Diamond ◇ at top left
    cx, cy, d = round(195 * s), y_top + round(35 * s), round(10 * s)
    draw.line([(cx, cy - d), (cx + d, cy), (cx, cy + d), (cx - d, cy), (cx, cy - d)], fill=white, width=w_line)

    # 2. Top-Right HUD Corner
    draw.line([(width - round(180 * s), y_top), (width - round(65 * s), y_top)], fill=white, width=w_bold)
    draw.line([(width - round(65 * s), y_top), (width - round(65 * s), y_top + round(45 * s))], fill=cyan, width=w_line)
    draw.line([(width - round(210 * s), y_top), (width - round(190 * s), y_top)], fill=cyan, width=w_line)

    # 3. Bottom-Left Bracket
    y_bot = height - round(175 * s) if height > 300 else height - round(45 * s)
    draw.line([(round(40 * s), y_bot), (round(140 * s), y_bot)], fill=white, width=w_bold)
    draw.line([(round(140 * s), y_bot), (round(140 * s), y_bot + round(28 * s))], fill=pink, width=w_line)

    # 4. Bottom-Right Bracket with crosshair ✕
    draw.line([(width - round(210 * s), y_bot), (width - round(110 * s), y_bot)], fill=white, width=w_bold)
    draw.line([(width - round(110 * s), y_bot), (width - round(110 * s), y_bot + round(28 * s))], fill=cyan, width=w_line)
    mx, my, sz = width - round(140 * s), y_bot - round(14 * s), round(7 * s)
    draw.line([(mx - sz, my - sz), (mx + sz, my + sz)], fill=white, width=w_line)
    draw.line([(mx - sz, my + sz), (mx + sz, my - sz)], fill=white, width=w_line)

    # 5. Neon Lightning Arcs on Kicks
    if lightning and pulse > 0.06:
        seed_cycle = (frame_index * 100) // (7 * fps)
        pts_pink = _generate_lightning((round(75 * s), 0), (round(270 * s), round(250 * s)), seed=seed_cycle * 101, displace=45 * s)
        draw.line(pts_pink, fill=ink(7, (255, 0, 128), pulse * .7), width=max(2, round(4 * s)))
        draw.line(pts_pink, fill=ink(8, (255, 190, 225), pulse * .95), width=max(1, round(2 * s)))

        pts_cyan = _generate_lightning((width - round(100 * s), 0), (width - round(310 * s), round(270 * s)), seed=seed_cycle * 202, displace=45 * s)
        draw.line(pts_cyan, fill=ink(9, (0, 229, 255), pulse * .7), width=max(2, round(4 * s)))
        draw.line(pts_cyan, fill=ink(10, (210, 250, 255), pulse * .95), width=max(1, round(2 * s)))


class RecordLabelBank:
    """36 linearly spaced Gaussian-windowed projections over the last 172 ms."""
    def __init__(self, rate, preset="record_label", index=0):
        milliseconds, taper = VIZZY_WINDOWS[preset][index]
        self.history = np.zeros(round(rate*milliseconds/1000))
        self.count = len(self.history)//8
        t = np.arange(self.count)*8/rate
        window = np.exp(-.5*((np.arange(self.count)-(self.count-1)/2)/(self.count/6))**2)
        if taper == "hann":
            window = np.hanning(self.count)
        elif taper == "hamming":
            window = np.hamming(self.count)
        self.kernel = np.exp(-2j*np.pi*np.linspace(*VIZZY[preset][:3])[:,None]*t)*window*(2/window.sum())

    def update(self, samples):
        self.history = np.concatenate((self.history,samples))[-len(self.history):]
        pcm = self.history[-self.count*8:].reshape(-1,8).mean(axis=1)
        return np.abs(np.sum(self.kernel*pcm,axis=1))


class AuraWave:
    """Bottom-filled contours with fractional pixel coverage along each crest."""
    def __init__(self, width, frame_height, fps):
        self.u = np.linspace(0, 1, width)
        self.x = np.arange(width)
        self.taper = np.sin(np.pi * self.u) ** .82
        self.height, self.fps = frame_height, fps
        self.env = np.zeros(3)
        self.points = np.zeros((width+2, 2), dtype=np.float32)
        self.points[1:-1,0] = self.x
        self.points[-1,0] = width-1
        self.bands = [slice(math.ceil(a * FFT_SIZE / SAMPLE_RATE), math.ceil(b * FFT_SIZE / SAMPLE_RATE))
                      for a, b in ((20, 95), (95, 200), (1200, 6500))]

    def draw(self, buf, draw, magnitudes, index, sensitivity, strength):
        target = np.minimum(1, [3 * sensitivity * np.linalg.norm(magnitudes[s]) for s in self.bands])
        self.env += (target - self.env) * (1 - np.where(target > self.env, .6, .79) ** (30 / self.fps))
        sub, punch, high = self.env
        t, u = index / self.fps, self.u
        phase = .035 * np.sin(t * 1.65)
        back = .22 + .80 * np.exp(-((u-.74-phase)/.15)**2) + .72*np.exp(-((u-.23+phase)/.12)**2)
        front = .28 + .72 * np.exp(-((u-.45-phase)/.19)**2) + .065*np.cos(4.2*np.pi*u+t*.6)
        amp = self.height * .20 * strength / (1.25 * (1 + .16*punch)) * self.taper
        base = max(4, self.height*.006)
        black = base + amp*(sub*back + punch*.24*np.maximum(0,np.sin(5.2*np.pi*u+.8)))
        white = .75*base + amp*(sub*front + punch*.20*np.maximum(0,np.cos(4.8*np.pi*u-.5))
                                + high*.045*np.sin(22*np.pi*u+t*9))
        buf.fill(0)
        # Fill interiors in Pillow, then integrate both layers over the two edge pixels.
        edges = []
        for heights, color in ((black,(5,5,8,255)), (white,(255,255,255,255))):
            y = buf.shape[0] - np.clip(heights, 1, buf.shape[0]-2)
            rows = np.floor(y).astype(int)
            self.points[1:-1,1] = rows + 1
            self.points[[0,-1],1] = buf.shape[0]
            draw.polygon(self.points, fill=color)
            edges.append(y)
        for edge in edges:
            row = edge.astype(int)
            w = np.clip(row+1-edges[1],0,1)
            b = np.maximum(0,np.clip(row+1-edges[0],0,1)-w)
            alpha = w+b
            for channel, matte in enumerate((5,5,8)):
                buf[row,self.x,channel] = np.rint((255*w+matte*b)/np.maximum(alpha,1e-9))
            buf[row,self.x,3] = np.rint(255*alpha)


class _NeonTitle:
    """Indexed 1080p overlay for Nocturn Dark's classic twin spectrum."""
    def __init__(self, font_path, text, accent, shake, timeline, fps, effect):
        self.dream = effect == "dream"
        self.fps = fps
        self.shake, self.timeline = shake, timeline
        self.mask = np.zeros((1080, 1920), np.uint8)
        self.image = Image.frombuffer("L", (1920, 1080), self.mask, "raw", "L", 0, 1)
        self.image.readonly = 0
        self.draw = ImageDraw.Draw(self.image)
        size = 100
        while True:
            font = ImageFont.truetype(str(font_path), size)
            spacing = round_half_up(size * .1)
            width = font.getlength(text) + len(text)*spacing
            if width <= 1920*.84 or size <= 18:
                break
            size -= 2
        self.size = size
        self.step = min(1920*.78, width*1.12)/56
        self.glyphs = Image.new("L", (math.ceil(width)+128, size*2+64))
        draw = ImageDraw.Draw(self.glyphs)
        x = 64
        for char in text:
            draw.text((x, self.glyphs.height/2-size*.06), char, font=font, anchor="lm", fill=255, stroke_width=1)
            x += font.getlength(char)+spacing
        self.stamps = {}
        self.palette = bytearray(1024)
        def ink(i, rgb, opacity):
            self.palette[4*i:4*i+4] = bytes((*rgb[::-1], opacity))
        ink(1, accent, 255)
        ink(2, (255, 0, 127), 110)
        ink(3, (0, 229, 255), 110)
        for i, alpha in enumerate((12, 28, 54, 88, 133, 185, 226, 255), 4):
            ink(i, tuple(round(c+(255-c)*.25) for c in accent) if i >= 10 else accent, alpha)
        ink(12, (255, 190, 225), 255)
        ink(13, (255, 255, 255), 240)
        if self.dream:
            for i in (2, 3, 12, 13):
                ink(i, accent, 0)
        if timeline:
            layout, _, reference, _ = timeline
            ink(14, (160,175,160) if reference else (80,80,80), 219)
            ink(15, (208,215,208) if reference else (255,255,255), 255)
            self.clock = ImageFont.truetype(str(font_path), layout.timer_size)
            self.second = -1
        self.particles = []
        for i in range(40):
            seed = ((i+1)*0x9e3779b1) & 0xffffffff
            def rand():
                nonlocal seed
                seed ^= (seed << 13) & 0xffffffff
                seed ^= seed >> 17
                seed ^= (seed << 5) & 0xffffffff
                return seed / 4294967296
            self.particles.append((rand(), rand(), 1.5+rand()*4.5, .00004+rand()*.00012, (rand()-.5)*.00006, .2+rand()*.5))

    def stamp(self, pulse):
        # Quantize only the small title sprite, never the background or bar heights.
        key = round(pulse*24)
        if key not in self.stamps:
            scale = 1 + key*.065/24
            glyph = self.glyphs.resize(tuple(round(v*scale) for v in self.glyphs.size), Image.Resampling.BILINEAR)
            a = np.asarray(glyph, dtype=np.float32)/255
            for radius in (2, 5, 14+key*.7):
                blur = np.asarray(glyph.filter(ImageFilter.GaussianBlur(radius)), dtype=np.float32)/255
                a += (1-a)*blur
            indexed = np.digitize(a*255, [6,20,41,71,110,159,205,241]).astype(np.uint8)
            indexed[indexed>0] += 3
            sprite = Image.fromarray(indexed)
            self.stamps[key] = sprite, sprite.point([0]+[255]*255)
        return self.stamps[key]

    def render(self, index, pulse, levels):
        self.mask.fill(0)
        d = self.draw
        now = index*1000/self.fps
        motion = pulse*self.shake*(.45 if self.dream else 1.25)
        cx = 960 + math.sin(now*.047)*motion*12
        cy = 1080*.76 + math.cos(now*.061)*motion*8
        scale = 1+pulse*.065
        slope = math.sin(now*.035)*pulse*.003
        if self.dream:
            for ink, alpha in zip((2,3,12,13), (.26,.39,.51,.64)):
                self.palette[4*ink+3] = round(255*alpha*(.7+pulse*.5))
        for i,(x,y,r,vy,vx,alpha) in enumerate(self.particles):
            px = ((x+vx*index*30/self.fps+.05)%1.1-.05)*1920
            py = ((y-vy*index*30/self.fps+.05)%1.1-.05)*1080
            r *= 1+pulse*.3
            if self.dream:
                d.ellipse((px-r-5,py-r-5,px+r+5,py+r+5), fill=4)
                ink = (2,3,12,13)[int((alpha-.2)*8)]
            else:
                ink = 2+i%2
            d.ellipse((px-r,py-r,px+r,py+r), fill=ink)
        step = self.step*scale
        width = max(2.5, step*.58)
        gap = self.size*.78*scale
        bars = []
        for i,level in enumerate(levels):
            h = max(4,level*self.size*.86)*scale
            for j in (i,55-i):
                x = cx+(j-28)*step
                y = cy+(x-cx)*slope
                bars.append((x,y-gap-h,x+width-1,y-gap+h*.18))
                bars.append((x,y+gap-h*.18,x+width-1,y+gap+h))
        # Draw the farthest halo first so adjacent bars share the light.
        # Three opacity bands avoid a full-canvas blur on every audio hop.
        for pad, ink in ((10,5), (6,6), (3,7)):
            for x,y,right,bottom in bars:
                d.rectangle((x-pad,y-pad,right+pad,bottom+pad), fill=ink)
        for x,y,right,bottom in bars:
            d.rectangle((round(x),round(y),round(right),round(bottom)), fill=1)
        stamp, mask = self.stamp(pulse)
        self.image.paste(stamp, (round(cx-stamp.width/2),round(cy-stamp.height/2)), mask)
        if not self.dream:
            # The Canvas HUD inherits the title transform. Only its upper left is visible.
            def point(x,y):
                return round(cx+scale*(x-y*slope)), round(cy+scale*(y+x*slope))
            d.line([point(55,95),point(55,50),point(145,50)], fill=3, width=2)
            d.line([point(155,50),point(180,50)], fill=13, width=3)
            d.line([point(195,75),point(205,85),point(195,95),point(185,85),point(195,75)], fill=13, width=2)
            if pulse>.06:
                pts = [point(*p) for p in _generate_lightning((75,0),(270,250),(index*100//(7*self.fps))*101,45)]
                self.palette[12*4+3] = round(242*pulse)
                d.line(pts, fill=2, width=4)
                d.line(pts, fill=12, width=2)
        if self.timeline:
            from config import timestamp
            layout,total,ref,times = self.timeline
            x,y,w,h = layout.bar_x,layout.bar_y,layout.bar_w,layout.bar_h
            pos = x+round(w*min(1,index/self.fps/total))
            d.rectangle((x,y,x+w-1,y+h-1), fill=14)
            d.rectangle((x,y,pos,y+h-1), fill=1)
            r = 8 if ref else 7
            d.ellipse((pos-r,y+h/2-r,pos+r,y+h/2+r), fill=1)
            if times:
                if self.second != index//self.fps:
                    self.second = index//self.fps
                    self.labels = Image.new("L",(w,self.clock.size+8))
                    labels = ImageDraw.Draw(self.labels)
                    labels.fontmode = "1"
                    labels.text((4 if ref else 0,0),timestamp(self.second,not ref and total>=3600),
                                font=self.clock,anchor="lt",fill=15 if ref else 1)
                    labels.text((w-10 if ref else w,0),timestamp(total,total>=3600),font=self.clock,anchor="rt",fill=15)
                    self.label_mask = self.labels.point([0]+[255]*255)
                self.image.paste(self.labels,(x,layout.timer_y),self.label_mask)


def stream_techno_overlay(pipe: BinaryIO, audio: Path, ffmpeg: str, duration: float,
                          width: int, height: int, canvas_width: int, font_path: Path,
                          text: str = "TECHNO MIX", accent: tuple[int, int, int] = (57, 255, 20),
                          bounce: float = 1.0, sensitivity: float = 1.0,
                          fps: int = 30, log: Path | None = None,
                          effect: str = "pulse", shake: float = .65,
                          beat_style: str = "classic", compact_bottom: bool = False,
                          palette_bottom: bool = False,
                          canvas_height: int | None = None,
                          transport_height: int | None = None, wave_strength: float = 1.25,
                          submit_cyber=None, analysis_frames=None, start_seconds=0, timeline=None) -> None:
    """Decode one audio hop at a time and emit a transparent, compact HUD frame."""
    import tempfile

    text = " ".join(text.split()).upper()[:40] or "TECHNO MIX"
    profiles = {"pulse": {"shake": 1.0, "hud_scale": .065, "release": .78},
                "glitch": {"shake": 1.35, "hud_scale": .08, "release": .76},
                "dream": {"shake": .45, "hud_scale": .035, "release": .84},
                "strobe": {"shake": .85, "hud_scale": .075, "release": .75},
                "cyber": {"shake": 1.25, "hud_scale": .085, "release": .77}}
    profile = profiles.get(effect, profiles["pulse"])
    width += width % 2
    height += height % 2
    resolved_canvas_height = canvas_height if canvas_height is not None else (
        round_half_up(canvas_width * 9 / 16) if canvas_width >= 640 else height
    )
    bottom_beat = effect in VIZZY or effect in {"mix", "aura_wave"} or beat_style != "classic"
    neon = not bottom_beat and effect in {"cyber", "dream"} and (submit_cyber or analysis_frames is not None)
    if neon:
        classic_bins = 2 + np.rint((np.arange(27,-1,-1)/27)**1.7*1021).astype(int)
        if submit_cyber:
            title = _NeonTitle(font_path, text, accent, shake, timeline, fps, effect)
    elif not bottom_beat:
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

    # Pre-allocate reusable buffers for bottom beat styles (zero-copy to pipe).
    bottom_rgba_buf = np.zeros((height, width, 4), dtype=np.uint8) if (bottom_beat and not palette_bottom) else None
    bottom_l_buf = np.zeros((height, width), dtype=np.uint8) if (bottom_beat and palette_bottom) else None
    if bottom_rgba_buf is not None:
        bottom_frame = Image.frombuffer("RGBA", (width, height), bottom_rgba_buf.data, "raw", "RGBA", 0, 1)
        bottom_frame.readonly = 0
        bottom_draw = ImageDraw.Draw(bottom_frame, "RGBA")
        strip_h = transport_height or (bottom_strip_height(height) if compact_bottom else height)
        strip_offset = height - strip_h
        bottom_out_view = memoryview(bottom_rgba_buf[strip_offset:height, :, :])
    elif bottom_l_buf is not None:
        bottom_frame = Image.frombuffer("L", (width, height), bottom_l_buf.data, "raw", "L", 0, 1)
        bottom_frame.readonly = 0
        bottom_draw = ImageDraw.Draw(bottom_frame, "L")
        strip_h = transport_height or (bottom_strip_height(height) if compact_bottom else height)
        strip_offset = height - strip_h
        bottom_out_view = memoryview(bottom_l_buf[strip_offset:height, :])
    else:
        bottom_frame = bottom_draw = bottom_out_view = None
        strip_offset = 0

    rng = random.Random(613)
    particles = [{"x": rng.random(), "y": rng.random(), "r": 1.5 + rng.random() * 4.5,
                  "vx": (rng.random() - .5) * .0006,
                  "vy": .0004 + rng.random() * .0012,
                  "alpha": .2 + rng.random() * .55}
                 for _ in range(40)]
    smooth_bars = np.zeros(28, dtype=np.float32)
    spectrum = BeatSpectrum(sample_rate=SAMPLE_RATE, fps=fps, transient=False)
    aura = AuraWave(width, resolved_canvas_height, fps) if effect == "aura_wave" else None
    if effect in VIZZY:
        banks = [RecordLabelBank(SAMPLE_RATE,effect,i) for i in range(len(VIZZY_WINDOWS[effect]))]
        geometry = overlay_geometry_for_style("classic",canvas_width,resolved_canvas_height,effect)
    previous_kick = pulse = kick_average = 0.0
    bottom_smooth = np.zeros(32, dtype=np.float32)
    veed_buffers = create_veed_buffers()
    veed_palette = derive_veed_palette(accent)
    last_beat_frame = -fps
    frame_count = math.ceil(duration * fps)
    position = 0
    band_indices = np.clip(np.round(2 + (np.arange(32) / 31.0) ** 1.35 * (len(spectrum.values) - 3)),
                           0, len(spectrum.values) - 1).astype(int)
    center_kick = np.cos(np.linspace(0, np.pi / 2, 32).astype(np.float32))
    center_kick_mirror = (center_kick * (1.0 - 0.35 * (np.arange(32, dtype=np.float32) / 31.0))).astype(np.float32)
    # Raw pal8 carries exact BGRA colors, not a lossy image quantization.
    palette = bytearray(1024)
    palette[4:8] = bytes((*accent[::-1], 240))
    if is_veed_style(beat_style):
        palette[4:8] = bytes((*accent[::-1], 242))
    palette[8:12] = bytes((*accent[::-1], 255))
    cyber_kernel = np.array([0.06, 0.24, 0.40, 0.24, 0.06], dtype=np.float32)
    cyber_interp = 192
    cyber_xs = np.linspace(0, width, cyber_interp)
    cyber_idx = np.linspace(0, 31, cyber_interp)
    cyber_i0 = np.floor(cyber_idx).astype(int)
    cyber_i1 = np.clip(cyber_i0 + 1, 0, 31)
    cyber_mu = (1.0 - np.cos((cyber_idx - cyber_i0) * np.pi)) / 2.0
    if beat_style == "cyber_wave" and submit_cyber is None and analysis_frames is None:
        def gradient(stops, alpha):
            x = (np.arange(width) + .5) / width
            rgb = np.column_stack([np.interp(x, [0, .5, 1], channel) for channel in zip(*stops)])
            row = Image.fromarray(np.rint(rgb).astype(np.uint8)[None, :, :])
            row.putalpha(alpha)
            return row.resize((width, height), Image.Resampling.NEAREST)

        front = gradient(((255, 0, 128), (180, 50, 220), (13, 229, 255)), 235)
        crest = gradient(((255, 160, 210), (220, 180, 255), (160, 245, 255)), 255)
        mask = Image.new("1", (width, height))
        brush = ImageDraw.Draw(mask)
    with (log.open("w+b") if log else tempfile.TemporaryFile()) as errors:
        decoder = subprocess.Popen([ffmpeg, "-v", "error", "-nostdin",
                                    *(["-ss", str(start_seconds)] if start_seconds else []), "-i", str(audio),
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
                if effect in VIZZY:
                    position = next_position
                    spectra = [bank.update(samples) for bank in banks]
                    levels = spectra[0]
                    bottom_rgba_buf.fill(0)
                    scale = canvas_width / 1920
                    # A soft knee and a shared kick envelope also lift adjacent quiet bands.
                    energy = sensitivity * (levels + .2*levels.max())
                    heights = 245 * (1 - np.exp(-3.8*bounce*np.sqrt(energy)))
                    for index,(x0,y0,x1,y1,dx,dy,thickness,color) in enumerate(VIZZY[effect][3]):
                        levels = spectra[min(index,len(spectra)-1)]
                        radius = max(1,round(thickness*scale/2))
                        if effect == "aria_edge":
                            alpha = round(127.5 * math.exp(-12*bounce*math.sqrt(.2*levels.max())))
                            bottom_draw.rectangle((0,92*scale,canvas_width,991*scale),fill=(0,0,0,alpha))
                            continue
                        if effect in {"neon_drink","anime_dubstep","phonk-aura"}:
                            u = np.linspace(0,1,len(levels))
                            wave = 245*(1-np.exp(-3.8*bounce*np.sqrt(sensitivity*levels)))
                            points = list(zip((x0+(x1-x0)*u)*scale-geometry.overlay_x,
                                              (y0+dy*wave*np.sin(np.pi*u))*scale-geometry.overlay_y))
                            bottom_draw.polygon(points,fill=color)
                            continue
                        for i,level in enumerate(heights):
                            if effect == "white_visualizer" and i % 4 or effect == "syrex" and i % 2:
                                continue
                            u = i/(len(levels)-1)
                            x = (x0+(x1-x0)*u)*scale-geometry.overlay_x
                            y = (y0+(y1-y0)*u)*scale-geometry.overlay_y
                            ex,ey = x+dx*level*scale,y+dy*level*scale
                            if effect in {"white_visualizer","syrex"}:
                                bottom_draw.rectangle((min(x,ex)-radius,min(y,ey)-radius,max(x,ex)+radius,max(y,ey)+radius),fill=color)
                                continue
                            bottom_draw.rounded_rectangle((min(x,ex)-radius,min(y,ey)-radius,max(x,ex)+radius,max(y,ey)+radius), radius=radius,fill=color)
                    pipe.write(bottom_out_view)
                    continue
                values = spectrum.update(samples, 1.0)
                rms = spectrum.last_rms
                position = next_position

                magnitudes = spectrum.last_magnitudes
                # Linear bass energy preserves kick transients even in loud,
                # compressed masters where log-frequency values saturate.
                kick = min(1.0, float(np.sqrt(np.sum(magnitudes[2:9] ** 2))) * 3)
                rise = kick - previous_kick
                min_interval_frames = max(2, round(fps * 0.065))
                transient_threshold = max(0.024, kick_average * 0.12)
                is_transient = (rise > transient_threshold and kick > 0.035)
                is_high_beat = (kick > max(0.12, kick_average * 1.10) and rise > 0.008)
                is_peak_impact = (kick > max(0.24, kick_average * 1.28))
                onset = ((frame_index - last_beat_frame) >= min_interval_frames
                         and (is_transient or is_high_beat or is_peak_impact))
                pulse *= math.exp(-1 / (fps * (0.16 if effect == "dream" else 0.095)))
                if onset:
                    last_beat_frame = frame_index
                    pulse = min(1.0, (0.68 + kick * 0.72) * bounce)
                elif kick > 0.18:
                    pulse = max(pulse, min(0.65, (kick - 0.12) * 1.25 * bounce))
                kick_average += (kick - kick_average) * (1 - math.exp(-1 / (fps * 0.35)))
                previous_kick = kick

                if neon:
                    # Web Audio byte-frequency range is -100 to -30 dB.
                    db = 20*np.log10(np.maximum(magnitudes[classic_bins]*.21, 1e-8))
                    raw = np.clip((db+100)/70,0,1)
                    smooth_bars[:] = smooth_bars*.56 + np.minimum(1,raw*sensitivity*1.4)*.44
                    levels = np.minimum(1, smooth_bars.astype(float)**.88*(1+pulse*.24)).tolist()
                    if analysis_frames is not None:
                        analysis_frames.append([pulse,*levels])
                    else:
                        title.render(frame_index,pulse,levels)
                        submit_cyber(pipe,frame_index,pulse,title.mask,title.palette)
                    continue

                if aura is not None:
                    aura.draw(bottom_rgba_buf, bottom_draw, magnitudes, frame_index, sensitivity, wave_strength)
                    bottom_rgba_buf[0, 0] = (0, round(pulse * 255), 0, 0)
                    pipe.write(bottom_out_view)
                    continue
                if bottom_beat:
                    # Full-width or centered HUD beat overlay leaves artwork unobscured.
                    style = normalize_beat_style(beat_style, effect)
                    if is_veed_style(style):
                        if analysis_frames is not None:
                            from veed_bars_styles import compute_bar_amplitudes
                            count = 96 if style == "veed_formation_thin_aligned" else 44
                            bars = compute_bar_amplitudes(values, count, pulse, rms, bounce, sensitivity,
                                                          fps, veed_buffers, style)
                            analysis_frames.append([pulse, *bars])
                            continue
                        if submit_cyber and style == "veed_formation_thin_aligned":
                            bottom_l_buf[45:105].fill(0)
                            bottom_l_buf[565:1000].fill(0)
                        else:
                            (bottom_l_buf if palette_bottom else bottom_rgba_buf).fill(0)
                        frame_state = {
                            "values48": values,
                            "kick_pulse": pulse,
                            "rms": rms,
                            "bounce": bounce,
                            "sensitivity": sensitivity,
                            "accent": accent,
                            "palette": veed_palette,
                            "width": width,
                            "height": height,
                            "canvas_width": canvas_width,
                            "canvas_height": resolved_canvas_height,
                            "hud_rect": (0, 0, width, height),
                            "frame_index": frame_index,
                            "fps": fps,
                            "dt": 1.0 / max(1, fps),
                            "buffers": veed_buffers,
                        }
                        dispatch_veed_style(bottom_frame, bottom_draw, style, frame_state)
                        if effect == "cyber":
                            _draw_cyber_hud(bottom_draw, width, height, pulse, frame_index, fps,
                                            palette if palette_bottom else None,
                                            lightning=(style != "veed_formation_thin_aligned"))
                        if submit_cyber:
                            submit_cyber(pipe, frame_index, pulse, bottom_l_buf, palette)
                            continue
                        if palette_bottom:
                            bottom_l_buf[strip_offset, 0] = 3
                        else:
                            bottom_rgba_buf[strip_offset, 0] = (0, round(pulse * 255), 0, 0)
                        pipe.write(bottom_out_view)
                        if palette_bottom:
                            palette[12:16] = bytes((0, round(pulse * 255), 0, 0))
                            pipe.write(palette)
                        continue

                    is_mirror = style == "mirror"
                    if palette_bottom:
                        bottom_l_buf.fill(0)
                        frame = bottom_frame
                        draw = bottom_draw
                    else:
                        bottom_rgba_buf.fill(0)
                        frame = bottom_frame
                        draw = bottom_draw

                    # Match the center-out frequency order used by the browser.
                    raw_bars = np.clip(values[band_indices] * sensitivity, 0, 1)
                    center_curve = center_kick_mirror if is_mirror else (center_kick * (1.0 - 0.25 * (np.arange(32, dtype=np.float32) / 31.0)))
                    perceptual = raw_bars ** (1.12 if is_mirror else 0.95)
                    beat_mult = (0.56 if is_mirror else 0.58) + pulse * (0.44 * center_curve + 0.14) * bounce
                    transient_kick = pulse * ((0.12 if is_mirror else 0.15) * center_curve * bounce)
                    val = perceptual * beat_mult + transient_kick
                    knee = 0.75
                    excess = np.maximum(0, val - knee)
                    denom = 0.35 + 0.25 * bounce
                    target = np.clip(np.where(val > knee, knee + (1.0 - knee) * np.tanh(excess / denom), val), 0, 1)
                    attack_factor = 0.03
                    decay_factor = 0.68 if is_mirror else 0.58
                    coefficients = 1 - np.where(target > bottom_smooth, attack_factor, decay_factor) ** (30 / fps)
                    bottom_smooth += (target - bottom_smooth) * coefficients
                    bottom_smooth[bottom_smooth < 0.0005] = 0
                    if analysis_frames is not None:
                        analysis_frames.append([pulse, *bottom_smooth.tolist()])
                        continue
                    scale = 0.25
                    res_scale = (resolved_canvas_height / 1080.0) if height > 120 else 1.0
                    heights = np.maximum(3, np.concatenate((bottom_smooth[::-1], bottom_smooth)) * height * scale)
                    step = width / 64
                    baseline = height - (max(2, round_half_up(3 * res_scale)) if height > 120 else 3)
                    gap = max(1, round_half_up(3 * res_scale)) if height > 120 else 3
                    margin = max(1, round_half_up(2 * width / 1920.0))
                    line_w = max(1, round_half_up(3 * res_scale)) if height > 120 else 3
                    if style == "wave":
                        draw.line([((i + .5) * step, baseline - float(h)) for i, h in enumerate(heights)],
                                  fill=2 if palette_bottom else (*accent, 255), width=line_w)
                    elif style == "cyber_wave":
                        smooth_p = np.convolve(np.pad(bottom_smooth, (2, 2), mode="edge"), cyber_kernel, mode="valid")
                        drift = math.sin(frame_index * (2 * math.pi / (fps * 2.5))) * 0.08
                        smooth_c = np.roll(smooth_p, 3) * (0.85 + drift)
                        max_hw = height * 0.38
                        curve_p = np.clip((smooth_p[cyber_i0] * (1 - cyber_mu) + smooth_p[cyber_i1] * cyber_mu) * max_hw + 16, 8, height - 8)
                        curve_c = np.clip((smooth_c[cyber_i0] * (1 - cyber_mu) + smooth_c[cyber_i1] * cyber_mu) * (max_hw * 0.88) + 12, 6, height - 8)
                        if submit_cyber:
                            _draw_cyber_hud(draw, width, height, pulse, frame_index, fps, palette)
                            submit_cyber(pipe, frame_index, pulse, bottom_l_buf, palette, (curve_p, curve_c))
                            continue
                        pts_c = [(0, height)] + [(cyber_xs[ci], height - curve_c[ci]) for ci in range(cyber_interp)] + [(width, height)]
                        draw.polygon(pts_c, fill=(0, 229, 255, 195))
                        draw.line([(cyber_xs[ci], height - curve_c[ci]) for ci in range(cyber_interp)],
                                  fill=(120, 245, 255, 240), width=max(1, round_half_up(2 * res_scale)))
                        points = list(zip(cyber_xs, height - curve_p))
                        brush.rectangle((0, 0, width, height), fill=0)
                        brush.polygon([(0, height), *points, (width, height)], fill=1)
                        frame.paste(front, (0, 0), mask)
                        brush.rectangle((0, 0, width, height), fill=0)
                        brush.line(points, fill=1, width=max(2, round_half_up(3 * res_scale)))
                        frame.paste(crest, (0, 0), mask)
                    else:
                        for i, extent in enumerate(heights):
                            if style == "blocks":
                                x, bar_w = i * step + margin, max(2, step - 2 * margin)
                                unit = max(5, round(height * 0.022))
                                for row in range(max(1, math.ceil(extent / unit))):
                                    top = baseline - (row + 1) * unit
                                    draw.rectangle(inclusive_rect(x, top, bar_w, unit - gap),
                                                   fill=1 if palette_bottom else (*accent, 240))
                            elif style == "mirror":
                                bar_w = max(2, int(step - 8))
                                if i < 32:
                                    x = round(i * step + (step - bar_w) / 2)
                                else:
                                    mx = round((63 - i) * step + (step - bar_w) / 2)
                                    x = width - mx - bar_w
                                center_y = height * 0.85
                                top_i = round_half_up(center_y - extent / 2)
                                h_i = max(1, round_half_up(extent))
                                radius = min(bar_w // 2, max(1, h_i // 2))
                                draw.rounded_rectangle((x, top_i, x + bar_w - 1, top_i + h_i - 1),
                                                       radius=radius,
                                                       fill=1 if palette_bottom else (*accent, 240))
                            else:
                                x, bar_w = i * step + margin, max(2, step - 2 * margin)
                                top = baseline - extent
                                draw.rectangle(inclusive_rect(x, top, bar_w, extent),
                                               fill=1 if palette_bottom else (*accent, 240))
                    if effect == "cyber":
                        _draw_cyber_hud(draw, width, height, pulse, frame_index, fps)
                    if palette_bottom:
                        bottom_l_buf[strip_offset, 0] = 3
                    else:
                        bottom_rgba_buf[strip_offset, 0] = (0, round(pulse * 255), 0, 0)
                    pipe.write(bottom_out_view)
                    if palette_bottom:
                        palette[12:16] = bytes((0, round(pulse * 255), 0, 0))
                        pipe.write(palette)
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

                if effect in {"glitch", "strobe", "cyber"}:
                    scan_y = round((frame_index * 9) % height)
                    scan_color = (255, 255, 255) if effect == "strobe" else ((0, 229, 255) if effect == "cyber" else accent)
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
                if effect == "cyber":
                    _draw_cyber_hud(draw, width, height, pulse, frame_index, fps)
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
