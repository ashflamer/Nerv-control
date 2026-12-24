"""On-screen overlays & annotations (Skydive-style) — arrows, circles, highlights, text labels,
drawn LIVE on top of your apps. Click-through, transparent, colors customizable by voice.

Also powers "Show Me" coaching (agent.py): Nerv circles where you should click, step by step,
instead of taking over. Tkinter-based, headless-safe (no display -> prints instead).
"""
from __future__ import annotations
import queue, threading, time

class Overlay:
    def __init__(self, settings):
        self.s = settings
        self.q: queue.Queue = queue.Queue()
        self._win = None; self._canvas = None; self._root = None
        self._thread = None; self.ready = False
        self.enabled = True

    # ---------- thread-safe public API ----------
    def arrow(self, x, y, text: str = "", ms: int = 4000):
        self.q.put(("arrow", (int(x), int(y), text, ms)))
    def circle(self, x, y, r=40, text: str = "", ms: int = 4000):
        self.q.put(("circle", (int(x), int(y), int(r), text, ms)))
    def highlight(self, x, y, w, h, text: str = "", ms: int = 4000):
        self.q.put(("rect", (int(x), int(y), int(w), int(h), text, ms)))
    def label(self, x, y, text: str, ms: int = 4000):
        self.q.put(("label", (int(x), int(y), text, ms)))
    def clear(self): self.q.put(("clear", None))
    def set_colors(self, text_color=None, bg_color=None, accent_color=None):
        if text_color: self.s.overlay_text_color = text_color
        if bg_color: self.s.overlay_bg_color = bg_color
        if accent_color: self.s.overlay_accent_color = accent_color

    # ---------- UI thread ----------
    def start(self):
        if self._thread: return
        self._thread = threading.Thread(target=self._run, daemon=True); self._thread.start()

    def _run(self):
        try:
            import tkinter as tk
        except Exception:
            print("[overlay] tkinter unavailable — annotations will be logged only.")
            while True:
                try: kind, val = self.q.get(timeout=1)
                except queue.Empty: continue
                print(f"[overlay] {kind} {val}")
        self.tk = tk
        root = tk.Tk(); self._root = root
        root.withdraw()  # invisible root; overlay is a borderless Toplevel
        win = tk.Toplevel(root); self._win = win
        win.overrideredirect(True)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        win.geometry(f"{sw}x{sh}+0+0")
        win.attributes("-topmost", True)
        try:
            win.attributes("-transparentcolor", "black")   # Windows: 'black' pixels fully transparent
        except Exception:
            try: win.attributes("-alpha", 0.35)
            except Exception: pass
        win.configure(bg="black")
        self._make_clickthrough(win)
        self._canvas = tk.Canvas(win, bg="black", highlightthickness=0, bd=0)
        self._canvas.pack(fill="both", expand=True)
        self.ready = True
        self._poll(); root.mainloop()

    @staticmethod
    def _make_clickthrough(win):
        """Windows: make the overlay ignore all mouse input (clicks pass through to apps below)."""
        try:
            import ctypes
            GWL_EXSTYLE = -20
            WS_EX_LAYERED = 0x80000; WS_EX_TRANSPARENT = 0x20; WS_EX_TOOLWINDOW = 0x80
            hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
            style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE,
                                                style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW)
        except Exception:
            pass

    def _poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                try: self._draw(kind, val)
                except Exception as e: print(f"[overlay] {e}")
        except queue.Empty:
            pass
        if self._root:
            try: self._root.after(60, self._poll)
            except Exception: pass

    # ---------- drawing ----------
    def _colors(self):
        return (self.s.overlay_text_color or "#ffffff",
                self.s.overlay_bg_color or "#1d4ed8",
                self.s.overlay_accent_color or "#facc15")

    def _tag(self): return f"a{int(time.time()*1000)%10**9}"

    def _expire(self, tag, ms):
        if self._root:
            try: self._root.after(ms, lambda: self._canvas and self._canvas.delete(tag))
            except Exception: pass

    def _draw(self, kind, val):
        c = self._canvas
        if c is None:
            print(f"[overlay] {kind} {val}"); return
        fg, bg, accent = self._colors()
        if kind == "clear":
            c.delete("all"); return
        tag = self._tag()
        if kind == "arrow":
            x, y, text, ms = val
            c.create_line(x + 120, y + 120, x, y, fill=accent, width=5, arrow="last",
                          arrowshape=(18, 22, 8), tags=tag)
            if text: self._text_box(x + 130, y + 110, text, tag)
            self._expire(tag, ms)
        elif kind == "circle":
            x, y, r, text, ms = val
            c.create_oval(x - r, y - r, x + r, y + r, outline=accent, width=5, tags=tag)
            if text: self._text_box(x - r, y - r - 34, text, tag)
            self._pulse(x, y, r, tag, 3); self._expire(tag, ms)
        elif kind == "rect":
            x, y, w, h, text, ms = val
            c.create_rectangle(x, y, x + w, y + h, outline=accent, width=4, tags=tag)
            if text: self._text_box(x, y - 34, text, tag)
            self._expire(tag, ms)
        elif kind == "label":
            x, y, text, ms = val
            self._text_box(x, y, text, tag); self._expire(tag, ms)

    def _text_box(self, x, y, text, tag):
        fg, bg, _ = self._colors()
        t = self._canvas.create_text(x, y, text=text, fill=fg, anchor="w",
                                     font=("Segoe UI", 12, "bold"), tags=tag)
        bb = self._canvas.bbox(t)
        if bb:
            r = self._canvas.create_rectangle(bb[0] - 8, bb[1] - 4, bb[2] + 8, bb[3] + 4,
                                              fill=bg, outline="", tags=tag)
            self._canvas.tag_raise(t, r)

    def _pulse(self, x, y, r, tag, times):
        if times <= 0 or not self._canvas: return
        try:
            ring = self._canvas.create_oval(x - r - 12, y - r - 12, x + r + 12, y + r + 12,
                                            outline=self.s.overlay_bg_color, width=3, tags=tag)
            self._root.after(350, lambda: self._canvas and self._canvas.delete(ring))
            self._root.after(500, lambda: self._pulse(x, y, r, tag, times - 1))
        except Exception:
            pass
