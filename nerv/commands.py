"""Command router — maps spoken text to actions. macOS Voice Control command set.
Pure-python (no Windows calls at import) so it's unit-testable anywhere.
Returns (spoken_reply, handled: bool).
"""
from __future__ import annotations
import re, difflib, threading, time
from . import actions
from .config import APPS, load_custom_commands

TIMERS: list[threading.Timer] = []

def _timer(secs, fn):
    t = threading.Timer(secs, fn); t.daemon = True; t.start(); return t

def _num_words(s: str) -> str:
    return (s.replace(" multiplied by ", " * ").replace(" divided by ", " / ")
             .replace(" plus ", " + ").replace(" minus ", " - ").replace(" times ", " * ")
             .replace(" to the power of ", " ** ").replace(" percent of ", " * ").replace("percent", "/100*"))

def _extract(pattern, text):
    m = re.search(pattern, text)
    if not m: return None
    for g in m.groups():
        if g is not None: return g.strip()
    return m.group(0).strip()

POLITE_RE = re.compile(
    r"^(?:please |can you |could you |would you |will you |will ya |i want you to |i want to |"
    r"i need you to |i would like you to |go ahead and |just |now |quickly |kindly )+")
POLITE_END_RE = re.compile(r"(?:,? ?please| for me| right now| now)?$")

COMPOUND_SPLIT_RE = re.compile(r"\s+and then\s+|\s*,?\s+then\s+|\s*,?\s+and\s+")
ACTION_VERBS = ("open", "launch", "start", "run", "play", "search", "google", "show", "find",
                "call", "video", "voice", "text", "message", "whatsapp", "type", "write",
                "dictate", "click", "press", "close", "go", "take", "create", "set", "turn",
                "minimize", "maximize", "scroll", "lock", "mute", "shutdown", "restart")

def _normalize_natural(t: str) -> str:
    """Strip politeness & filler: 'could you show me the weather in chennai please' -> 'show me the weather in chennai'."""
    t = POLITE_RE.sub("", t).strip()
    t = re.sub(r"^(?:hey )?(?:nerv|computer|assistant)[, ]*", "", t).strip()
    t = re.sub(r"^(?:tell me|show me|get me|give me|bring me|let me see) (.+)", r"\1", t)
    t = re.sub(r"^(?:the |a |an )", "", t)
    t = POLITE_END_RE.sub("", t).strip()
    return t

