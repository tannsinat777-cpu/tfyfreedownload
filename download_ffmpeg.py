#!/usr/bin/env python3
"""
TFY FreeDownloader - FFmpeg Auto Downloader
Downloads portable ffmpeg.exe and ffprobe.exe for Windows into bin/ folder.
"""

import os
import sys
import zipfile
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
BIN_DIR = BASE_DIR / "bin"
BIN_DIR.mkdir(parents=True, exist_ok=True)

FFMPEG_EXE = BIN_DIR / "ffmpeg.exe"
FFPROBE_EXE = BIN_DIR / "ffprobe.exe"

# Direct static zip build for Windows
FFMPEG_URL = "https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"

# Safe UTF-8 console output on Windows
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

def download_ffmpeg():
    if FFMPEG_EXE.exists() and FFPROBE_EXE.exists():
        print("[*] FFmpeg & FFprobe are already installed in bin/")
        return True

    print("[*] Downloading portable FFmpeg for 1080p/4K audio+video stream merging...")
    zip_path = BIN_DIR / "ffmpeg.zip"


    try:
        def show_progress(block_num, block_size, total_size):
            downloaded = block_num * block_size
            if total_size > 0:
                percent = min(100, (downloaded / total_size) * 100)
                sys.stdout.write(f"\rDownloading FFmpeg: {percent:.1f}% [{downloaded//1048576}MB / {total_size//1048576}MB]")
                sys.stdout.flush()

        urllib.request.urlretrieve(FFMPEG_URL, zip_path, reporthook=show_progress)
        print("\n📦 Extracting FFmpeg binaries...")

        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            for file_info in zip_ref.infolist():
                if file_info.filename.endswith("ffmpeg.exe"):
                    file_info.filename = "ffmpeg.exe"
                    zip_ref.extract(file_info, BIN_DIR)
                elif file_info.filename.endswith("ffprobe.exe"):
                    file_info.filename = "ffprobe.exe"
                    zip_ref.extract(file_info, BIN_DIR)

        if zip_path.exists():
            zip_path.unlink()

        print("✅ Portable FFmpeg ready in bin/ folder!")
        return True
    except Exception as e:
        print(f"\n⚠️ Note: Could not auto-download FFmpeg ({e}). Basic downloads (720p/HD & direct streams) still work perfectly!")
        return False

if __name__ == "__main__":
    download_ffmpeg()
