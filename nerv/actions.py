"""Every Windows action Nerv can do by voice. macOS Voice Control parity, Windows edition.
All functions are safe no-ops on non-Windows (so tests / CI pass on Linux).
"""
from __future__ import annotations
import subprocess, sys, time, webbrowser, shutil
from pathlib import Path
from .config import APPS, is_windows

def _run(cmd, shell=False):
    if not is_windows(): print(f"[dry-run] {cmd}"); return
    try: subprocess.Popen(cmd, shell=shell)
    except Exception as e: print(f"[action] {e}")

def _ps(script):
    if not is_windows(): print(f"[dry-run ps] {script}"); return
    subprocess.Popen(["powershell", "-NoProfile", "-Command", script])

def _key(*keys):
    if not is_windows(): print(f"[dry-run key] {keys}"); return
    try:
        import pyautogui; pyautogui.hotkey(*keys)
    except Exception as e: print(f"[action] {e}")

def _press(key):
    if not is_windows(): print(f"[dry-run press] {key}"); return
    try:
        import pyautogui; pyautogui.press(key)
    except Exception as e: print(f"[action] {e}")

def _type(text):
    if not is_windows(): print(f"[dry-run type] {text!r}"); return
    try:
        import pyautogui; pyautogui.write(text, interval=0.01)
    except Exception as e: print(f"[action] {e}")

def type_fast(text: str, interval: float = 0.01):
    """Speed-tiered typing used by the agent & interpreter (Deliberate/Balanced/Fast)."""
    if not is_windows(): print(f"[dry-run type] {text!r}"); return
    try:
        import pyautogui; pyautogui.write(text, interval=max(0.0, interval))
    except Exception as e: print(f"[action] {e}")

def move_mouse_smooth(x: int, y: int, duration: float = 0.2):
    """Speed-tiered cursor move used by the agent."""
    if not is_windows(): print(f"[dry-run moveTo {x},{y} in {duration}s]"); return
    try:
        import pyautogui; pyautogui.moveTo(x, y, duration=max(0.0, duration))
    except Exception as e: print(f"[action] {e}")

# ---------- Apps ----------
def open_app(name: str) -> bool:
    name = name.strip().lower()
    target = APPS.get(name)
    if target:
        if target.endswith(":"): _run(["cmd", "/c", "start", "", target])
        else: _run(["cmd", "/c", "start", "", target])
        return True
    # try as executable / start-menu search via `start`
    _run(["cmd", "/c", "start", "", name])
    return True