class Router:
    def __init__(self, speaker, settings, hud=None, brain=None, agent=None,
                 interpreter=None, overlay=None, stream=None):
        self.sp = speaker; self.s = settings; self.hud = hud
        self.brain = brain; self.agent = agent
        self.interpreter = interpreter; self.overlay = overlay; self.stream = stream
        self.listener = None       # wired by main.py — enables 'stop listening' / 'wake up' for real
        self.custom = load_custom_commands()
        self.last = ""
        self.typing_mode = False   # seamless talk <-> type switching (Ctrl+D)

    def say(self, t): 
        if self.s.speak_responses: self.sp.say(t)
        if self.hud: self.hud.log(f"Nerv: {t}")

    # ---------- early action execution (fires while you're still speaking) ----------
    EARLY_CMDS = ("open ", "launch ", "volume up", "volume down", "mute", "scroll up", "scroll down",
                  "press enter", "click", "show desktop", "minimize", "maximize", "play", "pause")

    def handle_early(self, partial: str) -> bool:
        """Called on partial transcripts. Executes obvious commands immediately (Skydive-style
        early action execution). Returns True if an early action was fired."""
        if self.agent and self.agent.is_running(): return False   # don't interfere mid-task
        t = (partial or "").strip().lower()
        if len(t) < 6: return False
        for w in sorted(self.s.wake_words, key=len, reverse=True):
            if t.startswith(w): t = t[len(w):].strip(" ,"); break
        if not t: return False
        for c in self.EARLY_CMDS:
            if t == c.strip() or t.startswith(c):
                # only fire when the partial looks complete (ends on a stable word)
                return self.handle((partial or ""), early=True)[1]
        return False

    def handle(self, raw: str, early: bool = False) -> tuple[str, bool]:
        text = raw.strip().lower()
        if not text: return "", False
        self.last = text
        if self.hud: self.hud.log(f"You: {raw}")

        # ---- agent running: seamless mid-task steering (no wake word needed) ----
        if self.agent and self.agent.is_running() and not early:
            t0 = text
            for w in sorted(self.s.wake_words, key=len, reverse=True):
                if t0.startswith(w): t0 = t0[len(w):].strip(" ,"); break
            if t0 in ("stop", "stop it", "stop nerv", "emergency stop", "abort", "cancel task", "stop task"):
                self.agent.emergency_stop(); return "stopped", True
            if self.agent.waiting_confirm and t0 in ("yes", "yeah", "yep", "confirm", "go ahead", "do it", "continue"):
                self.agent.confirm(True); self.say("Continuing."); return "yes", True
            if self.agent.waiting_confirm and t0 in ("no", "nope", "don't", "cancel", "stop"):
                self.agent.confirm(False); return "no", True
            if t0 in ("do it for me", "you do it", "take over", "do it yourself"):
                task = self.agent.task_text
                self.agent.emergency_stop(quiet=True)
                self.agent.start_task(task); return "takeover", True
            self.agent.steer(t0)   # anything else = live correction / new goal
            return "steering", True
        # pending confirmation even if loop momentarily between steps
        if self.agent and self.agent.waiting_confirm and text in ("yes", "no", "cancel"):
            self.agent.confirm(text == "yes"); return text, True

        # ---- live interpretation: translate everything you say ----
        if self.interpreter and self.interpreter.active and not early:
            t0 = text
            for w in sorted(self.s.wake_words, key=len, reverse=True):
                if t0.startswith(w): t0 = t0[len(w):].strip(" ,"); break
            if t0 in ("stop interpreting", "stop interpretation", "interpret off", "translate off"):
                self.interpreter.stop(); return "interpret off", True
            self.interpreter.handle_transcript(raw)
            return "interpreted", True

        # wake-word gating (macOS: "Hey Siri" / Voice Control wake)
        if self.s.wake_word_enabled and not self.typing_mode and not early:
            stripped = text
            for w in sorted(self.s.wake_words, key=len, reverse=True):
                if stripped.startswith(w):
                    stripped = stripped[len(w):].strip(" ,"); break
            else:
                # if it was ONLY a wake word, acknowledge
                if text in self.s.wake_words:
                    self.say("Yes? I'm listening."); return "Yes?", True
                # not addressed to Nerv -> ignore when always-listening wake mode
                # (push-to-talk mode bypasses this)
                if self.s.always_listening:
                    return "", False
            text = stripped
            if not text: self.say("Yes? I'm listening."); return "Yes?", True
        else:
            for w in sorted(self.s.wake_words, key=len, reverse=True):
                if text.startswith(w):
                    text = text[len(w):].strip(" ,"); break

        # custom voice triggers ("when I say good morning, open chrome")
        from . import triggers as _tr
        trig = _tr.match_voice_trigger(self.s, text)
        if trig:
            reply, handled = self.handle(trig, early=True)
            self.say(f"Running your trigger: {text}."); return text, True

        # custom commands first
        if text in self.custom:
            cmd = self.custom[text]
            actions._run(["cmd", "/c", "start", "", cmd]); self.say(f"Running {text}."); return text, True

        # ---- GENERAL compound commands: "<do this> and <do that>" / "... then ..." ----
        # works for ANY action verbs: open spotify and play rathinamo, open youtube and search lofi,
        # turn on wifi and open chrome, open notepad and type hello, open chrome and search laptops...
        parts = [p.strip() for p in COMPOUND_SPLIT_RE.split(text) if p.strip()]
        if len(parts) >= 2 and not re.search(r"\b(control|ctrl|alt|shift|windows|win)\b.*\band\b", text) \
                and not re.search(r"\d\s+and\s+\d", text):
            first, second = parts[0], parts[1]
            first_verb = first.split(" ", 1)[0] if first.split() else ""
            second_verb = second.split(" ", 1)[0] if second.split() else ""
            if first_verb in ("open", "launch", "start", "run") or second_verb in ACTION_VERBS:
                # context carry: "open youtube and search lofi" -> search ON youtube; "open chrome and search x" -> in chrome
                first_l = first.lower()
                if second_verb in ("search", "google", "find", "look"):
                    rest = second.split(" ", 1)[1] if " " in second else ""
                    if "youtube" in first_l: second = f"search youtube for {rest}"
                    elif "spotify" in first_l: second = f"play {rest}"
                    elif any(b in first_l for b in ("chrome", "edge", "firefox", "browser")):
                        b = next(b for b in ("chrome", "edge", "firefox", "browser") if b in first_l)
                        second = f"search {rest} in {b}"
                elif second_verb in ("play",) and "spotify" in first_l:
                    second = f"play {second.split(' ', 1)[1]} on spotify" if " " in second else second
                elif second_verb in ("type", "write", "dictate") and first_verb in ("open", "launch", "start"):
                    pass  # "open notepad and type hello" already works as-is
                self.say(f"On it — {first}, then {second}.")
                def _seq(parts=parts, first=first, second=second):
                    try:
                        self.handle(first, early=True)
                        time.sleep(2.5)               # let the app open first
                        self.handle(second, early=True)
                        for extra in parts[2:]:      # three-step chains work too
                            time.sleep(1.0); self.handle(extra, early=True)
                    except Exception as e:
                        print(f"[router] compound: {e}")
                threading.Thread(target=_seq, daemon=True).start()
                return "compound", True

        r = self._route(text)
        # ---- natural-language cleanup retry: strip "could you / please / tell me / the..." and try again ----
        if r is None and not early:
            norm = _normalize_natural(text)
            if norm and norm != text:
                r = self._route(norm)
                if r is not None:
                    reply, handled = r
                    if reply: self.say(reply)
                    return reply, handled
        if r is not None:
            reply, handled = r
            if reply: self.say(reply)
            return reply, handled
        # fuzzy fallback for app names: "open chrom" -> chrome
        m = re.match(r"open (.+)", text)
        if m:
            cand = difflib.get_close_matches(m.group(1), list(APPS.keys()), n=1, cutoff=0.6)
            if cand: actions.open_app(cand[0]); self.say(f"Opening {cand[0]}."); return cand[0], True
        # anything else -> hand to the computer-use agent (offline LLM) if present
        if self.agent and not early:
            self.agent.start_task(text)
            return "agent", True
        self.say("Sorry, I didn't understand that command. Say 'help' for what I can do.")
        return "unknown", False

    def _route(self, t: str):
        A = actions
        # --- help / status ---
        if t in ("help", "what can you do", "commands", "show commands"): self.say(HELP_TEXT); return HELP_TEXT, True
        if t in ("stop listening", "go to sleep", "sleep mode", "mute yourself"):
            self.say("Going to sleep. Press Ctrl+Alt+M or Ctrl+Space when you need me.")
            if self.listener:
                threading.Timer(2.0, self.listener.stop).start()   # stop after we finish saying goodbye
            return "sleep", True
        if t in ("wake up", "start listening", "resume listening", "unmute yourself"):
            if self.listener and not self.listener.listening:
                self.listener.start(); self.say("I'm listening again."); return "wake", True
            self.say("I'm already listening."); return "wake", True
        if t in ("who are you", "your name"): self.say("I'm Nerv, your voice assistant for Windows."); return "intro", True
        if t in ("thank you", "thanks"): self.say("Anytime."); return "thanks", True
        if t in ("goodbye", "bye", "exit", "quit nerv", "close nerv", "shut up"): self.say("Goodbye."); threading.Timer(1, lambda: __import__("os")._exit(0)).start(); return "bye", True

        # --- time / date / info (Siri parity) ---
        if t in ("what time is it", "time", "current time"): 
            info = A.system_info(); self.say(f"It's {info.get('time','')}."); return info.get('time',''), True
        if t in ("what day is it", "date", "what's the date", "today's date"):
            info = A.system_info(); self.say(f"Today is {info.get('date','')}."); return info.get('date',''), True
        if t in ("system info", "computer info", "how is my computer", "battery"):
            info = A.system_info()
            msg = f"CPU at {info.get('cpu',0):.0f} percent, RAM at {info.get('ram_percent',0):.0f} percent" + (f", battery {info['battery']} percent." if info.get('battery') is not None else ".")
            self.say(msg); return msg, True
        if t.startswith("weather"):
            city = t.replace("weather", "").replace("in", "").strip()
            msg = A.weather(city or self.s.weather_city); self.say(msg); return msg, True

        # --- calculator ---
        if t.startswith(("calculate", "what is", "compute", "how much is")):
            expr = _num_words(re.sub(r"^(calculate|what is|compute|how much is)\s*", "", t))
            if any(c in expr for c in "+-*/"):
                ans = A.calculate(expr); self.say(f"That equals {ans}."); return ans, True

        # --- timer / reminder (Siri parity) ---
        m = _extract(r"(?:set (?:a )?timer for|timer for) (.+)", t)
        if m:
            secs = self._parse_duration(m)
            if secs:
                TIMERS.append(_timer(secs, lambda: self.say("Time's up!")))
                self.say(f"Timer set for {m}."); return "timer", True
        m = _extract(r"(?:remind me to|reminder to) (.+)", t)
        if m:
            TIMERS.append(_timer(60, lambda: self.say(f"Reminder: {m}")))
            self.say(f"I'll remind you to {m} in one minute."); return "reminder", True

        # --- dictation / typing (macOS Dictation) — unless it names a target app ("type hello in notepad") ---
        if t.startswith(("type ", "dictate ", "write ", "say ")) and not re.search(
                r" (?:in|into|on) (?:the )?(?:notepad|word|wordpad|sticky notes?)(?: app)?$", t):
            txt = t.split(" ", 1)[1]; A.speak_text(txt); self.say(f"Typed {txt}."); return txt, True
        if t in ("press enter", "press return"): A.press_key("enter"); return "enter", True
        m = _extract(r"press (.+)", t)
        if m: A.press_key(m); return m, True
        m = _extract(r"(?:press|hold) (control|ctrl|alt|shift|windows|win) \+ (.+)", t)
        if m: A.hotkey(f"{m}"); return m, True
        m = _extract(r"press (.+) and (.+)", t)
        if m: A.hotkey(f"{m}"); return m, True

        # --- mouse (macOS: Mouse / Grid) ---
        if t in ("show numbers", "show grid", "grid", "show number grid"): 
            if self.hud: self.hud.show_grid()
            self.say("Grid shown. Say a number to zoom, then a number to click."); return "grid", True
        if t in ("hide grid", "hide numbers"): 
            if self.hud: self.hud.hide_grid()
            return "hide grid", True
        if t in ("click", "click mouse", "left click"): A.click(); return "click", True
        if t in ("right click",): A.click(button="right"); return "right click", True
        if t in ("double click",): A.click(double=True); return "double click", True
        m = _extract(r"click (\d+)", t)
        if m and self.hud: self.hud.grid_click(int(m)); return m, True
        if t.startswith("move mouse"):
            m2 = re.search(r"move mouse (?:to )?(\d+)[ ,]+(\d+)", t)
            if m2: A.move_mouse(int(m2.group(1)), int(m2.group(2))); return m2.group(0), True
            m2 = re.search(r"move mouse (up|down|left|right)(?: (\d+))?", t)
            if m2:
                d = {"up": (0, -int(m2.group(2) or 100)), "down": (0, int(m2.group(2) or 100)),
                     "left": (-int(m2.group(2) or 100), 0), "right": (int(m2.group(2) or 100), 0)}[m2.group(1)]
                A.move_mouse(dx=d[0], dy=d[1]); return m2.group(1), True
        if t.startswith("drag"):
            m2 = re.search(r"drag (?:from )?(\d+)[ ,]+(\d+) to (\d+)[ ,]+(\d+)", t)
            if m2: A.drag(*map(int, m2.groups())); return "drag", True
        if t.startswith("scroll"):
            d = "up" if "up" in t else "down"; amt = int(_extract(r"scroll (?:up|down) (\d+)", t) or 5)
            A.scroll(d, amt); return d, True

        # --- windows ---
        if t in ("minimize", "minimize window"): A.window("minimize"); return "minimize", True
        if t in ("maximize", "maximize window", "full screen", "fullscreen"): A.window("maximize"); return "maximize", True
        if t in ("restore", "restore window"): A.window("restore"); return "restore", True
        if t in ("snap left", "move left"): A.window("snap left"); return "snap left", True
        if t in ("snap right", "move right"): A.window("snap right"); return "snap right", True
        if t in ("switch window", "switch windows", "next window", "alt tab"): A.switch_window(); return "switch", True
        if t in ("show desktop", "desktop"): A.show_desktop(); return "desktop", True
        if t in ("close window", "close this"): A.close_app(""); return "close window", True
        if t in ("task view",): A.window("task view"); return "task view", True
        if t in ("search", "windows search", "start"): A.window("search"); return "search", True
        if t in ("new desktop",): A.window("new desktop"); return "new desktop", True

        # --- apps ---
        m = _extract(r"open (.+)", t)
        if m: A.open_app(m); self.say(f"Opening {m}."); return m, True
        m = _extract(r"close (.+)", t)
        if m: A.close_app(m); self.say(f"Closing {m}."); return m, True
        m = _extract(r"launch (.+)", t)
        if m: A.open_app(m); self.say(f"Opening {m}."); return m, True

        # --- system ---
        if t in ("volume up", "turn volume up", "increase volume"): A.set_volume(delta=2); return "volume up", True
        if t in ("volume down", "turn volume down", "decrease volume"): A.set_volume(delta=-2); return "volume down", True
        if t in ("mute", "mute volume", "silence"): A.set_volume(mute=True); return "mute", True
        m = _extract(r"(?:set volume to|volume) (\d+)", t)
        if m: A.set_volume(level=int(m)); return m, True
        m = _extract(r"(?:set brightness to|brightness) (\d+)", t)
        if m: A.set_brightness(int(m)); self.say(f"Brightness {m} percent."); return m, True
        if t in ("brightness up",): A.set_brightness(80); return "brightness up", True
        if t in ("brightness down",): A.set_brightness(40); return "brightness down", True
        if t in ("turn wifi on", "turn on wifi", "wifi on", "enable wifi", "switch on wifi", "wifi enable"): A.toggle_wifi(True); self.say("Wi-Fi on."); return "wifi on", True
        if t in ("turn wifi off", "turn off wifi", "wifi off", "disable wifi", "switch off wifi", "wifi disable"): A.toggle_wifi(False); self.say("Wi-Fi off."); return "wifi off", True
        if t in ("turn bluetooth on", "turn on bluetooth", "bluetooth on", "enable bluetooth"): A.toggle_bluetooth(True); return "bt on", True
        if t in ("turn bluetooth off", "turn off bluetooth", "bluetooth off", "disable bluetooth"): A.toggle_bluetooth(False); return "bt off", True
        if t in ("dark mode", "turn dark mode on", "enable dark mode"): A.toggle_dark_mode(True); self.say("Dark mode on."); return "dark", True
        if t in ("light mode", "turn dark mode off"): A.toggle_dark_mode(False); self.say("Light mode on."); return "light", True
        if t in ("airplane mode", "toggle airplane"): A.toggle_airplane(True); return "airplane", True
        if t in ("lock", "lock computer", "lock screen"): A.power("lock"); return "lock", True
        if t in ("sleep", "sleep computer", "put computer to sleep"): A.power("sleep"); self.say("Sleeping."); return "sleep", True
        if t in ("shutdown", "shut down", "turn off computer", "turn off"): A.power("shutdown"); self.say("Shutting down in 5 seconds. Say 'cancel shutdown' to stop."); return "shutdown", True
        if t in ("restart", "reboot computer"): A.power("restart"); self.say("Restarting in 5 seconds."); return "restart", True
        if t in ("cancel shutdown", "cancel"): 
            try:
                import subprocess
                if __import__("nerv.config", fromlist=["is_windows"]).is_windows():
                    subprocess.Popen(["shutdown", "/a"])
                else:
                    print("[dry-run] shutdown /a")
            except Exception as e:
                print(f"[action] cancel shutdown: {e}")
            self.say("Shutdown cancelled."); return "cancel", True
        if t in ("screenshot", "take screenshot", "take a screenshot"): A.screenshot(); self.say("Screenshot saved to Pictures."); return "screenshot", True
        if t in ("start nerv on startup", "run at startup", "enable startup"): A.startup_toggle(True); self.say("Nerv will start with Windows."); return "startup on", True
        if t in ("disable startup", "remove from startup"): A.startup_toggle(False); return "startup off", True

        # --- clipboard / editing (macOS: Editing) ---
        for phrase, act in [("copy", "copy"), ("paste", "paste"), ("cut", "cut"), ("select all", "select all"),
                            ("undo", "undo"), ("redo", "redo"), ("save", "save"), ("print", "print"),
                            ("find", "find"), ("new tab", "new tab"), ("close tab", "close tab"),
                            ("refresh", "refresh"), ("go back", "back"), ("go forward", "forward")]:
            if t == phrase: A.clipboard(act); return act, True

        # --- media ---
        if t in ("play", "play music", "resume"): A.media("play"); return "play", True
        if t in ("pause", "pause music"): A.media("pause"); return "pause", True
        if t in ("next song", "next track", "skip"): A.media("next"); return "next", True
        if t in ("previous song", "previous track", "back song"): A.media("previous"); return "previous", True

        # --- files / Finder ---
        m = _extract(r"open (?:folder|file|path) (.+)", t)
        if m: A.open_path(m); return m, True
        m = _extract(r"create (?:a )?(?:new )?(?:folder|directory) (?:called )?(.+)", t)
        if m: p = A.create_folder(m); self.say(f"Created folder {m}."); return p, True
        m = _extract(r"create (?:a )?(?:new )?(?:file|document) (?:called )?(.+)", t)
        if m: p = A.create_file(m); self.say(f"Created file {m}."); return p, True
        m = _extract(r"(?:search for|find) (?:file )?(?:called )?(.+)", t)
        if m:
            hits = A.search_files(m)
            self.say(f"Found {len(hits)} results. Opening the first." if hits else "No files found.")
            if hits: A.open_path(hits[0])
            return str(hits), True
        m = _extract(r"(?:delete|remove) (.+)", t)
        if m: A.delete_path(m); self.say(f"Deleted {m}."); return m, True
        if t in ("list files", "what files are here", "show files"):
            files = A.list_files(); self.say(", ".join(files[:10]) or "No files."); return str(files), True
        m = _extract(r"take a note (?:saying )?(.+)|note (.+)", t)
        if m:
            txt = m; Path(self.s.notes_file).parent.mkdir(parents=True, exist_ok=True)
            with open(self.s.notes_file, "a", encoding="utf-8") as f: f.write(f"{time.ctime()}: {txt}\n")
            self.say("Note saved."); return txt, True

        # --- web ---
        m = _extract(r"open (?:website |site |url )?(.+\.(?:com|org|net|io|in|co|dev))", t)
        if m: A.open_url(m); self.say(f"Opening {m}."); return m, True
        m = _extract(r"(?:search (?:youtube|google|bing) for|youtube) (.+)", t)
        if m:
            eng = "youtube" if "youtube" in t else "google"; A.web_search(m, eng); self.say(f"Searching {eng} for {m}."); return m, True
        m = _extract(r"search for (.+)|google (.+)", t)
        if m: A.web_search(m); self.say(f"Searching for {m}."); return m, True
        m = _extract(r"go to (.+)", t)
        if m: A.open_url(m); return m, True

        # ================= Skydive-style computer use (offline GPU brain) =================
        # --- emergency stop (voice equivalent of Esc×2 / Stop button) ---
        if t in ("stop", "emergency stop", "stop it", "abort", "stop everything", "halt"):
            if self.agent: self.agent.emergency_stop()
            if self.overlay: self.overlay.clear()
            self.say("Stopped."); return "stop", True
        # --- brain / GPU status & zero-retention info (must come before 'do <task>') ---
        if t in ("brain status", "ai status", "gpu status", "model status", "what model are you using"):
            msg = self.brain.describe_status() if self.brain else "Brain not configured — rule-based commands only."
            self.say(msg); return msg, True
        if t in ("privacy status", "media retention", "do you record me", "are you recording",
                 "do you record my screen", "are you recording me"):
            msg = ("I never record or store your screen or audio — everything stays in memory only "
                   "and is discarded instantly. Only short text action summaries go to the local log.")
            self.say(msg); return msg, True
        # --- full computer-use task: "do <anything>" / "computer use <task>" ---
        m = _extract(r"(?:do|perform|complete) (?!you |i )(?:the following task:? )?(.+)", t) or \
            _extract(r"(?:computer use|agent|take control and) (.+)", t)
        if m and self.agent:
            self.agent.start_task(m); return f"task: {m}", True
        # --- "Show Me" interactive coaching ---
        m = _extract(r"(?:show me how to|show me to|guide me(?: to)?|coach me(?: to)?|teach me(?: to)?) (.+)", t)
        if m and self.agent:
            self.agent.start_task(m, coach=True); return f"coach: {m}", True
        # --- research / web results IN A SPECIFIC BROWSER (opens, searches, shows — by itself) ---
        m = re.match(r"^(?:show me|show|find me|find|get me|get|pull up|bring up) (.+?)(?: in| on| using) "
                     r"(chrome|google chrome|edge|microsoft edge|firefox|the browser|browser)$", t)
        if m:
            topic, browser = m.group(1).strip(), m.group(2).strip()
            scholar = any(k in topic for k in ("research paper", "research", "papers", "paper", "scholar", "journal", "studies", "study"))
            topic = re.sub(r"^(?:the )?(?:research )?papers? (?:for|on|about) ", "", topic)
            topic = re.sub(r"^(?:the )?(?:research )?papers? ", "", topic)
            topic = re.sub(r"^(?:for|on|about) ", "", topic).strip() or topic
            url = A.browser_search(topic, browser, scholar=scholar)
            kind = "research papers" if scholar else "results"
            self.say(f"Showing {kind} for {topic} in {browser}.")
            return url, True
        m = re.match(r"^(?:search|google|look up|look for|find)(?: for)? (.+?)(?: in| on| using) "
                     r"(chrome|google chrome|edge|microsoft edge|firefox|the browser|browser)$", t)
        if m:
            topic, browser = m.group(1).strip(), m.group(2).strip()
            url = A.browser_search(topic, browser, scholar=("research paper" in topic or "papers" in topic))
            self.say(f"Searching for {topic} in {browser}."); return url, True
        # --- play a specific song ("play rathinamo", "play believer on youtube") ---
        m = re.match(r"^play (?:the (?:song|track) |some |music (?:of|by) )?(.+?)(?: on (spotify|youtube))?$", t)
        if m and m.group(1) not in ("music",):
            song = m.group(1).strip()
            app = (m.group(2) or ("youtube" if "youtube" in t else "spotify"))
            A.play_song(song, app)
            self.say(f"Playing {song} on {app}.")
            # if the AI agent is installed it can press play if the first attempt lands on results
            if self.agent and getattr(self.brain, "available", False):
                def _assist():
                    import time as _t
                    _t.sleep(4)
                    self.agent.start_task(f"in {app}, play the first search result for {song}")
                threading.Thread(target=_assist, daemon=True).start()
            return f"play {song}", True
        # --- WhatsApp messages ("text mom saying i will be late", "message dad that i reached") ---
        m = re.match(r"^(?:text|message|whatsapp|send (?:a )?(?:whatsapp )?(?:message )?to) (.+?) "
                     r"(?:saying|that|say) (.+)$", t)
        if m:
            contact, msg_txt = m.group(1).strip(), m.group(2).strip()
            res = A.whatsapp_message(contact, msg_txt)
            if res == "sent":
                self.say(f"Sent '{msg_txt}' to {contact} on WhatsApp.")
            elif res == "typed":
                self.say(f"I typed the message in {contact}'s chat — press enter to send, or say 'press enter'.")
            else:
                self.say(f"I couldn't reach {contact} on WhatsApp right now.")
            return f"message {contact}", True
        # --- "type/write X in notepad" (open the app AND type, in one sentence) ---
        m = re.match(r"^(?:type|write|dictate) (.+?) (?:in|into|on) (notepad|word|wordpad|sticky notes|"
                     r"stickynotes|sticky notes app|the notepad|notepad app)$", t)
        if m:
            txt, app = m.group(1).strip(), m.group(2).strip().replace("the ", "").replace(" app", "")
            def _open_and_type(app=app, txt=txt):
                A.open_app("notepad" if "notepad" in app else app)
                import time as _t; _t.sleep(2.0)
                A.type_fast(txt, 0.01)
            threading.Thread(target=_open_and_type, daemon=True).start()
            self.say(f"Typing '{txt}' in {app}."); return txt, True
        # --- bare "search X" / "google X" (web search — 'search for X' still searches your files) ---
        m = re.match(r"^(?:search|google|look up|lookup) (.+)$", t)
        if m and not t.startswith(("search for", "search my", "search files", "search file")):
            q = m.group(1).strip()
            A.web_search(q, "youtube" if "youtube" in t else "google")
            self.say(f"Searching for {q}."); return q, True
        # --- calls via WhatsApp ("video call mom", "call dad on whatsapp") ---
        m = re.match(r"^(video call|voice call|call|ring) (.+?)(?: on whatsapp)?$", t)
        if m and len(m.group(2).strip()) > 1:
            kind, contact = m.group(1), m.group(2).strip()
            video = "video" in kind
            res = A.whatsapp_call(contact, video=video)
            if res == f"calling {contact}":
                self.say(f"{'Video' if video else 'Voice'} calling {contact} on WhatsApp.")
            elif res:
                # chat is open but the call button needs eyes — hand to the AI agent if installed
                self.say(f"I opened {contact}'s chat on WhatsApp.")
                if self.agent and getattr(self.brain, "available", False):
                    self.agent.start_task(f"in WhatsApp, {'video call' if video else 'voice call'} the contact {contact}")
                else:
                    self.say(f"The chat with {contact} is open. The call button is at the top right — say 'click on video call', or let my AI finish it once it's installed.")
            else:
                self.say(f"I couldn't reach {contact} on WhatsApp right now.")
            return f"{kind} {contact}", True
        # --- live screen perception ---
        if t in ("what's on my screen", "what is on my screen", "describe screen", "describe my screen",
                 "what do you see", "look at my screen", "read my screen"):
            from . import vision
            msg = vision.describe_screen(self.stream, self.brain)
            self.say(msg); return msg, True
        m = _extract(r"(?:click|tap|press) (?:on )?(?:the )?[\"']?(.+?)[\"']? (?:button|link|option|tab|menu)?$", t)
        if m and self.stream and len(m) > 1 and not re.match(r"^\d+$", m):
            from . import vision
            found = vision.find_text(self.stream, m)
            if found:
                x, y = found["center"]
                if self.overlay: self.overlay.circle(x, y, r=22, text=found["text"], ms=1500)
                A.click(x, y); self.say(f"Clicked {found['text']}."); return found["text"], True
            self.say(f"I couldn't find '{m}' on screen."); return "not found", True
        # --- real-time language interpretation ---
        m = _extract(r"^(?:interpret|interpretation mode|translation mode|translate everything)(?: to| into| in)? (.+)$", t)
        if m:
            if self.interpreter is None:
                from .translate import Interpreter
                self.interpreter = Interpreter(self.s, brain=self.brain, speaker=self.sp, hud=self.hud)
            lang = m.replace("language", "").strip()
            if lang and lang not in ("off", "mode"):
                self.interpreter.start(lang); return f"interpret {lang}", True
        if t in ("stop interpreting", "stop interpretation", "interpret off"):
            if self.interpreter: self.interpreter.stop()
            return "interpret off", True
        m = re.match(r"translate (.+) (?:to|into|in) ([a-z]+(?: [a-z]+)?)$", t)
        if m:
            from .translate import Interpreter
            inst = self.interpreter or Interpreter(self.s, brain=self.brain)
            out = inst.translate(m.group(1), m.group(2))
            if out:
                if self.hud: self.hud.log(f"🌍 {m.group(2)}: {out}")
                A.type_fast(out, 0.005)
                self.say(f"{out}"); return out, True
            self.say("Translation isn't available yet — run setup_brain.bat for the free offline model, or pip install argostranslate.")
            return "no translator", False
        # --- speed tiers (Deliberate / Balanced / Fast) + model speed ---
        m = _extract(r"(?:set |change )?(?:cursor |mouse |your )?speed(?: to)? (deliberate|balanced|fast|fastest|slow|normal)", t) or \
            _extract(r"be (more )?(deliberate|balanced|fast|fastest|slow)", t)
        if m:
            m = m if isinstance(m, str) else t
            mode = next((w for w in ("deliberate", "balanced", "fastest", "fast") if w in t), None)
            if "slow" in t: mode = "deliberate"
            if "normal" in t: mode = "balanced"
            if mode:
                self.s.speed_mode = mode; self.s.model_speed = "fastest" if mode == "fastest" else "default"
                try: self.s.save()
                except Exception: pass
                self.say(f"Speed set to {mode}."); return mode, True
        # --- overlay appearance (customizable annotations) ---
        m = _extract(r"(?:set |change )?overlay (text )?colou?r(?: to)? ([a-z#]+)", t)
        if m:
            parts = re.findall(r"[a-z#]+", m)
            color = parts[-1] if parts else ""
            name_map = {"red": "#ef4444", "blue": "#3b82f6", "green": "#22c55e", "yellow": "#facc15",
                        "white": "#ffffff", "black": "#000000", "purple": "#a855f7", "orange": "#f97316",
                        "pink": "#ec4899", "cyan": "#22d3ee", "grey": "#9ca3af", "gray": "#9ca3af"}
            color = name_map.get(color, color)
            if "background" in t or " bg" in t:
                self.s.overlay_bg_color = color
            elif "accent" in t:
                self.s.overlay_accent_color = color
            else:
                self.s.overlay_text_color = color
            if self.overlay: self.overlay.set_colors(self.s.overlay_text_color, self.s.overlay_bg_color, self.s.overlay_accent_color)
            try: self.s.save()
            except Exception: pass
            self.say("Overlay colour updated."); return color, True
        if t in ("clear annotations", "clear overlay", "clear drawings"):
            if self.overlay: self.overlay.clear()
            return "cleared", True
        # --- custom voice & gesture triggers ---
        m = re.match(r"when i say (.+?)[, ]+(?:do|run|open|say) (.+)$", t)
        if m:
            from . import triggers
            triggers.add_voice_trigger(self.s, m.group(1), m.group(2))
            self.say(f"Done. When you say '{m.group(1)}', I'll do '{m.group(2)}'."); return "trigger added", True
        if t in ("enable snap trigger", "snap trigger on", "turn on snap trigger"):
            self.s.snap_trigger_enabled = True
            try: self.s.save()
            except Exception: pass
            self.say("Snap trigger on — snap your fingers and I'll wake up."); return "snap on", True
        if t in ("disable snap trigger", "snap trigger off", "turn off snap trigger"):
            self.s.snap_trigger_enabled = False
            try: self.s.save()
            except Exception: pass
            self.say("Snap trigger off."); return "snap off", True
        # --- talk <-> type seamless switching ---
        if t in ("switch to typing", "typing mode", "type mode"):
            self.typing_mode = True
            if self.hud: self.hud.focus_input()
            self.say("Typing mode — type your command."); return "typing", True
        if t in ("switch to voice", "voice mode", "talk mode", "listening mode"):
            self.typing_mode = False
            self.say("Voice mode — I'm listening."); return "voice", True
        # --- brain-powered free-form Q&A / anything else ---
        if t.startswith(("ask ", "question ")):
            q = t.split(" ", 1)[1]
            if self.brain and self.brain.available:
                # converse(): rolling-summary context — long chats NEVER grow RAM
                ans = self.brain.converse(q)
                if ans: self.say(ans); return ans, True
            self.say("The offline AI model isn't installed yet — say 'set up your brain' and I'll install it myself, free.")
            return "no brain", False
        if t in ("set up your brain", "setup your brain", "install your brain", "install brain",
                 "set up ai", "install ai", "download model", "download your model"):
            if self.brain:
                import threading as _th
                def _setup():
                    ok = self.brain.auto_setup(progress=lambda m: (print(m), self.hud and self.hud.log(m)))
                    self.say("My brain is installed and ready." if ok else
                             "Setup couldn't finish — I'll keep trying in the background. Voice commands work fine meanwhile.")
                self.say("Setting up my free offline AI now — I'll do it all myself. This is a one-time download.")
                _th.Thread(target=_setup, daemon=True).start()
                return "brain setup", True
            self.say("Brain isn't configured."); return "no brain", False

        return None

    @staticmethod
    def _parse_duration(s: str) -> int | None:
        s = s.strip()
        m = re.match(r"(\d+)\s*(second|minute|hour)s?", s)
        if not m: return None
        n, u = int(m.group(1)), m.group(2)
        return n * {"second": 1, "minute": 60, "hour": 3600}[u]

