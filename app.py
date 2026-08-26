#!/usr/bin/env python3
"""
TFY FreeDownloader - Backend Server
Supports 1-Click Video Downloads from YouTube, Facebook, TikTok, Instagram, Twitter/X, and more!
"""

import os
import sys
import json
import time
import uuid
import queue
import threading
import subprocess
import traceback
from datetime import datetime
from pathlib import Path
from flask import Flask, request, jsonify, render_template, send_from_directory, Response
from flask_cors import CORS
import yt_dlp

# Base directory setup
BASE_DIR = Path(__file__).resolve().parent
DOWNLOADS_DIR = BASE_DIR / "downloads"
DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
CONFIG_FILE = BASE_DIR / "config.json"
BIN_DIR = BASE_DIR / "bin"
BIN_DIR.mkdir(parents=True, exist_ok=True)

# Add local bin to PATH for portable ffmpeg if present
os.environ["PATH"] = str(BIN_DIR) + os.pathsep + os.environ.get("PATH", "")

# Load / Save Config
def load_config():
    default_cfg = {
        "download_dir": str(DOWNLOADS_DIR),
        "auto_clipboard": True,
        "default_quality": "best",
        "default_format": "mp4",
        "theme": "dark",
        "language": "kh"
    }
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                default_cfg.update(cfg)
        except Exception:
            pass
    return default_cfg

def save_config(cfg):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"Error saving config: {e}")

app_config = load_config()

STATIC_DIR = BASE_DIR / "static"

# Flask Setup
app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="")
CORS(app)

# In-memory Task and History State
tasks_lock = threading.Lock()
active_tasks = {}
task_subscribers = {} # task_id -> list of queue.Queue

# Helper: Detect Platform from URL
def detect_platform(url: str) -> dict:
    url_lower = url.lower()
    if "youtube.com" in url_lower or "youtu.be" in url_lower:
        is_short = "/shorts/" in url_lower
        return {"name": "YouTube Shorts" if is_short else "YouTube", "icon": "youtube", "color": "#FF0000"}
    elif "facebook.com" in url_lower or "fb.watch" in url_lower or "fb.com" in url_lower:
        is_reel = "/reel/" in url_lower or "/reels/" in url_lower
        return {"name": "Facebook Reels" if is_reel else "Facebook", "icon": "facebook", "color": "#1877F2"}
    elif "tiktok.com" in url_lower:
        return {"name": "TikTok (No Watermark)", "icon": "tiktok", "color": "#00F2FE"}
    elif "instagram.com" in url_lower:
        return {"name": "Instagram", "icon": "instagram", "color": "#E1306C"}
    elif "twitter.com" in url_lower or "x.com" in url_lower:
        return {"name": "Twitter / X", "icon": "twitter", "color": "#1DA1F2"}
    elif "threads.net" in url_lower:
        return {"name": "Threads", "icon": "threads", "color": "#FFFFFF"}
    elif "pinterest.com" in url_lower or "pin.it" in url_lower:
        return {"name": "Pinterest", "icon": "pinterest", "color": "#E60023"}
    else:
        return {"name": "Universal Video", "icon": "globe", "color": "#00F5D4"}

# Helper: Format seconds to MM:SS or HH:MM:SS
def format_duration(seconds):
    if not seconds:
        return "Unknown"
    try:
        s = int(seconds)
        m, s = divmod(s, 60)
        h, m = divmod(m, 60)
        if h > 0:
            return f"{h}:{m:02d}:{s:02d}"
        return f"{m}:{s:02d}"
    except Exception:
        return "Unknown"

# Helper: Format bytes to human-readable size
def format_bytes(bytes_count):
    if not bytes_count:
        return "0 MB"
    for unit in ['B', 'KB', 'MB', 'GB']:
        if bytes_count < 1024.0:
            return f"{bytes_count:.2f} {unit}"
        bytes_count /= 1024.0
    return f"{bytes_count:.2f} TB"

# Helper: Format number (views, likes)
def format_count(count):
    if not count:
        return None
    try:
        c = int(count)
        if c >= 1_000_000:
            return f"{c/1_000_000:.1f}M"
        if c >= 1_000:
            return f"{c/1_000:.1f}K"
        return str(c)
    except Exception:
        return str(count)

