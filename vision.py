"""100% Offline Skydive-style Screen Vision, Mouse, Click & Unicode Typing."""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import io
import json
import re
import time
from typing import Optional

import ollama
from PIL import ImageGrab

VISION_MODEL = "qwen2.5vl:3b"


def _capture_jpeg_bytes(max_w: int = 1024) -> tuple[bytes, int, int]:
    """Capture primary screen in memory and return (jpeg_bytes, screen_w, screen_h)."""
    img = ImageGrab.grab()
    sw, sh = img.size
    if sw > max_w:
        nh = int(sh * (max_w / sw))
        img = img.resize((max_w, nh))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=80)
    return buf.getvalue(), sw, sh


def describe_screen(question: str = "Briefly describe what is currently visible on the screen in 1-2 sentences.") -> str:
    """Analyze the current desktop/app screen using the local offline vision model."""
    jpg, _, _ = _capture_jpeg_bytes()
    resp = ollama.chat(
        model=VISION_MODEL,
        keep_alive="15m",
        options={"num_predict": 140, "temperature": 0.3},
        messages=[{"role": "user", "content": question, "images": [jpg]}],
    )
    return resp["message"]["content"].strip()


def click_on_screen(target: str) -> str:
    """Find a UI element on the live screen via local vision and click it."""
    jpg, sw, sh = _capture_jpeg_bytes()
    prompt = (
        f"Look at this screenshot. Find the UI element '{target}'. "
        "Reply ONLY with JSON percentages from top-left (0 to 100), e.g. {\"x\": 45, \"y\": 12}. "
        "If not found, reply {\"x\": -1, \"y\": -1}."
    )
    resp = ollama.chat(
        model=VISION_MODEL,
        keep_alive="15m",
        options={"num_predict": 40, "temperature": 0.0},
        messages=[{"role": "user", "content": prompt, "images": [jpg]}],
    )
    raw = resp["message"]["content"]
    m = re.search(r"\{[^}]+\}", raw)
    if not m:
        return f"Could not locate {target} on the screen."
    try:
        coords = json.loads(m.group(0))
        px, py = float(coords.get("x", -1)), float(coords.get("y", -1))
    except Exception:
        return f"Could not parse coordinates for {target}."
    if px < 0 or py < 0 or px > 100 or py > 100:
        return f"I cannot see {target} on the screen right now."

    u32 = ctypes.windll.user32
    abs_x = int((px / 100.0) * sw)
    abs_y = int((py / 100.0) * sh)
    u32.SetCursorPos(abs_x, abs_y)
    time.sleep(0.05)
    u32.mouse_event(0x0002, 0, 0, 0, 0)
    u32.mouse_event(0x0004, 0, 0, 0, 0)
    return f"Clicked on {target}."


def move_mouse(direction: str, pixels: int = 160) -> str:
    """Move cursor smoothly in a given direction (left/right/up/down/center)."""
    u32 = ctypes.windll.user32
    if direction == "center":
        sw, sh = u32.GetSystemMetrics(0), u32.GetSystemMetrics(1)
        u32.SetCursorPos(sw // 2, sh // 2)
        return "Moved cursor to center."
    pt = ctypes.wintypes.POINT()
    u32.GetCursorPos(ctypes.byref(pt))
    dx = -pixels if direction == "left" else (pixels if direction == "right" else 0)
    dy = -pixels if direction == "up" else (pixels if direction == "down" else 0)
    u32.SetCursorPos(max(0, pt.x + dx), max(0, pt.y + dy))
    return f"Moved mouse {direction}."


def type_text(text: str, press_enter: bool = False) -> str:
    """Type Unicode text into the currently focused application."""
    u32 = ctypes.windll.user32
    KEYEVENTF_UNICODE = 0x0004
    KEYEVENTF_KEYUP = 0x0002

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", ctypes.c_ushort),
            ("wScan", ctypes.c_ushort),
            ("dwFlags", ctypes.c_ulong),
            ("time", ctypes.c_ulong),
            ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
        ]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", ctypes.c_ulong), ("ki", KEYBDINPUT), ("pad", ctypes.c_ubyte * 8)]

    for ch in text:
        code = ord(ch)
        inp_down = INPUT(type=1, ki=KEYBDINPUT(0, code, KEYEVENTF_UNICODE, 0, None))
        inp_up = INPUT(type=1, ki=KEYBDINPUT(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, None))
        u32.SendInput(1, ctypes.byref(inp_down), ctypes.sizeof(INPUT))
        u32.SendInput(1, ctypes.byref(inp_up), ctypes.sizeof(INPUT))
        time.sleep(0.01)

    if press_enter:
        u32.keybd_event(0x0D, 0, 0, 0)
        u32.keybd_event(0x0D, 0, 2, 0)
    return f"Typed {text}."
