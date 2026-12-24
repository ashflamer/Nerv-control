"""Nerv entry point — wires perception -> brain -> agent -> actions, plus HUD, tray, hotkeys.

Skydive-style, all offline on your own GPU:
  * live screen streaming (RAM only, zero retention)
  * wake-word voice + typed commands (Ctrl+D switches seamlessly)
  * computer-use agent with human yield, Esc×2 emergency stop, sensitive confirmations
  * on-screen overlays/annotations, 'Show Me' coaching, real-time interpretation
  * SELF-SETUP + SELF-HEALING: installs its own AI model on first run, guards your RAM,
    restarts crashed components, and always falls back gracefully — it never dies.
"""
from __future__ import annotations
import sys, threading, time, traceback
from .config import Settings, is_windows
from .speaker import Speaker
from .listener import Listener
from .commands import Router
from .hud import HUD
from .brain import Brain, RamGuard
from .vision import ScreenStream
from .overlay import Overlay
from .agent import TaskAgent
from .translate import Interpreter
from . import triggers as trig

def main():
    settings = Settings.load()

    # ---- global crash guard: log and keep Nerv alive no matter what ----
    log_path = settings.log_file
    def _excepthook(exc_type, exc, tb):
        try:
            msg = "".join(traceback.format_exception(exc_type, exc, tb))
            with open(log_path, "a", encoding="utf-8") as f: f.write(f"[crash-guard] {msg}\n")
            print(f"[crash-guard] recovered from: {exc}")
        except Exception:
            pass
    sys.excepthook = _excepthook
    try:
        threading.excepthook = lambda a: _excepthook(a.exc_type, a.exc_value, a.exc_traceback)
    except Exception:
        pass
    print("=" * 64)
    print("  NERV — Offline Computer Use + Voice Control for Windows")
    print("  Say: 'Hey Nerv, open Notepad'  •  'Hey Nerv, do <any task>'")
    print("  'Hey Nerv, show me how to ...'  •  'Hey Nerv, help'")
    print(f"  Hotkeys: {settings.launch_key} summon  •  {settings.mode_switch_key} talk⇄type  •  Esc×2 stop")
    print("  Privacy: screen & audio stay in RAM only — never recorded, never stored.")
    print("=" * 64)

    hud = HUD(settings)
    threading.Thread(target=hud.run, daemon=True).start()

    speaker = Speaker(rate=settings.tts_rate, voice=settings.tts_voice, enabled=settings.speak_responses)
    speaker.start()

    # ---- perception & brain ----
    brain = Brain(settings)
    print(f"[brain] {brain.describe_status()}")
    stream = ScreenStream(settings)
    stream.start()                                    # continuous live screen feed (RAM only)
    overlay = Overlay(settings)
    overlay.start()
    interpreter = Interpreter(settings, brain=brain, speaker=speaker, hud=hud)
    agent = TaskAgent(settings, brain, stream, speaker, hud=hud, overlay=overlay)
    router = Router(speaker, settings, hud=hud, brain=brain, agent=agent,
                    interpreter=interpreter, overlay=overlay, stream=stream)

    # ---- HUD wiring: typed commands, Stop button, push-to-talk ----
    hud.on_typed_command = lambda txt: router.handle(txt)
    hud.on_stop = agent.emergency_stop
    def ptt():
        hud.set_status("🎤 Listening (push-to-talk)…")
        settings.always_listening = False             # next utterance is for Nerv regardless of wake word
        def restore():
            time.sleep(12); settings.always_listening = True
        threading.Thread(target=restore, daemon=True).start()
    hud.on_ptt = ptt

    # ---- voice pipeline ----
    def on_transcript(text, final):
        hud.set_status(f"🎤 {text}" if not final else f"✓ {text}")
        if final:
            print(f"[heard] {text}")
            router.handle(text)
    listener = Listener(settings, on_transcript, on_level=hud.set_level, on_early=router.handle_early)
    router.listener = listener                        # 'stop listening' / 'wake up' now actually work
    listener.start()

    # ---- snap trigger (finger snap wakes Nerv) ----
    snap = None
    if getattr(settings, "snap_trigger_enabled", False):
        def on_snap():
            act = getattr(settings, "snap_action", "listen")
            hud.set_status("✨ Snap detected")
            if act == "listen":
                speaker.say("Yes?"); ptt()
            elif act == "toggle_listening":
                (listener.stop if listener.listening else listener.start)()
            else:
                router.handle(act, early=True)
        snap = trig.SnapDetector(settings, on_snap)
        listener.on_raw_level = snap.feed_level       # reuse the mic stream (no second mic open)
        snap.start()

    # ---- camera look-gestures (optional) ----
    if getattr(settings, "camera_gestures", False):
        def look_left(): hud.set_status("👈 look left")
        def look_right(): hud.set_status("👉 look right")
        cam = trig.CameraGestures(settings, look_left, look_right)
        if cam.available(): cam.start()
        else: print("[camera-gestures] opencv not installed — disabled (pip install opencv-python)")

    hud.set_status("● Listening… say 'Hey Nerv'")
    speaker.say("Nerv is ready. Say Hey Nerv, then your command.")

    # ---- FIRST-RUN AUTO-SETUP: Nerv installs its own free AI on your GPU, by itself ----
    def brain_setup_loop():
        if not getattr(settings, "auto_setup", True):
            return
        if brain.available and brain.backend != "none":
            hud.log(f"Nerv: Brain already ready — {brain.text_model} on your hardware ✔")
            return
        attempts = 0
        while attempts < 5:
            attempts += 1
            hud.set_status(f"🧠 Setting up my AI (attempt {attempts}) — voice commands work meanwhile…")
            def progress(msg):
                print(msg); hud.log(msg)
            ok = brain.auto_setup(progress=progress)
            if ok:
                hud.set_status(f"🧠 Brain ready — {brain.text_model} (offline, on your hardware)")
                speaker.say("My offline AI is installed and ready. I can now do full computer tasks for you.")
                return
            wait = min(300, 30 * attempts)
            hud.set_status(f"🧠 AI setup will retry in {wait}s — everything else works fine")
            time.sleep(wait)   # backoff: retry quietly (e.g. Wi-Fi not connected yet)
    threading.Thread(target=brain_setup_loop, daemon=True).start()

    # ---- RAM GUARD + housekeeping: flat memory, idle unload, component health ----
    guard = RamGuard(settings, brain)
    def housekeeping_loop():
        while True:
            try:
                guard.check()                 # high RAM -> shrink context -> unload -> smaller model
                brain.maybe_idle_unload()     # free RAM/VRAM when you haven't used the AI for a while
                if not stream._running:       # screen stream crashed? restart it
                    stream.start()
            except Exception as e:
                print(f"[housekeeping] {e}")
            time.sleep(5)
    threading.Thread(target=housekeeping_loop, daemon=True).start()

    # ---- global hotkeys (work from inside ANY app) ----
    if is_windows():
        try:
            import keyboard
            # Ctrl+Space: summon Nerv from any app (customizable in config.json -> launch_key)
            keyboard.add_hotkey(settings.launch_key, lambda: (
                hud.focus_input(), hud.set_status("🎤 Nerv summoned — speak or type")))
            # Ctrl+D: seamless talk <-> type switching
            def switch_mode():
                router.typing_mode = not router.typing_mode
                hud.flash_mode("type" if router.typing_mode else "voice")
                if router.typing_mode: hud.focus_input()
                speaker.say("Typing mode." if router.typing_mode else "Voice mode, I'm listening.")
            keyboard.add_hotkey(settings.mode_switch_key, switch_mode)
            # push-to-talk / toggle / grid
            keyboard.add_hotkey(settings.toggle_listening_key, lambda: (
                listener.stop() if listener.listening else listener.start(),
                hud.set_status("● Listening…" if listener.listening else "⏸ Paused")))
            keyboard.add_hotkey(settings.grid_key, hud.show_grid)
            # Esc twice within 1s: INSTANT EMERGENCY STOP (without closing the app)
            if getattr(settings, "esc_double_stop", True):
                state = {"last": 0.0}
                def on_esc(_e):
                    now = time.time()
                    if now - state["last"] < 1.0:
                        agent.emergency_stop()
                    state["last"] = now
                keyboard.on_press_key("esc", on_esc)
            print(f"[hotkeys] {settings.launch_key} summon • {settings.mode_switch_key} talk⇄type • "
                  f"{settings.grid_key} grid • Esc×2 emergency stop")
        except Exception as e:
            print(f"[hotkeys] unavailable ({e}) — voice + typed commands still work.")

    # ---- console typing (works everywhere, incl. headless) ----
    def stdin_loop():
        for line in sys.stdin:
            line = line.strip()
            if line: router.handle(line)
    threading.Thread(target=stdin_loop, daemon=True).start()

    # ---- tray icon (optional) ----
    try:
        import pystray
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (64, 64), "#0b0f1a"); d = ImageDraw.Draw(img)
        d.ellipse([8, 8, 56, 56], fill="#22c55e"); d.text((22, 22), "N", fill="white")
        def _quit(icon, item):
            icon.stop(); sys.exit(0)
        def _stop_task(icon, item):
            agent.emergency_stop()
        tray = pystray.Icon("Nerv", img, "Nerv — Voice Control",
                            menu=pystray.Menu(
                                pystray.MenuItem("Emergency stop current task", _stop_task),
                                pystray.MenuItem("Show / Hide HUD", lambda i, it: hud.focus_input()),
                                pystray.MenuItem("Quit Nerv", _quit)))
        threading.Thread(target=tray.run, daemon=True).start()
    except Exception:
        pass  # tray is optional

    try:
        while True: time.sleep(1)
    except KeyboardInterrupt:
        print("\n[Nerv] Bye."); listener.stop(); speaker.stop(); stream.stop()

if __name__ == "__main__":
    main()
