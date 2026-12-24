"""Nerv Brain setup — installs a FREE, FULLY OFFLINE AI model that runs on YOUR GPU.

What this does (one time, internet needed ONLY for the download):
  1. Detects your GPU (NVIDIA/AMD) and VRAM.
  2. Installs Ollama (free, open-source local LLM runner — no account, no key) if missing.
  3. Downloads the best FREE open model that fits your GPU (e.g. qwen2.5:7b for 8 GB VRAM)
     plus a free vision model (moondream / qwen2.5vl) so Nerv can SEE your screen.
  4. After this, everything runs 100% OFFLINE on your GPU forever.

Run:  python download_model.py --brain        (or run setup_brain.bat)
Also downloads the offline speech model if missing:  python download_model.py
"""
from __future__ import annotations
import subprocess, sys, shutil, time

def setup_brain() -> int:
    from nerv.config import Settings
    from nerv.brain import Brain, detect_gpu
    s = Settings.load()
    gpu = detect_gpu()
    if gpu.get("name"):
        print(f"[brain] GPU found: {gpu['name']} — {gpu['vram_gb']} GB VRAM ({gpu['vendor']})")
    else:
        print("[brain] No GPU detected — a small fast model will run on CPU instead (still free, still offline).")

    if shutil.which("ollama") is None:
        print("[brain] Ollama (free local AI runner) is not installed.")
        print("[brain] Installing it now with winget (free, no account needed)…")
        try:
            r = subprocess.run(["winget", "install", "--id", "Ollama.Ollama", "-e",
                                "--accept-package-agreements", "--accept-source-agreements"],
                               capture_output=False)
            if r.returncode != 0: raise RuntimeError("winget failed")
            print("[brain] Ollama installed. Starting it…")
            subprocess.Popen(["ollama", "serve"], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            time.sleep(4)
        except Exception as e:
            print(f"[brain] Could not auto-install ({e}).")
            print("[brain] Install it free from https://ollama.com/download and run this again.")
            return 1
    else:
        # make sure the server is up
        try:
            import urllib.request
            urllib.request.urlopen(s.ollama_host + "/api/tags", timeout=2)
        except Exception:
            print("[brain] Starting Ollama server…")
            subprocess.Popen(["ollama", "serve"], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            time.sleep(4)

    brain = Brain(s)
    if not brain._ollama_up():
        print("[brain] Ollama server not reachable. Open a terminal and run: ollama serve")
        return 1
    ok = brain.ensure_models(progress=print)
    if ok:
        print("\n[brain] ✅ DONE — your FREE offline AI is ready.")
        print(f"[brain] Text model:   {brain.text_model}  (runs on your GPU)")
        print(f"[brain] Vision model: {brain.vision_model}  (Nerv can SEE your screen)")
        print("[brain] From now on everything is 100% offline. Start Nerv and say:")
        print("        'Hey Nerv, do <any task>'   •   'Hey Nerv, show me how to <task>'")
        return 0
    print("[brain] Model download failed — check your internet connection and run again.")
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
