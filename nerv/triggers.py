"""Custom voice & gesture triggers (Skydive-style cues):

* Voice triggers   — "when I say good morning, open chrome" -> custom audio cues run any action.
* Snap trigger     — a finger snap on the mic wakes Nerv / runs a custom action (transient detection).
* Camera gestures  — optional webcam cues (look left/right) if opencv is installed. Graceful no-op.

All detection runs in RAM only — no audio/video is ever recorded or stored.
"""
from __future__ import annotations
import threading, time

# ---------------- snap detection (mic transient) ----------------
class SnapDetector:
    """Listens to mic levels; a sharp short spike (finger snap / clap) fires the callback."""

    def __init__(self, settings, on_snap):
        self.s = settings; self.on_snap = on_snap
        self._running = False; self._thread = None
        self._last_fire = 0.0
        self.threshold = 0.35          # spike level (0..1)
        self.silence_needed = 0.5      # must be quiet before the spike (so speech doesn't trigger)

    def start(self):
        if self._running: return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True); self._thread.start()

    def stop(self): self._running = False

    def feed_level(self, level: float):
        """Alternative feed: the Listener already computes mic levels — it can push them here."""
        now = time.time()
        if level > self.threshold and now - self._last_fire > 1.5:
            self._last_fire = now
            try: self.on_snap()
            except Exception: pass

    def _loop(self):
        try:
            import numpy as np, sounddevice as sd
        except Exception:
            return
        sr = 16000; win = 1600  # 100 ms windows
        quiet_since = time.time()
        def cb(indata, frames, t, status):
            nonlocal quiet_since
            lvl = float(abs(np.frombuffer(bytes(indata), dtype=np.int16)).mean()) / 32768.0
            now = time.time()
            if lvl < 0.02:
                quiet_since = now
            elif lvl > self.threshold and now - quiet_since > self.silence_needed and now - self._last_fire > 1.5:
                self._last_fire = now
                try: self.on_snap()
                except Exception: pass
        try:
            with sd.RawInputStream(samplerate=sr, blocksize=win, dtype="int16", channels=1, callback=cb):
                while self._running: time.sleep(0.2)
        except Exception as e:
            print(f"[snap] mic unavailable: {e}")

# ---------------- camera look-gestures (optional) ----------------
class CameraGestures:
    """Optional: look left / look right on webcam -> run callbacks (e.g. switch camera/monitor).
    Needs opencv-python (free). Without it, silently disabled. Frames never touch disk."""

    def __init__(self, settings, on_look_left=None, on_look_right=None):
        self.s = settings
        self.on_look_left = on_look_left; self.on_look_right = on_look_right
        self._running = False; self._thread = None

    def available(self) -> bool:
        try:
            import cv2  # noqa: F401  (availability check)
            return True
        except Exception:
            return False

    def start(self):
        if self._running or not self.available(): return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True); self._thread.start()

    def stop(self): self._running = False

    def _loop(self):
        try:
            import cv2
            cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
            cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
            last_fire = 0.0
            while self._running:
                ok, frame = cap.read()
                if not ok: break
                h, w = frame.shape[:2]
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                faces = cascade.detectMultiScale(gray, 1.2, 5, minSize=(80, 80))
                now = time.time()
                if len(faces) and now - last_fire > 3.0:
                    (x, y, fw, fh) = faces[0]
                    cx = x + fw / 2
                    if cx < w * 0.28 and self.on_look_left:
                        last_fire = now; self.on_look_left()
                    elif cx > w * 0.72 and self.on_look_right:
                        last_fire = now; self.on_look_right()
                time.sleep(0.2)
            cap.release()
        except Exception as e:
            print(f"[camera-gestures] {e} — disabled")

# ---------------- voice trigger storage ----------------
def add_voice_trigger(settings, phrase: str, action: str):
    d = dict(getattr(settings, "voice_triggers", {}) or {})
    d[phrase.strip().lower()] = action.strip()
    settings.voice_triggers = d
    try: settings.save()
    except Exception: pass
    return d

def match_voice_trigger(settings, text: str) -> str | None:
    d = getattr(settings, "voice_triggers", {}) or {}
    t = text.strip().lower()
    if t in d: return d[t]
    for phrase, act in d.items():
        if phrase and phrase in t:
            return act
    return None
