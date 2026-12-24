"""Nerv HUD — compact floating panel (Skydive-style) + macOS-style numbered grid overlay.

* Compact panel floats at TOP-CENTER of the screen and can be DRAGGED to either top corner
  (or anywhere) — just like the Skydive floating panel.
* Seamless mode switching: a one-line text box — press Ctrl+D (or say "switch to typing")
  and type commands at any point, then go right back to talking.
* Red STOP button — halts the current task instantly without closing Nerv (Esc×2 works too).
* Always-on-top, mic level meter, live transcript. Runs in its own thread, headless-safe.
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
        self._entry = None
        self._expanded = False
        self.on_typed_command = None     # set by main: callable(str) — typed commands go to router
        self.on_stop = None              # set by main: callable() — red Stop button
        self.on_ptt = None               # set by main: callable() — push-to-talk
        self.grid_state = {"level": 0, "bounds": None}  # level 0 = full screen
        self.mode = "voice"              # voice | type

    # ---- thread-safe API (called from listener/router/agent threads) ----
    def log(self, msg: str): self.q.put(("log", msg))
    def set_status(self, msg: str): self.q.put(("status", msg))
    def set_level(self, v: float): self.q.put(("level", v))
    def show_grid(self): self.q.put(("grid", None))
    def hide_grid(self): self.q.put(("hide_grid", None))
    def grid_click(self, n: int): self.q.put(("grid_click", n))
    def focus_input(self): self.q.put(("focus_input", None))
    def flash_mode(self, mode: str): self.q.put(("mode", mode))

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
        root.title("Nerv")
        root.attributes("-topmost", bool(getattr(self.s, "hud_always_on_top", True)))
        try: root.attributes("-alpha", getattr(self.s, "hud_opacity", 0.92))
        except Exception: pass
        root.configure(bg="#0b0f1a")
        root.resizable(False, False)

        sw = root.winfo_screenwidth()
        compact = getattr(self.s, "hud_compact", True)
        w = 560 if compact else 420
        h = 74 if compact else 260
        x = max(0, (sw - w) // 2)      # top-center (Skydive position)
        root.geometry(f"{w}x{h}+{x}+6")

        # ---- drag handle: drag the panel anywhere / to either top corner ----
        def start_move(e): root._dx, root._dy = e.x, e.y
        def do_move(e):
            root.geometry(f"+{e.x_root - root._dx}+{e.y_root - root._dy}")
        def end_move(e):  # snap to top corners if released near them
            sw2 = root.winfo_screenwidth(); px = root.winfo_x()
            if root.winfo_y() < 60:
                if px < 120: root.geometry(f"+6+6")
                elif px > sw2 - w - 120: root.geometry(f"+{sw2 - w - 6}+6")

        bar = tk.Frame(root, bg="#0b0f1a"); bar.pack(fill="x", padx=10, pady=(6, 0))
        bar.bind("<Button-1>", start_move); bar.bind("<B1-Motion>", do_move); bar.bind("<ButtonRelease-1>", end_move)
        title = tk.Label(bar, text="● Nerv", fg="#4ade80", bg="#0b0f1a", font=("Segoe UI", 10, "bold"), cursor="fleur")
        title.pack(side="left"); title.bind("<Button-1>", start_move); title.bind("<B1-Motion>", do_move); title.bind("<ButtonRelease-1>", end_move)
        self._status = tk.Label(bar, text="Listening… say 'Hey Nerv'", fg="#9ca3af", bg="#0b0f1a",
                                font=("Segoe UI", 9), anchor="w", cursor="fleur")
        self._status.pack(side="left", padx=8)
        self._status.bind("<Button-1>", start_move); self._status.bind("<B1-Motion>", do_move); self._status.bind("<ButtonRelease-1>", end_move)
        self._mode_lbl = tk.Label(bar, text="🎤", fg="#e5e7eb", bg="#0b0f1a", font=("Segoe UI", 10))
        self._mode_lbl.pack(side="left")
        tk.Button(bar, text="■ Stop", command=self._stop_clicked, bg="#7f1d1d", fg="white",
                  font=("Segoe UI", 8, "bold"), relief="flat", padx=6).pack(side="right")
        tk.Button(bar, text="▾", command=self._toggle_expand, bg="#1f2937", fg="white",
                  relief="flat", padx=6).pack(side="right", padx=(0, 4))

        self._level = tk.Canvas(root, height=4, bg="#111827", highlightthickness=0)
        self._level.pack(fill="x", padx=10, pady=(4, 0))
        self._level.create_rectangle(0, 0, 0, 4, fill="#22c55e", tags="fill")

        # seamless talk <-> type input (Ctrl+D)
        row = tk.Frame(root, bg="#0b0f1a"); row.pack(fill="x", padx=10, pady=(4, 6))
        self._entry = tk.Entry(row, bg="#111827", fg="#e5e7eb", insertbackground="#e5e7eb",
                               font=("Segoe UI", 9), relief="grey", bd=1)
        self._entry.pack(side="left", fill="x", expand=True)
        self._entry.insert(0, "Type a command… (Ctrl+D toggles voice ⇄ typing)")
        self._entry.bind("<FocusIn>", self._entry_focus_in)
        self._entry.bind("<Return>", self._entry_submit)
        tk.Button(row, text="🎤", command=self._ptt_clicked, bg="#1f2937", fg="white",
                  relief="flat", padx=6).pack(side="left", padx=(4, 0))
        tk.Button(row, text="🔢", command=self.show_grid, bg="#1f2937", fg="white",
                  relief="flat", padx=6).pack(side="left", padx=(2, 0))

        self._transcript = tk.Text(root, height=8, bg="#111827", fg="#e5e7eb", font=("Consolas", 9),
                                   wrap="word", state="disabled")
        if not compact:
            self._transcript.pack(fill="both", expand=True, padx=10, pady=(0, 8)); self._expanded = True
        root.protocol("WM_DELETE_WINDOW", root.withdraw)  # X hides to tray — Nerv keeps listening
        self._poll(); root.mainloop()

    # ---- panel events ----
    def _stop_clicked(self):
        if self.on_stop: self.on_stop()
        else: self.log("Nerv: Stopped.")

    def _ptt_clicked(self):
        if self.on_ptt: self.on_ptt()
        else: self.log("Push-to-talk: hold Ctrl+Alt+N and speak (or Ctrl+Space from any app).")

    def _toggle_expand(self):
        if not self._root or not self._transcript: return
        if self._expanded:
            self._transcript.pack_forget(); self._expanded = False
            w = self._root.winfo_width(); self._root.geometry(f"{w}x74")
        else:
            self._transcript.pack(fill="both", expand=True, padx=10, pady=(0, 8)); self._expanded = True
            w = max(420, self._root.winfo_width()); self._root.geometry(f"{w}x250")

    def _entry_focus_in(self, _e):
        if self._entry.get().startswith("Type a command"):
            self._entry.delete(0, "end")

    def _entry_submit(self, _e=None):
        txt = self._entry.get().strip()
        if txt and not txt.startswith("Type a command"):
            self._entry.delete(0, "end")
            if self.on_typed_command: self.on_typed_command(txt)
            else: self.log(f"You (typed): {txt}")

    # ---- queue pump ----
    def _poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log" and self._transcript:
                    self._transcript.configure(state="normal"); self._transcript.insert("end", val + "\n")
                    self._transcript.see("end"); self._transcript.configure(state="disabled")
                elif kind == "status" and self._status:
                    self._status.configure(text=val[:70])
                elif kind == "level" and self._level:
                    w = self._level.winfo_width() or 540
                    self._level.coords("fill", 0, 0, int(w * min(1.0, val * 4)), 4)
                elif kind == "grid": self._open_grid()
                elif kind == "hide_grid": self._close_grid()
                elif kind == "grid_click": self._grid_click(val)
                elif kind == "focus_input" and self._entry:
                    try:
                        self._root.deiconify(); self._root.lift()
                        self._entry.focus_set()
                        if self._entry.get().startswith("Type a command"): self._entry.delete(0, "end")
                    except Exception: pass
                elif kind == "mode":
                    self.mode = val or "voice"
                    if self._mode_lbl: self._mode_lbl.configure(text="⌨️" if val == "type" else "🎤")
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
