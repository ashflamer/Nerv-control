"""Live screen perception — continuous video-style feed, NOT slow screenshot loops.

* ScreenStream: background thread grabs frames at `screen_stream_fps` (mss, ~free) and keeps ONLY
  the latest frame in RAM. Nothing is ever written to disk (zero media retention by default).
* Change detection so the agent reacts instantly to on-screen changes.
* Optional OCR of visible text (rapidocr/tesseract if installed; graceful no-op otherwise).
* describe_screen(): sends the live frame to the free offline vision model (brain.py).
* find_text(): locates on-screen text -> pixel coordinates, so Nerv can click "the Send button".
"""
from __future__ import annotations
import threading, time

class ScreenStream:
    def __init__(self, settings):
        self.s = settings
        self._lock = threading.Lock()
        self._frame = None          # PIL.Image, RAM only
        self._frame_small = None    # tiny copy for cheap diffing
        self._running = False
        self._thread = None
        self.frames_seen = 0
        self.changes_seen = 0
        self.last_change_ts = 0.0
        self.size = (0, 0)

    def start(self):
        if self._running: return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True); self._thread.start()

    def stop(self):
        self._running = False

    def _loop(self):
        fps = max(1.0, float(getattr(self.s, "screen_stream_fps", 8.0) or 8.0))
        delay = 1.0 / fps
        while self._running:
            t0 = time.time()
            img = grab_screen()
            if img is not None:
                small = img.resize((64, 36))
                with self._lock:
                    if self._frame_small is not None and _diff(self._frame_small, small) > 6.0:
                        self.changes_seen += 1; self.last_change_ts = time.time()
                    self._frame, self._frame_small = img, small
                    self.frames_seen += 1; self.size = img.size
            time.sleep(max(0.0, delay - (time.time() - t0)))

    def latest(self):
        """Latest live frame (PIL.Image) or None. In RAM only."""
        with self._lock:
            return self._frame

    def region(self, x, y, w, h):
        f = self.latest()
        return f.crop((x, y, x + w, y + h)) if f else None

def _diff(a, b) -> float:
    try:
        from PIL import ImageChops, ImageStat
        d = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
        return sum(ImageStat.Stat(d).mean) / 3.0
    except Exception:
        return 0.0

def grab_screen():
    """One frame of the desktop as PIL.Image, fully in memory. None if unavailable."""
    try:
        import mss
        from PIL import Image
        with mss.mss() as sct:
            mon = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            raw = sct.grab(mon)
            return Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
    except Exception:
        try:
            import pyautogui
            return pyautogui.screenshot()   # in-memory PIL image, NOT saved to disk
        except Exception:
            return None

def ocr_lines(img) -> list[dict]:
    """OCR the frame -> [{'text','box':(x,y,w,h)}]. Uses rapidocr (free, offline) or pytesseract.
    Returns [] when no OCR engine is installed — everything else still works."""
    if img is None: return []
    try:
        from rapidocr_onnxruntime import RapidOCR  # free, offline
        global _RAPID
        try: engine = _RAPID
        except NameError: engine = _RAPID = RapidOCR()
        import numpy as np
        res, _ = engine(np.array(img))
        out = []
        for box, text, conf in (res or []):
            xs = [p[0] for p in box]; ys = [p[1] for p in box]
            out.append({"text": text, "box": (int(min(xs)), int(min(ys)),
                                               int(max(xs) - min(xs)), int(max(ys) - min(ys))),
                        "conf": float(conf)})
        return out
    except Exception:
        pass
    try:
        import pytesseract
        data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
        out = []
        for i, txt in enumerate(data["text"]):
            if txt.strip():
                out.append({"text": txt, "box": (data["left"][i], data["top"][i],
                                                 data["width"][i], data["height"][i]), "conf": 1.0})
        return out
    except Exception:
        return []

def find_text(stream_or_img, needle: str) -> dict | None:
    """Find on-screen text -> {'text','box','center':(cx,cy)} or None."""
    img = stream_or_img.latest() if hasattr(stream_or_img, "latest") else stream_or_img
    needle = (needle or "").strip().lower()
    if img is None or not needle: return None
    best = None
    for item in ocr_lines(img):
        t = item["text"].lower()
        if needle in t or t in needle:
            x, y, w, h = item["box"]
            cand = {"text": item["text"], "box": item["box"], "center": (x + w // 2, y + h // 2)}
            if best is None or len(t) > len(best["text"]):
                best = cand
    return best

def describe_screen(stream, brain, question: str = "Describe what is on the screen right now, concisely.") -> str:
    """Ask the free offline vision model what's on the live screen."""
    img = stream.latest() if hasattr(stream, "latest") else stream
    if img is None: return "I can't see the screen right now."
    if brain and getattr(brain, "vision_available", False):
        from .brain import image_to_b64
        ans = brain.chat([{"role": "user", "content": question}], images_b64=[image_to_b64(img)], max_tokens=250)
        if ans: return ans
    # no vision model: fall back to OCR text summary
    lines = ocr_lines(img)
    if lines:
        return "On screen I can read: " + ", ".join(dict.fromkeys(l["text"] for l in lines))[:400]
    return ("I can see the screen but I have no vision model or OCR installed yet. "
            "Run setup_brain.bat to add the free offline vision model.")
