"""Jarvis Multi-Model Local Coordinator (100% Offline, D:\\AI Sandboxed)."""
from __future__ import annotations

import ctypes
import datetime
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path
from urllib.parse import quote_plus

import psutil

# Enforce offline & D:\AI isolation before importing model libraries
os.environ.setdefault("OLLAMA_HOST", "http://127.0.0.1:11434")
os.environ.setdefault("OLLAMA_MODELS", r"D:\AI\models")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
os.environ.setdefault("TEMP", r"D:\AI\temp")
os.environ.setdefault("TMP", r"D:\AI\temp")

import ollama

from tools.sandbox import (
    list_workspace_files,
    log_audit,
    open_approved_url,
    read_workspace_file,
    require_approval,
    write_workspace_file,
)
from ui import JarvisMonitorUI
from vision import click_on_screen, describe_screen, move_mouse, type_text
from voice import VoiceListener, speak_text, stop_speaking

ROUTER_MODEL = "qwen2.5:3b"
CODER_MODEL = "qwen2.5-coder:3b"
EMBED_MODEL = "nomic-embed-text"
MEMORY_FILE = Path(r"D:\AI\jarvis\data\memory.json")
CHAT_HISTORY: list[dict[str, str]] = []
LAST_YT_VIDEOS: list[str] = []
AUTO_SCROLL_DIR = 0
ONLINE_MODE = False
KILL_COMMANDS = {
    "jarvis kill",
    "जार्विस किल",
    "kill",
    "stop",
    "exit",
    "quit",
    "shutdown",
    "रुको",
    "बंद करो",
}

SYSTEM_PROMPT = """You are JARVIS—a warm, friendly, witty, and super helpful personal AI buddy & desktop assistant running locally on the user's PC.
Rules:
1. Talk like a friendly, smart companion in 1-3 clear sentences. Match the user's language: if they speak/write Hindi or Hinglish, reply in simple, natural Hindi (Devanagari); if English, reply in crisp, friendly British English.
2. You have full knowledge of coding, science, tech, daily life, and PC help, and you can also control the user's desktop safely.
3. Safety: You can only read/write files inside D:\\AI\\workspace (writes need user approval). You can NEVER delete files or access C: drive.

When the user asks to perform an action (even casually in Hindi or English), reply ONLY with the matching JSON:
- Scroll page: {"route": "scroll", "dir": "down" or "up"}
- Close app/tab: {"route": "close_app", "name": "..."}
- Minimize/Maximize app: {"route": "window_action", "action": "minimize" or "maximize", "name": "..."}
- Open app: {"route": "open_app", "name": "..."}
- See/describe screen: {"route": "screen_describe", "question": "..."}
- Click something on screen: {"route": "screen_click", "target": "..."}
- Type text: {"route": "type_text", "text": "..."}
- Move mouse: {"route": "move_mouse", "dir": "left" or "right" or "up" or "down" or "center"}
- Write code/scripts: {"route": "coder", "task": "..."}
- Workspace files: {"route": "list_files"} / {"route": "read_file", "path": "..."} / {"route": "write_file", "path": "...", "content": "..."}
For all normal friendly chat or questions, reply directly in natural text (no JSON)."""


def save_memory(user_msg: str, reply: str) -> None:
    MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    history = []
    if MEMORY_FILE.exists():
        try:
            history = json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            history = []
    history.append({"user": user_msg, "jarvis": reply})
    MEMORY_FILE.write_text(json.dumps(history[-50:], ensure_ascii=False, indent=2), encoding="utf-8")


def try_parse_route(text: str) -> dict | None:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.strip("`").lstrip("json").strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            return None
    return None


