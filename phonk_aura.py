"""Local phonk AURA analysis and Pillow rendering, shared with the web preview.

Analysis is sampled at 60 Hz in bounded ten-second chunks. Each chunk has a
four-second warmup, making seek, preview and export use identical initial state.
"""
from __future__ import annotations

from collections import OrderedDict, deque
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
from pathlib import Path
import subprocess
import threading
import uuid

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from config import find_font, run_tool
from phonk_aura_settings import PhonkAuraSettings, ANALYSIS_KEYS

RATE = 44100
ANALYSIS_FPS = 60
CHUNK_SECONDS = 10
FFT_SIZE = 2048
# Zero padding samples the short Hann spectrum more densely without adding latency.
FFT_BINS = 4096
ANALYSIS_REVISION = 6
REVISION = 5
ANALYSIS_CACHE_ID = hashlib.sha256(b"phonk-aura-analysis").hexdigest()[:32]
_cache_lock = threading.Lock()


LAYER_KEYS = ("background_fit", "brightness", "contrast", "saturation", "blur", "artwork_width",
                     "artwork_height", "artwork_rotation", "artwork_saturation", "artwork_border",
                     "artwork_glow", "artwork_shadow", "spectrum_color", "text", "text_size",
                     "text_x", "text_y", "text_color")

def layer_key(artwork, background, settings):
    signature = {"revision": REVISION, "artwork": str(artwork), "background": str(background),
                 "settings": {key: settings[key] for key in LAYER_KEYS}}
    return hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()[:32]


def options(value):
    return PhonkAuraSettings.model_validate(value or {}).model_dump()


def media_paths(store, image_id, settings):
    artwork = store.upload_path(settings.get("artwork_id") or image_id, "image")
    background_id = settings.get("background_id") or image_id
    metadata = store.upload(background_id)
    if metadata["kind"] not in {"image", "video"}:
        raise ValueError("Nền phải là ảnh hoặc video.")
    return artwork, store.upload_path(background_id), metadata["kind"] == "video"


def _color_image(image, saturation, contrast=1, brightness=1, blur=0):
    image = ImageEnhance.Color(image.convert("RGB")).enhance(saturation)
    image = ImageEnhance.Contrast(image).enhance(contrast)
    image = ImageEnhance.Brightness(image).enhance(brightness)
    if blur:
        image = image.filter(ImageFilter.GaussianBlur(blur))
    return image


