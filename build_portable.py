"""Build a self-contained Windows x64 archive; never package user media/history."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import time
import zipfile

from config import ROOT
from zip_portable import preflight


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--destination", type=Path, default=ROOT.parent / "releases")
    parser.add_argument("--ffmpeg-dir", type=Path, required=True)
    parser.add_argument("--name", default="AuraStudio-Portable-Windows-x64")
    args = parser.parse_args()
    output = args.destination.resolve()
    output.mkdir(parents=True, exist_ok=True)
    stage = output / (args.name + "-build-" + str(time.time_ns())) / "AuraStudio"
    stage.mkdir(parents=True)
    for name in ("phonk_aura.py", "phonk_aura_settings.py", "phonk-aura.defaults.json", "config.py", "audio_processor.py", "layout_builder.py", "intro_animator.py", "video_renderer.py",
                 "reactive_spectrum.py", "veed_styles_core.py", "techno_visualizer.py", "main.py", "web_server.py", "web_store.py", "web_resources.py", "web_worker.py",
                 "START.cmd", "start-web.cmd", "run.cmd", "ZIP_LAI.cmd", "zip_portable.py",
                 "CACH_ZIP_LAI.txt", "README.md", "VALIDATION.md",
                 "requirements.txt", "requirements-dev.txt", "requirements-lock-win-py311.txt"):
        shutil.copy2(ROOT / name, stage / name)
    for optional_name in ("cyber_mix.py", "cyber_mix.c", "veed_bars_styles.py", "veed_wave_styles.py"):
        if (ROOT / optional_name).is_file():
            shutil.copy2(ROOT / optional_name, stage / optional_name)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "*.part", "*.tmp")
    for name in ("web", "assets", "tests"):
        shutil.copytree(ROOT / name, stage / name, ignore=ignore)
    # Only the Python distribution and model cache, never .env / output / uploads.
    for name in ("python", "models"):
        shutil.copytree(ROOT / ".runtime" / name, stage / ".runtime" / name, ignore=ignore)
    if (ROOT / ".runtime/cyber_mix_v3.dll").is_file():
        shutil.copy2(ROOT / ".runtime/cyber_mix_v3.dll", stage / ".runtime/cyber_mix_v3.dll")
    # Embedded Python searches only package-relative directories.
    (stage / ".runtime/python/python311._pth").write_text(
        "python311.zip\n.\nLib\\site-packages\n..\\..\nimport site\n", encoding="ascii")
    if os.name == "nt":
        system = Path(os.environ.get("WINDIR", "C:/Windows")) / "System32"
        for name in ("msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "msvcp140_atomic_wait.dll",
                     "msvcp140_codecvt_ids.dll", "concrt140.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
            if (system / name).is_file():
                shutil.copy2(system / name, stage / ".runtime/python" / name)
    ffmpeg = args.ffmpeg_dir.resolve()
    tools = stage / ".tools/ffmpeg"
    tools.mkdir(parents=True)
    for name in ("ffmpeg.exe", "ffprobe.exe"):
        shutil.copy2(ffmpeg / "bin" / name, tools / name)
    for name in ("LICENSE", "README.txt"):
        shutil.copy2(ffmpeg / name, tools / name)
    for name in ("input/music", "output"):
        (stage / name).mkdir(parents=True, exist_ok=True)
    instructions = """AURA STUDIO — BẢN PORTABLE WINDOWS 64-BIT

1. Giải nén TOÀN BỘ file ZIP vào một thư mục bình thường.
2. Mở thư mục AuraStudio, nhấp đúp START.cmd.
3. Trình duyệt tự mở web. Nếu chưa mở, vào http://127.0.0.1:8877.
4. Chọn ảnh, thêm nhạc, sửa chữ/màu; bấm Thử 15 giây hoặc Tạo video.

Không chạy START.cmd ngay bên trong file ZIP.
Không cần cài Python, FFmpeg, Node hoặc tải thêm thư viện.
Đã kèm model tách nền u2netp và font Montserrat Black.
Dùng được offline; chế độ model khác ngoài u2netp có thể cần tải thêm.

