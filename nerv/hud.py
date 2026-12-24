"""Tkinter HUD + macOS-style numbered grid overlay (Voice Control 'Show Numbers').
Runs in its own thread; thread-safe via queue. Headless-safe: if no display, logs only.
"""
from __future__ import annotations
import queue, threading

class HUD:
    def __init__(self, settings):
        self.s = settings
        self.q: queue.Queue = queue.Queue()
        self._grid = None
        self._root = None
        self._transcript = None
        self._status = None
        self._level = None
        self.grid_state = {"level": 0, "bounds": None}  # level 0 = full screen

    # ---- thread-safe API (called from listener/router threads) ----
    def log(self, msg: str): self.q.put(("log", msg))
    def set_status(self, msg: str): self.q.put(("status", msg))
    def set_level(self, v: float): self.q.put(("level", v))
    def show_grid(self): self.q.put(("grid", None))
    def hide_grid(self): self.q.put(("hide_grid", None))
    def grid_click(self, n: int): self.q.put(("grid_click", n))

    # ---- UI thread ----
    def run(self):
        try:
            import tkinter as tk
        except Exception as e:
            print(f"[hud] tkinter unavailable ({e}) — running headless, voice still works.")
            while True: threading.Event().wait(3600)
            return
        self.tk = tk
        root = tk.Tk(); self._root = root
        root.title("Nerv — Voice Control")
        root.attributes("-topmost", True)
        try: root.attributes("-alpha", self.s.hud_opacity)
        except Exception: pass
        root.geometry("420x260+20+20"); root.resizable(False, False)
        root.configure(bg="#0b0f1a")
        self._status = tk.Label(root, text="● Listening… say 'Hey Nerv'", fg="#4ade80", bg="#0b0f1a", font=("Segoe UI", 11, "bold"), anchor="w")
        self._status.pack(fill="x", padx=12, pady=(10, 2))
        self._transcript = tk.Text(root, height=9, bg="#111827", fg="#e5e7eb", font=("Consolas", 9), wrap="word", state="disabled")
        self._transcript.pack(fill="both", expand=True, padx=12, pady=6)
        bar = tk.Frame(root, bg="#0b0f1a"); bar.pack(fill="x", padx=12, pady=(0, 10))
        tk.Button(bar, text="🎤 Push-to-talk", command=lambda: self.q.put(("ptt", None)), bg="#1f2937", fg="white").pack(side="left")
        tk.Button(bar, text="🔢 Grid", command=self.show_grid, bg="#1f2937", fg="white").pack(side="left", padx=6)
        tk.Button(bar, text="❓ Help", command=lambda: self.log("Say: Hey Nerv, help"), bg="#1f2937", fg="white").pack(side="left")
        tk.Button(bar, text="✕ Quit", command=root.destroy, bg="#7f1d1d", fg="white").pack(side="right")
        self._level = tk.Canvas(root, height=6, bg="#111827", highlightthickness=0); self._level.pack(fill="x", padx=12, pady=(0, 8))
        self._level.create_rectangle(0, 0, 0, 6, fill="#22c55e", tags="fill")
        root.protocol("WM_DELETE_WINDOW", root.destroy)
        self._poll(); root.mainloop()

    def _poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log" and self._transcript:
                    self._transcript.configure(state="normal"); self._transcript.insert("end", val + "\n")
                    self._transcript.see("end"); self._transcript.configure(state="disabled")
                elif kind == "status" and self._status: self._status.configure(text=val)
                elif kind == "level" and self._level:
                    w = self._level.winfo_width() or 396
                    self._level.coords("fill", 0, 0, int(w * min(1.0, val * 4)), 6)
                elif kind == "grid": self._open_grid()
                elif kind == "hide_grid": self._close_grid()
                elif kind == "grid_click": self._grid_click(val)
                elif kind == "ptt": self.log("Push-to-talk: hold Ctrl+Alt+N and speak.")
        except queue.Empty: pass
        if self._root:
            try: self._root.after(80, self._poll)
            except Exception: pass

    # ---- Grid overlay (macOS Voice Control numbers) ----
    def _open_grid(self):
        if self._grid: return
        tk = self.tk; root = self._root
        w, h = root.winfo_screenwidth(), root.winfo_screenheight()
        bounds = self.grid_state["bounds"] or (0, 0, w, h)
        x0, y0, x1, y1 = bounds
        win = tk.Toplevel(root); self._grid = win
        win.title("Nerv Grid — say a number"); win.attributes("-topmost", True)
        win.geometry(f"{x1-x0}x{y1-y0}+{x0}+{y0}"); win.configure(bg="#000000")
        try: win.attributes("-alpha", 0.35)
        except Exception: pass
        self.grid_state["bounds"] = bounds
        for r in range(3):
            for c in range(3):
                n = r * 3 + c + 1
                b = tk.Button(win, text=str(n), font=("Segoe UI", 28, "bold"), bg="#1e3a5f", fg="white",
                              command=lambda n=n: self._grid_click(n))
                b.grid(row=r, column=c, sticky="nsew")
                win.grid_rowconfigure(r, weight=1); win.grid_columnconfigure(c, weight=1)
        tk.Label(win, text="Say a number to zoom in, then a number to click  •  'hide grid' to close",
                 bg="black", fg="yellow", font=("Segoe UI", 12)).grid(row=3, column=0, columnspan=3, sticky="ew")

    def _close_grid(self):
        if self._grid:
            try: self._grid.destroy()
            except Exception: pass
            self._grid = None; self.grid_state = {"level": 0, "bounds": None}

    def _grid_click(self, n: int):
        if not self._grid: return
        x0, y0, x1, y1 = self.grid_state["bounds"] or (0, 0, self._root.winfo_screenwidth(), self._root.winfo_screenheight())
        r, c = divmod(n - 1, 3)
        w, h = (x1 - x0) // 3, (y1 - y0) // 3
        cx, cy = x0 + c * w + w // 2, y0 + r * h + h // 2
        if self.grid_state["level"] == 0:
            # zoom into that cell
            self.grid_state = {"level": 1, "bounds": (x0 + c * w, y0 + r * h, x0 + (c + 1) * w, y0 + (r + 1) * h)}
            self._close_grid(); self._open_grid()
            self.log(f"Zoomed to zone {n}. Say another number to click.")
        else:
            from . import actions; actions.click(cx, cy); self._close_grid()
            self.log(f"Clicked zone {n} at {cx},{cy}.")
