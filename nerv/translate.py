"""Real-time language interpretation (Skydive-style) — speak in one language, Nerv types/displays
it in another, with minimal lag. 100% offline and free:

  1) Argos Translate (free offline neural translation) if installed        -> best
  2) Your local LLM (brain.py — Ollama) translating                        -> great
  3) Otherwise: shows the original text and tells you how to enable offline translation.

Commands: "interpret to spanish" ... "stop interpreting" / "translate <text> to <language>".
"""
from __future__ import annotations
import threading

LANG_ALIASES = {
    "spanish": "es", "french": "fr", "german": "de", "italian": "it", "portuguese": "pt",
    "dutch": "nl", "russian": "ru", "japanese": "ja", "chinese": "zh", "mandarin": "zh",
    "korean": "ko", "arabic": "ar", "hindi": "hi", "tamil": "ta", "telugu": "te",
    "english": "en", "turkish": "tr", "polish": "pl", "swedish": "sv", "greek": "el",
    "hebrew": "he", "thai": "th", "vietnamese": "vi", "indonesian": "id", "ukrainian": "uk",
    "bengali": "bn", "gujarati": "gu", "marathi": "mr", "kannada": "kn", "malayalam": "ml",
}

def lang_code(name: str) -> str:
    n = (name or "").strip().lower()
    return LANG_ALIASES.get(n, n if len(n) == 2 else "")

class Interpreter:
    def __init__(self, settings, brain=None, speaker=None, hud=None):
        self.s = settings; self.brain = brain; self.sp = speaker; self.hud = hud
        self.target = (settings.interpret_target or "").lower()   # "" = off
        self.type_on_screen = True     # typed into the focused app as you speak
        self.show_on_hud = True
        self.source_lang = "en"
        self._argos = None
        self._load_argos()

    def _load_argos(self):
        try:
            import argostranslate.translate as at   # free, offline neural MT
            self._argos = at
        except Exception:
            self._argos = None

    @property
    def active(self) -> bool: return bool(self.target)

    def start(self, language: str):
        self.target = language.strip().lower()
        self.s.interpret_target = self.target
        msg = (f"Interpreting into {self.target} now — just keep speaking. "
               f"Say 'stop interpreting' to end.")
        self._say(msg)

    def stop(self):
        self.target = ""; self.s.interpret_target = ""
        self._say("Interpretation off.")

    def _say(self, t):
        if self.sp and getattr(self.s, "speak_responses", True): self.sp.say(t)
        if self.hud: self.hud.log(f"Nerv: {t}")

    def translate(self, text: str, target: str = "") -> str:
        tgt_name = (target or self.target or "english").strip().lower()
        tgt = lang_code(tgt_name)
        if not text.strip(): return ""
        # 1) Argos offline translation pack
        if self._argos and tgt:
            try:
                res = self._argos.translate(text, self.source_lang, tgt)
                if res: return res
            except Exception:
                pass
        # 2) offline LLM translation (your GPU)
        if self.brain and getattr(self.brain, "available", False):
            out = self.brain.ask(
                f'Translate this into {tgt_name}. Reply with ONLY the translation, nothing else:\n\n{text}',
                system="You are a precise translator. Output only the translated text.")
            if out: return out.strip().strip('"')
        return ""   # caller decides what to do

    def handle_transcript(self, text: str):
        """Called for every final transcript while interpretation is ON."""
        if not self.active or not text.strip(): return
        out = self.translate(text)
        if out:
            if self.hud and self.show_on_hud:
                self.hud.log(f"🌍 {self.target}: {out}")
            if self.type_on_screen:
                from . import actions
                actions.type_fast(out + " ", 0.005)   # real-time typing into the focused app
        else:
            if self.hud:
                self.hud.log(f"🌍 ({self.target} translation unavailable — install the free offline "
                              f"translator via 'pip install argostranslate' + language pack, "
                              f"or run setup_brain.bat for LLM translation.)")
