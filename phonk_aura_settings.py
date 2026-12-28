"""Validated, versioned settings and editor metadata for phonk AURA."""
from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


def control(default, label, group, **limits):
    return Field(default=default, title=label, json_schema_extra={"group": group}, **limits)


class PhonkAuraSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    version: Literal[2] = 2
    enabled: bool = control(True, "Bật preset", "Tổng thể")
    scale: float = control(1, "Tỉ lệ toàn cảnh", "Tổng thể", ge=.5, le=1.5)
    opacity: float = control(1, "Độ rõ toàn cảnh", "Tổng thể", ge=0, le=1)
    background_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    artwork_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    background_enabled: bool = control(True, "Hiện nền", "Nền")
    background_x: float = control(.5, "Tâm nền X", "Nền", ge=0, le=1)
    background_y: float = control(.5, "Tâm nền Y", "Nền", ge=0, le=1)
    background_scale: float = control(1, "Tỉ lệ nền", "Nền", ge=.5, le=2)
    background_fit: Literal["cover", "contain"] = control("cover", "Cách ghép nền", "Nền")
    brightness: float = control(.22, "Độ sáng", "Nền", ge=0, le=2)
    contrast: float = control(1.15, "Tương phản", "Nền", ge=.2, le=2)
    saturation: float = control(1, "Bão hòa màu", "Nền", ge=0, le=2)
    blur: float = control(0, "Độ mờ (px tại 1080p)", "Nền", ge=0, le=30)
    vignette: float = control(0, "Tối góc", "Nền", ge=0, le=1)
    artwork_enabled: bool = control(True, "Hiện bìa", "Bìa")
    artwork_x: float = control(.5, "Tâm bìa X", "Bìa", ge=0, le=1)
    artwork_y: float = control(.5, "Tâm bìa Y", "Bìa", ge=0, le=1)
    artwork_width: float = control(.34, "Chiều rộng / khung hình", "Bìa", ge=.1, le=.8)
    artwork_height: float = control(.604444, "Chiều cao / khung hình", "Bìa", ge=.1, le=1)
    artwork_rotation: float = control(0, "Góc xoay (độ)", "Bìa", ge=-180, le=180)
    artwork_opacity: float = control(1, "Độ rõ bìa", "Bìa", ge=0, le=1)
    artwork_saturation: float = control(1, "Màu bìa", "Bìa", ge=0, le=2)
    artwork_border: float = control(0, "Viền bìa (px)", "Bìa", ge=0, le=20)
    artwork_glow: float = control(0, "Quầng sáng bìa (px)", "Bìa", ge=0, le=40)
    artwork_shadow: float = control(0, "Bóng bìa", "Bìa", ge=0, le=1)
    ribbon_wave: bool = control(False, "Sóng đôi chân khung", "Sóng")
    spectrum_enabled: bool = control(True, "Hiện sóng", "Sóng")
    spectrum_x: float = control(.5, "Tâm sóng X", "Sóng", ge=0, le=1)
    spectrum_y: float = control(.5, "Đường giữa Y", "Sóng", ge=0, le=1)
    spectrum_width: float = control(1, "Chiều rộng / khung hình", "Sóng", ge=.1, le=1)
    spectrum_height: float = control(.11, "Biên độ tối đa / chiều cao", "Sóng", ge=.01, le=.4)
    spectrum_min: float = control(2, "Nét tối thiểu (px)", "Sóng", ge=0, le=10)
    spectrum_points: int = control(64, "Số điểm", "Sóng", ge=16, le=128)
    spectrum_mirror: bool = control(False, "Phản chiếu hai bên", "Sóng")
    spectrum_color: str = control("#FFFFFF", "Màu sóng", "Sóng", pattern=r"^#[0-9a-fA-F]{6}$")
    spectrum_gradient: bool = control(False, "Chuyển màu", "Sóng")
    spectrum_color_end: str = control("#AADDFF", "Màu cuối", "Sóng", pattern=r"^#[0-9a-fA-F]{6}$")
    spectrum_opacity: float = control(1, "Độ rõ sóng", "Sóng", ge=0, le=1)
    spectrum_glow: float = control(6, "Quầng sáng sóng (px)", "Sóng", ge=0, le=40)
    bottom_mist: float = control(0, "Sương sáng chân khung", "Lớp phủ", ge=0, le=1)
    overlay_particles: float = control(0, "Hạt sáng trôi nổi", "Lớp phủ", ge=0, le=1)
    edge_aura: float = control(0, "Hào quang viền theo bass", "Lớp phủ", ge=0, le=1)
    sensitivity: float = control(1, "Độ nhạy", "Âm thanh", ge=.1, le=4)
    gain: float = control(1, "Gain", "Âm thanh", ge=.1, le=4)
    smoothing: float = control(.35, "Làm mượt theo dải tần", "Âm thanh", ge=0, le=1)
    frequency_min: float = control(25, "Tần số thấp nhất (Hz)", "Âm thanh", ge=20, le=8000)
    frequency_max: float = control(350, "Tần số cao nhất (Hz)", "Âm thanh", ge=40, le=20000)
    frequency_scale: Literal["linear", "log"] = control("linear", "Phân bố tần số", "Âm thanh")
    bass_weight: float = control(1, "Trọng số bass dưới 250 Hz", "Âm thanh", ge=0, le=3)
    mid_weight: float = control(1, "Trọng số mid 250–4000 Hz", "Âm thanh", ge=0, le=3)
    high_weight: float = control(1, "Trọng số high trên 4000 Hz", "Âm thanh", ge=0, le=3)
    attack: float = control(.015, "Thời gian lên (giây)", "Âm thanh", ge=.005, le=.3)
    release: float = control(.10, "Thời gian hạ (giây)", "Âm thanh", ge=.02, le=1)
    peak_decay: float = control(.035, "Giữ đỉnh (giây)", "Âm thanh", ge=0, le=.5)
    motion_enabled: bool = control(True, "Chuyển động theo bass", "Chuyển động")
    motion_intensity: float = control(1, "Cường độ", "Chuyển động", ge=0, le=2)
    artwork_pulse: float = control(.035, "Mức phóng bìa", "Chuyển động", ge=0, le=.15)
    background_pulse: float = control(0, "Mức phóng nền", "Chuyển động", ge=0, le=.15)
    background_shake: float = control(0, "Rung ngang dọc nền", "Chuyển động", ge=0, le=.03)
    text_enabled: bool = control(False, "Hiện chữ", "Chữ")
    text: str = control("PHONK", "Nội dung", "Chữ", max_length=80)
    text_x: float = control(.5, "Tâm chữ X", "Chữ", ge=0, le=1)
    text_y: float = control(.76, "Tâm chữ Y", "Chữ", ge=0, le=1)
    text_size: int = control(64, "Cỡ chữ (px)", "Chữ", ge=12, le=160)
    text_color: str = control("#FFFFFF", "Màu chữ", "Chữ", pattern=r"^#[0-9a-fA-F]{6}$")
    output_height: Literal[720, 1080, 1440, 2160] = control(1080, "Độ phân giải", "Xuất video")
    fps: Literal[24, 30, 60] = control(30, "Khung hình/giây", "Xuất video")

    @model_validator(mode="after")
    def frequency_range(self):
        if self.frequency_min >= self.frequency_max:
            raise ValueError("Tần số thấp nhất phải nhỏ hơn tần số cao nhất.")
        return self


DEFAULTS = PhonkAuraSettings().model_dump()
ANALYSIS_KEYS = ("spectrum_points", "sensitivity", "gain", "smoothing", "frequency_min",
                 "frequency_max", "frequency_scale", "bass_weight", "mid_weight",
                 "high_weight", "attack", "release", "peak_decay")