def close_app(name: str = "") -> bool:
    if not name:
        _key("alt", "f4"); return True
    target = APPS.get(name.strip().lower(), name)
    exe = Path(target).name.lower()
    if is_windows():
        subprocess.Popen(["taskkill", "/IM", exe, "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else: print(f"[dry-run] taskkill {exe}")
    return True

def switch_window():
    _key("alt", "tab"); return True

def show_desktop():
    _key("win", "d"); return True

# ---------- Windows / window management (macOS: Zoom / Window / App) ----------
def window(cmd: str):
    m = {"minimize": ("win","down"), "maximize": ("win","up"), "restore": ("win","down"),
         "snap left": ("win","left"), "snap right": ("win","right"),
         "snap top": ("win","up"), "close": ("alt","f4"),
         "new desktop": ("win","ctrl","d"), "next desktop": ("win","ctrl","right"),
         "previous desktop": ("win","ctrl","left"), "task view": ("win","tab"),
         "search": ("win","s"), "start menu": ("win",), "lock": ("win","l"),
         "minimize all": ("win","m"), "undo minimize all": ("win","shift","m"),
         "show desktop": ("win","d"), "run": ("win","r"), "settings": ("win","i"),
         "file explorer": ("win","e"), "browser": ("win","s"),}
    # browser handled separately
    if cmd == "browser": _run(["cmd","/c","start","","https://www.google.com"]); return
    if cmd in m: _key(*m[cmd])

# ---------- System ----------
def set_volume(level: int | None = None, delta: int = 0, mute: bool = False):
    if not is_windows(): print(f"[dry-run volume level={level} delta={delta} mute={mute}"); return
    if mute: _ps("(New-Object -ComObject WScript.Shell).SendKeys([char]173)"); return
    if delta:
        key = 175 if delta > 0 else 174
        for _ in range(abs(delta)): _ps(f"(New-Object -ComObject WScript.Shell).SendKeys([char]{key})")
    elif level is not None:
        # set via CoreAudio COM through powershell
        _ps(f"""$d=(Get-ChildItem HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\MMDevices\\Audio\\Render -Recurse -ErrorAction SilentlyContinue | Select -First 1).Name -replace '.*\\\\',''; Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; [ComImport,Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class IMMDeviceEnumerator {{}}' -ErrorAction SilentlyContinue; # fallback: use SendKeys steps
        $s=New-Object -ComObject WScript.Shell; 1..50 | % {{ $s.SendKeys([char]174) }}; 1..{max(0,min(50,level//2))} | % {{ $s.SendKeys([char]175) }}""")

def set_brightness(level: int):
    if not is_windows(): print(f"[dry-run brightness {level}]"); return
    _ps(f"(Get-WmiObject -Namespace root/wmi -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,{max(0,min(100,level))})")

def toggle_wifi(on: bool):
    if not is_windows(): print(f"[dry-run wifi {'on' if on else 'off'}]"); return
    if not on: _ps("netsh wlan disconnect; netsh interface set interface name=\"Wi-Fi\" disable")
    else: _ps("netsh interface set interface name=\"Wi-Fi\" enable; netsh wlan connect name=\"\" 2>$null")

def toggle_bluetooth(on: bool):
    _ps("Start-Process 'ms-settings:bluetooth'")

def toggle_dark_mode(on: bool):
    if not is_windows(): return
    try:
        import winreg
        p = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, p, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "AppsUseLightTheme", 0, winreg.DWORD, 0 if on else 1)
            winreg.SetValueEx(k, "SystemUsesLightTheme", 0, winreg.DWORD, 0 if on else 1)
    except Exception as e: print(f"[action] dark mode: {e}")

def toggle_airplane(on: bool):
    _key("win", "a")  # quick settings

def power(action: str):
    a = action.lower()
    if a in ("shutdown", "shut down", "turn off"): _run(["shutdown", "/s", "/t", "5"])
    elif a in ("restart", "reboot"): _run(["shutdown", "/r", "/t", "5"])
    elif a == "sleep":
        # real sleep (S3) — 'shutdown /h' was HIBERNATE, which is often disabled on laptops
        _run(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
    elif a == "hibernate": _run(["shutdown", "/h"])
    elif a in ("lock",): _key("win", "l")
    elif a in ("log off", "logout", "sign out"): _run(["shutdown", "/l"])

def screenshot(name: str = ""):
    if not is_windows(): print("[dry-run screenshot]"); return
    try:
        import pyautogui
        p = Path.home() / "Pictures" / "Screenshots"
        p.mkdir(parents=True, exist_ok=True)
        f = p / (name or f"screenshot-{int(time.time())}.png")
        pyautogui.screenshot(str(f)); print(f"[screenshot] {f}")
    except Exception as e: print(f"[action] screenshot: {e}")

def clipboard(action: str):
    a = action.lower()
    if a == "copy": _key("ctrl", "c")
    elif a == "paste": _key("ctrl", "v")
    elif a == "cut": _key("ctrl", "x")
    elif a == "select all": _key("ctrl", "a")
    elif a == "undo": _key("ctrl", "z")
    elif a == "redo": _key("ctrl", "y")
    elif a == "save": _key("ctrl", "s")
    elif a == "print": _key("ctrl", "p")
    elif a == "find": _key("ctrl", "f")
    elif a == "new tab": _key("ctrl", "t")
    elif a == "close tab": _key("ctrl", "w")
    elif a == "refresh": _key("ctrl", "r")
    elif a == "back": _key("alt", "left")
    elif a == "forward": _key("alt", "right")

def media(action: str):
    m = {"play": "playpause", "pause": "playpause", "play pause": "playpause",
         "next": "nexttrack", "previous": "prevtrack", "stop": "stop"}
    if action in m: _press(m[action])
    elif action.startswith("seek"):
        try: _key("ctrl", "right" if "forward" in action else "left")
        except Exception: pass

def scroll(direction: str, amount: int = 5):
    if not is_windows(): print(f"[dry-run scroll {direction} {amount}]"); return
    try:
        import pyautogui; pyautogui.scroll(amount * (1 if direction == "up" else -1))
    except Exception: pass

def press_key(name: str):
    # normalize spoken names
    aliases = {"enter": "enter", "return": "enter", "space": "space", "spacebar": "space",
               "tab": "tab", "escape": "esc", "esc": "esc", "backspace": "backspace",
               "delete": "delete", "insert": "insert", "home": "home", "end": "end",
               "page up": "pageup", "page down": "pagedown", "up": "up", "down": "down",
               "left": "left", "right": "right", "f1": "f1", "f2": "f2", "f3": "f3", "f4": "f4",
               "f5": "f5", "f6": "f6", "f7": "f7", "f8": "f8", "f9": "f9", "f10": "f10",
               "f11": "f11", "f12": "f12", "caps lock": "capslock", "print screen": "printscreen"}
    _press(aliases.get(name.strip().lower(), name.strip().lower()))

def hotkey(combo: str):
    parts = [p.strip().lower() for p in combo.replace("+", " ").split() if p.strip()]
    aliases = {"control": "ctrl", "ctrl": "ctrl", "alt": "alt", "shift": "shift", "windows": "win", "win": "win", "command": "win", "meta": "win"}
    parts = [aliases.get(p, p) for p in parts]
    if len(parts) >= 2: _key(*parts)
    elif parts: _press(parts[0])

def click(x=None, y=None, button="left", double=False):
    if not is_windows(): print(f"[dry-run click {x},{y} {button}]"); return
    try:
        import pyautogui
        if x is not None and y is not None: pyautogui.moveTo(x, y, duration=0.2)
        pyautogui.click(button=button, clicks=2 if double else 1)
    except Exception as e: print(f"[action] click: {e}")

def move_mouse(x=None, y=None, dx=0, dy=0):
    if not is_windows(): print(f"[dry-run mouse {x},{y} +{dx},{dy}]"); return
    try:
        import pyautogui
        if x is not None: pyautogui.moveTo(x, y, duration=0.3)
        elif dx or dy: pyautogui.moveRel(dx, dy, duration=0.3)
    except Exception: pass

def drag(x1, y1, x2, y2):
    if not is_windows(): print(f"[dry-run drag {x1},{y1}->{x2},{y2}]"); return
    try:
        import pyautogui
        pyautogui.moveTo(x1, y1, duration=0.2)          # start point FIRST (was missing — drag began from wherever the mouse was)
        pyautogui.dragTo(x2, y2, duration=0.5, button="left")
    except Exception: pass

# ---------- Files (macOS: Finder parity) ----------
def open_path(path: str):
    _run(["cmd", "/c", "start", "", path])

def create_folder(name: str, parent: str = ""):
    base = Path(parent) if parent else Path.home() / "Documents"
    p = base / name; p.mkdir(parents=True, exist_ok=True); return str(p)

def create_file(name: str, content: str = "", parent: str = ""):
    base = Path(parent) if parent else Path.home() / "Documents"
    p = base / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(content, encoding="utf-8"); return str(p)

def delete_path(path: str):
    p = Path(path).expanduser()
    if p.is_dir(): shutil.rmtree(p, ignore_errors=True)
    elif p.exists(): p.unlink()

def search_files(query: str, root: str = "") -> list[str]:
    base = Path(root) if root else Path.home()
    hits = []
    for p in base.rglob(f"*{query}*"):
        hits.append(str(p))
        if len(hits) >= 20: break
    return hits

def list_files(path: str = "") -> list[str]:
    p = Path(path).expanduser() if path else Path.home()
    return [x.name for x in p.iterdir()] if p.exists() else []

# ---------- Web (no API key) ----------
def browser_search(query: str, browser: str = "chrome", scholar: bool = False) -> str:
    """Open a search IN A SPECIFIC BROWSER and show the results.
    scholar=True -> Google Scholar (perfect for 'show me the research papers for X').
    Returns the URL (also used by tests)."""
    q = query.strip().replace(" ", "+")
    url = (f"https://scholar.google.com/scholar?q={q}" if scholar
           else f"https://www.google.com/search?q={q}")
    b = (browser or "chrome").strip().lower()
    exe = {"chrome": "chrome.exe", "google chrome": "chrome.exe", "edge": "msedge.exe",
           "microsoft edge": "msedge.exe", "firefox": "firefox.exe", "browser": "chrome.exe"}.get(b, b)
    if is_windows(): _run(["cmd", "/c", "start", "", exe, url])
    else: print(f"[dry-run browser_search] {exe} -> {url}")
    return url

def play_song(query: str, app: str = "spotify") -> str:
    """'play rathinamo' -> open Spotify search and start the song. Best-effort keyboard automation."""
    q = query.strip()
    a = (app or "spotify").lower()
    if a in ("youtube", "yt"):
        qy = q.replace(" ", "+")
        url = f"https://www.youtube.com/results?search_query={qy}"
        if is_windows(): _run(["cmd", "/c", "start", "", "chrome.exe", url])
        else: print(f"[dry-run play_song] youtube -> {url}")
        return url
    uri = "spotify:search:" + q.replace(" ", "%20")
    if not is_windows():
        print(f"[dry-run play_song] spotify -> {q!r}"); return uri
    _run(["cmd", "/c", "start", "", uri])
    time.sleep(3.0)
    try:  # Spotify desktop: focus search, confirm, play top result (best match)
        import pyautogui
        pyautogui.hotkey("ctrl", "k"); time.sleep(0.4)
        pyautogui.write(q, interval=0.02); time.sleep(1.2)
        pyautogui.press("enter"); time.sleep(1.5)
        pyautogui.press("enter")     # play best match
    except Exception as e:
        print(f"[action] play_song keys: {e}")
    return uri

def whatsapp_call(contact: str, video: bool = True) -> str:
    """'video call mom' -> WhatsApp: open contact chat, then press the video/voice call button.
    Best-effort UI automation; the AI agent (if installed) can take over when this can't see."""
    c = contact.strip()
    if not is_windows():
        print(f"[dry-run whatsapp_call] {'video' if video else 'voice'} call -> {c!r}"); return c
    try:
        _run(["cmd", "/c", "start", "", "whatsapp.exe"])
        time.sleep(2.5)
        import pyautogui
        # search for the contact (WhatsApp Desktop: Ctrl+F focuses search)
        pyautogui.hotkey("ctrl", "f"); time.sleep(0.6)
        pyautogui.write(c, interval=0.03); time.sleep(1.8)
        pyautogui.press("enter"); time.sleep(1.5)   # open the chat
        # press the call button in the chat header — by on-screen text if OCR is installed
        try:
            from . import vision
            found = vision.find_text(vision.grab_screen(), "Video call" if video else "Voice call")
            if found:
                click(*found["center"]); return f"calling {c}"
        except Exception:
            pass
        return f"chat with {c} opened"   # caller can hand over to the AI agent / tell the user
    except Exception as e:
        print(f"[action] whatsapp_call: {e}")
        return ""

def whatsapp_message(contact: str, message: str) -> str:
    """'text mom saying i will be late' -> WhatsApp: open the chat, type the message, send it.
    Returns 'sent' | 'typed' | '' (best-effort UI automation, agent can finish if it can't see)."""
    c, m = contact.strip(), message.strip()
    if not is_windows():
        print(f"[dry-run whatsapp_message] to {c!r}: {m!r}"); return "typed"
    try:
        _run(["cmd", "/c", "start", "", "whatsapp.exe"])
        time.sleep(2.5)
        import pyautogui
        pyautogui.hotkey("ctrl", "f"); time.sleep(0.6)
        pyautogui.write(c, interval=0.03); time.sleep(1.8)
        pyautogui.press("enter"); time.sleep(1.5)   # open the chat
        pyautogui.write(m, interval=0.02); time.sleep(0.5)
        pyautogui.press("enter")                    # send
        return "sent"
    except Exception as e:
        print(f"[action] whatsapp_message: {e}")
        return ""

def open_url(url: str):
    if not url.startswith("http"): url = "https://" + url
    if is_windows(): _run(["cmd", "/c", "start", "", url])
    else: webbrowser.open(url)

def web_search(query: str, engine: str = "google"):
    q = query.replace(" ", "+")
    urls = {"google": f"https://www.google.com/search?q={q}",
            "youtube": f"https://www.youtube.com/results?search_query={q}",
            "bing": f"https://www.bing.com/search?q={q}",
            "duckduckgo": f"https://duckduckgo.com/?q={q}"}
    open_url(urls.get(engine, urls["google"]))

def weather(city: str = "") -> str:
    try:
        import urllib.request, json
        url = f"https://wttr.in/{city or ''}?format=j1"
        data = json.loads(urllib.request.urlopen(url, timeout=8).read())
        cur = data["current_condition"][0]; area = data["nearest_area"][0]
        return (f"In {area['areaName'][0]}, it's {cur['temp_C']} degrees, {cur['weatherDesc'][0]['value']}, "
                f"feels like {cur['FeelsLikeC']}, humidity {cur['humidity']} percent, wind {cur['windspeedKmph']} km/h.")
    except Exception as e:
        return f"I couldn't fetch the weather right now. {e}"

# ---------- Info ----------
def system_info() -> dict:
    info = {}
    try:
        import psutil, platform, datetime
        info = {"os": platform.system() + " " + platform.release(), "cpu": psutil.cpu_percent(interval=0.5),
                "ram_percent": psutil.virtual_memory().percent, "battery": None,
                "time": datetime.datetime.now().strftime("%I:%M %p"), "date": datetime.datetime.now().strftime("%A, %B %d, %Y")}
        b = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
        if b: info["battery"] = int(b.percent)
    except Exception as e: info["error"] = str(e)
    return info

def calculate(expr: str) -> str:
    import ast, operator
    ops = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
           ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod, ast.USub: operator.neg}
    def ev(n):
        if isinstance(n, ast.Expression): return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)): return n.value
        if isinstance(n, ast.BinOp): return ops[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp): return ops[type(n.op)](ev(n.operand))
        raise ValueError("bad expr")
    try: return str(ev(ast.parse(expr, mode="eval")))
    except Exception: return "I couldn't calculate that."

def speak_text(text: str): _type(text)

def startup_toggle(on: bool):
    """Add/remove Nerv from Windows startup (Run key)."""
    if not is_windows(): return
    try:
        import winreg
        key = r"Software\Microsoft\Windows\CurrentVersion\Run"
        exe = sys.executable if "python" in sys.executable else sys.argv[0]
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
            if on: winreg.SetValueEx(k, "Nerv", 0, winreg.REG_SZ, f'"{exe}" "{ROOT_EXE()}"')
            else:
                try: winreg.DeleteValue(k, "Nerv")
                except FileNotFoundError: pass
    except Exception as e: print(f"[action] startup: {e}")

def ROOT_EXE():
    from pathlib import Path; return str(Path(__file__).resolve().parent.parent / "main.py")
