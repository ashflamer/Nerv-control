# Nerv — Full Voice Control + Offline AI Computer Use for Windows 🎤🖥️

**macOS Voice Control + Siri + real-time AI computer use, rebuilt for Windows. 100% offline. Zero API keys. Your GPU, your rules.**

Say **"Hey Nerv, open Chrome"** and your whole laptop obeys — or say **"Hey Nerv, do \<any task\>"** and Nerv *sees your live screen, thinks with a free local model on your GPU, and operates the computer for you.* No cloud, no subscription, no key. Speech (Vosk), voice replies (Windows SAPI), and the AI brain (Ollama / llama.cpp) all run entirely on your machine.

---

## ⚡ Quick start (Windows)

```bat
1. Right-click install.bat  →  Run as administrator   (one-time setup)
2. Double-click the "Nerv" shortcut on your Desktop
3. Say:  "Hey Nerv, open Notepad"   or   "Hey Nerv, help"   🎉
```

**Unlock the AI computer use (free offline model on your GPU):**
```bat
You don't have to do anything. On first run, Nerv installs its own free AI by itself:
it detects your GPU **and** system RAM, installs Ollama if needed, downloads the
model that fits YOUR hardware, and tells you by voice when it's ready.
(Watch it happen in a terminal any time: setup_brain.bat  — or say "Hey Nerv, set up your brain")
```
One-time download of a **free** open model sized to your hardware. After that it's **100% offline forever**. Works on NVIDIA, AMD, or even CPU-only. If the download can't finish (no internet yet), Nerv keeps working by voice and **retries by itself on every start** until it succeeds.

**Manual setup:**
```bat
pip install -r requirements.txt
python download_model.py            # offline speech model (~40 MB, one-time)
python download_model.py --brain    # free offline AI brain on your GPU (optional but awesome)
python main.py
```

---

## 🤖 AI Computer Use (offline, on your GPU)

| Feature | How it works in Nerv |
|---|---|
| **Live screen streaming** | Continuous video-style feed of your desktop (8 fps, RAM only) — Nerv reacts instantly, no slow screenshot loops |
| **Sees your screen** | Free offline vision model (moondream / qwen2.5-VL) — say `what's on my screen` |
| **Live voice streaming** | Mic processed in real time while you speak |
| **Early action execution** | Obvious commands (`open notepad`, `volume up`) start executing **while you're still speaking** |
| **Seamless talk ⇄ typing** | Press `Ctrl+D` any time to type instead of talk — and back again |
| **Mid-task steering** | Nerv is working? Just say/type corrections — they're injected live ("actually use the blue folder") |
| **Custom voice & gesture triggers** | `when I say good morning, open chrome` · `enable snap trigger` (finger snap wakes Nerv) · optional webcam look-gestures |
| **Real-time language interpretation** | `interpret to Spanish` — everything you speak is typed on-screen in Spanish, live. 25+ languages (Spanish, Tamil, Hindi, Japanese…) |
| **Full UI automation** | `do <any task>` — clicks, types, scrolls, fills forms, organizes files, navigates windows across apps |
| **On-screen overlays & annotations** | Nerv draws arrows, circles, highlights and text labels **on top of your apps** |
| **Customizable overlay appearance** | `overlay color to yellow` · `set overlay background blue` (or edit `config.json`) |
| **"Show Me" coaching** | `show me how to <task>` — Nerv guides you step-by-step with pulsing highlights instead of taking over. Say `do it for me` to hand over control |
| **Deliberate / Balanced / Fast** | `set speed to fast` — cursor & typing speed in three tiers |
| **Default / Fastest model speed** | `set speed to fastest` — switches to the snappier small model for rapid action |
| **Compact floating panel** | Slim panel at **top-center**, drag it anywhere — it snaps to either top corner |
| **Global summon shortcut** | `Ctrl+Space` — summon Nerv from inside any app (customizable in `config.json`) |
| **Automatic human yield** | The instant **you** move the mouse or type, Nerv pauses and hands control back — resumes when you stop |
| **Instant emergency stop** | **Esc twice within 1 second** (or the red ■ Stop button, or say `stop`) — halts the task instantly without closing the app |
| **Sensitive action confirmations** | Before sending messages/emails, deleting files, paying, posting, or shutdown — Nerv pauses: *"This is about to… Should I continue? Say yes or no."* |
| **Zero media retention** | Screen video and voice audio are **never recorded or stored** — RAM only, discarded instantly. Only short text action summaries go to the local log. Say `do you record me` to hear this |
| **Windows 10 / 11** | Built for Windows 10 (19041+) and Windows 11 |
| **Granular permissions** | Runs as Administrator only because *you* asked for full access — you grant mic/screen/input at install |

---

## 🗣️ What you can say (complete command table)

| Category | Commands |
|---|---|
| **Wake word** | `Hey Nerv, …` / `Hey computer, …` |
| **AI computer use** | `do <any task>` · `show me how to <task>` · `do it for me` · `stop` |
| **Screen vision** | `what's on my screen` · `click on <text>` |
| **Interpretation** | `interpret to Spanish/Tamil/Hindi…` · `stop interpreting` · `translate <text> to <language>` |
| **Speed & overlay** | `set speed to deliberate/balanced/fast/fastest` · `overlay color to red` · `clear annotations` |
| **Triggers** | `when I say good morning, open chrome` · `enable snap trigger` |
| **Mode** | `switch to typing` / `switch to voice` (or `Ctrl+D` anytime) |
| **Apps** | `open Chrome`, `close Notepad` (45+ apps built in) |
| **Windows** | `minimize`, `maximize`, `snap left/right`, `switch window`, `show desktop`, `new desktop` |
| **Grid / mouse** | `show numbers` → number to zoom → number to click · `click` · `drag…` · `scroll down` |
| **Keyboard & dictation** | `press enter`, `press control and c`, `type hello world`, `copy/paste/undo/redo/save` |
| **System** | `volume up/down/mute`, `set brightness to 80`, `turn wifi off`, `bluetooth on`, `dark mode` |
| **Power** | `lock`, `sleep`, `shutdown`, `restart`, `cancel shutdown` |
| **Media & calls** | `play`, `pause`, `next song`, `play rathinamo`, `play believer on youtube`, `video call mom`, `call dad on whatsapp` |
| **Multi-step ("and/then")** | ANY action combo: `open spotify and play rathinamo` · `open whatsapp and video call mom` · `open youtube and search lofi` (searches ON youtube) · `open chrome and search best laptops` · `turn on wifi and open chrome` · `open notepad and type hello` · 3-step chains — context-aware, runs in order |
| **Natural language** | `can you please open notepad` · `could you tell me the weather in chennai` · `i want you to open spotify and play rathinamo` — politeness/filler understood, `turn on wifi` = `turn wifi on` |
| **Messaging** | `text mom saying i will be late` — WhatsApp: opens the chat, types, sends |
| **Research in a browser** | `show me the research papers for app development in chrome` (opens Google Scholar in Chrome and shows results) · `search dogs in firefox` |
| **Files** | `create folder called Projects`, `search for report`, `list files`, `delete …` |
| **Web** | `open youtube.com`, `search google for cats`, `weather in London` (free, no key) |
| **Siri-style** | `what time is it`, `what's the date`, `set a timer for 5 minutes`, `remind me to…`, `calculate 12 plus 8`, `take a note saying buy milk` |
| **Brain & privacy** | `brain status` · `do you record me` · `ask <any question>` |
| **Help** | `help` |

### Custom commands & triggers
Edit `custom_commands.json` — anything you say maps to an app, folder, or URL:
```json
{ "open my projects": "C:\\Users\\You\\Documents\\Projects" }
```
Or by voice: `when I say good morning, open chrome` — saved automatically.

