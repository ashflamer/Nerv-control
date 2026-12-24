# Nerv — Full Voice Control for Windows 🎤

**macOS Voice Control + Siri, rebuilt for Windows. 100% offline. Zero API keys.**

Say **"Hey Nerv, open Chrome"** and your whole laptop obeys — apps, windows, mouse, keyboard, files, system, web. No cloud, no subscription, no key. Speech recognition (Vosk) and voice replies (Windows SAPI) run entirely on your machine.

---

## ⚡ Quick start (Windows)

```bat
1. Right-click install.bat  →  Run as administrator   (one-time setup)
2. Double-click the "Nerv" shortcut on your Desktop
3. Say:  "Hey Nerv, open Notepad"   🎉
```

> `install.bat` installs packages, downloads the offline speech model (~40 MB, one-time), and creates a desktop shortcut that always launches as Administrator for full system access.

**Manual setup:**
```bat
pip install -r requirements.txt
python download_model.py
python main.py
```

---

## 🗣️ What you can say (macOS parity checklist)

| macOS feature | Nerv command |
|---|---|
| **Hey Siri / wake word** | `Hey Nerv, …` / `Hey computer, …` |
| **Open / Close app** | `open Chrome`, `close Notepad` (40+ apps built in) |
| **Window mgmt** | `minimize`, `maximize`, `snap left/right`, `switch window`, `show desktop`, `new desktop` |
| **Show Numbers / Grid** | `show numbers` → say a number to zoom → say a number to click |
| **Mouse control** | `click`, `right click`, `double click`, `move mouse up 200`, `drag from 100,100 to 500,500` |
| **Keyboard** | `press enter`, `press control and c`, `press F5` |
| **Dictation** | `type hello world` |
| **Scroll** | `scroll down`, `scroll up 10` |
| **Editing** | `copy`, `paste`, `cut`, `select all`, `undo`, `redo`, `save`, `find` |
| **Volume / Brightness** | `volume up/down`, `mute`, `set volume to 70`, `set brightness to 80` |
| **Wi-Fi / Bluetooth / Dark mode** | `turn wifi off`, `bluetooth on`, `dark mode` |
| **Power** | `lock`, `sleep`, `shutdown`, `restart`, `cancel shutdown` |
| **Screenshot** | `take a screenshot` → saved to `Pictures\Screenshots` |
| **Media** | `play`, `pause`, `next song`, `previous song` |
| **Finder → Files** | `create folder called Projects`, `search for report`, `list files`, `delete …` |
| **Web** | `open youtube.com`, `search google for cats`, `weather in London` (free, no key) |
| **Siri-style** | `what time is it`, `what's the date`, `set a timer for 5 minutes`, `remind me to call mom`, `calculate 12 plus 8` |
| **Notes** | `take a note saying buy milk` → `Documents\Nerv Notes.txt` |
| **Startup** | `start nerv on startup` |
| **Help** | `help` |

### Custom commands
Edit `custom_commands.json` — anything you say maps to an app, folder, or URL:
```json
{ "open my projects": "C:\\Users\\You\\Documents\\Projects" }
```

### Hotkeys (global, work in any app)
| Key | Action |
|---|---|
| `Ctrl+Alt+N` | Push-to-talk |
| `Ctrl+Alt+M` | Toggle listening on/off |
| `Ctrl+Alt+G` | Show number grid |

---

## 🔐 Permissions & "full access"

- `run.bat` / the desktop shortcut **auto-elevate to Administrator** (UAC prompt) — Nerv can then control any window, any app, system settings, and power actions.
- Say `start nerv on startup` to add Nerv to Windows startup.
- Everything is **offline by default**: Vosk STT + Windows SAPI TTS. The only network calls are the free, key-less ones you ask for (`weather`, `search`) — and even those are optional.

## 🧩 Architecture

```
Microphone ──► Vosk (offline STT) ──► Router (commands.py) ──► actions.py ──► Windows
                                        │  ▲
                                        ▼  │  pyttsx3 (offline TTS)
                                     HUD (Tkinter) + Grid overlay + Tray
```

| File | Role |
|---|---|
| `nerv/listener.py` | Vosk offline STT (+ free fallback) |
| `nerv/speaker.py` | Offline TTS via Windows SAPI |
| `nerv/commands.py` | Voice → action router (all macOS commands) |
| `nerv/actions.py` | Every Windows action: apps, windows, system, files, web, power |
| `nerv/hud.py` | Always-on-top HUD + numbered grid overlay |
| `nerv/main.py` | Wiring, hotkeys, tray icon |
| `config.json` | Wake words, hotkeys, voice, HUD settings |

## 🧪 Tests
```bat
pip install pytest
python -m pytest tests/ -v
```

## ⚠️ Notes
- **Microphone permission**: allow mic access when Windows asks (Settings → Privacy → Microphone).
- **First run**: the Vosk model download is the only internet step; after that Nerv works in airplane mode.
- **Accuracy**: speak clearly; `config.json` → `sample_rate` can be raised to 44100 if your mic prefers it.
- Built for Windows 10/11. Code is OS-guarded so tests pass anywhere.
