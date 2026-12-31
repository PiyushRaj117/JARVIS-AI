"""Localhost-only 127.0.0.1 HUD Server with real psutil telemetry & JarvisHUD API."""
from __future__ import annotations

import http.server
import json
import os
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import psutil

HUD_HTML = Path(r"D:\AI\jarvis\hud.html")
THREE_JS = Path(r"D:\AI\jarvis\vendor\three.min.js")


class JarvisMonitorUI:
    """Serves hud.html, local three.min.js, and real psutil stats on 127.0.0.1:8765."""

    def __init__(self) -> None:
        self.state = "ready"
        self.online = False
        self.theme = "blue"
        self.mini_mode = False
        self._mini_seq = 0
        self.level: Optional[float] = None
        self.logs: list[str] = []
        self._sub_seq = 0
        self._subtitle: Optional[dict] = None
        self._card_seq = 0
        self._card: Optional[dict] = None
        self._on_command: Optional[Callable[[str], None]] = None
        self._on_stop: Optional[Callable[[], None]] = None
        self._on_talk: Optional[Callable[[], None]] = None
        self._window = None
        self._last_net = psutil.net_io_counters()
        self._last_net_t = time.monotonic()

    def set_handlers(
        self,
        on_command: Callable[[str], None],
        on_stop: Callable[[], None],
        on_talk: Optional[Callable[[], None]] = None,
    ) -> None:
        self._on_command = on_command
        self._on_stop = on_stop
        self._on_talk = on_talk

    def set_state(self, state: str, status_text: str = "") -> None:
        mapping = {"idle": "ready", "ready": "ready", "listening": "listening", "thinking": "thinking", "speaking": "speaking"}
        self.state = mapping.get(state, "ready")

    def set_network_mode(self, online: bool) -> None:
        self.online = online

    def set_theme(self, theme: str) -> None:
        self.theme = "red" if theme == "red" else "blue"

    def set_mini(self, is_mini: bool) -> None:
        self.mini_mode = bool(is_mini)
        self._mini_seq += 1

    def show_card(self, title: str, text: str) -> None:
        self._card_seq += 1
        self._card = {"seq": self._card_seq, "title": title, "text": text}

    def set_level(self, val: Optional[float]) -> None:
        self.level = val

    def say(self, who: str, text: str) -> None:
        self._sub_seq += 1
        self._subtitle = {"seq": self._sub_seq, "who": who, "text": text}

    def log(self, message: str) -> None:
        self.logs.append(message)
        self.logs = self.logs[-30:]

    def _collect_payload(self) -> bytes:
        now = time.monotonic()
        dt = max(0.2, now - self._last_net_t)
        cur_net = psutil.net_io_counters()
        down_kb = round(((cur_net.bytes_recv - self._last_net.bytes_recv) / dt) / 1024, 1) if self.online else 0.0
        up_kb = round(((cur_net.bytes_sent - self._last_net.bytes_sent) / dt) / 1024, 1) if self.online else 0.0
        self._last_net, self._last_net_t = cur_net, now

        cpu = psutil.cpu_percent(interval=None)
        cores = psutil.cpu_percent(interval=None, percpu=True) or [cpu]
        ram = psutil.virtual_memory().percent
        d_usage = psutil.disk_usage("D:\\")

        storage = []
        for part in psutil.disk_partitions(all=False):
            if "cdrom" in part.opts or not part.mountpoint:
                continue
            try:
                du = psutil.disk_usage(part.mountpoint)
                storage.append({
                    "name": part.device.rstrip("\\:"),
                    "freeGB": round(du.free / (1024**3)),
                    "totalGB": max(1, round(du.total / (1024**3))),
                })
            except OSError:
                pass

        return json.dumps(
            {
                "state": self.state,
                "theme": self.theme,
                "mini": {"seq": self._mini_seq, "on": self.mini_mode},
                "level": self.level,
                "subtitle": self._subtitle,
                "card": self._card,
                "stats": {
                    "cpu": cpu,
                    "ram": ram,
                    "gpu": 0,
                    "temp": 0,
                    "disk": d_usage.percent,
                    "down": down_kb,
                    "up": up_kb,
                    "cores": cores,
                },
                "storage": storage[:5],
                "today": {
                    "headline": f"D:\\AI Sandbox ({round(d_usage.free / (1024**3))} GB Free)",
                    "detail": "100% Offline · Read-Only Code Locked" if not self.online else "Online (Browser Link Only)",
                },
                "accounts": [
                    {"name": "Ollama", "connected": True},
                    {"name": "Piper", "connected": True},
                    {"name": "Sandbox", "connected": True},
                    {"name": "Internet", "connected": self.online},
                ],
                "logs": self.logs,
            },
            ensure_ascii=False,
        ).encode("utf-8")

    def start(self) -> None:
        ui_ref = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                return

            def do_GET(self) -> None:
                if self.path == "/api/status":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(ui_ref._collect_payload())
                elif self.path == "/vendor/three.min.js":
                    data = THREE_JS.read_bytes() if THREE_JS.exists() else b""
                    self.send_response(200)
                    self.send_header("Content-Type", "application/javascript; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(data)
                else:
                    html = HUD_HTML.read_bytes() if HUD_HTML.exists() else b"<h1>HUD missing</h1>"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(html)

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(length) if length else b"{}"
                if self.path == "/api/command" and ui_ref._on_command:
                    text = json.loads(body.decode("utf-8")).get("text", "").strip()
                    if text:
                        threading.Thread(target=ui_ref._on_command, args=(text,), daemon=True).start()
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'{"ok":true}')
                elif self.path == "/api/stop" and ui_ref._on_stop:
                    ui_ref._on_stop()
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'{"ok":true}')
                elif self.path == "/api/talk":
                    ui_ref.set_state("listening")
                    if ui_ref._on_talk:
                        ui_ref._on_talk()
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'{"ok":true}')
                else:
                    self.send_response(404)
                    self.end_headers()

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()

    def close(self) -> None:
        if self._window is not None:
            try:
                self._window.destroy()
            except Exception:
                pass

    def run_overlay_window(self) -> None:
        """Open a true transparent, frameless, always-on-top WebView2 overlay window."""
        try:
            import ctypes
            import ctypes.wintypes
            import webview

            user32 = ctypes.windll.user32
            gdi32 = ctypes.windll.gdi32
            sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
            ui_ref = self

            class Bridge:
                def set_mini(self, is_mini: bool) -> None:
                    win = ui_ref._window
                    if win is None:
                        return
                    hwnd = user32.FindWindowW(None, "JARVIS HUD")
                    if is_mini:
                        win.resize(160, 160)
                        win.move(sw // 2 - 80, sh - 185)
                        time.sleep(0.06)
                        if hwnd:
                            rect = ctypes.wintypes.RECT()
                            user32.GetWindowRect(hwnd, ctypes.byref(rect))
                            pw = max(10, rect.right - rect.left)
                            ph = max(10, rect.bottom - rect.top)
                            rgn = gdi32.CreateEllipticRgn(0, 0, pw, ph)
                            user32.SetWindowRgn(hwnd, rgn, True)
                    else:
                        if hwnd:
                            user32.SetWindowRgn(hwnd, 0, True)
                        win.move(0, 0)
                        win.resize(sw, sh)

            self._window = webview.create_window(
                "JARVIS HUD",
                "http://127.0.0.1:8765/hud.html?overlay",
                width=sw,
                height=sh,
                x=0,
                y=0,
                frameless=True,
                transparent=True,
                on_top=True,
                js_api=Bridge(),
            )

            def on_loaded() -> None:
                try:
                    self._window.evaluate_js("document.body.classList.add('wv')")
                except Exception:
                    pass

            self._window.events.loaded += on_loaded
            webview.start(gui="edgechromium")
        except Exception:
            edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
            if os.path.exists(edge):
                subprocess.Popen(
                    [edge, "--app=http://127.0.0.1:8765/hud.html?overlay", "--start-fullscreen"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            while True:
                time.sleep(1)
