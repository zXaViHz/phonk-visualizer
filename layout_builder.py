"""Pillow compositor; rembg is imported only for raw character images."""
from __future__ import annotations

from pathlib import Path
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from config import customize_timeline, get_layout


def load_source(path: Path) -> Image.Image:
    with Image.open(path) as opened:
        return ImageOps.exif_transpose(opened).convert("RGBA")


def record_label_art(source, work, font, artist, song, preset="record_label"):
    if preset != "record_label":
        path = work / "temp_base_layout.png"
        vizzy_cover(source, font, artist, song, preset, work).save(path)
        return path
    image = load_source(source).convert("RGB")
    canvas = ImageEnhance.Brightness(fit(image,(1920,1080)).filter(ImageFilter.GaussianBlur(50))).enhance(.63)
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((201,210,1722,869), radius=48, outline="white", width=7)
    cover = fit(image,(598,598))
    mask = Image.new("L",cover.size)
    ImageDraw.Draw(mask).rounded_rectangle((0,0,597,597), radius=42, fill=255)
    canvas.paste(cover,(233,242),mask)
    for text,y,size in ((artist,360,80),(song,462,68)):
        face = ImageFont.truetype(str(font),size)
        while size>12 and face.getlength(text)>780:
            size-=1
            face=ImageFont.truetype(str(font),size)
        draw.text((884,y),text,font=face,fill="white",anchor="lm")
    path = work / "temp_base_layout.png"
    canvas.save(path)
    return path


def vizzy_cover(source, font, artist, song, preset, work):
    import json
    root = Path(__file__).parent / "assets" / "vizzy"
    art = load_source(source)
    size = (1920,1080)
    motion_backgrounds = {"white_visualizer":"white_bg.jpg", "aria_edge":"aria_bg.jpg",
                          "anime_dubstep":"anime_bg.jpg"}
    motion = preset in motion_backgrounds and (root / (preset + ".mp4")).is_file()
    canvas = fit(art,size)
    if motion:
        background = fit(load_source(root / motion_backgrounds[preset]),size)
        if preset == "white_visualizer":
            canvas = Image.new("RGBA",size)
        elif preset == "anime_dubstep":
            canvas.putalpha(225)
    def paste(image, box):
        layer = fit(image, (box[2]-box[0], box[3]-box[1]))
        canvas.alpha_composite(layer, box[:2])
    def label(value, xy, size, anchor, color="white"):
        face = ImageFont.truetype(str(font),size)
        while size > 12 and face.getlength(value) > 1800:
            size -= 2
            face = ImageFont.truetype(str(font),size)
        ImageDraw.Draw(canvas).text(xy,value,font=face,anchor=anchor,fill=color)
    if preset == "phonk-aura":
        canvas = ImageEnhance.Brightness(ImageOps.grayscale(canvas).convert("RGBA")).enhance(.2)
        paste(ImageOps.grayscale(art).convert("RGBA"),(633,213,1287,867))
    elif preset == "white_visualizer":
        cover = art
        if not motion:
            canvas = canvas.filter(ImageFilter.GaussianBlur(18))
        for box in [(499,160,654,428),(1270,527,1427,796),(672,156,1247,797)]:
            paste(cover,box)
            ImageDraw.Draw(canvas).rectangle(box,outline="white",width=7)
        icons = json.loads((root/"layers.json").read_text("utf8"))[preset]
        for icon in icons:
            side = round(1920*icon["sx"])
            layer = ImageOps.contain(load_source(root/icon["file"]),(side,side))
            canvas.alpha_composite(layer,(round(960+icon["x"]-layer.width/2),round(540-icon["y"]-layer.height/2)))
        label(artist,(119,1007),24,"lm")
        label(song,(119,1041),21,"lm")
    elif preset == "neon_drink":
        canvas = canvas.filter(ImageFilter.GaussianBlur(9))
        glow = Image.new("RGBA",canvas.size)
        glow.paste(fit(art,(824,824)),(548,128))
        canvas.alpha_composite(glow.filter(ImageFilter.GaussianBlur(20)))
        paste(art,(548,128,1372,952))
    elif preset == "syrex":
        draw = ImageDraw.Draw(canvas)
        draw.line((0,131,1920,131),fill="#e688db",width=6)
        draw.rectangle((0,926,1920,1080),fill="#21032e")
        label(artist,(960,963),27,"mm")
        label(song,(960,1021),53,"mm")
    elif preset == "aria_edge":
        gray = ImageOps.grayscale(canvas)
        edges = gray.filter(ImageFilter.FIND_EDGES)
        edges = ImageEnhance.Contrast(edges).enhance(3)
        canvas = Image.blend(gray, ImageChops.lighter(gray, edges), .8).convert("RGBA")
        if motion:
            canvas.putalpha(210)
        draw = ImageDraw.Draw(canvas)
        draw.rectangle((0,0,1920,92),fill="black")
        draw.rectangle((0,991,1920,1080),fill="black")
        label(artist+" - "+song,(960,1032),48,"mm")
    else:
        paste(load_source(root/"c24eb92f7f11.png"),(0,790,296,1080))
        ImageDraw.Draw(canvas).rectangle((296,1038,1920,1080),fill="black")
        label(artist+" - "+song,(1108,1058),31,"mm","#68d9df")
    if motion:
        canvas.save(work / "vizzy-foreground.png")
        background.alpha_composite(canvas)
        canvas = background
    return canvas.convert("RGB")


