"""Nerv Brain setup — installs a FREE, FULLY OFFLINE AI model sized to YOUR GPU + RAM.

You normally NEVER need to run this: Nerv installs its own brain automatically on first run
(auto_setup in config.json) and retries by itself until it succeeds. This script is just the
manual equivalent if you want to watch it happen in a terminal.

What it does (one time, internet needed ONLY for the download):
  1. Detects your GPU (NVIDIA/AMD), VRAM and system RAM.
  2. Installs Ollama (free, open-source local LLM runner — no account, no key) if missing.
  3. Downloads the best FREE open model that fits your hardware, plus a free vision model.
  4. After this, everything runs 100% OFFLINE on your GPU forever.

Run:  python download_model.py --brain        (or run setup_brain.bat)
Also downloads the offline speech model if missing:  python download_model.py
"""
from __future__ import annotations
import sys

def setup_brain() -> int:
    """One command does it ALL — Nerv installs its own free AI, sized to YOUR GPU + RAM."""
    from nerv.config import Settings
    from nerv.brain import Brain
    s = Settings.load()
    brain = Brain(s)
    ok = brain.auto_setup(progress=print)
    if ok:
        print("\n[brain] ✅ DONE — your FREE offline AI is ready.")
        print(f"[brain] Text model:   {brain.text_model}  (sized to your GPU + RAM)")
        print(f"[brain] Vision model: {brain.vision_model}  (Nerv can SEE your screen)")
        print(f"[brain] Context:      {brain.num_ctx} tokens — auto-slimmed, RAM stays flat forever")
        print("[brain] From now on everything is 100% offline. Start Nerv and say:")
        print("        'Hey Nerv, do <any task>'   •   'Hey Nerv, show me how to <task>'")
        return 0
    print("[brain] Setup couldn't finish right now (no internet?).")
    print("[brain] No problem — Nerv retries BY ITSELF on every start until it succeeds.")
    return 1

def setup_speech():
    """One-time Vosk speech model download (~40 MB). After this, speech recognition is offline too."""
    import io, urllib.request, zipfile
    from nerv.config import VOSK_MODEL_DIR
    if VOSK_MODEL_DIR.exists():
        print(f"[speech] Offline speech model already present: {VOSK_MODEL_DIR.name} ✔")
        return
    url = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
    print(f"[speech] Downloading offline speech model (~40 MB, one-time)…")
    VOSK_MODEL_DIR.parent.mkdir(parents=True, exist_ok=True)
    data = urllib.request.urlopen(url, timeout=300).read()
    zipfile.ZipFile(io.BytesIO(data)).extractall(VOSK_MODEL_DIR.parent)
    print("[speech] Done ✔ — speech recognition now works fully offline.")

if __name__ == "__main__":
    if "--brain" in sys.argv:
        sys.exit(setup_brain())
    setup_speech()
    if "--all" in sys.argv:
        sys.exit(setup_brain())
