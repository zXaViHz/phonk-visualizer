"""Repack an extracted portable app without uploads or render history."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import uuid
import zipfile

ROOT = Path(__file__).resolve().parent
APP_FILES = (
    "config.py", "audio_processor.py", "layout_builder.py", "video_renderer.py", "reactive_spectrum.py",
    "main.py", "web_server.py", "web_store.py", "web_worker.py", "zip_portable.py",
    "START.cmd", "start-web.cmd", "run.cmd", "ZIP_LAI.cmd", "README.md", "VALIDATION.md",
    "requirements.txt", "requirements-dev.txt", "requirements-lock-win-py311.txt",
    "HUONG_DAN.txt", "CACH_ZIP_LAI.txt", "THIRD_PARTY_NOTICES.txt",
)


def package_files(root: Path) -> list[Path]:
    files = [root / name for name in APP_FILES if (root / name).is_file()]
    for folder in (".runtime", ".tools", "assets", "web", "tests"):
        for path in (root / folder).rglob("*"):
            relative = path.relative_to(root)
            if (path.is_file() and "__pycache__" not in relative.parts
                    and path.suffix.lower() not in {".pyc", ".pyo", ".part", ".tmp"}):
                files.append(path)
    return sorted(files)


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def repack(root: Path, output: Path) -> dict:
    for required in (".runtime/python/python.exe", ".tools/ffmpeg/ffmpeg.exe", ".tools/ffmpeg/ffprobe.exe",
                     "START.cmd", "web_server.py", "web/index.html"):
        if not (root / required).is_file():
            raise ValueError("Thư mục chưa đủ bản portable: thiếu " + required
                             + ". Hãy dùng thư mục AuraStudio đã giải nén đầy đủ.")
    if output.exists():
        raise ValueError("ZIP đã tồn tại, hãy chọn tên khác: " + str(output))
    output.parent.mkdir(parents=True, exist_ok=True)
    files = package_files(root)
    print(f"Đang kiểm tra và nén {len(files)} tệp. Có thể mất vài phút…", flush=True)
    manifest = {"product": "Aura Studio Portable", "platform": "Windows x64", "release": "aura-speed-v6",
                "entry_point": "START.cmd", "user_data_included": False,
                "files": {path.relative_to(root).as_posix(): digest(path) for path in files}}
    temp = output.with_name(output.name + "." + uuid.uuid4().hex + ".part")
    try:
        with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as bundle:
            for path in files:
                bundle.write(path, "AuraStudio/" + path.relative_to(root).as_posix())
            bundle.writestr("AuraStudio/MANIFEST.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            bundle.writestr("AuraStudio/input/music/", b"")
            bundle.writestr("AuraStudio/output/", b"")
        print("Đang kiểm tra tính toàn vẹn ZIP…", flush=True)
        with zipfile.ZipFile(temp) as bundle:
            bad = bundle.testzip()
            if bad:
                raise ValueError("ZIP bị lỗi ở tệp " + bad)
        temp.rename(output)
        (root / "MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        checksum = digest(output)
        output.with_suffix(".zip.sha256.txt").write_text(checksum + "  " + output.name + "\n", encoding="ascii")
        return {"archive": str(output), "bytes": output.stat().st_size, "sha256": checksum,
                "files": len(files), "release": "aura-speed-v5"}
    finally:
        temp.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Nén lại Aura Studio portable, bỏ qua tệp cá nhân")
    stamp = datetime.now(timezone(timedelta(hours=7))).strftime("%Y%m%d-%H%M%S")
    parser.add_argument("--output", type=Path, default=ROOT.parent / ("AuraStudio-Portable-" + stamp + ".zip"))
    args = parser.parse_args()
    try:
        result = repack(ROOT, args.output.resolve())
        print("\nĐã tạo ZIP: " + result["archive"], flush=True)
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 0
    except (ValueError, OSError) as exc:
        print("Không nén được: " + str(exc), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
