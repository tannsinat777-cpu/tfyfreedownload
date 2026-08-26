#!/usr/bin/env python3
"""
TFY FreeDownloader - Local Launcher
Starts local Flask server, waits for readiness, and auto-opens browser.
"""

import os
import sys
import time
import socket
import webbrowser
import threading
import urllib.request
from pathlib import Path

# Safe UTF-8 console
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

def is_port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(('127.0.0.1', port)) == 0

def kill_port_owner(port):
    if sys.platform == "win32":
        try:
            import subprocess
            out = subprocess.check_output(f"netstat -ano | findstr :{port}", shell=True, text=True, errors='ignore')
            for line in out.strip().splitlines():
                parts = line.split()
                if len(parts) >= 5 and "LISTENING" in parts:
                    pid = parts[-1]
                    if pid != "0" and int(pid) != os.getpid():
                        subprocess.run(f"taskkill /F /PID {pid}", shell=True, capture_output=True)
        except Exception:
            pass

def main():
    print("=" * 65)
    print("   🚀 TFY FreeDownloader (1-Click Local Video Downloader)")
    print("=" * 65)
    print(" [*] Checking system environment...")

    port = 5000
    if is_port_in_use(port):
        print(f" [*] Cleaning up previous session on port {port}...")
        kill_port_owner(port)
        time.sleep(1)

    # Import and start Flask app in a background daemon thread
    try:
        from app import app, app_config, DOWNLOADS_DIR
    except Exception as e:
        print(f" [ERROR] Could not load app: {e}")
        input("\nPress Enter to exit...")
        return

    def run_flask():
        import logging
        log = logging.getLogger('werkzeug')
        log.setLevel(logging.ERROR)
        app.run(host="0.0.0.0", port=port, debug=False, threaded=True)

    server_thread = threading.Thread(target=run_flask, daemon=True)
    server_thread.start()

    # Wait for server readiness
    print(" [*] Starting server engine...")
    server_ready = False
    for _ in range(30):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1) as resp:
                if resp.status == 200:
                    server_ready = True
                    break
        except Exception:
            time.sleep(0.3)

    if not server_ready:
        print(" [!] Server took longer than expected to respond, but continuing...")

    local_url = f"http://127.0.0.1:{port}"
    download_path = app_config.get("download_dir", str(DOWNLOADS_DIR))

    print("\n" + "=" * 65)
    print("   ✅ TFY FREEDOWNLOADER IS READY & RUNNING!")
    print("=" * 65)
    print(f"   💻 Local URL:        {local_url}")
    print(f"   📁 Downloads Folder: {download_path}")
    print("   (Keep this window open while using the app)")
    print("=" * 65 + "\n")

    # Auto-open browser
    try:
        webbrowser.open(local_url)
    except Exception:
        pass

    # Keep alive
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[*] Stopping TFY FreeDownloader. Goodbye!")

if __name__ == "__main__":
    main()
