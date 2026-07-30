"""Build Clipoi.app pada mesin macOS (lokal atau GitHub Actions)."""

import os
import platform
import shutil
import subprocess
import sys


def require_tool(name):
    path = shutil.which(name)
    if not path:
        raise RuntimeError(
            f"{name} tidak ditemukan. Install dahulu, misalnya: brew install {name}"
        )
    return path


def build_app():
    if sys.platform != "darwin":
        raise SystemExit("build_macos.py harus dijalankan pada macOS.")

    if not os.path.isdir("dist"):
        raise SystemExit("Folder dist tidak ditemukan. Jalankan npm ci lalu npm run build.")

    ffmpeg = require_tool("ffmpeg")
    ffprobe = require_tool("ffprobe")
    deno = require_tool("deno")
    sep = os.pathsep

    for folder in ("build", "dist_pyinstaller"):
        shutil.rmtree(folder, ignore_errors=True)

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--windowed", "--onedir",
        "--name", "Clipoi",
        "--osx-bundle-identifier", "id.aifounder.clipoi",
        "--add-data", f"dist{sep}dist",
        "--add-binary", f"{ffmpeg}{sep}.",
        "--add-binary", f"{ffprobe}{sep}.",
        "--add-binary", f"{deno}{sep}.",
        "--collect-data", "faster_whisper",
        "--collect-data", "mediapipe",
        "--collect-data", "yt_dlp_ejs",
        "--hidden-import", "webview",
        "--hidden-import", "pydub",
        "--hidden-import", "cv2",
        "--distpath", "dist_pyinstaller",
        "app.py",
    ]
    subprocess.run(cmd, check=True)

    shutil.rmtree("dist_macos", ignore_errors=True)
    os.makedirs("dist_macos", exist_ok=True)
    shutil.move(os.path.join("dist_pyinstaller", "Clipoi.app"), "dist_macos/Clipoi.app")
    print(f"Build selesai: dist_macos/Clipoi.app ({platform.machine()})")


if __name__ == "__main__":
    build_app()