def handle_query(user_input: str) -> str:
    log_audit("USER_INPUT", user_input)
    now_str = datetime.datetime.now().strftime("%A, %d %B %Y, %I:%M %p")
    mode_str = "Online (Browser links enabled)" if ONLINE_MODE else "100% Offline"
    sys_msg = f"{SYSTEM_PROMPT}\nCurrent time: {now_str}. Network mode: {mode_str}."
    CHAT_HISTORY.append({"role": "user", "content": user_input})
    del CHAT_HISTORY[:-12]
    resp = ollama.chat(
        model=ROUTER_MODEL,
        keep_alive="30m",
        options={"num_predict": 140, "temperature": 0.5},
        messages=[{"role": "system", "content": sys_msg}, *CHAT_HISTORY],
    )
    reply = resp["message"]["content"]
    CHAT_HISTORY.append({"role": "assistant", "content": reply})
    route = try_parse_route(reply)

    if route:
        kind = route.get("route")
        if kind == "scroll":
            d = 1 if route.get("dir") == "up" else -1
            ctypes.windll.user32.mouse_event(0x0800, 0, 0, d * 600, 0)
            return "Scrolling up." if d > 0 else "Scrolling down."
        if kind == "close_app":
            nm = str(route.get("name", "")).strip()
            return f"Closed {nm}." if nm and _close_target(nm) else f"Could not find {nm} window."
        if kind == "window_action":
            act = "minimize" if route.get("action") == "minimize" else "maximize"
            nm = str(route.get("name", "")).strip()
            return f"{act.title()}d {nm}." if nm and _window_action(nm, act) else f"Could not find {nm} window."
        if kind == "open_app":
            nm = str(route.get("name", "")).lower().strip()
            simple_apps = {"notepad": ["notepad.exe"], "calculator": ["calc.exe"], "paint": ["mspaint.exe"], "explorer": ["explorer.exe"]}
            if nm in simple_apps:
                subprocess.Popen(simple_apps[nm], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return f"Opening {nm}."
        if kind == "screen_describe":
            return describe_screen(str(route.get("question", user_input)))
        if kind == "screen_click":
            return click_on_screen(str(route.get("target", "")))
        if kind == "type_text":
            return type_text(str(route.get("text", "")))
        if kind == "move_mouse":
            return move_mouse(str(route.get("dir", "center")))
        if kind == "coder":
            coder_resp = ollama.chat(
                model=CODER_MODEL,
                messages=[
                    {"role": "system", "content": "साफ़ कोड लिखो और हिंदी में संक्षिप्त समझाओ।"},
                    {"role": "user", "content": route.get("task", user_input)},
                ],
            )
            reply = coder_resp["message"]["content"]
        elif kind == "list_files":
            files = list_workspace_files()
            reply = "D:\\AI\\workspace की फ़ाइलें:\n" + ("\n".join(files) if files else "(फ़ोल्डर खाली है)")
        elif kind == "read_file":
            reply = read_workspace_file(route.get("path", ""))
        elif kind == "write_file":
            reply = write_workspace_file(route.get("path", ""), route.get("content", ""))

    save_memory(user_input, reply)
    log_audit("JARVIS_REPLY", reply[:200])
    return reply


def shutdown_all() -> None:
    """Cleanly stop local Ollama server and exit."""
    import subprocess

    log_audit("SHUTDOWN", "User triggered kill switch")
    subprocess.run(
        ["taskkill", "/F", "/IM", "ollama.exe"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def _scroll_worker() -> None:
    while True:
        if AUTO_SCROLL_DIR != 0:
            ctypes.windll.user32.mouse_event(0x0800, 0, 0, AUTO_SCROLL_DIR * 55, 0)
            time.sleep(0.75)
        else:
            time.sleep(0.15)


def _window_action(name: str, action: str) -> bool:
    """Minimize or maximize any visible window matching name (or 'browser')."""
    u32 = ctypes.windll.user32
    low = name.lower().strip()
    aliases = ["chrome", "edge", "firefox"] if ("browser" in low or "ब्राउज़र" in low) else [low]
    matched = []
    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(hwnd, _):
        if u32.IsWindowVisible(hwnd):
            length = u32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                u32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value.lower()
                if "jarvis hud" not in title and any(a in title for a in aliases):
                    matched.append(hwnd)
        return True

    u32.EnumWindows(EnumWindowsProc(cb), 0)
    if not matched:
        return False
    sw_cmd = 6 if action == "minimize" else 3  # SW_MINIMIZE=6, SW_MAXIMIZE=3
    for hwnd in matched:
        u32.ShowWindow(hwnd, sw_cmd)
        if action == "maximize":
            u32.SetForegroundWindow(hwnd)
    return True


def _close_target(name: str) -> bool:
    """Close a whitelisted app process or a matching browser tab/window by title."""
    u32 = ctypes.windll.user32
    low = name.lower().strip()
    proc_map = {
        "calculator": ["CalculatorApp.exe", "calc.exe"],
        "calc": ["CalculatorApp.exe", "calc.exe"],
        "कैलकुलेटर": ["CalculatorApp.exe", "calc.exe"],
        "notepad": ["notepad.exe"],
        "paint": ["mspaint.exe"],
        "browser": ["chrome.exe", "msedge.exe"],
        "ब्राउज़र": ["chrome.exe", "msedge.exe"],
        "chrome": ["chrome.exe"],
        "edge": ["msedge.exe"],
    }
    for key, exes in proc_map.items():
        if key in low:
            for exe in exes:
                subprocess.run(["taskkill", "/F", "/IM", exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            return True

    # Otherwise find a visible window whose title contains the target name (e.g. youtube, skydrive, google)
    matched_hwnd = []
    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(hwnd, _):
        if u32.IsWindowVisible(hwnd):
            length = u32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                u32.GetWindowTextW(hwnd, buf, length + 1)
                if low in buf.value.lower():
                    matched_hwnd.append(hwnd)
        return True

    u32.EnumWindows(EnumWindowsProc(cb), 0)
    if matched_hwnd:
        hwnd = matched_hwnd[0]
        if any(t in low for t in ("youtube", "यूट्यूब", "skydrive", "onedrive", "google", "tab")):
            u32.SetForegroundWindow(hwnd)
            time.sleep(0.08)
            u32.keybd_event(0x11, 0, 0, 0)  # Ctrl down
            u32.keybd_event(0x57, 0, 0, 0)  # W down
            u32.keybd_event(0x57, 0, 2, 0)  # W up
            u32.keybd_event(0x11, 0, 2, 0)  # Ctrl up
        else:
            u32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
        return True
    return False


def _extract_ordinal(low_cmd: str) -> int | None:
    ordinals = [
        ("10th", 10), ("tenth", 10), ("9th", 9), ("ninth", 9), ("8th", 8), ("eighth", 8),
        ("7th", 7), ("seventh", 7), ("6th", 6), ("sixth", 6), ("5th", 5), ("fifth", 5), ("पाँच", 5),
        ("4th", 4), ("fourth", 4), ("चौथ", 4), ("3rd", 3), ("third", 3), ("तीसर", 3),
        ("2nd", 2), ("second", 2), ("दूसर", 2), ("1st", 1), ("first", 1), ("पहल", 1),
    ]
    for tok, num in ordinals:
        if tok in low_cmd:
            return num
    return None


def main() -> None:
    global ONLINE_MODE, AUTO_SCROLL_DIR
    threading.Thread(target=_scroll_worker, daemon=True).start()
    ui = JarvisMonitorUI()

    def run_hud_command(cmd_text: str) -> None:
        global ONLINE_MODE, AUTO_SCROLL_DIR
        stop_speaking()
        ui.say("user", cmd_text)
        low_cmd = cmd_text.lower()
        if low_cmd in KILL_COMMANDS:
            ui.set_state("speaking")
            msg = "Shutting down all local systems now."
            ui.say("jarvis", msg)
            speak_text(msg, on_level=ui.set_level)
            shutdown_all()
            ui.close()
            os._exit(0)
        if any(k in low_cmd for k in ("online on", "go online", "ऑनलाइन ऑन", "online mode on")):
            ONLINE_MODE = True
            ui.set_network_mode(True)
            ui.log("Online mode enabled (browser links)")
            msg = "Online mode is now active. Say search or YouTube followed by your query."
            ui.say("jarvis", msg)
            ui.set_state("speaking")
            speak_text(msg, on_level=ui.set_level)
            ui.set_state("ready")
            return
        if any(k in low_cmd for k in ("online off", "go offline", "offline mode", "ऑनलाइन बंद")):
            ONLINE_MODE = False
            ui.set_network_mode(False)
            ui.log("Offline mode restored")
            msg = "Offline mode restored. All external connections are locked."
            ui.say("jarvis", msg)
            ui.set_state("speaking")
            speak_text(msg, on_level=ui.set_level)
            ui.set_state("ready")
            return
        if any(k in low_cmd for k in ("minimize", "mini mode", "मिनिमाइज", "छोटा हो", "खुद को छोटा")):
            target = ""
            for pref in ("minimize ", "मिनिमाइज "):
                if pref in low_cmd:
                    target = low_cmd.split(pref, 1)[1].strip()
                    break
            if target and not any(w in target for w in ("jarvis", "yourself", "खुद", "hud", "mode")):
                msg = f"Minimized {target}." if _window_action(target, "minimize") else f"Could not find {target} window."
            else:
                ui.set_mini(True)
                msg = "Minimizing to compact orb mode."
            ui.say("jarvis", msg)
            ui.set_state("speaking")
            speak_text(msg, on_level=ui.set_level)
            ui.set_state("ready")
            return
        if any(k in low_cmd for k in ("restore", "maximize", "मैक्सिमाइज", "बड़ा हो", "खुल जाओ", "show hud")):
            target = ""
            for pref in ("maximize ", "restore ", "मैक्सिमाइज "):
                if pref in low_cmd:
                    target = low_cmd.split(pref, 1)[1].strip()
                    break
            if target and not any(w in target for w in ("jarvis", "yourself", "खुद", "hud")):
                msg = f"Maximized {target}." if _window_action(target, "maximize") else f"Could not find {target} window."
            else:
                ui.set_mini(False)
                msg = "Restoring full HUD."
            ui.say("jarvis", msg)
            ui.set_state("speaking")
            speak_text(msg, on_level=ui.set_level)
            ui.set_state("ready")
            return
        if any(k in low_cmd for k in ("stop scrolling", "stop scroll", "स्क्रॉल रोको")):
            AUTO_SCROLL_DIR = 0
            ui.say("jarvis", "Stopped scrolling.")
            return
        if any(k in low_cmd for k in ("continue scrolling", "scroll continue", "continuous scrolling", "auto scroll", "keep scrolling", "लगातार स्क्रॉल")):
            AUTO_SCROLL_DIR = 1 if "up" in low_cmd or "ऊपर" in low_cmd else -1
            ui.say("jarvis", "Slow continuous scrolling started. Say stop scrolling to pause.")
            return
        if any(k in low_cmd for k in ("play this one", "play this", "click this", "open this")):
            u32 = ctypes.windll.user32
            u32.mouse_event(0x0002, 0, 0, 0, 0)  # Left down
            u32.mouse_event(0x0004, 0, 0, 0, 0)  # Left up
            ui.say("jarvis", "Playing selected item.")
            return
        if any(k in low_cmd for k in ("skip ad", "skip ads", "ऐड स्किप", "skip")):
            u32 = ctypes.windll.user32
            for vk in (0x09, 0x0D):  # Tab, Enter
                u32.keybd_event(vk, 0, 0, 0)
                u32.keybd_event(vk, 0, 2, 0)
                time.sleep(0.05)
            ui.say("jarvis", "Attempting to skip ad.")
            return
        if any(k in low_cmd for k in ("fullscreen", "full screen", "फुल स्क्रीन")):
            u32 = ctypes.windll.user32
            u32.keybd_event(0x46, 0, 0, 0)  # 'F'
            u32.keybd_event(0x46, 0, 2, 0)
            ui.say("jarvis", "Toggled fullscreen.")
            return
        if any(k in low_cmd for k in ("go back", "previous page", "पीछे जाओ")):
            u32 = ctypes.windll.user32
            u32.keybd_event(0x12, 0, 0, 0)  # Alt
            u32.keybd_event(0x25, 0, 0, 0)  # Left
            u32.keybd_event(0x25, 0, 2, 0)
            u32.keybd_event(0x12, 0, 2, 0)
            ui.say("jarvis", "Going back.")
            return
        if any(k in low_cmd for k in ("scroll down", "नीचे स्क्रॉल", "page down", "scroll", "स्क्रॉल")):
            AUTO_SCROLL_DIR = 0
            up = any(u in low_cmd for u in ("up", "ऊपर"))
            ctypes.windll.user32.mouse_event(0x0800, 0, 0, 600 if up else -600, 0)
            ui.say("jarvis", "Scrolling up." if up else "Scrolling down.")
            return
        if any(k in low_cmd for k in ("move mouse", "mouse ", "माउस ", "cursor ")):
            d = "center"
            if any(w in low_cmd for w in ("left", "बाएँ", "बाएं")):
                d = "left"
            elif any(w in low_cmd for w in ("right", "दाएँ", "दाएं")):
                d = "right"
            elif any(w in low_cmd for w in ("up", "ऊपर")):
                d = "up"
            elif any(w in low_cmd for w in ("down", "नीचे")):
                d = "down"
            msg = move_mouse(d)
            ui.say("jarvis", msg)
            return
        if any(k in low_cmd for k in ("type ", "टाइप ", "लिखो ")):
            txt = cmd_text
            for pref in ("type ", "टाइप करो ", "टाइप ", "लिखो "):
                if pref in low_cmd:
                    txt = cmd_text[low_cmd.index(pref) + len(pref) :].strip()
                    break
            if txt:
                msg = type_text(txt)
                ui.say("jarvis", msg)
                return
        if any(k in low_cmd for k in ("on screen", "my screen", "see screen", "read screen", "screen dekho", "स्क्रीन पर", "स्क्रीन देखो")):
            ui.set_state("thinking")
            msg = describe_screen(cmd_text)
            ui.say("jarvis", msg)
            ui.set_state("speaking")
            speak_text(msg, on_level=ui.set_level)
            ui.set_state("ready")
            return
        if low_cmd.startswith("click on ") or low_cmd.startswith("click "):
            target = cmd_text.split("click on ", 1)[1].strip() if "click on " in low_cmd else cmd_text.split("click ", 1)[1].strip()
            if target and target.lower() not in ("this", "this one"):
                ui.set_state("thinking")
                msg = click_on_screen(target)
                ui.say("jarvis", msg)
                ui.set_state("speaking")
                speak_text(msg, on_level=ui.set_level)
                ui.set_state("ready")
                return
        if low_cmd in {"pause", "pause video", "resume", "play pause", "वीडियो रोको", "वीडियो चलाओ"}:
            ctypes.windll.user32.keybd_event(0xB3, 0, 0, 0)
            ctypes.windll.user32.keybd_event(0xB3, 0, 2, 0)
            ui.say("jarvis", "Toggled playback.")
            return
        if any(k in low_cmd for k in ("next video", "next track", "अगला वीडियो")):
            ctypes.windll.user32.keybd_event(0xB0, 0, 0, 0)
            ctypes.windll.user32.keybd_event(0xB0, 0, 2, 0)
            ui.say("jarvis", "Skipping to next.")
            return
        if any(k in low_cmd for k in ("close ", "बंद करो ", "band karo ")):
            target_name = ""
            for pref in ("close ", "बंद करो ", "band karo "):
                if pref in low_cmd:
                    target_name = low_cmd.split(pref, 1)[1].strip()
                    break
            if target_name and _close_target(target_name):
                msg = f"Closed {target_name}."
            else:
                msg = f"Could not find an open window for {target_name or 'that app'}."
            ui.say("jarvis", msg)
            ui.set_state("speaking")
            speak_text(msg, on_level=ui.set_level)
            ui.set_state("ready")
            return
        ord_idx = _extract_ordinal(low_cmd)
        if ord_idx is not None and any(k in low_cmd for k in ("video", "वीडियो", "item", "option", "file", "फ़ाइल", "desktop", "डेस्कटॉप", "select", "open", "play")):
            if "desktop" in low_cmd or "डेस्कटॉप" in low_cmd:
                desktop_dir = Path(os.path.expanduser("~/Desktop"))
                items = sorted([p for p in desktop_dir.iterdir() if not p.name.startswith(".")], key=lambda p: p.name.lower())
                if 0 < ord_idx <= len(items):
                    target_item = items[ord_idx - 1]
                    os.startfile(str(target_item))
                    msg = f"Opening {target_item.stem} from Desktop."
                else:
                    msg = f"Desktop item number {ord_idx} was not found."
            elif "video" in low_cmd or "वीडियो" in low_cmd:
                if ONLINE_MODE and 0 < ord_idx <= len(LAST_YT_VIDEOS):
                    vid = LAST_YT_VIDEOS[ord_idx - 1]
                    url = f"https://www.youtube.com/watch?v={vid}&autoplay=1"
                    webbrowser.open(url)
                    msg = f"Playing video number {ord_idx} on YouTube."
                else:
                    msg = "Search YouTube first in online mode, or say play followed by the video name."
            else:
                u32 = ctypes.windll.user32
                for _ in range(ord_idx):
                    u32.keybd_event(0x28, 0, 0, 0)  # Down arrow
                    u32.keybd_event(0x28, 0, 2, 0)
                    time.sleep(0.04)
                u32.keybd_event(0x0D, 0, 0, 0)  # Enter
                u32.keybd_event(0x0D, 0, 2, 0)
                msg = f"Selected item number {ord_idx}."
            ui.say("jarvis", msg)
            ui.set_state("speaking")
            speak_text(msg, on_level=ui.set_level)
            ui.set_state("ready")
            return
        if low_cmd.startswith("play ") or "play " in low_cmd:
            q = low_cmd.split("play ", 1)[1].strip()
            if q:
                if not ONLINE_MODE:
                    msg = "System is offline. Say online on first to play YouTube videos."
                else:
                    search_url = f"https://www.youtube.com/results?search_query={quote_plus(q)}"
                    target_url = search_url
                    try:
                        req = urllib.request.Request(search_url, headers={"User-Agent": "Mozilla/5.0"})
                        html = urllib.request.urlopen(req, timeout=4).read().decode("utf-8", errors="ignore")
                        ids = list(dict.fromkeys(re.findall(r'"videoId":"([A-Za-z0-9_-]{11})"', html)))
                        if ids:
                            LAST_YT_VIDEOS[:] = ids[:10]
                            target_url = f"https://www.youtube.com/watch?v={ids[0]}&autoplay=1"
                    except Exception:
                        pass
                    webbrowser.open(target_url)
                    log_audit("PLAY_YT", target_url)
                    msg = f"Playing {q} on YouTube."
                ui.say("jarvis", msg)
                ui.set_state("speaking")
                speak_text(msg, on_level=ui.set_level)
                ui.set_state("ready")
                return
        if any(k in low_cmd for k in ("open ", "खोल", "launch ", "start ")):
            app_map = {
                "notepad": ["notepad.exe"],
                "calculator": ["calc.exe"],
                "calc": ["calc.exe"],
                "paint": ["mspaint.exe"],
                "explorer": ["explorer.exe"],
                "edge": [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"],
                "chrome": [r"C:\Program Files\Google\Chrome\Application\chrome.exe"],
                "skydrive": ["https://onedrive.live.com"],
                "onedrive": ["https://onedrive.live.com"],
            }
            for name, cmd_args in app_map.items():
                if name in low_cmd:
                    if cmd_args[0].startswith("https://"):
                        if not ONLINE_MODE:
                            msg = f"System is offline. Say online on first to open {name}."
                        else:
                            webbrowser.open(cmd_args[0])
                            msg = f"Opening {name}."
                    else:
                        subprocess.Popen(cmd_args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        msg = f"Opening {name}."
                    ui.say("jarvis", msg)
                    ui.set_state("speaking")
                    speak_text(msg, on_level=ui.set_level)
                    ui.set_state("ready")
                    return
        if "youtube" in low_cmd or "यूट्यूब" in low_cmd or any(k in low_cmd for k in ("google ", "search ")):
            if not ONLINE_MODE:
                msg = "System is offline. Say online on first to open YouTube or search."
            else:
                if "youtube" in low_cmd or "यूट्यूब" in low_cmd:
                    q = ""
                    for sep in ("youtube", "यूट्यूब"):
                        if sep in low_cmd:
                            q = low_cmd.split(sep, 1)[1].strip(" :-")
                            break
                    for noise in ("open", "खोलो", "खोल दे", "खोल", "on", "for", "search"):
                        if q.startswith(noise + " ") or q == noise:
                            q = q[len(noise):].strip()
                    url = f"https://www.youtube.com/results?search_query={quote_plus(q)}" if q else "https://www.youtube.com"
                    if q:
                        try:
                            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                            html = urllib.request.urlopen(req, timeout=4).read().decode("utf-8", errors="ignore")
                            ids = list(dict.fromkeys(re.findall(r'"videoId":"([A-Za-z0-9_-]{11})"', html)))
                            if ids:
                                LAST_YT_VIDEOS[:] = ids[:10]
                        except Exception:
                            pass
                    msg = f"Opening YouTube{' for ' + q if q else ''}."
                else:
                    q = cmd_text.split(" ", 1)[1].strip() if " " in cmd_text else ""
                    url = f"https://www.google.com/search?q={quote_plus(q)}" if q else "https://www.google.com"
                    msg = f"Opening browser search for {q}." if q else "Opening Google."
                webbrowser.open(url)
                log_audit("OPEN_URL", url)
            ui.say("jarvis", msg)
            ui.set_state("speaking")
            speak_text(msg, on_level=ui.set_level)
            ui.set_state("ready")
            return
        if any(k in low_cmd for k in ("time", "date", "samay", "tarikh", "टाइम", "डेट", "समय", "तारीख")):
            now = datetime.datetime.now()
            msg = f"The time is {now.strftime('%I:%M %p')}, and today's date is {now.strftime('%A, %d %B %Y')}."
            ui.say("jarvis", msg)
            ui.set_state("speaking")
            speak_text(msg, on_level=ui.set_level)
            ui.set_state("ready")
            return
        if any(k in low_cmd for k in ("cpu", "ram", "memory", "storage", "disk", "system status", "system details", "सिस्टम")):
            cpu = psutil.cpu_percent(interval=0.1)
            ram = psutil.virtual_memory().percent
            d_free = round(psutil.disk_usage("D:\\").free / (1024**3))
            c_free = round(psutil.disk_usage("C:\\").free / (1024**3))
            msg = f"CPU is at {cpu:.0f} percent, memory at {ram:.0f} percent. Drive D has {d_free} gigabytes free and Drive C has {c_free} gigabytes free."
            ui.show_card("SYSTEM TELEMETRY", msg)
            ui.say("jarvis", msg)
            ui.set_state("speaking")
            speak_text(msg, on_level=ui.set_level)
            ui.set_state("ready")
            return
        if any(k in low_cmd for k in ("sharingan", "sharing gun", "sheringan", "saringan", "sarigan", "शरिंगन", "शारिंगन", "सारिंगन")):
            turn_on = not ("off" in low_cmd or "बंद" in low_cmd or "band" in low_cmd)
            ONLINE_MODE = turn_on
            ui.set_network_mode(turn_on)
            ui.set_theme("red" if turn_on else "blue")
            msg = "Sharingan mode activated. Online mode enabled." if turn_on else "Sharingan mode off. Returning to offline HUD."
            ui.say("jarvis", msg)
            ui.set_state("speaking")
            speak_text(msg, on_level=ui.set_level)
            ui.set_state("ready")
            return
        ui.set_state("thinking")
        ans = handle_query(cmd_text)
        if any(k in low_cmd for k in ("पैनल", "इंटरफ़ेस", "इंटरफेस", "panel", "card", "दिखाओ")):
            ui.show_card("JARVIS PANEL", ans)
        ui.say("jarvis", ans)
        ui.set_state("speaking")
        speak_text(ans, on_level=ui.set_level)
        ui.set_state("ready")

    def on_hud_stop() -> None:
        stop_speaking()
        ui.set_level(None)
        ui.set_state("ready")

    listener = VoiceListener(
        on_wake=lambda: ui.say("jarvis", "Ji, boliye..."),
        on_command=run_hud_command,
        on_state=ui.set_state,
        on_level=ui.set_level,
    )
    ui.set_handlers(run_hud_command, on_hud_stop, listener.trigger_listen)
    ui.start()
    listener.start()
    ui.log("Jarvis चालू हुआ (100% ऑफ़लाइन, D:\\AI सैंडबॉक्स)")

    def startup_greeting() -> None:
        msg = "System online. All local systems are ready, sir."
        ui.say("jarvis", msg)
        ui.set_state("speaking")
        speak_text(msg, on_level=ui.set_level)
        ui.set_state("ready")

    threading.Thread(target=startup_greeting, daemon=True).start()

    def cli_loop() -> None:
        global ONLINE_MODE
        print("==================================================")
        print("  Jarvis (100% लोकल, ऑफ़लाइन, D:\\AI सैंडबॉक्स)")
        print("  ऑनलाइन मोड: बंद (केवल आपकी अनुमति पर चालू होगा)")
        print("  पूरा सिस्टम बंद करने का कमांड: 'Jarvis Kill'")
        print("==================================================")
        while True:
            try:
                ui.set_state("idle", "तैयार (आपकी बात का इंतज़ार)")
                user_input = input("\nआप: ").strip()
                if not user_input:
                    continue
                ui.log(f"आप: {user_input}")
                low = user_input.lower()
                if low in KILL_COMMANDS:
                    ui.set_state("speaking", "बंद हो रहा हूँ...")
                    msg = "पूरा सिस्टम और लोकल मॉडल सुरक्षित रूप से बंद किया जा रहा है।"
                    print(f"Jarvis: {msg}")
                    speak_text(msg)
                    shutdown_all()
                    ui.close()
                    os._exit(0)
                if low in {"ऑनलाइन ऑन करो", "online on"}:
                    if require_approval("ऑनलाइन मोड चालू करना (सिर्फ़ ब्राउज़र लिंक खोलने के लिए)"):
                        ONLINE_MODE = True
                        ui.set_network_mode(True)
                        ui.log("ऑनलाइन मोड चालू (केवल ब्राउज़र लिंक)")
                        print("Jarvis: ऑनलाइन मोड चालू हो गया है (हर लिंक से पहले फिर भी पूछूँगा)।")
                    else:
                        print("Jarvis: ऑनलाइन मोड बंद ही रखा गया है।")
                    continue
                if low in {"ऑनलाइन बंद करो", "online off"}:
                    ONLINE_MODE = False
                    ui.set_network_mode(False)
                    log_audit("ONLINE_OFF", "Switched back to offline mode")
                    ui.log("ऑफ़लाइन मोड वापस चालू")
                    print("Jarvis: अब सिस्टम फिर से 100% ऑफ़लाइन है।")
                    continue
                if low.startswith("youtube ") or low.startswith("यूट्यूब "):
                    q = user_input.split(" ", 1)[1].strip().replace(" ", "+")
                    res = open_approved_url(f"https://www.youtube.com/results?search_query={q}", ONLINE_MODE)
                    ui.log(f"ब्राउज़र: {res}")
                    print(f"\nJarvis: {res}")
                    continue

                ui.set_state("thinking", "सोच रहा हूँ...")
                ui.say("user", user_input)
                answer = handle_query(user_input)
                ui.log(f"Jarvis: {answer[:120]}")
                print(f"\nJarvis: {answer}")
                ui.set_state("speaking", "बोल रहा हूँ...")
                ui.say("jarvis", answer)
                speak_text(answer, on_level=ui.set_level)
            except KeyboardInterrupt:
                print("\nJarvis: तुरंत रोका गया।")
                shutdown_all()
                ui.close()
                os._exit(0)
            except Exception as exc:
                ui.log(f"त्रुटि: {exc}")
                print(f"\nत्रुटि: {exc}", file=sys.stderr)

    threading.Thread(target=cli_loop, daemon=True).start()
    ui.run_overlay_window()


if __name__ == "__main__":
    main()
