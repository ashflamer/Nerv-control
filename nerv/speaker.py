"""Offline text-to-speech via Windows SAPI (pyttsx3). No API key, no internet."""
from __future__ import annotations
import threading, queue

class Speaker:
    def __init__(self, rate: int = 175, voice: str = "", enabled: bool = True):
        self.rate, self.voice, self.enabled = rate, voice, enabled
        self._q: queue.Queue = queue.Queue()
        self._engine = None
        self._thread = None
        self._lock = threading.Lock()

    def _init_engine(self):
        try:
            import pyttsx3
            e = pyttsx3.init()
            e.setProperty("rate", self.rate)
            if self.voice:
                try: e.setProperty("voice", self.voice)
                except Exception: pass
            self._engine = e
        except Exception as ex:
            self._engine = None
            print(f"[speaker] pyttsx3 unavailable ({ex}) — voice replies disabled, text HUD still works.")

    def _loop(self):
        self._init_engine()
        while True:
            text = self._q.get()
            if text is None: break
            if self._engine:
                try:
                    self._engine.say(text); self._engine.runAndWait()
                except Exception: pass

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
