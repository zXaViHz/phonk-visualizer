"""CLI entry point for phonk_visualizer_pipeline."""
from __future__ import annotations

import argparse
import math
from pathlib import Path
import sys
import tempfile

from config import ROOT, find_binary, find_font, parse_color, timestamp


def positive(value: str) -> float:
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("must be a positive finite number")
    return number


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="phonk_visualizer_pipeline",
                                description="Render a 1080p/30fps Aura music mix with neon audio spectrum.")
    p.add_argument("--image", type=Path, default=ROOT / "input/thumbnail.jpg")
    p.add_argument("--background-image", type=Path, help="Separate backdrop artwork (useful for thumbnails with text)")
    p.add_argument("--music-dir", type=Path, default=ROOT / "input/music")
    p.add_argument("--output", type=Path, default=ROOT / "output/aura_mix.mp4")
    p.add_argument("--style", choices=("youtube", "classic"), default="youtube",
                   help="Visual preset (default: youtube, matched to the supplied reference)")
    p.add_argument("--color", help="Theme hex (default: #0066FF for youtube, #00FF55 for classic)")
    p.add_argument("--title", default="Empire Phonk", help="Colored brand / channel title")
    p.add_argument("--brand", help="Colored brand / channel title (overrides --title)")
    p.add_argument("--char-side", choices=("left", "right"), default="right",
                   help="Character side of the split card (default: right)")
    p.add_argument("--char-zoom", type=float, default=1.35, help="Close-up crop scale, 1.0–2.0")
    p.add_argument("--heading", default="AURA", help="Large background title")
    p.add_argument("--wave-strength", type=float, default=1.25, help="Beat spectrum strength, 0.5 to 2.5")
    p.add_argument("--heading-opacity", type=float, default=.50, help="Heading opacity, 0.1 to 1.0")
    p.add_argument("--subtitle", default="AURA BOOSTER")
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--raw-image", action="store_true", help="Extract foreground and add layered typography")
    modes.add_argument("--text-overlay", action="store_true", help="Add titles while keeping the original image")
    modes.add_argument("--ready-thumbnail", action="store_true", help="Use existing artwork (default)")
    p.add_argument("--gpu", action="store_true", help="Encode with NVIDIA h264_nvenc")
    p.add_argument("--encoder", choices=("auto", "cpu", "amd", "nvidia"), default="cpu",
                   help="Auto detects AMD AMF / NVIDIA NVENC, otherwise CPU")
    p.add_argument("--render-preset", choices=("balanced", "fast", "draft"), default="fast",
                   help="balanced: 1080p30 quality; fast: 1080p30 speed; draft: 720p24")
    p.add_argument("--shuffle", action="store_true")
    p.add_argument("--seed", type=int, help="Reproducible shuffle seed")
    p.add_argument("--test", type=positive, metavar="SECONDS", help="Render only the first N seconds")
    p.add_argument("--font", type=Path)
    p.add_argument("--rembg-model", default="u2netp", help="Raw mode model (default: compact u2netp)")
    p.add_argument("--particles", type=Path, help="Loop a particle video over the outer background")
    p.add_argument("--no-particles", action="store_true", help="Ignore assets/particles.mp4")
    p.add_argument("--ffmpeg", help="FFmpeg executable (or FFMPEG_BINARY environment variable)")
    p.add_argument("--ffprobe", help="ffprobe executable (or FFPROBE_BINARY environment variable)")
    p.add_argument("--overwrite", action="store_true", help="Replace an existing output video")
    p.add_argument("--keep-temp", action="store_true", help="Retain intermediate audio/layout/filtergraph")
    p.add_argument("--dry-run", action="store_true", help="Validate inputs and print plan without rendering")
    return p


def main(argv: list[str] | None = None) -> int:
    # Windows redirected consoles may use a legacy code page. Preserve path
    # handling while keeping diagnostics printable in any terminal encoding.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    p = parser()
    args = p.parse_args(argv)
    work = None
    try:
        from audio_processor import process_audio, scan_tracks
        from layout_builder import build_layout, load_source
        from video_renderer import check_encoder, render_video

        color = parse_color(args.color or ("#0066FF" if args.style == "youtube" else "#00FF55"))
        if not 1 <= args.char_zoom <= 2:
            raise ValueError("Character zoom must be between 1.0 and 2.0")
        if not .5 <= args.wave_strength <= 2.5 or not .1 <= args.heading_opacity <= 1:
            raise ValueError("Wave strength must be 0.5–2.5 and heading opacity 0.1–1.0")
        image = args.image.resolve()
        if not image.is_file():
            raise ValueError(f"Image not found: {image}")
        load_source(image)
        background = args.background_image.resolve() if args.background_image else None
        if background:
            load_source(background)
        ffmpeg = find_binary("ffmpeg", args.ffmpeg)
        ffprobe = find_binary("ffprobe", args.ffprobe)
        font = find_font(args.font)
        output = args.output.resolve()
        if output.suffix.lower() != ".mp4":
            raise ValueError("--output must end in .mp4")
        if output.exists() and not args.overwrite:
            raise ValueError(f"Output already exists: {output}. Use --overwrite to replace it.")
        if args.particles and args.no_particles:
            raise ValueError("Use either --particles or --no-particles")
        particles = args.particles or (ROOT / "assets/particles.mp4" if not args.no_particles else None)
        if particles is not None:
            if particles.is_file():
                particles = particles.resolve()
            elif args.particles:
                raise ValueError(f"Particle video not found: {particles}")
            else:
                particles = None
        tracks = scan_tracks(args.music_dir, ffprobe, args.shuffle, args.seed)
        protected = {image, font, *(t.path for t in tracks)}
        if background:
            protected.add(background)
        if particles:
            protected.add(particles)
        if output in protected:
            raise ValueError("Output cannot replace an input file")
        total = sum(t.duration for t in tracks)
        print(f"{len(tracks)} tracks | mix {timestamp(total, total >= 3600)} | "
              f"{'raw image' if args.raw_image else 'text overlay' if args.text_overlay else 'ready thumbnail'} | "
              f"{args.style} | {'1280x720 @ 24fps' if args.render_preset == 'draft' else '1920x1080 @ 30fps'}", flush=True)
        if args.dry_run:
            print(f"Render: {min(args.test or total, total):.2f}s -> {output}")
            for t in tracks:
                print(f"  {t.duration:.3f}s  {t.path}")
            return 0
        encoder = check_encoder(ffmpeg, encoder="nvidia" if args.gpu else args.encoder)
        output.parent.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix=".phonk-", dir=output.parent)).resolve()
        brand = args.brand or args.title
        base = build_layout(image, work, font, color, args.raw_image,
                            "" if args.style == "youtube" else brand,
                            args.subtitle, args.rembg_model, args.style, background,
                            args.heading, args.text_overlay, heading_opacity=args.heading_opacity,
                            composition_side=args.char_side, char_zoom=args.char_zoom, brand=brand)
        audio = process_audio(tracks, work, ffmpeg, ffprobe, args.test)
        render_video(base, audio.path, work, output, font, audio.total_duration,
                     audio.render_duration, color, ffmpeg, args.gpu, particles, args.overwrite, args.style,
                     wave_strength=args.wave_strength, encoder=encoder, render_preset=args.render_preset,
                     intro_animation=True, composition_side=args.char_side,
                     brand=brand, subtitle=args.subtitle, heading=args.heading,
                     heading_opacity=args.heading_opacity)
        # Keep a per-video tracklist and the requested conventional filename.
        import shutil
        shutil.copyfile(audio.tracklist, output.with_suffix(".tracklist.txt"))
        shutil.copyfile(audio.tracklist, output.parent / "tracklist.txt")
        print(f"Video: {output}\nTracklist: {output.with_suffix('.tracklist.txt')}")
        if args.test:
            print("Preview uses the full mix timeline; unrendered track durations come from ffprobe.")
        if args.keep_temp:
            print(f"Intermediate files: {work}")
        else:
            shutil.rmtree(work)
        return 0
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        if work:
            print(f"Intermediate files retained: {work}", file=sys.stderr)
        return 130
    except (OSError, ValueError, RuntimeError, ImportError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        if work:
            print(f"Intermediate files retained: {work}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