Sóng mới nảy theo bass/âm lượng, bật nhanh và hạ nhanh khi tiếng nhỏ.
Có thanh Độ nảy sóng theo beat và Độ rõ chữ lớn để bạn chỉnh.
Ảnh đã có chữ sẵn: chọn Thumbnail đã có chữ để tránh chồng chữ.

Giữ cửa sổ START mở khi đang dựng. Đóng tab không dừng video.
Kết quả và tệp bạn gửi nằm trong output/web của chính bản giải nén này.
Bản ZIP không chứa ảnh, nhạc hoặc lịch sử của người dùng.

Yêu cầu: Windows 10/11 64-bit, CPU x64, trình duyệt Chrome/Edge hiện đại.
Khuyên dùng RAM 8 GB trở lên và đủ ổ trống cho video.
CPU là mặc định; bật GPU chỉ khi card/driver NVIDIA tương thích NVENC.
Nếu cổng 8877 bận, app chọn cổng kế tiếp và tự mở đúng địa chỉ.
Muốn chuyển máy: đóng app rồi chép nguyên thư mục AuraStudio.
"""
    (stage / "HUONG_DAN.txt").write_text(instructions, encoding="utf-8-sig")
    (stage / "THIRD_PARTY_NOTICES.txt").write_text(
        "Bundled components and upstream sources:\n\n"
        "Python 3.11.9, PSF license: .runtime/python/LICENSE.txt\nhttps://www.python.org/downloads/release/python-3119/\n\n"
        "Python package licenses: .runtime/python/Lib/site-packages/*dist-info/licenses\n"
        "Exact package versions: requirements-lock-win-py311.txt\n\n"
        "FFmpeg / ffprobe, GPLv3: .tools/ffmpeg/LICENSE and README.txt\n"
        "Build/source information is included in that README.\nhttps://www.gyan.dev/ffmpeg/builds/\n\n"
        "Montserrat Black, SIL OFL: assets/fonts/Montserrat-OFL.txt\n"
        "https://github.com/JulietaUla/Montserrat\n\n"
        "rembg u2netp model: https://github.com/danielgatis/rembg\n"
        "https://github.com/xuebinqin/U-2-Net (Apache-2.0)\n\n"
        "Microsoft Visual C++ runtime DLLs, Microsoft Corporation.\n"
        "https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist\n",
        encoding="utf-8")
    imports = preflight(stage)
    print(json.dumps({"preflight": imports}), flush=True)
    files = sorted(path for path in stage.rglob("*") if path.is_file())
    manifest = {"product": "Aura Studio Portable", "platform": "Windows x64", "release": "aura-cyber-v11",
                "entry_point": "START.cmd", "user_data_included": False,
                "files": {path.relative_to(stage).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                          for path in files}}
    (stage / "MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    archive = output / (args.name + ".zip")
    if archive.exists():
        raise RuntimeError(f"Archive already exists; use a new --name: {archive}")
    temporary = archive.with_suffix(".zip.part")
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as bundle:
        for path in sorted(stage.rglob("*")):
            if path.is_file():
                bundle.write(path, "AuraStudio/" + path.relative_to(stage).as_posix())
        bundle.writestr("AuraStudio/input/music/", b"")
        bundle.writestr("AuraStudio/output/", b"")
    with zipfile.ZipFile(temporary) as bundle:
        bad = bundle.testzip()
        if bad:
            raise RuntimeError("Archive CRC verification failed: " + bad)
    temporary.replace(archive)
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".zip.sha256.txt").write_text(checksum + "  " + archive.name + "\n", encoding="ascii")
    print(json.dumps({"archive": str(archive), "stage": str(stage), "bytes": archive.stat().st_size,
                      "files": len(files) + 1, "sha256": checksum}, indent=2), flush=True)


if __name__ == "__main__":
    main()
