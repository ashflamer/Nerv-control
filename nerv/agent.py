"""Nerv Agent — real-time computer use, Skydive-style, 100% offline on YOUR GPU.

  * TaskAgent      — say "Hey Nerv, order the cheapest flight..." -> the agent SEES the live screen
                     (vision.py), THINKS with your free local LLM (brain.py), and OPERATES the
                     computer (click/type/scroll/open), step by step, until done.
  * Mid-task steering — talk or type WHILE it works: corrections/goals are injected live.
  * Early action execution — obvious commands start executing while you are still speaking.
  * Automatic human yield — the instant YOU move the mouse or type, Nerv pauses and hands
                     control back; resumes after you stop (config: human_yield, yield_resume_seconds).
  * Instant emergency stop — Esc twice within 1 second (or say "stop") halts the task
                     immediately WITHOUT closing the app.
  * Sensitive action confirmations — before sending messages/emails, deleting files, paying,
                     posting, shutting down... Nerv pauses and asks you first.
  * "Show Me" coaching — Coach guides you step-by-step with on-screen overlays instead of acting;
                     say "do it for me" any time to hand over control.
  * Zero media retention — screen frames & audio stay in RAM only; only text summaries are logged.
"""
from __future__ import annotations
import ctypes, re, threading, time
from . import actions

# ---------------- speed tiers (Deliberate / Balanced / Fast) ----------------
def speed_params(settings):
    try:
        from .brain import SPEEDS
        return SPEEDS.get(settings.speed_mode or "balanced", SPEEDS["balanced"])
    except Exception:
        return (0.2, 0.01, 0.12)

# ---------------- sensitive actions that need YOUR confirmation ----------------
SENSITIVE_PATTERNS = [
    (r"\b(send|e-?mail|message)\b.*\b(send|now)?\b", "send a message or email"),
    (r"\bdelete|erase|permanently|shred\b", "permanently delete something"),
    (r"\bbuy|purchase|pay\b|place (the )?order|checkout|donate\b|transfer\b", "spend money or pay"),
    (r"\bpost|publish|tweet|comment\b", "post something publicly"),
    (r"\bshut ?down|restart|format|factory reset|uninstall\b", "change power/system state"),
    (r"\binstall .*software|allow.*access|grant.*permission\b", "install software or grant permissions"),
]

def sensitive_reason(text: str) -> str | None:
    t = (text or "").lower()
    for pat, why in SENSITIVE_PATTERNS:
        if re.search(pat, t):
            return why
    return None

# ---------------- human activity detection (automatic yield) ----------------
def last_user_input_age() -> float:
    """Seconds since the user last moved the mouse / pressed a key. None-safe: 999 if unknown."""
    try:  # Windows
        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
        lii = LASTINPUTINFO(); lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            millis = ctypes.windll.kernel32.GetTickCount() - lii.dwTime
            return max(0.0, millis / 1000.0)
    except Exception:
        pass
    return 999.0  # unknown OS -> never yield

def screen_size() -> tuple[int, int]:
    try:
        import pyautogui
        w, h = pyautogui.size(); return int(w), int(h)
    except Exception:
        return (1920, 1080)

# ---------------- the agent ----------------
AGENT_SYSTEM = (
    "You are Nerv, an offline computer-use agent controlling a Windows PC for the user. "
    "You see the screen and act step by step. Respond ONLY with compact JSON: "
    '{"thought": str, "action": one of '
    '"click","double_click","right_click","type","key","hotkey","scroll","open","wait","done","ask", '
    '"x": int, "y": int, "text": str, "keys": [str], "dir": "up|down", "amount": int, "say": str}. '
    "Coordinates are pixels on the real screen. Use done when the task is complete, ask when you "
    "need the user. Never invent coordinates for things you cannot see. "
    "If new user instructions arrive mid-task (STEERING), obey them immediately."
)