def fit(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    return ImageOps.fit(image, size, method=Image.Resampling.LANCZOS)


def text_layer(size: tuple[int, int], text: str, font: Path, font_size: int,
               center: tuple[int, int], color: tuple, max_width: int,
               condensed: bool = False) -> Image.Image:
    layer = Image.new("RGBA", size)
    if not text.strip():
        return layer
    draw = ImageDraw.Draw(layer)
    face = ImageFont.truetype(str(font), font_size)
    if condensed and text:
        bounds = draw.textbbox((0, 0), text, font=face)
        glyph = Image.new("RGBA", (bounds[2] - bounds[0], bounds[3] - bounds[1]))
        ImageDraw.Draw(glyph).text((-bounds[0], -bounds[1]), text, font=face, fill=color)
        if glyph.width > max_width:
            glyph = glyph.resize((max_width, glyph.height), Image.Resampling.LANCZOS)
        layer.alpha_composite(glyph, (center[0] - glyph.width // 2, center[1] - glyph.height // 2))
        return layer
    while draw.textbbox((0, 0), text, font=face)[2] > max_width and font_size > 10:
        font_size -= 2
        face = ImageFont.truetype(str(font), font_size)
    draw.text(center, text, font=face, fill=color, anchor="mm")
    return layer


def aura_heading_layer(size: tuple[int, int], text: str, font: Path,
                        opacity: float = .50) -> Image.Image:
    """Oversized, translucent background lettering like the supplied reference.

    Keep the broad letter proportions; the final A deliberately extends past
    the right card edge instead of squeezing the whole word into a small box.
    """
    alpha = round(255 * opacity)
    layer = text_layer(size, text, font, 360, (1150, 218),
                       (255, 255, 255, alpha), 1050, condensed=True)
    # Lanczos can overshoot at glyph edges; keep the promised translucency.
    layer.putalpha(Image.fromarray(np.minimum(np.asarray(layer.getchannel("A")), alpha).astype(np.uint8)))
    return layer


def build_layout(image: Path, work: Path, font: Path, color: tuple[int, int, int],
                 raw: bool = False, title: str = "DOMINANCE",
                 subtitle: str = "AURA BOOSTER", model: str = "u2netp",
                 style: str = "classic", background_image: Path | None = None,
                 heading: str = "AURA", overlay_text: bool = False,
                 foreground_image: Path | None = None, heading_opacity: float = .50,
                 timeline_width: int = 100, timeline_offset: int = 0,
                 show_timeline_bar: bool = True, full_frame: bool = False,
                 title_scale: int = 100, subtitle_scale: int = 100,
                 title_position_x: int = 0, title_position_y: int = 0,
                 composition_side: str = "right", char_zoom: float = 1.35,
                 brand: str = "Empire Phonk", ready_image: bool = False,
                 clear_image: bool = False, title_offset_y: int = 0,
                 subtitle_offset_y: int = 0) -> Path:
    L = customize_timeline(style, timeline_width, timeline_offset, composition_side)
    reference = style == "youtube"
    source = load_source(image)
    # Flatten transparent artwork against black for the background.
    opaque = Image.new("RGBA", source.size, (0, 0, 0, 255))
    opaque.alpha_composite(source)
    path = work / "temp_base_layout.png"
    if full_frame or ready_image:
        if ready_image:
            # Preserve an already-designed thumbnail intact: no zoom crop,
            # split panel, AURA lettering, or generated titles.
            fitted = ImageOps.contain(opaque, (L.width, L.height), method=Image.Resampling.LANCZOS)
            frame = Image.new("RGBA", (L.width, L.height), (0, 0, 0, 255))
            frame.alpha_composite(fitted, ((L.width - fitted.width) // 2,
                                           (L.height - fitted.height) // 2))
            if show_timeline_bar:
                ImageDraw.Draw(frame).rounded_rectangle(
                    (L.bar_x, L.bar_y, L.bar_x + L.bar_w - 1, L.bar_y + L.bar_h - 1),
                    radius=L.bar_h // 2, fill=(160, 175, 160, 220))
            frame.save(path)
        else:
            fit(opaque, (L.width, L.height)).save(path)
        _write_playback_assets(work, color, reference, L)
        return path
    backdrop = opaque
    if background_image:
        background = load_source(background_image)
        backdrop = Image.new("RGBA", background.size, (0, 0, 0, 255))
        backdrop.alpha_composite(background)
    outer = ImageEnhance.Brightness(
        fit(backdrop, (L.width, L.height)).filter(
            ImageFilter.GaussianBlur(28 if reference else 30))).enhance(0.85 if reference else 0.5)
    yy, xx = np.ogrid[-1:1:complex(L.height), -1:1:complex(L.width)]
    alpha = np.clip((xx * xx + yy * yy) * (38 if reference else 65), 0, 130).astype(np.uint8)
    vignette = Image.new("RGBA", outer.size, (0, 0, 0, 0))
    vignette.putalpha(Image.fromarray(alpha))
    outer.alpha_composite(vignette)
    shadow = Image.new("RGBA", outer.size)
    ImageDraw.Draw(shadow).rectangle(
        (L.card_x - 15, L.card_y - 15, L.card_x + L.card_w + 15, L.card_y + L.card_h + 15),
        fill=(0, 0, 0, 190))
    outer.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(30)))
    card = fit(opaque, (L.card_w, L.card_h))
    if reference:
        # Keep the source and outer backdrop still; zoom only the card crop.
        if clear_image:
            # Keep the thumbnail sharp and fully visible inside the artwork card.
            card = fit(opaque, (L.card_w, L.card_h))
        elif composition_side == "center":
            # Keep the complete thumbnail visible and centered; text remains
            # in the right column for this third layout option.
            card = fit(opaque, (L.card_w, L.card_h))
        else:
            zw, zh = round(L.card_w * char_zoom), round(L.card_h * char_zoom)
            enlarged = fit(opaque, (zw, zh))
            # Select a focal crop from the thumbnail center, then move the
            # subject toward the chosen side to leave room for the text.
            anchor_x = .40 if composition_side == "right" else .60
            left = max(0, min(zw - L.card_w, round(anchor_x * zw - L.card_w / 2)))
            top = max(0, min(zh - L.card_h, round(.22 * zh - L.card_h / 2)))
            card = enlarged.crop((left, top, left + L.card_w, top + L.card_h))
        if not clear_image:
            blurred = ImageEnhance.Brightness(card.filter(ImageFilter.GaussianBlur(40))).enhance(.62)
            xx = np.arange(L.card_w, dtype=np.float32) / L.card_w
            amount = (np.clip((.62 - xx) / .32, 0, 1) if composition_side == "right"
                      else np.clip((xx - .38) / .32, 0, 1))
            panel = np.broadcast_to((amount * 255).astype(np.uint8), (L.card_h, L.card_w)).copy()
            card.paste(blurred, (0, 0), Image.fromarray(panel))
            card.save(work / "intro_card_clean.png")
    if raw or overlay_text or (reference and not clear_image):
        subject = None
        if raw:
            if foreground_image:
                subject = load_source(foreground_image)
            else:
                try:
                    from rembg import new_session, remove
                except ImportError as exc:
                    raise ValueError("Raw mode needs rembg and onnxruntime: pip install -r requirements.txt") from exc
                print(f"Extracting foreground ({model}); first use may download model weights...", flush=True)
                subject = remove(source, session=new_session(model, providers=["CPUExecutionProvider"]))
        if reference:
            # Subject is repositioned below; soften its original position in the
            # backdrop so the input character does not appear twice in focus.
            if raw:
                card = card.filter(ImageFilter.GaussianBlur(40))
            # Keep the original centered character in the thumbnail's center;
            # only the softened text panel follows the selected layout side.
            fade = Image.new("RGBA", card.size)
            xpos = np.arange(L.card_w) / L.card_w
            ramp = (np.clip((.72 - xpos) / .48, 0, 1) if composition_side == "right"
                    else np.clip((xpos - .28) / .48, 0, 1))
            fade.putalpha(Image.fromarray(np.broadcast_to((ramp * 170).astype(np.uint8),
                                                           (L.card_h, L.card_w)).copy()))
            card.alpha_composite(fade)
            heading_layer = Image.new("RGBA", card.size)
            text_center = round(L.card_w * (.25 if composition_side == "right" else .75))
            text_center += round(L.card_w * title_position_x / 100) * (1 if composition_side == "right" else -1)
            heading_center = round(L.card_w * (.25 if composition_side == "right" else .75))
            heading_text = text_layer(card.size, heading, font, 300, (heading_center, 195),
                                      (255, 255, 255, round(255 * heading_opacity)), 1080,
                                      condensed=True)
            heading_layer.alpha_composite(heading_text)
            clip = Image.new("L", card.size, 0)
            clip_draw = ImageDraw.Draw(clip)
            if composition_side == "right":
                clip_draw.rectangle((0, 0, L.card_w // 2 + 40, L.card_h), fill=255)
            else:
                clip_draw.rectangle((L.card_w // 2 - 40, 0, L.card_w, L.card_h), fill=255)
            clip = clip.filter(ImageFilter.GaussianBlur(18))
            heading_alpha = np.asarray(heading_layer.getchannel("A"), dtype=np.uint16)
            heading_layer.putalpha(Image.fromarray((heading_alpha * np.asarray(clip, dtype=np.uint16) // 255).astype(np.uint8)))
            card.alpha_composite(heading_layer)
            if subject is not None:
                subject = subject.convert("RGBA")
            bounds = (subject.getchannel("A").point(lambda a: 255 if a > 64 else 0).getbbox()
                      if subject is not None else None)
            if bounds:
                cutout = subject.crop(bounds)
                factor = min(1100 / cutout.width, (L.card_h * 1.24) / cutout.height)
                cutout = cutout.resize((round(cutout.width * factor), round(cutout.height * factor)),
                                      Image.Resampling.LANCZOS)
                subject_x = ((L.card_w - cutout.width) // 2 if composition_side == "center" else
                             (L.card_w - round(cutout.width * .90) if composition_side == "right"
                              else -round(cutout.width * .10)))
                card.alpha_composite(cutout, (subject_x, -12))
            brand_layer = text_layer(card.size, brand, font, round(70 * title_scale / 100),
                                     (text_center, 350 + title_position_y + title_offset_y), (*color, 255), 700)
            neon = Image.new("RGBA", card.size)
            secondary = text_layer(card.size, subtitle, font, round(94 * subtitle_scale / 100), (text_center, 465 + title_position_y + subtitle_offset_y),
                                    (255, 255, 255, 255), 760, condensed=True)
            card.alpha_composite(brand_layer)
        else:
            card.alpha_composite(text_layer(card.size, heading, font, 260, (900, 260),
                                             (245, 249, 245, round(255 * heading_opacity)), 1250))
            if subject is not None:
                card.alpha_composite(fit(subject.convert("RGBA"), card.size))
            neon = text_layer(card.size, title, font, round(68 * title_scale / 100),
                              (1050, 425 + title_position_y + title_offset_y), (*color, 255), 650)
            secondary = text_layer(card.size, subtitle, font, round(40 * subtitle_scale / 100), (1050, 500 + title_position_y + subtitle_offset_y),
                                    (255, 255, 255, 255), 650)
        for sigma in ((8, 3) if reference else (16, 6)):
            card.alpha_composite(neon.filter(ImageFilter.GaussianBlur(sigma)))
        card.alpha_composite(neon)
        card.alpha_composite(secondary)
    outer.alpha_composite(card, (L.card_x, L.card_y))
    decorations = Image.new("RGBA", outer.size)
    draw = ImageDraw.Draw(decorations)
    if show_timeline_bar:
        draw.rounded_rectangle((L.bar_x, L.bar_y, L.bar_x + L.bar_w - 1,
                                L.bar_y + L.bar_h - 1), radius=L.bar_h // 2,
                               fill=(160, 175, 160, 220) if reference else (80, 80, 80, 210))
    draw.rectangle((L.card_x, L.card_y, L.card_x + L.card_w - 1,
                    L.card_y + L.card_h - 1), outline=(*color, 40 if reference else 110), width=2)
    if reference:
        draw.line((L.card_x, L.card_y + L.card_h - 1,
                   L.card_x + L.card_w - 1, L.card_y + L.card_h - 1), fill=(*color, 210), width=2)
    outer.alpha_composite(decorations)
    outer.save(path)
    _write_playback_assets(work, color, reference, L)
    return path


def _write_playback_assets(work: Path, color: tuple[int, int, int], reference: bool, L) -> None:
    dot = Image.new("RGBA", (40, 40))
    radius = 8 if reference else 7
    ImageDraw.Draw(dot).ellipse((20 - radius, 20 - radius, 20 + radius, 20 + radius),
                               fill=(*color, 255))
    glow = dot.filter(ImageFilter.GaussianBlur(5))
    glow.alpha_composite(dot)
    glow.save(work / "playhead.png")
    # Apply the same rounded viewport to the animated fill as the static track.
    mask = Image.new("RGBA", (L.bar_w, L.bar_h), (0, 0, 0, 255))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, L.bar_w - 1, L.bar_h - 1),
                                           radius=L.bar_h // 2, fill=(255, 255, 255, 255))
    mask.save(work / "progress-mask.png")
