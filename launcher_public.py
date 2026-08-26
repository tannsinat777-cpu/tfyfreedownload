#!/usr/bin/env python3
"""
TFY FreeDownloader - Public Online Tunnel Launcher
Starts local Flask server, launches Cloudflare Tunnel, extracts the Public HTTPS URL,
and automatically opens it in the browser!
"""

import os
import sys
import re
import time
import socket
import webbrowser
import threading
import subprocess
import urllib.request
from pathlib import Path

# Safe UTF-8 console
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

BASE_DIR = Path(__file__).resolve().parent
BIN_DIR = BASE_DIR / "bin"
CLOUDFLARED_EXE = BIN_DIR / "cloudflared.exe"
TUNNEL_FILE = BASE_DIR / "tunnel_url.txt"

def is_port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(('127.0.0.1', port)) == 0

def kill_port_owner(port):
    if sys.platform == "win32":
        try:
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
    print("=" * 70, flush=True)
    print("   🌐 TFY FreeDownloader (PUBLIC ONLINE WEB SERVER)", flush=True)
    print("   🚀 Starting Local Server + Cloudflare Global Secure Tunnel...", flush=True)
    print("=" * 70, flush=True)

    port = 5000
    if is_port_in_use(port):
        print(f" [*] Cleaning up existing session on port {port}...", flush=True)
        kill_port_owner(port)
        time.sleep(1)

    # Check Cloudflared executable
    if not CLOUDFLARED_EXE.exists():
        print(f" [ERROR] Cloudflare binary not found at: {CLOUDFLARED_EXE}", flush=True)
        input("\nPress Enter to exit...")
        return

    # Import and start Flask app
    try:
        from app import app, app_config, DOWNLOADS_DIR
    except Exception as e:
        print(f" [ERROR] Could not load app: {e}", flush=True)
        input("\nPress Enter to exit...")
        return

    def run_flask():
        import logging
        log = logging.getLogger('werkzeug')
        log.setLevel(logging.ERROR)
        app.run(host="0.0.0.0", port=port, debug=False, threaded=True)

    server_thread = threading.Thread(target=run_flask, daemon=True)
    server_thread.start()

    # Wait for local server to be ready
    print(" [1/2] Waiting for local server to initialize...", flush=True)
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
        print(" [!] Local server is starting, continuing to tunnel...", flush=True)

    # Start Cloudflare Tunnel
    print(" [2/2] Connecting to Cloudflare Global Network...", flush=True)
    print("       (Please wait a few seconds while your public link is generated...)\n", flush=True)

    cmd = [str(CLOUDFLARED_EXE), "tunnel", "--url", f"http://127.0.0.1:{port}"]
    cf_proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding='utf-8',
        errors='replace',
        bufsize=1
    )

    public_url = None
    start_time = time.time()

    # Stream output and extract URL
    while time.time() - start_time < 45:
        line = cf_proc.stdout.readline()
        if not line:
            time.sleep(0.1)
            continue
        
        m = re.search(r'https://[a-zA-Z0-9-]+\.trycloudflare\.com', line)
        if m:
            public_url = m.group(0)
            break

    local_url = f"http://127.0.0.1:{port}"
    download_path = app_config.get("download_dir", str(DOWNLOADS_DIR))

    if not public_url:
        print("\n [!] Could not auto-detect tunnel URL within 45s.", flush=True)
        print(f" [*] You can still use locally at: {local_url}", flush=True)
    else:
        # Save to tunnel_url.txt
        try:
            with open(TUNNEL_FILE, "w", encoding="utf-8") as f:
                f.write(f"PUBLIC_URL={public_url}\nLOCAL_URL={local_url}\n")
        except Exception:
            pass

        print("\n" + "=" * 70, flush=True)
        print("   🎉 YOUR PUBLIC ONLINE DOWNLOADER IS READY!", flush=True)
        print("=" * 70, flush=True)
        print(f"   🌐 PUBLIC ONLINE LINK:  {public_url}", flush=True)
        print(f"   💻 LOCAL PC LINK:       {local_url}", flush=True)
        print(f"   📁 DOWNLOADS FOLDER:    {download_path}", flush=True)
        print("-" * 70, flush=True)
        print("   📱 You can open the Public Link on your Phone (iOS / Android),", flush=True)
        print("      or share it with friends anywhere in the world!", flush=True)
        print("   ⚠️  IMPORTANT: Keep this window OPEN to keep the link online.", flush=True)
        print("=" * 70 + "\n", flush=True)

        # Auto-open the public URL in default browser
        try:
            webbrowser.open(public_url)
        except Exception:
            pass

    # Keep tunnel alive and monitor
    try:
        while True:
            line = cf_proc.stdout.readline()
            if not line:
                if cf_proc.poll() is not None:
                    print("\n[!] Cloudflare Tunnel process exited.", flush=True)
                    break
                time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[*] Stopping Cloudflare Tunnel and Server. Goodbye!", flush=True)
    finally:
        try:
            cf_proc.terminate()
            cf_proc.wait(timeout=2)
        except Exception:
            pass

if __name__ == "__main__":
    main()
