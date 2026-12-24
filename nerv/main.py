"""Nerv entry point — wires listener -> router -> speaker + HUD + tray + hotkeys."""
from __future__ import annotations
import sys, threading, time
from .config import Settings, is_windows
from .speaker import Speaker
from .listener import Listener
from .commands import Router
from .hud import HUD

def main():
    settings = Settings.load()
    print("=" * 60); print("  NERV — Voice Control for Windows  (macOS parity, offline)")
    print("  Say: 'Hey Nerv, open Notepad'  •  'Hey Nerv, help' for all commands")
    print("  Hotkeys: Ctrl+Alt+N push-to-talk  •  Ctrl+Alt+M toggle listening  •  Ctrl+Alt+G grid")
    print("=" * 60)

    hud = HUD(settings)
    hud_thread = threading.Thread(target=hud.run, daemon=True); hud_thread.start()

    speaker = Speaker(rate=settings.tts_rate, voice=settings.tts_voice, enabled=settings.speak_responses)
    speaker.start()
    router = Router(speaker, settings, hud=hud)

    def on_transcript(text, final):
        hud.set_status(f"🎤 {text}" if not final else f"✓ {text}")
        if final:
            print(f"[heard] {text}")
            router.handle(text)

    listener = Listener(settings, on_transcript, on_level=hud.set_level)
    listener.start()
    hud.set_status("● Listening… say 'Hey Nerv'")
    speaker.say("Nerv is ready. Say Hey Nerv, then your command.")

    # global hotkeys (Windows only, needs `keyboard` package)
    if is_windows():
        try:
            import keyboard
            keyboard.add_hotkey(settings.toggle_listening_key, lambda: (
                listener.stop() if listener.listening else listener.start(),
                hud.set_status("● Listening…" if not listener.listening else "⏸ Paused")))
            keyboard.add_hotkey(settings.grid_key, hud.show_grid)
            print(f"[hotkeys] {settings.toggle_listening_key} toggle  •  {settings.grid_key} grid")
        except Exception as e:
            print(f"[hotkeys] unavailable ({e}) — voice wake-word still works.")

    # tray icon (optional)
    try:
        import pystray
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (64, 64), "#0b0f1a"); d = ImageDraw.Draw(img)
        d.ellipse([8, 8, 56, 56], fill="#22c55e"); d.text((22, 22), "N", fill="white")
        def _quit(icon, item): icon.stop(); sys.exit(0)
        tray = pystray.Icon("Nerv", img, "Nerv — Voice Control",
                            menu=pystray.Menu(pystray.MenuItem("Show / Hide HUD", lambda i, it: None),
                                              pystray.MenuItem("Quit Nerv", _quit)))
        threading.Thread(target=tray.run, daemon=True).start()
    except Exception:
        pass  # tray is optional

    try:
        while True: time.sleep(1)
    except KeyboardInterrupt:
        print("\n[Nerv] Bye."); listener.stop(); speaker.stop()

if __name__ == "__main__":
    main()
