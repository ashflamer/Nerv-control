"""Offline text-to-speech via Windows SAPI (pyttsx3). No API key, no internet.
Fallback chain so Nerv ALWAYS speaks: pyttsx3 -> SAPI via PowerShell -> silent text HUD.
"""
from __future__ import annotations
import threading, queue, subprocess, shutil

class Speaker:
    def __init__(self, rate: int = 175, voice: str = "", enabled: bool = True):
        self.rate, self.voice, self.enabled = rate, voice, enabled
        self._q: queue.Queue = queue.Queue()
        self._engine = None
        self._thread = None
        self.backend = "none"

    def _init_engine(self):
        try:
            import pyttsx3
            e = pyttsx3.init()
            e.setProperty("rate", self.rate)
            if self.voice:
                try: e.setProperty("voice", self.voice)
                except Exception: pass
            self._engine = e
            self.backend = "pyttsx3 (SAPI offline)"
        except Exception as ex:
            self._engine = None
            # FALLBACK 2: speak through Windows SAPI directly via PowerShell (no pyttsx3 needed)
            if _sapi_available():
                self.backend = "powershell-sapi (offline fallback)"
                print(f"[speaker] pyttsx3 unavailable ({ex}) — using Windows SAPI fallback.")
            else:
                self.backend = "text-only"
                print(f"[speaker] no voice engine ({ex}) — replies will show in the HUD text instead.")

    def _loop(self):
        self._init_engine()
        while True:
            text = self._q.get()
            if text is None: break
            try:
                if self._engine:
                    try:
                        self._engine.say(text); self._engine.runAndWait()
                        continue
                    except Exception:
                        self._engine = None       # engine died mid-run -> fall through to SAPI
                if self.backend == "powershell-sapi (offline fallback)" or _sapi_available():
                    _speak_sapi(text, self.rate)
            except Exception:
                pass  # never let TTS kill Nerv

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, daemon=True); self._thread.start()

    def say(self, text: str):
        if not self.enabled or not text: return
        # drop stale backlog so replies stay snappy
        while not self._q.empty():
            try: self._q.get_nowait()
            except Exception: break
        self._q.put(text)

    def stop(self):
        self._q.put(None)

def _sapi_available() -> bool:
    try:
        import sys
        return sys.platform.startswith("win") and bool(shutil.which("powershell"))
    except Exception:
        return False

def _speak_sapi(text: str, rate: int):
    """Offline SAPI speech through PowerShell — zero extra packages. Last line: silent (HUD shows text)."""
    try:
        safe = text.replace("'", "''").replace("\n", " ")[:400]
        ps = ("Add-Type -AssemblyName System.Speech; "
              "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
              f"$s.Rate = {max(-10, min(10, (rate - 175) // 15))}; "
              f"$s.Speak('{safe}')")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen(["powershell", "-NoProfile", "-Command", ps], creationflags=flags,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass
