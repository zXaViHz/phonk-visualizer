"""Generate the first two seconds of the Aura split-card typography reveal."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from config import customize_timeline, timestamp


def ease_out(value: float) -> float:
    p = min(1.0, max(0.0, value))
    return 1.0 - (1.0 - p) ** 3


def generate_intro_frames(clean_card: Path, work: Path, font_path: Path,
                          brand: str, subtitle: str, heading: str,
                          color: tuple[int, int, int], side: str,
                          total_seconds: float, enabled: bool = True,
                          heading_opacity: float = .22, title_scale: int = 100,
                          subtitle_scale: int = 100, show_bar: bool = True,
                          show_times: bool = True, title_position_x: int = 0,
                          title_position_y: int = 0, timeline_width: int = 100,
                          timeline_offset: int = 0, title_offset_y: int = 0,
                          subtitle_offset_y: int = 0) -> Path | None:
    """Write 60 opaque RGBA card frames; only this card region is animated."""
    if not enabled or not clean_card.is_file():
        return None
    clean = Image.open(clean_card).convert("RGBA")
    w, h = clean.size
    cx = round(w * (.25 if side == "right" else .75))
    cx += round(w * title_position_x / 100) * (1 if side == "right" else -1)
    text_left = side == "right"
    layout = customize_timeline("youtube", timeline_width, timeline_offset, side)
    timeline_x = layout.bar_x - layout.card_x
    timeline_y = layout.bar_y - layout.card_y
    font = lambda size: ImageFont.truetype(str(font_path), size)
    aura_clip = Image.new("L", (w, h), 0)
    mid = w // 2
    ImageDraw.Draw(aura_clip).rectangle((0, 0, mid + 40, h) if side == "right" else (mid - 40, 0, w - 1, h), fill=255)
    aura_clip = aura_clip.filter(ImageFilter.GaussianBlur(18))
    frames = work / "intro_frames"
    frames.mkdir(exist_ok=True)
    total_label = timestamp(total_seconds, total_seconds >= 3600)

    for idx in range(60):
        t = idx / 30
        frame = clean.copy()
        # An extra frosted layer starts heavy then settles to the designed panel.
        blur_p = ease_out(t / 1.8)
        extra = ImageEnhance.Brightness(clean.filter(ImageFilter.GaussianBlur(10 * (1 - blur_p)))).enhance(.92)
        panel_alpha = np.linspace(1, 0, w, dtype=np.float32) if text_left else np.linspace(0, 1, w, dtype=np.float32)
        panel_alpha = np.tile(np.clip(panel_alpha, 0, 1), (h, 1))
        panel_alpha *= max(0, 1 - blur_p) * .5
        extra.putalpha(Image.fromarray(np.uint8(panel_alpha * 255)))
        frame.alpha_composite(extra)

        # Oversized translucent AURA glides into the text half, clipped by card.
        aura_p = ease_out((t - .1) / 1.9)
        aura_alpha = round(255 * heading_opacity * min(1, max(0, t / 1.2)))
        if heading.strip():
            aura_font = font(300)
            aura_draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
            box = aura_draw.textbbox((0, 0), heading, font=aura_font)
            glyph = Image.new("RGBA", (box[2] - box[0], box[3] - box[1]), (0, 0, 0, 0))
            ImageDraw.Draw(glyph).text((-box[0], -box[1]), heading, font=aura_font,
                                       fill=(255, 255, 255, aura_alpha))
            if glyph.width > 1080:
                glyph = glyph.resize((1080, glyph.height), Image.Resampling.LANCZOS)
            heading_center = round(w * (.25 if text_left else .75))
            target_x = heading_center - glyph.width // 2
            target_x += round((220 if text_left else -220) * (1 - aura_p))
            target_y = 195 - glyph.height // 2
            aura_layer = Image.new("RGBA", (w, h))
            aura_layer.alpha_composite(glyph, (target_x, target_y))
            aura_layer.putalpha(ImageChops_multiply(aura_layer.getchannel("A"), aura_clip))
            frame.alpha_composite(aura_layer)

        stack_p = ease_out((t - .25) / 1.05)
        stack_alpha = round(255 * stack_p)
        offset = round(24 * (1 - stack_p))
        stack = Image.new("RGBA", (w, h))
        d = ImageDraw.Draw(stack)
        if stack_alpha:
            if brand.strip():
                d.text((cx, 350 + title_position_y + title_offset_y + offset), brand, font=font(round(70 * title_scale / 100)), fill=(*color, stack_alpha), anchor="mm")
            if subtitle.strip():
                d.text((cx, 465 + title_position_y + subtitle_offset_y + offset), subtitle, font=font(round(94 * subtitle_scale / 100)), fill=(255, 255, 255, stack_alpha), anchor="mm")
        frame.alpha_composite(stack)

        time_p = ease_out((t - .45) / .95)
        if time_p and show_bar:
            timeline = Image.new("RGBA", (w, h))
            td = ImageDraw.Draw(timeline)
            a = round(225 * time_p)
            x0, x1, y = timeline_x, timeline_x + layout.bar_w, timeline_y
            if show_times:
                td.text((x0, y - 32), "00:00", font=font(20), fill=(255, 255, 255, a), anchor="ls")
                td.text((x1, y - 32), total_label, font=font(20), fill=(255, 255, 255, a), anchor="rs")
            td.rounded_rectangle((x0, y, x1, y + layout.bar_h), radius=layout.bar_h // 2, fill=(190, 205, 200, a))
            ratio = min(1, t / total_seconds) if total_seconds > 0 else 0
            td.rounded_rectangle((x0, y, x0 + max(1, round(layout.bar_w * ratio)), y + layout.bar_h), radius=layout.bar_h // 2,
                                 fill=(*color, a))
            dot_x = x0 + round(layout.bar_w * ratio)
            td.ellipse((dot_x - 7, y - 3, dot_x + 7, y + layout.bar_h + 3), fill=(*color, a))
            frame.alpha_composite(timeline)
        frame.save(frames / f"frame_{idx:03d}.png", compress_level=1)
    return frames


def ImageChops_multiply(a: Image.Image, b: Image.Image) -> Image.Image:
    return Image.fromarray((np.asarray(a, dtype=np.uint16) * np.asarray(b, dtype=np.uint16) // 255).astype(np.uint8))
