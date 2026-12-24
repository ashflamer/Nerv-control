"""Configuration — no API keys required. Everything offline by default."""
from __future__ import annotations
import json, sys
from dataclasses import dataclass, field, asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"
CUSTOM_COMMANDS_PATH = ROOT / "custom_commands.json"
VOSK_MODEL_DIR = ROOT / "models" / "vosk-model-small-en-us-0.15"

WAKE_WORDS = ["hey nerv", "nerv", "hey computer", "computer", "hey assistant"]

# macOS Voice Control -> Windows parity map (documented in README)
APPS = {
    "notepad": "notepad.exe", "calculator": "calc.exe", "paint": "mspaint.exe",
    "explorer": "explorer.exe", "file explorer": "explorer.exe", "files": "explorer.exe",
    "chrome": "chrome.exe", "google chrome": "chrome.exe", "edge": "msedge.exe",
    "microsoft edge": "msedge.exe", "firefox": "firefox.exe",
    "spotify": "spotify.exe", "vlc": "vlc.exe", "media player": "wmplayer.exe",
    "settings": "ms-settings:", "control panel": "control.exe",
    "task manager": "taskmgr.exe", "terminal": "wt.exe", "command prompt": "cmd.exe",
    "powershell": "powershell.exe", "word": "winword.exe", "excel": "excel.exe",
    "powerpoint": "powerpnt.exe", "outlook": "outlook.exe", "teams": "ms-teams.exe",
    "discord": "discord.exe", "steam": "steam.exe", "code": "code.exe",
    "visual studio code": "code.exe", "zoom": "zoom.exe", "slack": "slack.exe",
    "whatsapp": "whatsapp.exe", "telegram": "telegram.exe",
    "camera": "microsoft.windows.camera:", "photos": "microsoft.windows.photos:",
    "store": "microsoft.windows.store:", "mail": "microsoft.windows.mail:",
    "maps": "windowsmaps:", "weather app": "microsoft.windows.weather:",
    "clock": "microsoft.windows.clock:", "snipping tool": "snippingtool.exe",
    "recorder": "soundrecorder.exe", "voice recorder": "soundrecorder.exe",
    "sticky notes": "stickynot.exe", "magnifier": "magnify.exe",
    "on screen keyboard": "osk.exe", "registry editor": "regedit.exe",
    "device manager": "devmgmt.msc", "disk cleanup": "cleanmgr.exe",
    "event viewer": "eventvwr.msc", "services": "services.msc",
    "computer management": "compmgmt.msc", "disk management": "diskmgmt.msc",
    "bluetooth settings": "ms-settings:bluetooth", "wifi settings": "ms-settings:network-wifi",
    "display settings": "ms-settings:display", "sound settings": "ms-settings:sound",
    "personalization": "ms-settings:personalization", "privacy settings": "ms-settings:privacy",
    "update settings": "ms-settings:windowsupdate", "about": "ms-settings:about",
    "system settings": "ms-settings:", "windows settings": "ms-settings:",
}