def prepare_layers(artwork, background, is_video, work, settings, ffmpeg):
    """Bake identical media, typography and masks for browser and exporter."""
    work.mkdir(parents=True, exist_ok=True)
    s = options(settings)
    if is_video:
        fit = ("scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080"
               if s["background_fit"] == "cover" else
               "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2")
        filters = (f"{fit},setsar=1,hue=s={s['saturation']},eq=contrast={s['contrast']},"
                   f"colorchannelmixer=rr={s['brightness']}:gg={s['brightness']}:bb={s['brightness']}")
        if s["blur"]:
            filters += f",gblur=sigma={s['blur']}"
        run_tool([ffmpeg, "-v", "error", "-nostdin", "-y", "-i", str(background),
                  "-map", "0:v:0", "-an", "-vf", filters, "-c:v", "libx264", "-threads", "4",
                  "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                  str(work / "background.mp4")])
        run_tool([ffmpeg, "-v", "error", "-nostdin", "-y", "-i", str(work / "background.mp4"),
                  "-frames:v", "1", str(work / "background.png")])
    else:
        with Image.open(background) as source:
            bg_image = ImageOps.exif_transpose(source).convert("RGB")
        fit = ImageOps.fit if s["background_fit"] == "cover" else ImageOps.contain
        fitted = fit(bg_image, (1920, 1080), Image.Resampling.LANCZOS)
        bg_image = Image.new("RGB", (1920, 1080))
        bg_image.paste(fitted, ((1920-fitted.width)//2, (1080-fitted.height)//2))
        bg_image = _color_image(bg_image, s["saturation"], s["contrast"], s["brightness"], s["blur"])
        bg_image.save(work / "background.png")
    width = max(1, round(s["artwork_width"]*1920))
    height = max(1, round(s["artwork_height"]*1080))
    with Image.open(artwork) as source:
        cover = ImageOps.fit(ImageOps.exif_transpose(source).convert("RGB"), (width,height), Image.Resampling.LANCZOS)
    cover = _color_image(cover, s["artwork_saturation"]).convert("RGBA")
    padding = 100
    sprite = Image.new("RGBA", (width+padding*2,height+padding*2))
    if s["artwork_shadow"]:
        shadow = Image.new("RGBA", sprite.size)
        ImageDraw.Draw(shadow).rectangle((padding+8,padding+12,padding+width+8,padding+height+12),fill=(0,0,0,round(255*s["artwork_shadow"])))
        sprite.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(16)))
    if s["artwork_glow"]:
        glow = Image.new("RGBA",sprite.size)
        ImageDraw.Draw(glow).rectangle((padding,padding,padding+width,padding+height),fill=s["spectrum_color"])
        sprite.alpha_composite(glow.filter(ImageFilter.GaussianBlur(s["artwork_glow"])))
    sprite.alpha_composite(cover,(padding,padding))
    if s["artwork_border"]:
        ImageDraw.Draw(sprite).rectangle((padding,padding,padding+width-1,padding+height-1),outline=s["spectrum_color"],width=round(s["artwork_border"]))
    sprite.rotate(-s["artwork_rotation"],resample=Image.Resampling.BICUBIC,expand=True).save(work / "artwork.png")
    text = Image.new("RGBA",(1920,1080))
    ImageDraw.Draw(text).text((s["text_x"]*1920,s["text_y"]*1080),s["text"],
                             font=ImageFont.truetype(str(find_font()),s["text_size"]),fill=s["text_color"],anchor="mm")
    text.save(work / "text.png")
    (work / "aura.json").write_text(json.dumps(s),encoding="utf8")
    renderer = AuraRenderer(work,s,1920,1080)
    renderer.frame(np.zeros(s["spectrum_points"]+1),None).save(work / "temp_base_layout.png")


def analyze_chunk(audio, duration, index, settings, ffmpeg, cache):
    s = options(settings)
    if index < 0 or index*CHUNK_SECONDS > duration:
        raise ValueError("Vị trí phân tích nằm ngoài bài nhạc.")
    signature = {"revision":ANALYSIS_REVISION,"file":str(audio.resolve()),"size":audio.stat().st_size,
                 "mtime":audio.stat().st_mtime_ns,"duration":duration,"index":index,
                 "settings":{k:s[k] for k in ANALYSIS_KEYS}}
    key = hashlib.sha256(json.dumps(signature,sort_keys=True).encode()).hexdigest()
    cache.mkdir(parents=True,exist_ok=True)
    target = cache / (key+".npy")
    if target.is_file():
        return np.load(target,allow_pickle=False)
    start = index*CHUNK_SECONDS
    warm_start = max(0,start-4)
    decode_start = max(0,warm_start-FFT_SIZE/RATE)
    end = min(duration,start+CHUNK_SECONDS+1/ANALYSIS_FPS)
    command = [ffmpeg,"-v","error","-nostdin","-ss",f"{decode_start:.9f}","-i",str(audio),
               "-t",f"{end-decode_start:.9f}","-vn","-map","0:a:0","-ar",str(RATE),"-ac","1","-f","f32le","pipe:1"]
    raw = subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60,
                         creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if raw.returncode:
        raise RuntimeError(raw.stderr.decode("utf8",errors="replace")[-2000:])
    pcm = np.frombuffer(raw.stdout,dtype="<f4")
    frequencies = (np.geomspace if s["frequency_scale"]=="log" else np.linspace)(s["frequency_min"],s["frequency_max"],s["spectrum_points"])
    bins = np.fft.rfftfreq(FFT_BINS,1/RATE)
    window = np.hanning(FFT_SIZE)
    magnitude_scale = 2/window.sum()
    weights = np.where(frequencies<250,s["bass_weight"],np.where(frequencies<4000,s["mid_weight"],s["high_weight"]))
    bass_bins = (bins>=25)&(bins<=150)
    envelope = np.zeros(s["spectrum_points"]+1)
    peaks = envelope.copy()
    sustained = np.zeros_like(frequencies)
    follow = 1-math.exp(-1/(ANALYSIS_FPS*.18))
    attack = 1-math.exp(-1/(ANALYSIS_FPS*s["attack"]))
    release = 1-math.exp(-1/(ANALYSIS_FPS*s["release"]))
    peak_factor = math.exp(-1/(ANALYSIS_FPS*max(.001,s["peak_decay"])))
    ticks = np.arange(round(warm_start*ANALYSIS_FPS),math.ceil(end*ANALYSIS_FPS)+1)
    positions = np.rint((ticks/ANALYSIS_FPS-decode_start)*RATE).astype(int)
    padded_pcm = np.pad(pcm,(FFT_SIZE,max(0,int(positions.max())-len(pcm))))
    windows = np.lib.stride_tricks.sliding_window_view(padded_pcm,FFT_SIZE)
    upper = np.searchsorted(bins,frequencies).clip(1,len(bins)-1)
    fraction = (frequencies-bins[upper-1])/(bins[upper]-bins[upper-1])
    drive = s["gain"]*s["sensitivity"]
    result = []
    for offset in range(0,len(ticks),64):
        batch = positions[offset:offset+64]
        spectra = np.abs(np.fft.rfft(windows[batch]*window,n=FFT_BINS,axis=1))*magnitude_scale
        levels = (spectra[:,upper-1]*(1-fraction)+spectra[:,upper]*fraction)*weights
        levels = np.maximum(0,levels-.0003)
        onset = np.empty_like(levels)
        for i,level in enumerate(levels):
            onset[i] = np.maximum(0,level-1.12*sustained)
            sustained += follow*(level-sustained)
        onset = np.maximum(0,onset-.75*np.median(onset,axis=1,keepdims=True))
        values = .12*(-np.expm1(-4*drive*levels)) + .88*(-np.expm1(-6*drive*onset))
        for _ in range(3):
            padded = np.pad(values,((0,0),(1,1)),mode="edge")
            average = (padded[:,:-2]+2*padded[:,1:-1]+padded[:,2:])/4
            values += (average-values)*s["smoothing"]
        bass_energy = np.linalg.norm(spectra[:,bass_bins],axis=1)*math.sqrt(FFT_SIZE/FFT_BINS)
        signals = np.column_stack((values,-np.expm1(-5*drive*bass_energy)))
        for tick,signal in zip(ticks[offset:],signals):
            peaks = np.maximum(signal,peaks*peak_factor)
            envelope += (peaks-envelope)*np.where(peaks>envelope,attack,release)
            if tick >= start*ANALYSIS_FPS:
                result.append(envelope.copy())
    result = np.asarray(result,dtype="<f4")
    temporary = target.with_name(key+"-"+uuid.uuid4().hex+".npy")
    np.save(temporary,result,allow_pickle=False)
    with _cache_lock:
        temporary.replace(target)
    return result


def sample_analysis(frames, seconds):
    position = max(0,seconds*ANALYSIS_FPS)
    index = min(int(position),len(frames)-1)
    following = min(index+1,len(frames)-1)
    fraction = position-int(position)
    return frames[index]*(1-fraction)+frames[following]*fraction


def contour(values, count=512):
    """Catmull-Rom interpolation, also implemented in web/phonk_aura.js."""
    position = np.linspace(0,len(values)-1,count)
    index = position.astype(int)
    fraction = position-index
    a = values[np.maximum(index-1,0)]
    b = values[index]
    c = values[np.minimum(index+1,len(values)-1)]
    d = values[np.minimum(index+2,len(values)-1)]
    return np.clip(.5*((2*b)+(-a+c)*fraction+(2*a-5*b+4*c-d)*fraction**2+(-a+3*b-3*c+d)*fraction**3),0,1)


def _round_half_up(value):
    return math.floor(value + 0.5)


def _parse_hex(color):
    value = color.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _hash01(index, salt):
    v = math.sin((index + 1) * 12.9898 + salt * 78.233) * 43758.5453
    return v - math.floor(v)


def overlay_drive(signal, s):
    if not s["motion_enabled"] or signal is None or len(signal) == 0:
        return 0.0
    bass = float(signal[-1])
    bands = signal[:-1]
    hit = min(1.0, 2.0 * max(0.0, float(np.max(bands)))) if len(bands) else 0.0
    intensity = min(1.5, max(0.0, float(s["motion_intensity"])))
    return min(1.0, 0.60 * bass + 0.40 * hit) * intensity


def background_motion(signal, seconds, s):
    if not s["motion_enabled"] or (not s["background_pulse"] and not s["background_shake"]):
        return 1.0, 0.0, 0.0
    bands = signal[:-1]
    bass = float(signal[-1])
    hit = min(1.0, float(np.max(bands)) * 2.0) if len(bands) else 0.0
    drive = min(1.0, 0.55 * bass + 0.45 * hit) * s["motion_intensity"]
    pulse = drive * s["background_pulse"]
    shake = drive * s["background_shake"]
    zoom = 1.0 + pulse + 2.0 * shake
    dx = shake * math.sin(seconds * 31.0 + 0.4 * math.sin(seconds * 13.0)) if shake else 0.0
    dy = shake * math.cos(seconds * 37.0 + 0.4 * math.sin(seconds * 17.0)) if shake else 0.0
    return zoom, dx, dy


class AuraRenderer:
    def __init__(self, work, settings, width, height):
        self.s = options(settings)
        self.width,self.height = width,height
        self.size = (width,height)
        self.scale = width/1920
        self.artwork = Image.open(work / "artwork.png").convert("RGBA")
        self.text = None
        if self.s["text_enabled"]:
            with Image.open(work / "text.png") as text:
                self.text = text.convert("RGBA").resize(self.size,Image.Resampling.LANCZOS)
        self.vignette = None
        if self.s["vignette"] and self.s["background_enabled"]:
            yy = np.arange(height,dtype=np.float32)[:,None]
            xx = np.arange(width,dtype=np.float32)[None,:]
            radius = np.clip(((xx-width/2)/(width/2))**2+((yy-height/2)/(height/2))**2,0,1)
            self.vignette = Image.fromarray((radius*self.s["vignette"]*255).astype("uint8"))
        self._edge_falloff = None
        if self.s["edge_aura"] > 0:
            yy_e = np.arange(height, dtype=np.float32)[:, None]
            xx_e = np.arange(width, dtype=np.float32)[None, :]
            r_e = np.clip(np.hypot((xx_e - width / 2.0) / (width / 2.0), (yy_e - height / 2.0) / (height / 2.0)), 0.0, 1.0)
            t_e = np.clip((r_e - 0.55) / 0.45, 0.0, 1.0)
            self._edge_falloff = (t_e ** 1.8).astype(np.float32)
        self._mist_top_y = round(0.58 * height)
        self._mist_linear = None
        self._mist_radial_top = height
        self._mist_radial = None
        if self.s["bottom_mist"] > 0:
            mist_h = height - self._mist_top_y
            if mist_h > 0:
                u_m = np.arange(mist_h, dtype=np.float32)[:, None] / float(mist_h)
                self._mist_linear = (0.55 * (u_m ** 2.2)).astype(np.float32)
            rx = 0.72 * width
            ry = 0.34 * height
            self._mist_radial_top = max(0, math.floor(height - ry))
            radial_h = height - self._mist_radial_top
            if radial_h > 0:
                yy_m = np.arange(self._mist_radial_top, height, dtype=np.float32)[:, None]
                xx_m = np.arange(width, dtype=np.float32)[None, :]
                r_m = np.clip(np.hypot((xx_m - width / 2.0) / rx, (yy_m - height) / ry), 0.0, 1.0)
                self._mist_radial = (0.55 * ((1.0 - r_m) ** 2.0)).astype(np.float32)
        self.art_cache = OrderedDict()
        self.art_cache_bytes = 0
        self.text_box = self.text.getbbox() if self.text is not None else None
        if self.text_box:
            self.text = self.text.crop(self.text_box)
        self.bg_source = None
        if self.s["background_enabled"]:
            with Image.open(work / "background.png") as background:
                bg_rgb = background.convert("RGB")
                self.bg_source = bg_rgb if bg_rgb.size == self.size else bg_rgb.resize(self.size, Image.Resampling.BILINEAR)
            self.still = self._background(self.bg_source)
        else:
            self.still = Image.new("RGB", self.size)

    def _has_bg_motion(self):
        s = self.s
        return bool(s["background_enabled"] and s["motion_enabled"] and (s["background_pulse"] or s["background_shake"]))

    def background_rect(self, signal=None, seconds=0):
        s = self.s
        zoom, dx_norm, dy_norm = background_motion(signal, seconds, s) if signal is not None else (1.0, 0.0, 0.0)
        w = max(1, _round_half_up(self.width * s["background_scale"] * zoom))
        h = max(1, _round_half_up(self.height * s["background_scale"] * zoom))
        x = _round_half_up(self.width * (s["background_x"] + dx_norm) - w / 2)
        y = _round_half_up(self.height * (s["background_y"] + dy_norm) - h / 2)
        return x, y, w, h

    def _background(self, image, signal=None, seconds=0):
        s = self.s
        if not s["background_enabled"]:
            return Image.new("RGB", self.size)
        source = image.convert("RGB") if image.mode != "RGB" else image
        x, y, w, h = self.background_rect(signal, seconds)
        if x == 0 and y == 0 and w == self.width and h == self.height and source.size == self.size:
            canvas = source.copy()
        elif x <= 0 and y <= 0 and x + w >= self.width and y + h >= self.height:
            sx, sy = source.width / w, source.height / h
            canvas = source.transform(self.size, Image.Transform.AFFINE,
                                      (sx, 0, -x * sx, 0, sy, -y * sy),
                                      resample=Image.Resampling.BILINEAR)
        else:
            canvas = Image.new("RGB", self.size)
            layer = source if source.size == (w, h) else source.resize((w, h), Image.Resampling.BILINEAR)
            canvas.paste(layer, (x, y))
        if self.vignette is not None:
            canvas.paste((0, 0, 0), (0, 0), self.vignette)
        return canvas

    def wave_mask(self, signal):
        s = self.s
        values = signal[:-1]
        if s["spectrum_mirror"]:
            values = np.concatenate((values[::-1],values))
        wave = contour(values)
        center_y = self.height*s["spectrum_y"]
        half = wave*self.height*s["spectrum_height"]+s["spectrum_min"]*self.scale/2
        x = np.linspace(self.width*(s["spectrum_x"]-s["spectrum_width"]/2),self.width*(s["spectrum_x"]+s["spectrum_width"]/2),len(wave))
        padding = math.ceil(s["spectrum_glow"]*self.scale*4+4)
        top = max(0,math.floor(center_y-half.max())-padding)
        bottom = min(self.height,math.ceil(center_y+half.max())+padding)
        if bottom>top:
            mask = Image.new("L",(self.width,bottom-top))
            points = list(zip(x,center_y-half-top))+list(zip(x[::-1],center_y+half[::-1]-top))
            ImageDraw.Draw(mask).polygon(points,fill=round(255*s["spectrum_opacity"]))
            return top, mask
        return top, None

    def artwork_rect(self, signal):
        s = self.s
        pulse = float(signal[-1])*s["motion_intensity"]*s["artwork_pulse"] if s["motion_enabled"] else 0
        zoom = _round_half_up((1+pulse)*1000)/1000
        w,h = (n*zoom for n in self.artwork.size)
        # Canvas rounds position before rounding size on the 1920x1080 design canvas.
        design = (_round_half_up(1920*s["artwork_x"]-w/2), _round_half_up(1080*s["artwork_y"]-h/2),
                  _round_half_up(w), _round_half_up(h))
        return tuple(_round_half_up(n*self.scale) for n in design)

    def ribbon_masks(self, signal, seconds):
        s = self.s
        x = np.linspace(0,1,257)
        xpos = self.width*(s["spectrum_x"]+(x-.5)*s["spectrum_width"])
        base = self.height*s["spectrum_y"]
        bottom = min(self.height,math.ceil(base)+1)
        bands = signal[:-1]
        bass = float(signal[-1])
        hit = min(1,float(np.max(bands))*2)
        top = max(0,math.floor(base-self.height*s["spectrum_height"]-s["spectrum_min"]*self.scale)-1)
        if bottom <= top:
            return []
        layers = []
        for i,opacity in enumerate((.78,.94)):
            phase = 2*math.pi*((1.55+.35*i)*x+seconds*(.17 if i else -.12)+.27*i)
            crest = (.5+.5*np.sin(phase+.55*np.sin(2*math.pi*x+seconds*.5)))**1.6
            amplitude = (.06+.40*bass+.54*hit)*(1-.13*i)
            y = base-s["spectrum_min"]*self.scale-self.height*s["spectrum_height"]*amplitude*crest
            mask = Image.new("L",(self.width,bottom-top))
            points = [(xpos[0],base-top),*zip(xpos,y-top),(xpos[-1],base-top)]
            ImageDraw.Draw(mask).polygon(points,fill=round(255*s["spectrum_opacity"]*opacity))
            layers.append((top,mask))
        return layers

    def frame(self, signal, video_frame=None, seconds=0):
        s = self.s
        if not s["enabled"]:
            return Image.new("RGB",self.size)
        if video_frame is not None:
            canvas = self._background(video_frame, signal if self._has_bg_motion() else None, seconds)
        elif self._has_bg_motion():
            canvas = self._background(self.bg_source, signal, seconds)
        else:
            canvas = self.still.copy()
        need_overlay = s["edge_aura"] > 0 or s["bottom_mist"] > 0 or s["overlay_particles"] > 0
        energy = overlay_drive(signal, s) if need_overlay else 0.0
        rgb_main = _parse_hex(s["spectrum_color"]) if need_overlay or (s["spectrum_enabled"] and s["ribbon_wave"] and s["spectrum_glow"] > 0) else None
        rgb_end = _parse_hex(s["spectrum_color_end"]) if need_overlay or (s["spectrum_enabled"] and s["ribbon_wave"] and s["spectrum_glow"] > 0) else None
        if s["edge_aura"] > 0 and self._edge_falloff is not None:
            alpha_peak = min(0.55, s["edge_aura"] * (0.14 + 0.86 * energy) * 0.42)
            edge_mask = Image.fromarray(np.rint(self._edge_falloff * (alpha_peak * 255.0)).astype("uint8"), "L")
            canvas.paste(rgb_end, (0, 0), edge_mask)
        if s["bottom_mist"] > 0:
            mist_rgb = tuple(round(0.75 * e + 0.25 * m) for e, m in zip(rgb_end, rgb_main))
            mist_peak = min(0.85, s["bottom_mist"] * (0.42 + 0.58 * energy) * 0.62)
            if self._mist_linear is not None:
                linear_arr = np.broadcast_to(
                    np.rint(self._mist_linear * (mist_peak * 255.0)).astype("uint8"),
                    (self.height - self._mist_top_y, self.width),
                )
                canvas.paste(mist_rgb, (0, self._mist_top_y), Image.fromarray(linear_arr, "L"))
            if self._mist_radial is not None:
                radial_mask = Image.fromarray(np.rint(self._mist_radial * (mist_peak * 255.0)).astype("uint8"), "L")
                canvas.paste(mist_rgb, (0, self._mist_radial_top), radial_mask)
        if s["spectrum_enabled"] and s["ribbon_wave"]:
            layers = self.ribbon_masks(signal, seconds)
            if s["spectrum_glow"] > 0 and layers:
                ribbon_top = min(m_top for m_top, _ in layers)
                ribbon_bottom = max(m_top + m.height for m_top, m in layers)
                padding = math.ceil(s["spectrum_glow"] * self.scale * 4 + 4)
                top = max(0, ribbon_top - padding)
                bottom = min(self.height, ribbon_bottom + padding)
                if bottom > top:
                    wave_layer = Image.new("RGBA", (self.width, bottom - top), (0, 0, 0, 0))
                    for (m_top, m), rgb in zip(layers, (rgb_end, rgb_main)):
                        layer = Image.new("RGBA", (self.width, m.height), (*rgb, 0))
                        layer.putalpha(m)
                        wave_layer.alpha_composite(layer, (0, m_top - top))
                    glow_layer = wave_layer.convert("RGBa").filter(
                        ImageFilter.GaussianBlur(s["spectrum_glow"] * self.scale)
                    ).convert("RGBA")
                    patch = canvas.crop((0, top, self.width, bottom)).convert("RGBA")
                    patch.alpha_composite(glow_layer)
                    patch.alpha_composite(wave_layer)
                    canvas.paste(patch.convert("RGB"), (0, top))
            else:
                for (top, mask), color in zip(layers, (s["spectrum_color_end"], s["spectrum_color"])):
                    canvas.paste(color, (0, top, self.width, top + mask.height), mask)
        elif s["spectrum_enabled"]:
            top, mask = self.wave_mask(signal)
            if mask is not None:
                bottom = top + mask.height
                color = s["spectrum_color"]
                if s["spectrum_gradient"]:
                    first = np.array(tuple(bytes.fromhex(color[1:])))
                    last = np.array(tuple(bytes.fromhex(s["spectrum_color_end"][1:])))
                    gradient = np.linspace(first,last,self.width).astype("uint8")[None,:,:]
                    color = Image.fromarray(gradient).resize(mask.size)
                box = (0, top, self.width, bottom)
                if s["spectrum_glow"]:
                    canvas.paste(color, box, mask.filter(ImageFilter.GaussianBlur(s["spectrum_glow"]*self.scale)))
                canvas.paste(color, box, mask)
        if s["artwork_enabled"]:
            x,y,w,h = self.artwork_rect(signal)
            size = (w,h)
            if size not in self.art_cache:
                sprite = self.artwork.resize(size,Image.Resampling.BILINEAR)
                alpha = sprite.getchannel("A")
                if s["artwork_opacity"] != 1:
                    alpha = alpha.point(lambda value:round(value*s["artwork_opacity"]))
                bounds = alpha.getbbox()
                tile = mask = None
                if bounds:
                    tile = sprite.crop(bounds).convert("RGB")
                    mask = alpha.crop(bounds)
                    if mask.getextrema()[0] == 255:
                        mask = None
                cost = tile.width*tile.height*(4 + int(mask is not None)) if tile else 0
                self.art_cache[size] = (bounds, tile, mask, cost)
                self.art_cache_bytes += cost
                while self.art_cache_bytes > 96*1024*1024 and len(self.art_cache)>1:
                    self.art_cache_bytes -= self.art_cache.popitem(last=False)[1][-1]
            self.art_cache.move_to_end(size)
            bounds, tile, mask, _ = self.art_cache[size]
            if tile:
                canvas.paste(tile,(x+bounds[0],y+bounds[1]),mask)
        if s["overlay_particles"] > 0:
            p_layer = Image.new("RGBA", self.size, (0, 0, 0, 0))
            draw = ImageDraw.Draw(p_layer, "RGBA")
            for i in range(42):
                h0 = _hash01(i, 1.0)
                h1 = _hash01(i, 2.0)
                h2 = _hash01(i, 3.0)
                h3 = _hash01(i, 4.0)
                vy = 32.0 + 58.0 * h2
                vx = 10.0 + 18.0 * (h3 - 0.35)
                py = 1120.0 - (((h1 * 1160.0 + vy * seconds) % 1160.0 + 1160.0) % 1160.0)
                sway = 18.0 * (0.4 + 0.6 * h2) * math.sin(seconds * (0.7 + 0.6 * h3) + h0 * 6.283185307179586)
                px = (((h0 * 2000.0 + vx * seconds + sway) % 2000.0 + 2000.0) % 2000.0) - 40.0
                edge_fade = min(1.0, max(0.0, (py + 20.0) / 160.0)) * min(1.0, max(0.0, (1100.0 - py) / 120.0))
                twinkle = 0.65 + 0.35 * math.sin(seconds * (1.8 + 2.2 * h3) + i * 1.7)
                alpha = min(0.90, s["overlay_particles"] * (0.18 + 0.42 * h2) * twinkle * (0.75 + 0.55 * energy) * edge_fade)
                if alpha <= 0.005:
                    continue
                mix_t = 0.20 + 0.55 * h2
                rgb = tuple(round((1.0 - mix_t) * e + mix_t * m) for e, m in zip(rgb_end, rgb_main))
                cx = px * self.scale
                cy = py * self.scale
                if i % 4 == 0:
                    length = (18.0 + 28.0 * h2) * (1.0 + 0.35 * energy) * self.scale
                    thickness = (1.4 + 1.4 * h2) * self.scale
                    angle = math.atan2(-vy, vx)
                    dx = math.cos(angle) * length * 0.5
                    dy = math.sin(angle) * length * 0.5
                    x1, y1 = cx - dx, cy - dy
                    x2, y2 = cx + dx, cy + dy
                    for pass_width, pass_alpha_scale in ((thickness * 2.6, 0.20), (thickness, 0.78)):
                        a_u8 = round(alpha * pass_alpha_scale * 255.0)
                        if a_u8 <= 0:
                            continue
                        r_cap = pass_width * 0.5
                        pts = []
                        for k in range(6):
                            theta = angle - math.pi * 0.5 + math.pi * k / 5.0
                            pts.append((x2 + r_cap * math.cos(theta), y2 + r_cap * math.sin(theta)))
                        for k in range(6):
                            theta = angle + math.pi * 0.5 + math.pi * k / 5.0
                            pts.append((x1 + r_cap * math.cos(theta), y1 + r_cap * math.sin(theta)))
                        draw.polygon(pts, fill=(*rgb, a_u8))
                else:
                    radius = (1.6 + 3.2 * (h2 ** 1.3)) * (1.0 + 0.25 * energy) * self.scale
                    for pass_r, pass_alpha_scale in ((radius * 2.4, 0.22), (radius, 0.85)):
                        a_u8 = round(alpha * pass_alpha_scale * 255.0)
                        if a_u8 > 0:
                            draw.ellipse((cx - pass_r, cy - pass_r, cx + pass_r, cy + pass_r), fill=(*rgb, a_u8))
            canvas = Image.alpha_composite(canvas.convert("RGBA"), p_layer).convert("RGB")
        if self.text_box:
            canvas.paste(self.text,self.text_box,self.text.getchannel("A"))
        if s["scale"] != 1:
            scaled = canvas.resize((round(self.width*s["scale"]),round(self.height*s["scale"])),Image.Resampling.BILINEAR)
            canvas = Image.new("RGB",self.size)
            canvas.paste(scaled,((self.width-scaled.width)//2,(self.height-scaled.height)//2))
        return canvas if s["opacity"] == 1 else ImageEnhance.Brightness(canvas).enhance(s["opacity"])



def frame_signals(tracks, duration, s, ffmpeg, cache):
    track_index = 0
    track_start = 0
    last_key = None
    pending = None
    pending_key = None
    with ThreadPoolExecutor(max_workers=1) as pool:
        for frame in range(math.ceil(duration*s["fps"])):
            elapsed = frame/s["fps"]
            while track_index<len(tracks)-1 and elapsed>=track_start+tracks[track_index][1]:
                track_start += tracks[track_index][1]
                track_index += 1
            audio,track_duration = tracks[track_index]
            local_time = min(elapsed-track_start,track_duration)
            chunk = int(local_time//CHUNK_SECONDS)
            key = (track_index,chunk)
            if key != last_key:
                if pending_key == key:
                    analysis = pending.result()
                else:
                    analysis = analyze_chunk(audio,track_duration,chunk,s,ffmpeg,cache)
                last_key = key
                next_track, next_chunk = track_index, chunk+1
                next_time = track_start + min(next_chunk*CHUNK_SECONDS,track_duration)
                if next_chunk*CHUNK_SECONDS >= track_duration:
                    next_track, next_chunk = track_index+1, 0
                if next_track < len(tracks) and next_time < duration:
                    source, length = tracks[next_track]
                    pending_key = (next_track,next_chunk)
                    pending = pool.submit(analyze_chunk,source,length,next_chunk,s,ffmpeg,cache)
            signal = sample_analysis(analysis,local_time-chunk*CHUNK_SECONDS)
            yield signal


def stream_frames(pipe, work, settings, tracks, duration, ffmpeg, cache):
    s = options(settings)
    height = s["output_height"]
    width = height*16//9
    renderer = AuraRenderer(work,s,width,height)
    decoder = None
    errors = None
    if (work / "background.mp4").is_file() and s["background_enabled"]:
        errors = (work / "background-decode.log").open("wb")
        decoder = subprocess.Popen([ffmpeg,"-v","error","-nostdin","-stream_loop","-1","-i",str(work / "background.mp4"),
                                    "-an","-vf",f"fps={s['fps']},scale={width}:{height}","-pix_fmt","rgba","-f","rawvideo","pipe:1"],
                                   stdout=subprocess.PIPE,stderr=errors,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    try:
        for index,signal in enumerate(frame_signals(tracks, duration, s, ffmpeg, cache)):
            video_frame = None
            if decoder:
                data = decoder.stdout.read(width*height*4)
                if len(data) != width*height*4:
                    raise RuntimeError("Không giải mã được video nền. Xem background-decode.log.")
                video_frame = Image.frombytes("RGBA",(width,height),data)
            pipe.write(renderer.frame(signal,video_frame,index/s["fps"]).tobytes())
    finally:
        if decoder:
            decoder.stdout.close()
            decoder.terminate()
            try:
                decoder.wait(timeout=5)
            except subprocess.TimeoutExpired:
                decoder.kill()
                decoder.wait()
            errors.close()

# For a still backdrop only the wave mask and the artwork rectangle change each frame.
# The encoder receives native YUV420 planes. Static images are uploaded once.
def gpu_scene(work, s, ffmpeg):
    bg_motion = bool(s["background_enabled"] and s["motion_enabled"] and (s["background_pulse"] or s["background_shake"]))
    if (not s["enabled"] or s["text_enabled"] or s["scale"] != 1 or s["opacity"] != 1
            or s["bottom_mist"] or s["overlay_particles"] or s["edge_aura"]
            or (s["ribbon_wave"] and s["spectrum_glow"])
            or (s["background_enabled"] and (work / "background.mp4").exists())
            or (bg_motion and (s["vignette"] or s["background_scale"] < 1 or s["background_x"] != .5 or s["background_y"] != .5))):
        return None
    height = s["output_height"]
    width = height*16//9
    probe = subprocess.run([ffmpeg, "-v", "error", "-init_hw_device", "opencl=gpu:,device_type=gpu",
                            "-filter_hw_device", "gpu", "-f", "lavfi", "-i", "color=s=16x16",
                            "-vf", "format=rgba,hwupload,hwdownload,format=rgba", "-frames:v", "1",
                            "-f", "null", "-"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if probe.returncode:
        return None
    renderer = AuraRenderer(work, s, width, height)
    (renderer.bg_source if bg_motion else renderer.still).save(work / "aura-backdrop.bmp")
    radius = math.ceil(height*s["spectrum_height"] + s["spectrum_min"]*renderer.scale
                       + s["spectrum_glow"]*renderer.scale*4 + 6)
    center = int(height*s["spectrum_y"])
    start, end = max(0, center-radius), min(height, center+radius+1)
    start -= start % 2
    end += end % 2
    rows = end-start
    first = bytes.fromhex(s["spectrum_color"][1:])
    last = bytes.fromhex(s["spectrum_color_end"][1:]) if s["spectrum_gradient"] else first
    ramp = np.linspace(list(first),list(last),width).astype("uint8")[None,:,:]
    ribbon = s["ribbon_wave"]
    if ribbon:
        ramp = np.empty((2,width,3),dtype=np.uint8)
        ramp[0] = list(bytes.fromhex(s["spectrum_color_end"][1:]))
        ramp[1] = list(first)
    Image.fromarray(ramp).resize((width,2)).save(work / "aura-ramp.bmp")
    # Each invocation writes one output plane. Full-resolution Y/U/V source textures
    # permit direct composition into the encoder's 4:2:0 layout.
    kernel = """
const sampler_t linear_sample = CLK_NORMALIZED_COORDS_FALSE | CLK_ADDRESS_CLAMP_TO_EDGE | CLK_FILTER_LINEAR;
__kernel void compose(write_only image2d_t dst, unsigned frame, read_only image2d_t control,
                      read_only image2d_t bg, read_only image2d_t art,
                      read_only image2d_t alpha, read_only image2d_t ramp) {
    int2 p = (int2)(get_global_id(0), get_global_id(1));
    int step = WIDTH/get_image_width(dst);
    float2 xy = (convert_float2(p)+.5f)*step;
#if BG_MOTION
    int4 bg_rect;
    for (int i=0;i<4;i++) {
        int lo = convert_int_rte(read_imagef(control,(int2)(i+8,0)).x*255.f);
        int hi = convert_int_rte(read_imagef(control,(int2)(i+12,0)).x*255.f);
        bg_rect[i] = lo+256*hi;
    }
    float2 bg_offset = xy - convert_float2(bg_rect.xy - 32768);
    float2 bg_uv = bg_offset * convert_float2(get_image_dim(bg)) / convert_float2(bg_rect.zw);
    float color = read_imagef(bg,linear_sample,bg_uv).x;
#else
    float color = read_imagef(bg,linear_sample,xy).x;
#endif
    int row = p.y - BAND_START/step;
    if (row >= 0 && row < BAND_ROWS/step) {
        float coverage = read_imagef(control,(int2)(p.x,row+2/step)).x;
        color = mix(color,read_imagef(ramp,linear_sample,(float2)(xy.x,.5f)).x,coverage);
#if RIBBON
        float front = read_imagef(control,(int2)(p.x,row+(2+BAND_ROWS)/step)).x;
        color = mix(color,read_imagef(ramp,linear_sample,(float2)(xy.x,1.5f)).x,front);
#endif
    }
    int4 rect;
    for (int i=0;i<4;i++) {
        int lo = convert_int_rte(read_imagef(control,(int2)(i,0)).x*255.f);
        int hi = convert_int_rte(read_imagef(control,(int2)(i+4,0)).x*255.f);
        rect[i] = lo+256*hi;
    }
    float2 offset = xy - convert_float2(rect.xy - 32768);
    if (all(offset >= 0) && all(offset < convert_float2(rect.zw))) {
        float2 uv = offset*convert_float2(get_image_dim(art))/convert_float2(rect.zw);
        float weight = read_imagef(alpha,linear_sample,uv).x*ART_ALPHA;
        color = mix(color,read_imagef(art,linear_sample,uv).x,weight);
    }
    write_imagef(dst,p,(float4)(color));
}
"""
    defines = dict(RIBBON=int(ribbon), BG_MOTION=int(bg_motion), BAND_START=start, BAND_ROWS=rows, WIDTH=width, ART_ALPHA=float(s["artwork_opacity"]))
    (work / "aura-compose.cl").write_text("".join(f"#define {k} {v}\n" for k,v in defines.items()) + kernel,
                                          encoding="ascii")
    graph = ("[0:v]hwupload[control];[2:v]format=yuv444p,hwupload[bg];"
             "[3:v]format=rgba,split[c][a];[c]format=yuv444p,hwupload[art];"
             "[a]alphaextract,split=3[a0][a1][a2];[a0][a1][a2]mergeplanes=0x001020:yuv444p,hwupload[alpha];"
             "[4:v]format=yuv444p,hwupload[ramp];"
             f"[control][bg][art][alpha][ramp]program_opencl=source=aura-compose.cl:kernel=compose:inputs=5:size={width}x{height},"
             "hwdownload,format=yuv420p[vout];[1:a]anull[aout]")
    packet_rows = rows*(2 if ribbon else 1)+2
    def make_packet(signal, seconds):
        packet = np.zeros(width*packet_rows*3//2,dtype=np.uint8)
        y_plane = packet[:width*packet_rows].reshape(packet_rows,width)
        u_plane,v_plane = packet[y_plane.size:].reshape(2,packet_rows//2,width//2)
        if s["spectrum_enabled"]:
            layers = renderer.ribbon_masks(signal,seconds) if ribbon else [renderer.wave_mask(signal)]
            for layer,(top,mask) in enumerate(layers):
                if mask is None:
                    continue
                if not ribbon and s["spectrum_glow"]:
                    glow = mask.filter(ImageFilter.GaussianBlur(s["spectrum_glow"]*renderer.scale))
                    mask = Image.composite(Image.new("L",mask.size,255),glow,mask)
                top += layer*rows
                y_plane[2+top-start:2+top-start+mask.height] = np.asarray(mask)
                chroma_top = (top-start)//2
                chroma_end = (top-start+mask.height+1)//2
                region = y_plane[2+2*chroma_top:2+2*chroma_end]
                small = Image.fromarray(region).resize((width//2,chroma_end-chroma_top),Image.Resampling.BOX)
                u_plane[1+chroma_top:1+chroma_end] = np.asarray(small)
                v_plane[1+chroma_top:1+chroma_end] = u_plane[1+chroma_top:1+chroma_end]
        if bg_motion:
            bx, by, bw, bh = renderer.background_rect(signal, seconds)
            bg_rect = np.array([32768 + bx, 32768 + by, bw, bh], dtype=np.uint16)
            for plane in (y_plane, u_plane, v_plane):
                plane[0, 8:12] = bg_rect & 255
                plane[0, 12:16] = bg_rect >> 8
        if s["artwork_enabled"]:
            x,y,w,h = renderer.artwork_rect(signal)
            rect = np.array([32768+x,32768+y,w,h],dtype=np.uint16)
            for plane in (y_plane,u_plane,v_plane):
                plane[0,:4] = rect & 255
                plane[0,4:8] = rect >> 8
        return packet

    def write(pipe, tracks, duration, cache):
        # Pillow releases the GIL during blur. Overlap that work with the pipe
        # and retain frame order with at most three packets in flight.
        pending = deque()
        with ThreadPoolExecutor(max_workers=2) as pool:
            for index,signal in enumerate(frame_signals(tracks,duration,s,ffmpeg,cache)):
                pending.append(pool.submit(make_packet,signal,index/s["fps"]))
                if len(pending) == 3:
                    pipe.write(memoryview(pending.popleft().result()))
            for future in pending:
                pipe.write(memoryview(future.result()))
    return f"{width}x{packet_rows}", graph, write