### Hotkeys (global, work in any app)
| Key | Action |
|---|---|
| `Ctrl+Space` | Summon Nerv from any app (customizable → `launch_key`) |
| `Ctrl+D` | Seamless talk ⇄ type switching |
| `Ctrl+Alt+N` | Push-to-talk |
| `Ctrl+Alt+M` | Toggle listening on/off |
| `Ctrl+Alt+G` | Show number grid |
| `Esc ×2 (1s)` | **Instant emergency stop** of the current task |

---

## 🧠 Your free offline GPU brain — installs & runs itself

Nerv's AI brain is **free open-source software** running **on your GPU**. It chooses the model from **both your GPU VRAM and your system RAM**, so it always fits and never chokes the machine:

| Your hardware | Auto-selected text model | Vision model | Context window |
|---|---|---|---|
| ≤ 4 GB VRAM | qwen2.5:3b | moondream | auto-sized to RAM |
| ≤ 8 GB VRAM | qwen2.5:7b | qwen2.5vl:3b | auto-sized to RAM |
| ≤ 16 GB VRAM | qwen2.5:14b | qwen2.5vl:7b | auto-sized to RAM |
| ≤ 24 GB VRAM | qwen2.5:32b | qwen2.5vl:7b | auto-sized to RAM |
| > 24 GB VRAM | qwen3:32b | qwen2.5vl:7b | auto-sized to RAM |
| No GPU, lots of RAM | qwen2.5:7b (runs on CPU) | moondream | auto-sized to RAM |
| No GPU, little RAM | qwen2.5:1.5b (runs on CPU) | moondream | auto-sized to RAM |

- Backends: **Ollama** (free, auto-installed by Nerv itself on first run) or **llama.cpp + GGUF** (`brain_backend: "llama_cpp"` + drop a `.gguf` into `models/`).
- Model speed tiers: `model_speed: "fastest"` swaps to a smaller, faster model for rapid actions.
- Cursor/typing tiers: `speed_mode: "deliberate" | "balanced" | "fast"`.
- **After the one-time download, unplug your internet — everything keeps working.**

## 🛟 Fallback & memory-safety system — it NEVER dies, NEVER fills your RAM

Nerv is built to keep running no matter what. Every layer has a fallback:

