"""
Speech-to-text — OFFLINE by default.
  1) Vosk (offline, no key, no internet) — preferred
  2) SpeechRecognition + Google Web Speech (free, no key) — fallback if Vosk model missing
Microphone via PyAudio / sounddevice / built-in wave fallback.
"""
from __future__ import annotations
import json, queue, threading, time
from pathlib import Path

class Listener:
    def __init__(self, settings, on_transcript, on_level=None, on_early=None):
        self.s = settings
        self.on_transcript = on_transcript   # callable(str, is_final: bool)
        self.on_level = on_level
        self.on_early = on_early             # early action execution: callable(partial_text) -> None
        self.listening = False
        self._stop = threading.Event()
        self._thread = None
        self._supervisor = None
        self.engine_name = "none"
        self._early_fired = False            # one early execution per utterance (no double-fire)
        self.on_raw_level = None             # optional extra level consumer (snap detector)
        self._restarts = 0

    # ---------- Vosk path ----------
    def _run_vosk(self):
        try:
            from vosk import Model, KaldiRecognizer
            import sounddevice as sd
        except Exception as ex:
            print(f"[listener] Vosk/sounddevice missing ({ex}) — falling back to SpeechRecognition")
            return self._run_sr()
        model_path = Path(self.s.vosk_model_path)
        if not model_path.exists():
            print(f"[listener] Vosk model not found at {model_path} — downloading it automatically (one-time, ~40 MB)…")
            try:
                from download_model import setup_speech
                setup_speech()                  # Nerv sets itself up — no manual step
            except Exception as ex:
                print(f"[listener] auto-download failed ({ex})")
        if not model_path.exists():
            print("  Still missing — using free web fallback for now; will retry offline model next start.")
            return self._run_sr()
        self.engine_name = "vosk (offline)"
        print(f"[listener] Loading Vosk model… {model_path.name}")
        model = Model(str(model_path))
        rec = KaldiRecognizer(model, self.s.sample_rate)
        q: queue.Queue = queue.Queue()
        def cb(indata, frames, t, status):
            q.put(bytes(indata))
            if self.on_level or self.on_raw_level:
                try:
                    import numpy as np
                    lvl = float(abs(np.frombuffer(bytes(indata), dtype=np.int16)).mean()) / 32768.0
                    if self.on_level: self.on_level(lvl)
                    if self.on_raw_level: self.on_raw_level(lvl)
                except Exception: pass
        with sd.RawInputStream(samplerate=self.s.sample_rate, blocksize=8000, dtype="int16", channels=1, callback=cb):
            while not self._stop.is_set():
                try: data = q.get(timeout=0.2)
                except queue.Empty: continue
                if rec.AcceptWaveform(data):
                    txt = json.loads(rec.Result()).get("text", "")
                    if txt:
                        self.on_transcript(txt, True)
                        self._early_fired = False
                else:
                    txt = json.loads(rec.PartialResult()).get("partial", "")
                    if txt:
                        self.on_transcript(txt, False)
                        # EARLY ACTION EXECUTION: clear commands start running while you're still speaking
                        if self.on_early and not self._early_fired:
                            try:
                                if self.on_early(txt):
                                    self._early_fired = True
                            except Exception: pass
        return

    # ---------- SpeechRecognition fallback (free, no API key) ----------
    def _run_sr(self):
        try:
            import speech_recognition as sr
        except Exception as ex:
            print(f"[listener] SpeechRecognition missing ({ex}). Run: pip install -r requirements.txt")
            return
        self.engine_name = "speech_recognition (free web)"
        r = sr.Recognizer(); r.energy_threshold = 300; r.dynamic_energy_threshold = True
        with sr.Microphone() as src:
            r.adjust_for_ambient_noise(src, duration=1)
            while not self._stop.is_set():
                try:
                    audio = r.listen(src, timeout=5, phrase_time_limit=8)
                    txt = r.recognize_google(audio)  # free, no key
                    if txt: self.on_transcript(txt.lower(), True)
                except Exception:
                    continue

    def start(self):
        if self.listening: return
        self.listening = True; self._stop.clear()
        self._thread = threading.Thread(target=self._safe_run, daemon=True); self._thread.start()
        # supervisor: if the speech engine EVER crashes, restart it — Nerv never stops listening
        if self._supervisor is None or not self._supervisor.is_alive():
            self._supervisor = threading.Thread(target=self._supervise, daemon=True)
            self._supervisor.start()

    def _safe_run(self):
        try:
            self._run_vosk()
        except Exception as ex:
            print(f"[listener] engine error ({ex}) — supervisor will restart it.")

    def _supervise(self):
        while self.listening and not self._stop.is_set():
            time.sleep(3)
            if self.listening and (self._thread is None or not self._thread.is_alive()):
                self._restarts += 1
                if self._restarts > 20:
                    print("[listener] too many restarts — pausing voice; typed commands (Ctrl+D) still work.")
                    return
                print(f"[listener] engine stopped unexpectedly — restarting (#{self._restarts})…")
                self._stop.clear()
                self._thread = threading.Thread(target=self._safe_run, daemon=True); self._thread.start()

    def stop(self):
        self.listening = False; self._stop.set()
