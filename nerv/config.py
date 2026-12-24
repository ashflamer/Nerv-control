"""Configuration — no API keys required. Everything offline by default."""
from __future__ import annotations
import json, os, sys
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
    stt_engine: str = "vosk"               # vosk (offline) | speech_recognition (free, no key) | auto
    vosk_model_path: str = str(VOSK_MODEL_DIR)
    sample_rate: int = 16000
    tts_rate: int = 175
    tts_voice: str = ""                    # "" = default Windows voice
    speak_responses: bool = True
    hud_always_on_top: bool = True
    hud_opacity: float = 0.92
    start_minimized_to_tray: bool = False
    run_at_startup: bool = False
    admin_mode: bool = True                # auto-elevate helpers where possible
    weather_city: str = ""                 # "" = auto via wttr.in (free, no key)
    notes_file: str = str(Path.home() / "Documents" / "Nerv Notes.txt")
    log_file: str = str(ROOT / "nerv.log")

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
    """User-defined commands: {"open my folder": "explorer C:\\\\Users\\\\me\\\\Docs"}"""
    if CUSTOM_COMMANDS_PATH.exists():
        try:
            return json.loads(CUSTOM_COMMANDS_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}

def is_windows() -> bool:
    return sys.platform.startswith("win")