@dataclass
class Settings:
    wake_words: list = field(default_factory=lambda: list(WAKE_WORDS))
    wake_word_enabled: bool = True
    always_listening: bool = True
    push_to_talk_key: str = "ctrl+alt+n"   # hold / toggle
    toggle_listening_key: str = "ctrl+alt+m"
    grid_key: str = "ctrl+alt+g"
    # --- Skydive-style shortcuts (global, work from any app) ---
    launch_key: str = "ctrl+space"         # summon Nerv from inside any app (customizable)
    mode_switch_key: str = "ctrl+d"        # seamless talk <-> type switching
    stt_engine: str = "vosk"               # vosk (offline) | speech_recognition (free, no key) | auto
    vosk_model_path: str = str(VOSK_MODEL_DIR)
    sample_rate: int = 16000
    tts_rate: int = 175
    tts_voice: str = ""                    # "" = default Windows voice
    speak_responses: bool = True
    hud_always_on_top: bool = True
    hud_opacity: float = 0.92
    hud_compact: bool = True               # compact floating panel (drag to any top corner)
    start_minimized_to_tray: bool = False
    run_at_startup: bool = False
    admin_mode: bool = True                # auto-elevate helpers where possible
    weather_city: str = ""                 # "" = auto via wttr.in (free, no key)
    notes_file: str = str(Path.home() / "Documents" / "Nerv Notes.txt")
    log_file: str = str(ROOT / "nerv.log")
    # --- offline GPU brain (free local LLM, powers computer-use agent) ---
    brain_backend: str = "auto"            # auto | ollama | llama_cpp | none   (all free, all offline)
    ollama_host: str = "http://127.0.0.1:11434"
    llm_model: str = ""                    # "" = auto-pick best FREE model for your GPU VRAM + system RAM
    vision_model: str = ""                 # "" = auto-pick free vision model sized to your hardware
    gpu_auto: bool = True                  # detect GPU + RAM, pick model size automatically
    model_speed: str = "default"           # default | fastest  (fastest = smaller model, more clicks/min)
    auto_setup: bool = True                # Nerv installs Ollama + downloads the right model BY ITSELF on first run
    # --- memory safety & fallbacks (never dies, never fills RAM) ---
    max_context_chars: int = 0             # 0 = auto-sized to your RAM/GPU; conversation is auto-slimmed forever
    ram_limit_percent: int = 85            # RAM guard: above this Nerv shrinks context -> unloads -> smaller model
    model_idle_unload_seconds: int = 300   # model leaves RAM/VRAM after idle minutes, reloads on demand (0 = never)
    fallback_enabled: bool = True          # full fallback ladders: big model -> small -> tiny -> CPU -> rule-based
    # --- computer-use agent (Skydive core) ---
    agent_max_steps: int = 25              # safety cap per task
    human_yield: bool = True               # pause the instant YOU move mouse / type
    yield_resume_seconds: float = 2.0      # resume after you stop touching the mouse/keyboard
    esc_double_stop: bool = True           # Esc twice within 1s = instant emergency stop
    confirm_sensitive: bool = True         # ask before send/delete/pay/shutdown...
    # --- speed tiers: deliberate | balanced | fast ---
    speed_mode: str = "balanced"
    # --- overlays & annotations (customizable appearance) ---
    overlay_text_color: str = "#ffffff"
    overlay_bg_color: str = "#1d4ed8"
    overlay_accent_color: str = "#facc15"
    # --- live perception ---
    screen_stream_fps: float = 8.0         # continuous live screen feed (RAM only, never saved)
    retain_media: bool = False             # ZERO retention by default: no screen video / audio stored
    # --- triggers & interpretation ---
    snap_trigger_enabled: bool = False     # finger-snap on mic triggers Nerv (voice/gesture cue)
    snap_action: str = "listen"            # listen | toggle_listening | custom phrase
    camera_gestures: bool = False          # optional webcam look left/right gestures (needs opencv)
    voice_triggers: dict = field(default_factory=dict)   # {"good morning": "open chrome"} custom cues
    interpret_target: str = ""             # live translation target language ("" = off)

    @classmethod
    def load(cls) -> "Settings":
        s = cls()
        if CONFIG_PATH.exists():
            try:
                data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                for k, v in data.items():
                    if hasattr(s, k):
                        setattr(s, k, v)
            except Exception:
                pass
        return s

    def save(self):
        CONFIG_PATH.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

def load_custom_commands() -> dict:
    """User-defined commands: {"open my folder": "explorer ..."}"""
    if CUSTOM_COMMANDS_PATH.exists():
        try:
            data = json.loads(CUSTOM_COMMANDS_PATH.read_text(encoding="utf-8"))
            return {k.strip().lower(): v for k, v in data.items()
                    if not str(k).startswith("_") and isinstance(v, str)}  # _comment etc. are not commands
        except Exception:
            return {}
    return {}
def is_windows() -> bool:
    return sys.platform.startswith("win")
