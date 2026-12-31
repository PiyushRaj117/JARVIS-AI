# JARVIS — 100% Offline, D:\AI-Sandboxed Desktop AI & Futuristic HUD

A local, privacy-first JARVIS desktop assistant built for Windows with an animated 3D WebGL/Canvas HUD, offline Whisper speech recognition (`Hey JARVIS`), offline Piper neural TTS (British English + Indian Hindi), and local Ollama LLM reasoning—strictly isolated inside `D:\AI`.

---

## Key Features

- **100% Offline & Localhost-Locked**
  - Runs completely offline by default (`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `ONLINE_MODE=False`).
  - Ollama binds strictly to `127.0.0.1:11434` and the HUD server binds strictly to `127.0.0.1:8765`.
  - Zero external CDNs (`vendor/three.min.js` is bundled locally).

- **Strict Security & Sandbox (`tools/sandbox.py`)**
  - **No Delete:** No `unlink`, `rmtree`, or `os.remove` anywhere in the codebase.
  - **No Upload / No Background Download:** Zero external upload/download utilities.
  - **Read-Only Code Protection:** Core scripts (`main.py`, `ui.py`, `voice.py`, `hud.html`, `tools/sandbox.py`, `start_jarvis.bat`, `stop_jarvis.bat`) are locked `Read-Only`.
  - **Workspace Isolation:** File read/write operations are restricted strictly to `D:\AI\workspace`, with explicit manual user confirmation (`require_approval`) before any write.

- **Futuristic 3D HUD & Mini Orb (`hud.html`, `ui.py`)**
  - Interactive 3D WebGL eye core that tracks cursor movement, surrounded by audio-reactive spectrum ticks, rotating holographic rings, and 3D isometric CPU core bars.
  - Live hardware telemetry via `psutil` (CPU, per-thread load, RAM, Drive C/D/E storage vials, network status).
  - **Sharingan Mode:** Smooth panel exit, crimson shockwave, and synchronized 3D Mangekyo Sharingan blades locked to eye movement.
  - **Circular Mini Orb Mode:** Minimizing clips the always-on-top WebView2 window into a clean `160×160` circle so you can work freely on other apps.

- **Hands-Free Offline Voice (`voice.py`)**
  - **Wake Word:** Stays muted until you say **"Hey JARVIS"** (or click `🎙 Talk`), then stays active for **2 minutes** (resetting on every command).
  - **Noise Reduction + Barge-In:** High-pass filter (`100 Hz`) removes fan/desk hum; speaking while JARVIS is talking immediately interrupts playback and listens to your new command.
  - **Bilingual Offline TTS:** British male voice (`en_GB-alan-medium.onnx`) for English and Indian male voice (`hi_IN-pratham-medium.onnx`) for Hindi/Hinglish.

---

## Project Structure

```text
D:\AI\jarvis\
├── main.py              # Coordinator, LLM routing, voice/app/browser commands
├── ui.py                # 127.0.0.1:8765 HTTP server + pywebview overlay window
├── voice.py             # Offline Whisper STT (small) + Piper TTS + barge-in
├── hud.html             # 3D WebGL eye core, Sharingan shader, telemetry HUD
├── start_jarvis.bat     # Isolated D:\AI launcher (starts Ollama + JARVIS)
├── stop_jarvis.bat      # Emergency shutdown for JARVIS & local Ollama
├── jarvis.ico           # Custom Sharingan desktop shortcut icon
├── vendor/
│   └── three.min.js     # Local Three.js r128 (zero CDN)
└── tools/
    └── sandbox.py       # D:\AI\workspace path guard, approval gate, audit log
```

---

## Voice & Text Commands

| Category | Commands |
| :--- | :--- |
| **Wake / Stop** | `"Hey JARVIS"`, `"Jarvis Kill"` / `"stop"` / `"exit"` |
| **Sharingan + Online** | `"Sharingan on"` (activates Red HUD + Online Mode), `"Sharingan off"` (returns to Blue HUD + 100% Offline) |
| **Online / Offline** | `"online on"`, `"online off"` |
| **Apps & Windows** | `"open notepad"`, `"open calculator"`, `"open chrome"`, `"open edge"`, `"open explorer"`, `"open skydrive"`, `"minimize <app>"`, `"maximize <app>"`, `"close <app>"` |
| **Self Mini Mode** | `"minimize"`, `"restore"` / `"maximize"` |
| **YouTube & Browser** | `"open youtube"`, `"play <video>"`, `"play second video"`, `"play this one"`, `"pause"`, `"next video"`, `"skip ad"`, `"fullscreen"`, `"go back"`, `"close youtube"` / `"close browser"` |
| **Scrolling** | `"scroll down"`, `"scroll up"`, `"continue scrolling"`, `"stop scrolling"` |
| **Desktop & System** | `"open desktop 2nd file"`, `"system status"` / `"CPU"` / `"RAM"`, `"time"` / `"date"` |

---

## Requirements & Setup

- **Python:** 3.12+ (isolated venv at `D:\AI\jarvis\venv`)
- **Packages:** `ollama`, `psutil`, `piper-tts`, `sounddevice`, `soundfile`, `faster-whisper`, `pywebview`, `numpy`, `scipy`
- **Local Ollama Models (`D:\AI\models`):** `qwen2.5:3b`, `qwen2.5-coder:3b`, `qwen2.5vl:3b` (Screen Vision), `nomic-embed-text`
- **Local Whisper (`D:\AI\models\whisper`):** `small`
- **Local Piper Voices (`D:\AI\models\piper`):** `en_GB-alan-medium.onnx`, `hi_IN-pratham-medium.onnx`

Launch with a single click from the `JARVIS` Desktop shortcut or run `start_jarvis.bat`.