@app.route("/")
@app.route("/index.html")
def index():
    if (STATIC_DIR / "index.html").exists():
        return send_from_directory(str(STATIC_DIR), "index.html")
    if os.path.exists("static/index.html"):
        return send_from_directory("static", "index.html")
    return "<h1>TFY FreeDownloader Server is Running!</h1><p>⚠️ Missing static/index.html on server. Please ensure the 'static' folder is committed to your repository.</p>", 200

@app.route("/api/info", methods=["POST"])
def get_video_info():
    data = request.get_json(force=True, silent=True) or {}
    url = data.get("url", "").strip()

    if not url:
        return jsonify({"success": False, "error": "សូមបញ្ចូល Link វីដេអូ (Please enter a valid URL)"}), 400

    platform_meta = detect_platform(url)

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": False,
        "noplaylist": True,
        "nocheckcertificate": True,
        "geo_bypass": True,
        "socket_timeout": 30,
        "http_headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        }
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if not info:
                return jsonify({"success": False, "error": "មិនអាចស្វែងរកព័ត៌មានវីដេអូបានទេ (Could not extract video info)"}), 404

            # Extract available formats (clean & organized)
            formats_raw = info.get("formats", [])
            video_qualities = {}
            audio_formats = []

            for f in formats_raw:
                f_id = f.get("format_id")
                ext = f.get("ext", "mp4")
                vcodec = f.get("vcodec", "none")
                acodec = f.get("acodec", "none")
                height = f.get("height")
                width = f.get("width")
                filesize = f.get("filesize") or f.get("filesize_approx")

                # Video streams
                if vcodec != "none" and (height or width):
                    effective_res = min(height, width) if (height and width) else (height or width)
                    max_dim = max(height, width) if (height and width) else effective_res
                    
                    if effective_res >= 2160 or max_dim >= 3840:
                        q_label = "4K (2160p)"
                        q_key = 2160
                    elif effective_res >= 1440 or max_dim >= 2560:
                        q_label = "2K (1440p)"
                        q_key = 1440
                    elif effective_res >= 1080 or max_dim >= 1920:
                        q_label = "1080p (Full HD)"
                        q_key = 1080
                    elif effective_res >= 720 or max_dim >= 1280:
                        q_label = "720p (HD)"
                        q_key = 720
                    elif effective_res >= 480 or max_dim >= 854:
                        q_label = "480p (SD)"
                        q_key = 480
                    elif effective_res >= 360 or max_dim >= 640:
                        q_label = "360p"
                        q_key = 360
                    else:
                        q_label = f"{effective_res}p"
                        q_key = effective_res

                    # Only keep the best bitrate / filesize format per resolution bucket
                    if q_key not in video_qualities or (filesize and not video_qualities[q_key].get("filesize")):
                        video_qualities[q_key] = {
                            "format_id": f_id,
                            "height": q_key,
                            "label": q_label,
                            "ext": "mp4",
                            "filesize": filesize,
                            "filesize_str": format_bytes(filesize) if filesize else "Auto"
                        }

            # Sort video qualities descending
            sorted_qualities = [video_qualities[h] for h in sorted(video_qualities.keys(), reverse=True)]
            
            # If no parsed qualities (direct mp4 sites, etc.), add default fallback
            if not sorted_qualities:
                sorted_qualities = [
                    {"format_id": "best", "height": 1080, "label": "Best Quality (HD/1080p)", "ext": "mp4", "filesize_str": "Auto"},
                    {"format_id": "best", "height": 720, "label": "Standard Quality (720p)", "ext": "mp4", "filesize_str": "Auto"}
                ]

            result = {
                "success": True,
                "url": url,
                "title": info.get("title", "Untitled Video"),
                "thumbnail": info.get("thumbnail") or (info.get("thumbnails", [{}])[-1].get("url") if info.get("thumbnails") else ""),
                "duration": info.get("duration"),
                "duration_str": format_duration(info.get("duration")),
                "uploader": info.get("uploader") or info.get("channel") or info.get("uploader_id") or "Unknown Creator",
                "view_count": info.get("view_count"),
                "view_count_str": format_count(info.get("view_count")),
                "platform": platform_meta,
                "video_qualities": sorted_qualities,
                "audio_formats": audio_formats,
                "webpage_url": info.get("webpage_url", url)
            }
            return jsonify(result)

    except Exception as e:
        traceback.print_exc()
        err_msg = str(e)
        if "Sign in to confirm you’re not a bot" in err_msg:
            err_msg = "YouTube Bot Protection: សូមព្យាយាមម្ដងទៀត ឬប្រើ Link ផ្សេង (YouTube requires verification)"
        return jsonify({"success": False, "error": f"កំហុសក្នុងការទាញយកព័ត៌មាន (Error): {err_msg}"}), 500

