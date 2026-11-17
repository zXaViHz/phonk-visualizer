"""Bounded-memory, amplitude/FFT driven neon spectrum. No procedural motion."""
from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path
import subprocess
from typing import BinaryIO

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

SAMPLE_RATE = 44100
FFT_SIZE = 2048
BANDS = 48


class BeatSpectrum:
    """Fast attack, short release, absolute loudness gate and low-end energy."""

    def __init__(self, sample_rate: int = SAMPLE_RATE, fps: int = 30, transient: bool = True):
        self.sample_rate, self.fps = sample_rate, fps
        self.transient = transient
        self.kick_pulse = self.kick_average = self.previous_bass = 0.0
        self.since_beat = 1.0
        self.window = np.hanning(FFT_SIZE).astype(np.float32)
        self.history = np.zeros(FFT_SIZE, dtype=np.float32)
        self.values = np.zeros(BANDS, dtype=np.float32)
        edges = np.geomspace(35, min(16000, sample_rate * .46), BANDS + 1)
        self.ranges = []
        for low, high in zip(edges[:-1], edges[1:]):
            start = max(1, round(low * FFT_SIZE / sample_rate))
            end = min(FFT_SIZE // 2 + 1, max(start + 1, round(high * FFT_SIZE / sample_rate)))
            self.ranges.append((start, end))
        self.band_starts = np.array([a for a, _ in self.ranges])
        self.band_ends = np.array([b for _, b in self.ranges])
        self.window_scale = 2 / self.window.sum()
        self.bass_end = max(2, round(180 * FFT_SIZE / sample_rate))
        self.last_rms = 0.0
        self.last_magnitudes = np.zeros(FFT_SIZE // 2 + 1, dtype=np.float32)

    def update(self, samples: np.ndarray, strength: float = 1.25) -> np.ndarray:
        samples = np.asarray(samples, dtype=np.float32).reshape(-1)
        if len(samples) >= FFT_SIZE:
            self.history[:] = samples[-FFT_SIZE:]
        elif len(samples):
            self.history[:-len(samples)] = self.history[len(samples):]
            self.history[-len(samples):] = samples
        else:
            self.history[:] = 0
        rms = float(np.sqrt(np.mean(samples * samples))) if len(samples) else 0.0
        magnitudes = np.abs(np.fft.rfft(self.history * self.window)) * self.window_scale
        self.last_rms = rms
        self.last_magnitudes = magnitudes
        cumulative = np.empty(len(magnitudes) + 1, dtype=np.float64)
        cumulative[0] = 0
        np.cumsum(magnitudes ** 2, dtype=np.float64, out=cumulative[1:])
        band_energy = np.sqrt(np.maximum(0, cumulative[self.band_ends] - cumulative[self.band_starts]))
        bass = float(np.sqrt(cumulative[self.bass_end] - cumulative[1]))
        volume = min(1.0, max(0.0, (rms - .0015) * 3.4) ** .65)
        kick = min(1.0, max(0.0, bass * 1.7) ** .65)
        shape = np.clip(band_energy * 2.4, 0, 1) ** .62
        # Smooth across frequency, not time: peaks stay in their frequency slots.
        shape = np.convolve(np.pad(shape, (2, 2), mode="edge"), [.08, .22, .4, .22, .08], mode="valid")
        if self.transient:
            dt = 1 / self.fps
            self.since_beat += dt
            self.kick_pulse *= math.exp(-dt / .085)
            onset = (bass > .015 and self.since_beat > .17
                     and (bass-self.previous_bass > max(.012, self.kick_average*.12)
                          or bass > max(.035, self.kick_average*1.45)))
            if onset:
                self.kick_pulse = min(1.0, bass * 2.4)
                self.since_beat = 0
            self.kick_average += (bass-self.kick_average)*(1-math.exp(-dt/.35))
            self.previous_bass = bass
            target = np.clip((shape*(.72+self.kick_pulse*.5)
                              +kick*(.08+self.kick_pulse*.35))*volume*strength,0,1)
        else:
            target = np.clip((shape * .72 + kick * .28) * volume * strength, 0, 1)
        if rms < .002:
            target[:] = 0
        # Calibrated at 30fps: one-frame attack and a crisp Phonk release.
        attack = 1 - .10 ** (30 / self.fps)
        release = 1 - (.45 if self.transient else .68) ** (30 / self.fps)
        self.values += (target - self.values) * np.where(target > self.values, attack, release)
        self.values[self.values < .0005] = 0
        return self.values.copy()


@lru_cache(maxsize=16)
def _spectrum_coordinates(width: int, bands: int) -> tuple[np.ndarray, np.ndarray]:
    return np.arange(width), np.linspace(0, width - 1, bands)

_GLOW_ALPHA = [min(180, value * 2) for value in range(256)]

def spectrum_alpha(values: np.ndarray, width: int, height: int) -> Image.Image:
    """Filled translucent mountains, bright outline, tight neon glow."""
    x, xs = _spectrum_coordinates(width, len(values))
    levels = np.interp(x, xs, values)
    bottom = height - 3
    points = list(zip(x.tolist(), (bottom - levels * (height - 15)).round().astype(int).tolist()))
    mask = Image.new("L", (width, height))
    draw = ImageDraw.Draw(mask)
    draw.polygon([(0, bottom), *points, (width - 1, bottom)], fill=42)
    draw.line(points, fill=255, width=3, joint="curve")
    glow = mask.filter(ImageFilter.GaussianBlur(4))
    return ImageChops.lighter(mask, glow.point(_GLOW_ALPHA))


def spectrum_frame(values: np.ndarray, width: int, height: int,
                   color: tuple[int, int, int]) -> bytes:
    rgba = Image.new("RGBA", (width, height), (*color, 0))
    rgba.putalpha(spectrum_alpha(values, width, height))
    return rgba.tobytes()


def _stop(process: subprocess.Popen) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def stream_spectrum(pipe: BinaryIO, audio: Path, ffmpeg: str, duration: float,
                    width: int, height: int, color: tuple[int, int, int],
                    fps: int = 30, strength: float = 1.25, log: Path | None = None,
                    alpha_only: bool = False) -> None:
    """Decode and draw one hop at a time; audio duration never changes RAM usage."""
    import tempfile
    with (log.open("w+b") if log else tempfile.TemporaryFile()) as errors:
        decoder = subprocess.Popen([ffmpeg, "-v", "error", "-nostdin", "-i", str(audio),
                                    "-t", f"{duration:.9f}", "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE),
                                    # Raw PCM needs sample-based timestamps, not rounded container PTS.
                                    "-af", "asetpts=N/SR/TB",
                                    "-f", "f32le", "pipe:1"], stdout=subprocess.PIPE, stderr=errors)
        spectrum = BeatSpectrum(fps=fps)
        position = 0
        try:
            for frame in range(math.ceil(duration * fps)):
                next_position = round((frame + 1) * SAMPLE_RATE / fps)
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
                values = spectrum.update(samples, strength)
                pipe.write(spectrum_alpha(values, width, height).tobytes() if alpha_only else
                           spectrum_frame(values, width, height, color))
                position = next_position
            decoder.stdout.close()
            # The requested last video frame may extend beyond the last sample.
            code = decoder.wait(timeout=15)
            if code:
                errors.seek(0)
                raise RuntimeError("Cannot decode spectrum audio: " + errors.read().decode("utf-8", errors="replace"))
        finally:
            decoder.stdout.close()
            _stop(decoder)