class TaskAgent:
    def __init__(self, settings, brain, stream, speaker, hud=None, overlay=None):
        self.s = settings; self.brain = brain; self.stream = stream
        self.sp = speaker; self.hud = hud; self.overlay = overlay
        self.running = False
        self._thread = None
        self._stop = threading.Event()
        self._paused = threading.Event()      # set = paused (yielded to human)
        self._steer_lock = threading.Lock()
        self.steer_msgs: list[str] = []
        self._confirm_evt = threading.Event()
        self._confirm_answer: bool | None = None
        self.waiting_confirm = False
        self.task_text = ""
        self.steps_done = 0
        self._last_agent_input = 0.0   # our own synthetic clicks/keys — NOT the human!

    # ---------- control API ----------
    def is_running(self) -> bool: return self.running

    def start_task(self, task: str, coach: bool = False):
        if self.running:
            self.steer(task); return
        self.task_text = task; self.steps_done = 0
        self._stop.clear(); self._paused.clear()
        self.steer_msgs = []
        self.running = True
        target = self._coach_loop if coach else self._loop
        self._thread = threading.Thread(target=target, args=(task,), daemon=True); self._thread.start()

    def steer(self, msg: str):
        """Mid-task steering: new detail / correction / goal change while Nerv is working."""
        with self._steer_lock:
            self.steer_msgs.append(msg)
        self._say(f"Got it — {msg}")
        if self.overlay: self.overlay.label(40, 80, f"↪ {msg}", 2500)

    def emergency_stop(self, quiet=False):
        """Instant stop. Halts the task immediately without closing the app."""
        was = self.running
        self._stop.set(); self._paused.clear()
        self._confirm_answer = False; self._confirm_evt.set()
        self.running = False
        if self.overlay: self.overlay.clear()
        if was and not quiet: self._say("Stopped. I'm still here whenever you need me.")
        if self.hud: self.hud.set_status("● Listening… say 'Hey Nerv'")

    def confirm(self, yes: bool):
        self._confirm_answer = yes; self._confirm_evt.set()

    # ---------- helpers ----------
    def _say(self, t):
        if t and getattr(self.s, "speak_responses", True): self.sp.say(t)
        if self.hud and t: self.hud.log(f"Nerv: {t}")

    def _status(self, t):
        if self.hud: self.hud.set_status(t)

    def _check_human_yield(self) -> bool:
        """Automatic human yield: pause the instant the USER moves the mouse or types.
        (Our OWN synthetic clicks/keys are ignored — otherwise Nerv would yield to itself.)"""
        if not getattr(self.s, "human_yield", True): return False
        our_input = (time.time() - self._last_agent_input) < 1.2
        if last_user_input_age() < 0.25 and not our_input:
            if not self._paused.is_set():
                self._paused.set()
                self._status("⏸ Paused — you have control")
                if self.overlay: self.overlay.label(40, 40, "⏸ Paused — you have control (Nerv resumes when you stop)", 2000)
            return True
        if self._paused.is_set():
            if last_user_input_age() >= float(getattr(self.s, "yield_resume_seconds", 2.0)):
                self._paused.clear()
                self._status("▶ Resuming…")
                if self.overlay: self.overlay.label(40, 40, "▶ Nerv resumes", 1200)
        return self._paused.is_set()

    def _drain_steering(self) -> list[str]:
        with self._steer_lock:
            msgs, self.steer_msgs = self.steer_msgs, []
        return msgs

    def _ask_confirmation(self, reason: str) -> bool:
        """Sensitive action confirmation — pauses and asks you first."""
        if not getattr(self.s, "confirm_sensitive", True): return True
        self.waiting_confirm = True
        self._confirm_evt.clear(); self._confirm_answer = None
        self._say(f"This is about to {reason}. Should I continue? Say yes or no.")
        self._status("⚠ Confirm — say yes or no")
        if self.overlay: self.overlay.label(40, 40, f"⚠ Confirm: {reason}?  (yes / no)", 8000)
        ok = self._confirm_evt.wait(timeout=30)
        self.waiting_confirm = False
        ans = bool(self._confirm_answer) if ok else False
        if not ans: self._say("Okay, I won't do that.")
        return ans

    # ---------- main loop ----------
    def _loop(self, task: str):
        try:
            if self.stream: self.stream.start()
            if self.overlay: self.overlay.label(40, 40, f"🎯 Task: {task}", 3000)
            self._say(f"On it — {task}.")
            if not (self.brain and self.brain.available):
                self._rule_based_task(task)
                return
            self._llm_loop(task)
        except Exception as e:
            print(f"[agent] {e}"); self._say("Sorry, that task hit a problem.")
        finally:
            self.running = False
            if self.overlay: self.overlay.clear()
            self._status("● Listening… say 'Hey Nerv'")

    def _llm_loop(self, task: str):
        move_s, type_i, pause_s = speed_params(self.s)
        sw, sh = screen_size()
        history = [{"role": "system", "content": AGENT_SYSTEM + f" Screen size is {sw}x{sh} pixels."},
                   {"role": "user", "content": f"TASK: {task}"}]
        max_steps = int(getattr(self.s, "agent_max_steps", 25))
        brain_failures = 0
        for step in range(max_steps):
            if self._stop.is_set(): return
            while self._check_human_yield():
                if self._stop.is_set(): return
                time.sleep(0.15)
            for m in self._drain_steering():
                history.append({"role": "user", "content": f"STEERING (new instruction from user): {m}"})
            try:
                img = self.stream.latest() if self.stream else None
                imgs = None
                if img is not None and getattr(self.brain, "vision_available", False):
                    from .brain import image_to_b64
                    imgs = [image_to_b64(img)]
                # RAM stays flat: history is slimmed to the brain's budget on EVERY step
                from .brain import _fit_to_budget
                history = _fit_to_budget(history, self.brain.ctx.max_chars if getattr(self.brain, "ctx", None) else 8000)
                step_prompt = "Here is the current screen." if imgs else \
                    "Screen capture unavailable — rely on the task and steps so far."
                plan = self.brain.ask_json(step_prompt + f" Step {step+1}/{max_steps}. Next action as JSON.",
                                          system=history[0]["content"], images_b64=imgs)
            except Exception as e:
                print(f"[agent] brain step failed: {e}")
                plan = {}
            if not plan:
                brain_failures += 1
                if brain_failures >= 3 or not (self.brain and self.brain.available):
                    # FALLBACK: the LLM died mid-task -> finish with rule-based mode, never crash
                    self._say("My AI hit a problem, so I'll finish what I can the simple way.")
                    self._rule_based_task(task)
                    return
                time.sleep(1.0)
                continue
            brain_failures = 0
            thought = plan.get("thought", "")
            act = (plan.get("action") or "").lower()
            say = plan.get("say") or ""
            if thought and self.hud: self.hud.log(f"🧠 {thought}")
            if say: self._say(say)
            if not act:
                self._say("I'm not sure how to continue, so I'll stop here."); return
            if act == "done":
                self._say(say or "Done!"); return
            if act == "ask":
                self._say(say or plan.get("text") or "What would you like me to do next?")
                return  # user replies -> routed back as steering/new task
            # sensitive action gate
            probe = " ".join(str(plan.get(k, "")) for k in ("text", "say", "thought")) + " " + task
            reason = sensitive_reason(probe)
            if reason and act in ("click", "double_click", "type", "key", "hotkey", "open"):
                if not self._ask_confirmation(reason):
                    history.append({"role": "assistant", "content": '{"action":"done","say":"cancelled"}'})
                    return
            self._execute(plan, move_s, type_i)
            self.steps_done += 1
            history.append({"role": "assistant", "content": str({k: plan.get(k) for k in ("action", "x", "y", "text", "keys")})})
            time.sleep(pause_s)
        self._say("I've reached my step limit and stopped safely.")

    def _execute(self, plan: dict, move_s: float, type_i: float):
        self._last_agent_input = time.time()   # mark: upcoming input is OURS, not the human's
        act = plan.get("action", "")
        x, y = plan.get("x"), plan.get("y")
        if act in ("click", "double_click", "right_click"):
            if x is None or y is None: return
            if self.overlay: self.overlay.circle(x, y, r=18, text="click", ms=1200)
            if act == "double_click": actions.click(x, y, double=True)
            elif act == "right_click": actions.click(x, y, button="right")
            else: actions.click(x, y)
        elif act == "type":
            actions.type_fast(str(plan.get("text", "")), type_i)
        elif act == "key":
            actions.press_key(str(plan.get("text", "")))
        elif act == "hotkey":
            actions.hotkey(" ".join(plan.get("keys", [])) or str(plan.get("text", "")))
        elif act == "scroll":
            actions.scroll(plan.get("dir", "down"), int(plan.get("amount", 5)))
        elif act == "open":
            actions.open_app(str(plan.get("text", "")))
        elif act == "wait":
            time.sleep(min(3.0, float(plan.get("amount", 1) or 1)))

    # ---------- rule-based fallback (no LLM installed yet) ----------
    def _rule_based_task(self, task: str):
        """Simple tasks still work with zero AI installed: 'open X', 'type Y', 'search for Z'..."""
        t = task.lower().strip()
        done_any = False
        m = re.match(r"(?:open|launch|start) (.+?)(?: and (?:type|write) (.+))?$", t)
        if m:
            actions.open_app(m.group(1)); done_any = True
            if m.group(2):
                time.sleep(1.5); actions.type_fast(m.group(2), 0.01)
        m = re.match(r"(?:type|write) (.+)", t)
        if m and not done_any:
            actions.type_fast(m.group(1), 0.01); done_any = True
        m = re.match(r"search (?:for )?(.+)", t)
        if m and not done_any:
            actions.web_search(m.group(1)); done_any = True
        if done_any:
            self._say("Done. For full AI computer use — see the screen, fill forms, multi-step tasks — run setup_brain.bat once to install the free offline model.")
        else:
            self._say("I can't do complex tasks yet because the offline AI model isn't installed. Run setup_brain.bat once — it's free and runs on your GPU — then I can do anything.")

    # ---------- "Show Me" coaching ----------
    def _coach_loop(self, task: str):
        """Interactive coaching: Nerv SHOWS you where to click with overlays instead of acting.
        Say 'do it for me' any time and the agent takes over."""
        try:
            if self.stream: self.stream.start()
            self._say(f"Okay, I'll show you how to {task}. Follow the highlights, or say 'do it for me'.")
            steps = self._coach_steps(task)
            for i, (hint, target) in enumerate(steps, 1):
                if self._stop.is_set(): return
                self._say(f"Step {i}: {hint}")
                found = None
                if target:
                    found = self._find_target(target) if self.stream else None
                if found and self.overlay:
                    x, y = found["center"]
                    self.overlay.circle(x, y, r=36, text=f"Step {i}: {hint}", ms=12000)
                elif self.overlay:
                    self.overlay.label(60, 100 + 40 * i, f"Step {i}: {hint}", ms=12000)
                self._status(f"👉 Show me — step {i}/{len(steps)}")
                # wait for the user to actually do it (screen changes) or say next/stop
                t0 = time.time(); changed = self.stream.changes_seen if self.stream else 0
                while time.time() - t0 < 25 and not self._stop.is_set():
                    time.sleep(0.4)
                    if self.stream and self.stream.changes_seen > changed and time.time() - t0 > 1.5:
                        break  # user did something -> move on
            self._say("That's it! Say 'do it for me' if you want me to take over next time.")
        finally:
            self.running = False
            if self.overlay: self.overlay.clear()
            self._status("● Listening… say 'Hey Nerv'")

    def _coach_steps(self, task: str) -> list[tuple[str, str | None]]:
        """Ask the offline LLM for coaching steps (fallback: one generic hint)."""
        if self.brain and self.brain.available:
            plan = self.brain.ask_json(
                f'Break "how to {task}" into 3-6 short coaching steps. JSON: {{"steps":[{{"hint":str,"target":str}}]}} '
                f'where target is the visible button/menu text to click (or empty).',
                system="You write concise UI walkthroughs for Windows 11. JSON only.")
            steps = plan.get("steps") or []
            out = [(s.get("hint", ""), (s.get("target") or None)) for s in steps if s.get("hint")]
            if out: return out
        return [(f"Look for '{task}' on screen and click it.", task)]

    def _find_target(self, target: str):
        try:
            from . import vision
            return vision.find_text(self.stream, target)
        except Exception:
            return None