from pathlib import Path  # noqa: E402  (used in note handler)

HELP_TEXT = """I can do all of this by voice:
Apps: open/close Notepad, Chrome, Calculator, Settings, Spotify, VS Code and 45+ more.
Windows: minimize, maximize, snap left/right, switch window, show desktop, new desktop.
System: volume up/down/mute, brightness, Wi-Fi on/off, Bluetooth, dark mode, lock, sleep, shutdown, restart, screenshot.
Mouse & keyboard: show numbers (grid), click a number, click on Send, scroll up/down, press Enter, type dictation, copy/paste/cut, undo/redo.
Media: play, pause, next, previous. Files: create folder/file, search files, delete, list files, take a note.
Web: open website, search Google/YouTube, weather in any city.
Siri-style: what time is it, what's the date, set a timer for 5 minutes, remind me to..., calculate 12 plus 8.
AI computer use (offline, on your GPU): do <any task> — I see your screen and operate the PC for you. What's on my screen. Show me how to <task> — I coach you with on-screen highlights. Say stop or press Esc twice to halt instantly. Speak while I work to steer me.
Extras: interpret to Spanish, set speed to fast, overlay colour blue, when I say good morning open Chrome, enable snap trigger, brain status.
Start by saying: Hey Nerv, open Notepad."""