# Download Manager Thread
def download_worker(task_id, url, format_type, quality, custom_filename, output_dir):
    def update_progress(data):
        with tasks_lock:
            if task_id in active_tasks:
                active_tasks[task_id].update(data)
                active_tasks[task_id]["updated_at"] = time.time()
                # Notify SSE subscribers
                subs = task_subscribers.get(task_id, [])
                for q in subs:
                    try:
                        q.put_nowait(dict(active_tasks[task_id]))
                    except queue.Full:
                        pass

    def ytdl_hook(d):
        status = d.get("status")
        if status == "downloading":
            total_bytes = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded_bytes = d.get("downloaded_bytes", 0)
            percent = 0.0
            if total_bytes > 0:
                percent = round((downloaded_bytes / total_bytes) * 100, 1)
            elif d.get("_percent_str"):
                try:
                    percent = float(d.get("_percent_str").replace("%", "").strip())
                except Exception:
                    pass

            speed = d.get("speed")
            speed_str = f"{format_bytes(speed)}/s" if speed else (d.get("_speed_str") or "Calculating...")
            eta = d.get("eta")
            eta_str = f"{eta}s" if eta else (d.get("_eta_str") or "...")

            filename = d.get("filename", "")
            if filename:
                filename = os.path.basename(filename)

            update_progress({
                "status": "downloading",
                "percent": percent,
                "downloaded_bytes": downloaded_bytes,
                "downloaded_str": format_bytes(downloaded_bytes),
                "total_bytes": total_bytes,
                "total_str": format_bytes(total_bytes) if total_bytes else "Calculating...",
                "speed_str": speed_str,
                "eta_str": eta_str,
                "filename": filename
            })

        elif status == "finished":
            filename = d.get("filename", "")
            if filename:
                filename = os.path.basename(filename)
            update_progress({
                "status": "processing",
                "percent": 99.0,
                "eta_str": "Finishing up...",
                "speed_str": "Finalizing...",
                "filename": filename
            })

        elif status == "error":
            update_progress({
                "status": "error",
                "error": "Error downloading video."
            })

    # Prepare format selector
    target_out_dir = Path(output_dir if output_dir else DOWNLOADS_DIR)
    target_out_dir.mkdir(parents=True, exist_ok=True)
    # Use character-based slice .80s to preserve multi-byte Khmer UTF-8 characters on Windows
    out_template = str(target_out_dir / "%(title).80s [%(id)s].%(ext)s")

    has_ffmpeg = (BIN_DIR / "ffmpeg.exe").exists() or (BIN_DIR / "ffmpeg").exists()

    ydl_opts = {
        "outtmpl": out_template,
        "progress_hooks": [ytdl_hook],
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "ignoreerrors": False,
        "nocheckcertificate": True,
        "geo_bypass": True,
        "socket_timeout": 30,
        "windowsfilenames": True,  # Fix Windows filename limitations
        "overwrites": True,
        "retries": 10,
        "fragment_retries": 10,
        "http_headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        }
    }


    if has_ffmpeg:
        ydl_opts["ffmpeg_location"] = str(BIN_DIR)
        ydl_opts["merge_output_format"] = "mp4"

    # Audio vs Video format configuration
    if format_type == "mp3" or format_type == "audio":
        ydl_opts["format"] = "bestaudio/best"
        if has_ffmpeg:
            ydl_opts["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "320",
            }]
    else:
        # Video formats
        quality_str = str(quality).strip().lower() if quality else "best"
        if has_ffmpeg:
            if quality_str == "best":
                ydl_opts["format"] = "bestvideo+bestaudio/best"
            elif quality_str.isdigit():
                h = int(quality_str)
                # Matches both landscape and portrait resolutions
                ydl_opts["format"] = f"bestvideo[height<={h}]+bestaudio/bestvideo[width<={h}]+bestaudio/best[height<={h}]/best"
            else:
                ydl_opts["format"] = f"{quality}+bestaudio/best"
        else:
            # Progressive fallback (single stream with video + audio)
            if quality_str == "best":
                ydl_opts["format"] = "best[ext=mp4]/best"
            elif quality_str.isdigit():
                h = int(quality_str)
                ydl_opts["format"] = f"best[height<={h}][ext=mp4]/best[height<={h}]/best"
            else:
                ydl_opts["format"] = "best[ext=mp4]/best"



    update_progress({"status": "starting", "percent": 0.0, "speed_str": "Starting...", "eta_str": "Connecting..."})

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            meta = ydl.extract_info(url, download=True)
            saved_filename = ""
            if meta:
                # Find final filename
                title = meta.get("title", "Media")
                vid_id = meta.get("id", "")
                ext = "mp3" if (format_type in ["mp3", "audio"]) else meta.get("ext", "mp4")
                
                # Check actual downloaded file on disk (pick newest completed file)
                if format_type in ["mp3", "audio"]:
                    candidate_files = [
                        p for p in target_out_dir.glob(f"*{vid_id}*.mp3")
                        if p.is_file() and not p.name.endswith(".temp.mp3") and not p.name.endswith(".part")
                    ]
                    if not candidate_files:
                        candidate_files = [
                            p for p in target_out_dir.glob(f"*{vid_id}*")
                            if p.is_file() and p.suffix.lower() in [".mp3", ".m4a", ".opus", ".wav"]
                        ]
                else:
                    candidate_files = [
                        p for p in target_out_dir.glob(f"*{vid_id}*")
                        if p.is_file() and not p.name.endswith(".temp.mp4") and not p.name.endswith(".part") and p.suffix.lower() in [".mp4", ".mkv", ".webm", ".mov"]
                    ]

                if candidate_files:
                    candidate_files.sort(key=lambda x: x.stat().st_mtime, reverse=True)
                    saved_path = candidate_files[0]
                    saved_filename = saved_path.name
                    file_size = saved_path.stat().st_size
                else:
                    saved_filename = f"{title}.{ext}"
                    file_size = meta.get("filesize") or 0
                    saved_path = target_out_dir / saved_filename

                # Clean up any leftover .temp files for this id
                for temp_f in target_out_dir.glob(f"*{vid_id}*.temp*"):
                    try:
                        temp_f.unlink(missing_ok=True)
                    except Exception:
                        pass
                for webp_f in target_out_dir.glob(f"*{vid_id}*.webp"):
                    try:
                        webp_f.unlink(missing_ok=True)
                    except Exception:
                        pass

                update_progress({
                    "status": "completed",
                    "percent": 100.0,
                    "filename": saved_filename,
                    "file_path": str(saved_path),
                    "file_size": file_size,
                    "file_size_str": format_bytes(file_size),
                    "title": title,
                    "thumbnail": meta.get("thumbnail", ""),
                    "completed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                })

    except Exception as e:
        traceback.print_exc()
        update_progress({
            "status": "error",
            "error": str(e),
            "percent": 0.0
        })

@app.route("/api/download", methods=["POST"])
def start_download():
    data = request.get_json(force=True, silent=True) or {}
    url = data.get("url", "").strip()
    format_type = data.get("format", "mp4") # mp4, mp3
    quality = data.get("quality", "best")   # best, 1080, 720, 480, mp3
    title = data.get("title", "Video")
    thumbnail = data.get("thumbnail", "")

    if not url:
        return jsonify({"success": False, "error": "សូមបញ្ចូល Link (Missing URL)"}), 400

    task_id = str(uuid.uuid4())
    platform = detect_platform(url)

    task_info = {
        "task_id": task_id,
        "url": url,
        "title": title,
        "thumbnail": thumbnail,
        "platform": platform,
        "format": format_type,
        "quality": quality,
        "status": "queued",
        "percent": 0.0,
        "downloaded_bytes": 0,
        "downloaded_str": "0 MB",
        "total_bytes": 0,
        "total_str": "...",
        "speed_str": "0 KB/s",
        "eta_str": "...",
        "filename": "",
        "file_path": "",
        "created_at": time.time(),
        "error": None
    }

    with tasks_lock:
        active_tasks[task_id] = task_info

    output_dir = app_config.get("download_dir", str(DOWNLOADS_DIR))

    # Launch background thread
    t = threading.Thread(
        target=download_worker,
        args=(task_id, url, format_type, quality, None, output_dir),
        daemon=True
    )
    t.start()

    return jsonify({"success": True, "task_id": task_id, "task": task_info})

@app.route("/api/progress/<task_id>")
def task_progress(task_id):
    with tasks_lock:
        task = active_tasks.get(task_id)
        if not task:
            return jsonify({"success": False, "error": "Task not found"}), 404
        return jsonify({"success": True, "task": task})

# Live SSE Progress Stream
@app.route("/api/stream/<task_id>")
def stream_progress(task_id):
    def event_stream():
        q = queue.Queue(maxsize=20)
        with tasks_lock:
            if task_id not in task_subscribers:
                task_subscribers[task_id] = []
            task_subscribers[task_id].append(q)
            # Send current initial state
            if task_id in active_tasks:
                initial_data = json.dumps(active_tasks[task_id])
                yield f"data: {initial_data}\n\n"

        try:
            while True:
                try:
                    data = q.get(timeout=25.0)
                    yield f"data: {json.dumps(data)}\n\n"
                    if data.get("status") in ["completed", "error"]:
                        break
                except queue.Empty:
                    # Heartbeat keep-alive
                    yield ": keepalive\n\n"
        finally:
            with tasks_lock:
                if task_id in task_subscribers and q in task_subscribers[task_id]:
                    task_subscribers[task_id].remove(q)

    return Response(event_stream(), mimetype="text/event-stream")

@app.route("/api/tasks", methods=["GET"])
def get_all_tasks():
    with tasks_lock:
        return jsonify({"success": True, "tasks": list(active_tasks.values())})

@app.route("/api/history", methods=["GET"])
def get_history():
    download_dir = Path(app_config.get("download_dir", str(DOWNLOADS_DIR)))
    if not download_dir.exists():
        return jsonify({"success": True, "files": []})

    files = []
    # Supported video & audio extensions
    extensions = {".mp4", ".mkv", ".webm", ".mp3", ".m4a", ".wav", ".flv", ".mov"}
    try:
        for p in download_dir.iterdir():
            try:
                if p.is_file() and not p.name.endswith(".part") and not p.name.endswith(".temp.mp4") and p.suffix.lower() in extensions:
                    stat = p.stat()
                    files.append({
                        "name": p.name,
                        "path": str(p),
                        "size": stat.st_size,
                        "size_str": format_bytes(stat.st_size),
                        "ext": p.suffix.lower().replace(".", ""),
                        "modified": stat.st_mtime,
                        "modified_str": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")
                    })
            except (PermissionError, OSError):
                continue
        # Sort newest first
        files.sort(key=lambda x: x["modified"], reverse=True)
    except Exception as e:
        print(f"Error reading history: {e}")

    return jsonify({"success": True, "files": files, "download_dir": str(download_dir)})


@app.route("/api/file/<path:filename>")
def serve_download_file(filename):
    import urllib.parse
    filename = urllib.parse.unquote(filename)
    download_dir = Path(app_config.get("download_dir", str(DOWNLOADS_DIR)))
    return send_from_directory(download_dir, filename, as_attachment=True)

@app.route("/api/stream-file/<path:filename>")
def serve_media_stream(filename):
    import urllib.parse
    filename = urllib.parse.unquote(filename)
    download_dir = Path(app_config.get("download_dir", str(DOWNLOADS_DIR)))
    return send_from_directory(download_dir, filename, as_attachment=False)

@app.route("/api/open-folder", methods=["POST"])
def open_folder():
    import urllib.parse
    data = request.get_json(force=True, silent=True) or {}
    target_path = data.get("path")
    folder_to_open = app_config.get("download_dir", str(DOWNLOADS_DIR))

    if target_path:
        target_path = urllib.parse.unquote(target_path)
        if not os.path.exists(target_path):
            fname = os.path.basename(target_path)
            alt = Path(folder_to_open) / fname
            if alt.exists():
                target_path = str(alt)

    try:
        if target_path and os.path.exists(target_path):
            if sys.platform == "win32":
                subprocess.Popen(f'explorer /select,"{os.path.normpath(target_path)}"')
            elif sys.platform == "darwin":
                subprocess.Popen(["open", "-R", target_path])
            else:
                subprocess.Popen(["xdg-open", os.path.dirname(target_path)])
        else:
            if sys.platform == "win32":
                os.startfile(os.path.normpath(folder_to_open))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder_to_open])
            else:
                subprocess.Popen(["xdg-open", folder_to_open])
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@app.route("/api/open-file", methods=["POST"])
def open_file():
    import urllib.parse
    data = request.get_json(force=True, silent=True) or {}
    target_path = data.get("path")
    folder_to_open = app_config.get("download_dir", str(DOWNLOADS_DIR))

    if target_path:
        target_path = urllib.parse.unquote(target_path)
        if not os.path.exists(target_path):
            fname = os.path.basename(target_path)
            alt = Path(folder_to_open) / fname
            if alt.exists():
                target_path = str(alt)

    if not target_path or not os.path.exists(target_path):
        return jsonify({"success": False, "error": "File not found"}), 404

    try:
        if sys.platform == "win32":
            os.startfile(os.path.normpath(target_path))
        elif sys.platform == "darwin":
            subprocess.Popen(["open", target_path])
        else:
            subprocess.Popen(["xdg-open", target_path])
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@app.route("/api/delete-file", methods=["POST"])
def delete_file():
    import urllib.parse
    data = request.get_json(force=True, silent=True) or {}
    target_path = data.get("path")
    folder_to_open = app_config.get("download_dir", str(DOWNLOADS_DIR))

    if target_path:
        target_path = urllib.parse.unquote(target_path)
        if not os.path.exists(target_path):
            fname = os.path.basename(target_path)
            alt = Path(folder_to_open) / fname
            if alt.exists():
                target_path = str(alt)

    if not target_path or not os.path.exists(target_path):
        return jsonify({"success": False, "error": "File not found"}), 404

    try:
        os.remove(target_path)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/settings", methods=["GET", "POST"])
def settings_handler():
    global app_config
    if request.method == "POST":
        data = request.get_json(force=True, silent=True) or {}
        new_dir = data.get("download_dir")
        if new_dir:
            try:
                Path(new_dir).mkdir(parents=True, exist_ok=True)
                app_config["download_dir"] = str(Path(new_dir).resolve())
            except Exception as e:
                return jsonify({"success": False, "error": f"Invalid directory: {e}"}), 400

        if "auto_clipboard" in data:
            app_config["auto_clipboard"] = bool(data["auto_clipboard"])
        if "default_quality" in data:
            app_config["default_quality"] = data["default_quality"]
        if "language" in data:
            app_config["language"] = data["language"]
        if "theme" in data:
            app_config["theme"] = data["theme"]

        save_config(app_config)
        return jsonify({"success": True, "config": app_config})

    return jsonify({"success": True, "config": app_config})

# Safe UTF-8 console output on Windows
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

if __name__ == "__main__":
    port = 5000
    print("=" * 60)
    print(f"  [*] TFY FreeDownloader Server is running!")
    print(f"  [*] URL: http://127.0.0.1:{port}")
    print(f"  [*] Downloads Folder: {app_config['download_dir']}")
    print("=" * 60)
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)

