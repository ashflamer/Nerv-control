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
    m = re.search(pattern, text); return m.group(1).strip() if m else None

class Router:
    def __init__(self, speaker, settings, hud=None):
        self.sp = speaker; self.s = settings; self.hud = hud
        self.custom = load_custom_commands()
        self.last = ""

    def say(self, t): 
        if self.s.speak_responses: self.sp.say(t)
        if self.hud: self.hud.log(f"Nerv: {t}")

    def handle(self, raw: str) -> tuple[str, bool]:
        text = raw.strip().lower()
        if not text: return "", False
        self.last = text
        if self.hud: self.hud.log(f"You: {raw}")

        # wake-word gating (macOS: "Hey Siri" / Voice Control wake)
        if self.s.wake_word_enabled:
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

        # custom commands first
        if text in self.custom:
            cmd = self.custom[text]
            actions._run(["cmd", "/c", "start", "", cmd]); self.say(f"Running {text}."); return text, True

        r = self._route(text)
        if r is not None:
            reply, handled = r
            if reply: self.say(reply)
            return reply, handled
        # fuzzy fallback for app names: "open chrom" -> chrome
        m = re.match(r"open (.+)", text)
        if m:
            cand = difflib.get_close_matches(m.group(1), list(APPS.keys()), n=1, cutoff=0.6)
            if cand: actions.open_app(cand[0]); self.say(f"Opening {cand[0]}."); return cand[0], True
        self.say("Sorry, I didn't understand that command. Say 'help' for what I can do.")
        return "unknown", False

    def _route(self, t: str):
        A = actions
        # --- help / status ---
        if t in ("help", "what can you do", "commands", "show commands"): self.say(HELP_TEXT); return HELP_TEXT, True
        if t in ("stop listening", "go to sleep", "sleep mode", "mute yourself"): self.say("Going to sleep. Say my name to wake me."); return "sleep", True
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

        # --- dictation / typing (macOS Dictation) ---
        if t.startswith(("type ", "dictate ", "write ", "say ")):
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
            m2 = _extract(r"move mouse (?:to )?(\d+)[ ,]+(\d+)", t)
            if m2: A.move_mouse(int(m2.group(1)), int(m2.group(2))); return m2, True
            m2 = _extract(r"move mouse (up|down|left|right)(?: (\d+))?", t)
            if m2:
                d = {"up": (0, -int(m2.group(2) or 100)), "down": (0, int(m2.group(2) or 100)),
                     "left": (-int(m2.group(2) or 100), 0), "right": (int(m2.group(2) or 100), 0)}[m2.group(1)]
                A.move_mouse(dx=d[0], dy=d[1]); return m2.group(1), True
        if t.startswith("drag"):
            m2 = _extract(r"drag (?:from )?(\d+)[ ,]+(\d+) to (\d+)[ ,]+(\d+)", t)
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
        if t in ("turn wifi on", "wifi on", "enable wifi"): A.toggle_wifi(True); self.say("Wi-Fi on."); return "wifi on", True
        if t in ("turn wifi off", "wifi off", "disable wifi"): A.toggle_wifi(False); self.say("Wi-Fi off."); return "wifi off", True
        if t in ("turn bluetooth on", "bluetooth on"): A.toggle_bluetooth(True); return "bt on", True
        if t in ("turn bluetooth off", "bluetooth off"): A.toggle_bluetooth(False); return "bt off", True
        if t in ("dark mode", "turn dark mode on", "enable dark mode"): A.toggle_dark_mode(True); self.say("Dark mode on."); return "dark", True
        if t in ("light mode", "turn dark mode off"): A.toggle_dark_mode(False); self.say("Light mode on."); return "light", True
        if t in ("airplane mode", "toggle airplane"): A.toggle_airplane(True); return "airplane", True
        if t in ("lock", "lock computer", "lock screen"): A.power("lock"); return "lock", True
        if t in ("sleep", "sleep computer", "put computer to sleep"): A.power("sleep"); self.say("Sleeping."); return "sleep", True
        if t in ("shutdown", "shut down", "turn off computer", "turn off"): A.power("shutdown"); self.say("Shutting down in 5 seconds. Say 'cancel shutdown' to stop."); return "shutdown", True
        if t in ("restart", "reboot computer"): A.power("restart"); self.say("Restarting in 5 seconds."); return "restart", True
        if t in ("cancel shutdown", "cancel"): 
            import subprocess; subprocess.Popen(["shutdown", "/a"]); self.say("Shutdown cancelled."); return "cancel", True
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
Apps: open/close Notepad, Chrome, Calculator, Settings, Spotify, VS Code and 40+ more.
Windows: minimize, maximize, snap left/right, switch window, show desktop, new desktop.
System: volume up/down/mute, brightness, Wi-Fi on/off, Bluetooth, dark mode, lock, sleep, shutdown, restart, screenshot.
Mouse & keyboard: show numbers (grid), click a number, scroll up/down, press Enter, type dictation, copy/paste/cut, undo/redo.
Media: play, pause, next, previous.
Files: create folder/file, search files, delete, list files, take a note.
Web: open website, search Google/YouTube, weather in any city.
Siri-style: what time is it, what's the date, set a timer for 5 minutes, remind me to..., calculate 12 plus 8.
Start by saying: Hey Nerv, open Notepad."""