**RAM stays flat, forever (long conversations don't fill memory):**
- **Context manager** — old turns are folded into a tiny rolling summary; only a sliding window of recent turns is ever sent. Hard character budget enforced on *every single request*, sized to your RAM/GPU. Talk for 10 hours — memory usage doesn't grow.
- **Context window auto-sized** to your hardware (2k–16k tokens), never bigger than your machine can hold.
- **Idle unload** — the model leaves RAM/VRAM after `model_idle_unload_seconds` (default 5 min) of not being used, and silently reloads on demand.

**RAM guard (watches your memory every 5 seconds):**
1. RAM climbs → **shrinks the context budget** instantly
2. Still high → **evicts the model from RAM/VRAM** (frees gigabytes in one second)
3. Still high → **steps down to a smaller model** automatically, mid-conversation
4. Extreme case → LLM pauses, **voice commands keep working 100%** — Nerv never dies, and relaxes back automatically when RAM frees up

**Model fallback ladder:** big model fails (missing, out of memory, crash) → smaller → tiny (1.5B) → CPU model → rule-based commands. Every rung keeps Nerv alive and useful. Mid-task AI death? The agent finishes the task the simple way instead of crashing.

**Component watchdogs:** Ollama crashed or hung → **restarted automatically** and the request is retried. Speech engine crashes → **listener supervisor restarts it** (typed commands via Ctrl+D work even if the mic ever fails). Voice engine missing → **PowerShell SAPI fallback** → text-only HUD. Screen stream dies → restarted. Any unexpected error → **global crash guard logs it and keeps running**.

**Setup fallbacks:** no internet on first run → everything rule-based works immediately, AI setup **retries itself with backoff on every start** until it succeeds. Ollama auto-install: winget → official silent installer → clear instructions.

---

## 🔐 Permissions & privacy ("full access", zero retention)

- `run.bat` / the desktop shortcut **auto-elevate to Administrator** (UAC prompt) — Nerv can then control any window, any app, system settings, and power actions. That is the full access you asked for, and you grant it at launch.
- **Zero media retention by default**: screen frames and mic audio live only in RAM and are overwritten continuously — nothing is ever written to disk. The log contains short text summaries of actions only (`retain_media: false`).
- Sensitive actions (send, delete, pay, post, shutdown) always pause for your confirmation (`confirm_sensitive: true`).
- The instant you touch mouse or keyboard, Nerv yields control to you (`human_yield: true`).

## 🧩 Architecture

```
Mic ──► Vosk (offline STT, live partials → early actions)
Camera/Screen ──► ScreenStream (live feed, RAM only) ──┐
                                                       ▼
                              Brain (Ollama / llama.cpp — your GPU, offline)
                                                       ▼
                    TaskAgent (plan → act → steer → yield → confirm → stop)
                                                       ▼
                 pyautogui / Windows actions  +  Overlay annotations  +  HUD
                                                       ▲
                       pyttsx3 (offline TTS) + Interpreter (live translation)
```

| File | Role |
|---|---|
| `nerv/listener.py` | Vosk offline STT + early action execution on partials |
| `nerv/brain.py` | Free offline GPU LLM: GPU/VRAM detection, model tiers, text + vision |
| `nerv/vision.py` | Live screen streaming (RAM only), OCR, find-on-screen, screen describe |
| `nerv/agent.py` | Computer-use agent: steering, human yield, Esc×2 stop, confirmations, Show-Me coach |
| `nerv/overlay.py` | Click-through on-screen annotations: arrows, circles, highlights, labels |
| `nerv/translate.py` | Real-time interpretation: Argos offline MT or local-LLM translation |
| `nerv/triggers.py` | Voice triggers, finger-snap detection, optional webcam look-gestures |
| `nerv/speaker.py` | Offline TTS via Windows SAPI |
| `nerv/commands.py` | Voice → action router (all macOS + AI commands) |
| `nerv/actions.py` | Every Windows action: apps, windows, system, files, web, power, speed tiers |
| `nerv/hud.py` | Compact draggable floating panel + numbered grid + Stop button + type box |
| `nerv/main.py` | Wiring, global hotkeys, Esc×2, tray, stdin typing |
| `setup_brain.bat` / `download_model.py --brain` | Manual trigger for the same self-install Nerv does automatically |
| `nerv/brain.py` internals | ContextManager (flat-RAM chats), RamGuard (staged relief), fallback ladders, Ollama watchdog |
| `config.json` | Every setting: hotkeys, models, speeds, colors, safety switches |

## 🧪 Tests
```bat
pip install pytest
python -m pytest tests/ -v
```
57 tests, OS-independent (dry-run on non-Windows): wake-word gating, apps, calculator, dictation, grid, timers, early execution, hardware-aware model choice (GPU+RAM), context manager bounded memory, RAM guard stages, fallback ladders, speaker/agent/brain survival under failure, compound multi-step commands, song play, WhatsApp calls, browser-specific research search, plus audit regressions (mouse/drag, cancel shutdown, pre-setup model pick, self-yield guard, sleep/wake), agent safety (stop/steer/confirm/sensitive detection), interpretation, triggers, speed tiers, overlay colors, privacy.

## ⚠️ Notes
- **Microphone permission**: allow mic access when Windows asks (Settings → Privacy → Microphone).
- **First run**: speech model + AI model downloads are the only internet steps; after that Nerv works in airplane mode.
- **Optional free add-ons** (in `requirements.txt`): `rapidocr-onnxruntime` (click any text on screen), `argostranslate` (fully offline translation), `opencv-python` (webcam gestures).
- Built for Windows 10/11. Code is OS-guarded so tests pass anywhere.
