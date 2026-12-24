"""Nerv Brain — a FREE, FULLY OFFLINE LLM that runs on YOUR GPU (and RAM). No API keys, no cloud, ever.

NEW in this version — built so it NEVER dies and NEVER eats all your RAM:
  * First-run AUTO-SETUP: Nerv installs Ollama + downloads the right model BY ITSELF
    (picked from your GPU VRAM + system RAM), shows progress in the HUD/voice. No manual steps.
  * Context manager: long conversations are SLIMMED automatically (rolling summary of old
    turns + sliding window) — RAM stays FLAT no matter how long you talk. It never "fills up".
  * RAM guard: watches system RAM; if usage climbs it shrinks the context, unloads the model
    from memory, and steps down to a smaller model — gracefully, mid-conversation.
  * Fallback chain: big model -> small model -> tiny model -> CPU model -> rule-based commands.
    Every step keeps Nerv alive and useful. Every request has timeouts + retries.
  * Watchdog: if Ollama crashes or hangs, Nerv restarts it automatically and retries.
  * Idle unload: the model leaves VRAM/RAM after a few idle minutes; it reloads on demand.

Backends (all free software):
  1) ollama      — https://ollama.com (free). One-time model download, then 100% offline, on your GPU.
  2) llama_cpp   — llama-cpp-python + a GGUF file on disk. Fully local, GPU offload supported.
  3) none        — no LLM: rule-based voice commands still work 100%.
"""
from __future__ import annotations
import base64, json, re, shutil, subprocess, threading, time, urllib.request  # noqa: F401
from pathlib import Path

# ---- free model catalogue (Ollama library, free open licenses) ----
# text tiers by GPU VRAM (GB): pick the smartest model that fits comfortably on the GPU
TEXT_TIERS = [(4, "qwen2.5:3b"), (8, "qwen2.5:7b"), (16, "qwen2.5:14b"), (24, "qwen2.5:32b"), (999, "qwen3:32b")]
FAST_TEXT_TIERS = [(4, "qwen2.5:1.5b"), (8, "qwen2.5:3b"), (16, "qwen2.5:7b"), (999, "qwen2.5:7b")]  # "fastest" tier
VISION_TIERS = [(4, "moondream"), (8, "qwen2.5vl:3b"), (12, "qwen2.5vl:7b"), (999, "qwen2.5vl:7b")]

# full fallback ladders — if a model fails (RAM, crash, missing), step down one rung, never die
TEXT_FALLBACK_LADDER = ["qwen2.5:32b", "qwen2.5:14b", "qwen2.5:7b", "qwen2.5:3b", "qwen2.5:1.5b"]
VISION_FALLBACK_LADDER = ["qwen2.5vl:7b", "qwen2.5vl:3b", "moondream"]

SPEEDS = {
    # speed tier -> (cursor move secs, typing interval secs, pause between agent actions)
    "deliberate": (0.50, 0.040, 0.35),
    "balanced":   (0.20, 0.010, 0.12),
    "fast":       (0.04, 0.002, 0.02),
}

def detect_gpu() -> dict:
    """Detect GPU + VRAM. nvidia-smi -> NVIDIA; WMI -> fallbacks. Never raises."""
    info = {"vendor": None, "name": None, "vram_gb": 0.0}
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5)
        if out.returncode == 0 and out.stdout.strip():
            name, mem = out.stdout.strip().splitlines()[0].rsplit(",", 1)
            info = {"vendor": "nvidia", "name": name.strip(), "vram_gb": round(float(mem) / 1024, 1)}
            return info
    except Exception:
        pass
    try:  # AMD / other via WMI (Windows)
        ps = ("(Get-CimInstance Win32_VideoController | Select-Object -First 1 Name,AdapterRAM | "
              "ForEach-Object { $_.Name + '|' + $_.AdapterRAM })")
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                             capture_output=True, text=True, timeout=8)
        if out.returncode == 0 and "|" in out.stdout:
            name, ram = out.stdout.strip().splitlines()[0].rsplit("|", 1)
            info = {"vendor": "amd/other", "name": name.strip(),
                    "vram_gb": round(float(ram or 0) / (1024 ** 3), 1)}
    except Exception:
        pass
    return info

def detect_ram_gb() -> float:
    try:
        import psutil
        return round(psutil.virtual_memory().total / (1024 ** 3), 1)
    except Exception:
        return 8.0

def ram_percent_used() -> float:
    try:
        import psutil
        return float(psutil.virtual_memory().percent)
    except Exception:
        return 0.0

def pick_model(tiers, vram_gb: float) -> str:
    for limit, model in tiers:
        if vram_gb <= limit:
            return model
    return tiers[-1][1]

def pick_text_model(vram_gb: float, ram_gb: float, fastest: bool = False) -> str:
    """Choose the model from BOTH GPU VRAM and system RAM — never picks something that
    would choke the machine. VRAM is the fast path; RAM is the CPU fallback budget."""
    tiers = FAST_TEXT_TIERS if fastest else TEXT_TIERS
    if vram_gb and vram_gb > 0.5:
        model = pick_model(tiers, vram_gb)
        # even with a GPU, keep total system safe: tiny RAM machines get a smaller model
        if ram_gb and ram_gb < 8 and model not in ("qwen2.5:1.5b", "qwen2.5:3b"):
            model = "qwen2.5:3b"
        return model
    # no GPU -> run on CPU using system RAM budget (~40% of RAM, minus OS headroom)
    budget_gb = max(2.0, (ram_gb or 8) * 0.4)
    cpu_tiers = [(3, "qwen2.5:1.5b"), (6, "qwen2.5:3b"), (10, "qwen2.5:7b"), (999, "qwen2.5:7b")]
    return pick_model(cpu_tiers, budget_gb)

def pick_vision_model(vram_gb: float, ram_gb: float) -> str:
    if vram_gb and vram_gb >= 6:
        return "qwen2.5vl:7b" if vram_gb >= 10 else "qwen2.5vl:3b"
    if vram_gb and vram_gb >= 3:
        return "qwen2.5vl:3b"
    return "moondream"   # tiny, runs anywhere

def pick_num_ctx(vram_gb: float, ram_gb: float) -> int:
    """Context window sized to the machine — big enough to be useful, small enough to
    NEVER fill RAM. Grows with your hardware, capped safely."""
    if vram_gb >= 12 and ram_gb >= 24: return 16384
    if vram_gb >= 8 and ram_gb >= 16:  return 8192
    if ram_gb >= 12:                   return 4096
    return 2048

def fallback_models_for(model: str, ladder: list[str]) -> list[str]:
    """Given the current model, return the smaller rungs to try if it fails."""
    try:
        i = next(idx for idx, m in enumerate(ladder) if m.split(":")[0] == model.split(":")[0] and m == model
                 or model.startswith(m) or m.startswith(model.split(":")[0]))
    except StopIteration:
        return ladder[-2:]
    below = ladder[i + 1:] if i + 1 < len(ladder) else []
    return below or [ladder[-1]]

# ---------------- context management: RAM stays FLAT forever ----------------
class ContextManager:
    """Keeps chat history inside a fixed budget so memory NEVER grows without bound.

    * system prompt is always pinned
    * recent turns kept verbatim (sliding window)
    * older turns are folded into a tiny rolling summary line ("Earlier: ...")
    * hard character budget — trimmed before every single request
    """

    def __init__(self, max_chars: int = 12000, keep_recent: int = 6):
        self.max_chars = max(2000, int(max_chars))
        self.keep_recent = max(2, int(keep_recent))
        self.turns: list[dict] = []          # user/assistant turns only
        self.summary = ""                    # rolling summary of dropped turns

    def add(self, role: str, content: str):
        if role not in ("user", "assistant") or not content:
            return
        self.turns.append({"role": role, "content": str(content)[:4000]})
        self._trim()

    def _trim(self):
        # fold everything older than the recent window into the rolling summary
        while len(self.turns) > self.keep_recent * 2:
            old = self.turns.pop(0)
            snippet = old["content"].replace("\n", " ")[:140]
            line = f"{old['role']}: {snippet}"
            self.summary = (self.summary + " | " + line) if self.summary else line
            if len(self.summary) > 1200:          # summary itself is bounded — flat RAM forever
                self.summary = "…" + self.summary[-1200:]
        # hard character budget across everything
        def total():
            return len(self.summary) + sum(len(t["content"]) for t in self.turns)
        while total() > self.max_chars and len(self.turns) > 2:
            self.turns.pop(0)
        while total() > self.max_chars and self.turns:
            self.turns[0]["content"] = self.turns[0]["content"][len(self.turns[0]["content"]) // 2:]
            if len(self.turns[0]["content"]) < 40:
                self.turns.pop(0)

    def build(self, system: str) -> list[dict]:
        msgs = [{"role": "system", "content": system or ""}]
        if self.summary:
            msgs.append({"role": "system", "content": f"Earlier conversation (summary): {self.summary}"})
        return msgs + list(self.turns)

    def reset(self):
        self.turns = []; self.summary = ""

    def size(self) -> int:
        return len(self.summary) + sum(len(t["content"]) for t in self.turns)

# ---------------- RAM guard ----------------
class RamGuard:
    """Watches system RAM. When it climbs, it acts in stages instead of letting Nerv die:
       stage 1: shrink context budget   stage 2: unload model from RAM/VRAM
       stage 3: step down to a smaller model   stage 4: pause LLM, rule-based mode (never dead)"""

    def __init__(self, settings, brain=None):
        self.s = settings; self.brain = brain
        self.limit = float(getattr(settings, "ram_limit_percent", 85) or 85)
        self.stage = 0
        self.last_action = 0.0

    def check(self) -> int:
        """Returns current stage 0..3; takes action when crossing the limit."""
        pct = ram_percent_used()
        now = time.time()
        if pct < self.limit - 8:               # recovered -> relax back
            self.stage = 0
            return 0
        if pct < self.limit:
            return self.stage
        if now - self.last_action < 10:        # don't thrash
            return self.stage
        self.last_action = now
        self.stage = min(3, self.stage + 1)
        try:
            if self.brain:
                if self.stage == 1:
                    self.brain.shrink_context()
                elif self.stage == 2:
                    self.brain.unload_models()
                elif self.stage >= 3:
                    self.brain.step_down_model()
        except Exception:
            pass
        return self.stage

# ---------------- the brain ----------------
class Brain:
    """Offline LLM access with auto-setup, flat-RAM context and full fallback ladders.
    `available` tells you if a model is ready — and Nerv ALWAYS works even when it isn't."""

    def __init__(self, settings):
        self.s = settings
        self.backend = "none"
        self.gpu = detect_gpu() if settings.gpu_auto else {"vendor": None, "name": None, "vram_gb": 0.0}
        self.ram_gb = detect_ram_gb()
        self.text_model = settings.llm_model
        self.vision_model = settings.vision_model
        self.num_ctx = pick_num_ctx(self.gpu.get("vram_gb", 0.0) or 0.0, self.ram_gb)
        self.ctx = ContextManager(max_chars=getattr(settings, "max_context_chars", None) or self.num_ctx * 3)
        self._lock = threading.Lock()
        self._llm = None                        # llama_cpp handle
        self._last_used = 0.0
        self._ollama_proc = None
        self.text_ladder: list[str] = []       # fallback ladder for current model
        self.vision_ladder: list[str] = []
        self.setup_state = {"stage": "idle", "detail": "", "progress": 0}
        self._detect()

    # ---------------- detection ----------------
    def _detect(self):
        want = (self.s.brain_backend or "auto").lower()
        if want in ("auto", "ollama") and self._ollama_up():
            self.backend = "ollama"
        elif want in ("auto", "llama_cpp"):
            self._try_llama_cpp()
        elif want == "none":
            self.backend = "none"
        # ALWAYS compute which free models fit this hardware (even before Ollama is installed),
        # so 'brain status' can show what WILL be used and auto_setup knows what to download.
        try:
            self._pick_models()
        except Exception as e:
            print(f"[brain] model pick: {e}")

    def _ollama_up(self) -> bool:
        try:
            with urllib.request.urlopen(self.s.ollama_host + "/api/tags", timeout=2) as r:
                return r.status == 200
        except Exception:
            return False

    def _installed_models(self) -> list[str]:
        try:
            with urllib.request.urlopen(self.s.ollama_host + "/api/tags", timeout=4) as r:
                return [m["name"] for m in json.loads(r.read()).get("models", [])]
        except Exception:
            return []

    def _pick_models(self):
        vram = self.gpu.get("vram_gb") or 0.0
        fastest = self.s.model_speed == "fastest"
        if not self.text_model:
            self.text_model = pick_text_model(vram, self.ram_gb, fastest)
        if not self.vision_model:
            self.vision_model = pick_vision_model(vram, self.ram_gb)
        # if an installed model matches better, prefer what's already downloaded (offline first)
        have = self._installed_models()
        if have:
            if not any(self.text_model in m for m in have):
                for m in have:
                    if any(k in m for k in ("qwen", "llama", "mistral", "gemma", "phi")):
                        self.text_model = m; break
            if not any(self.vision_model.split(":")[0] in m for m in have):
                for m in have:
                    if any(k in m for k in ("vl", "llava", "moondream", "vision", "minicpm-v")):
                        self.vision_model = m; break
        self._build_ladders(have)

    def _build_ladders(self, have: list[str]):
        """Fallback ladders: smaller models, preferring ones already installed locally."""
        def ladder_for(model, full):
            below = fallback_models_for(model, full)
            installed = [m for m in below if any(m in h for h in have)]
            missing = [m for m in below if m not in installed]
            return installed + missing          # prefer local ones, but keep all as last resort
        self.text_ladder = ladder_for(self.text_model, TEXT_FALLBACK_LADDER)
        self.vision_ladder = ladder_for(self.vision_model, VISION_FALLBACK_LADDER)

    def _try_llama_cpp(self):
        try:
            from llama_cpp import Llama  # free, local, GPU layers if built with CUDA
            ggufs = sorted(Path(__file__).resolve().parent.parent.glob("models/*.gguf"))
            if ggufs:
                layers = -1 if (self.gpu.get("vendor") == "nvidia") else 0
                self._llm = Llama(model_path=str(ggufs[0]), n_gpu_layers=layers,
                                  n_ctx=self.num_ctx, verbose=False)
                self.backend = "llama_cpp"
                self.text_model = ggufs[0].name
        except Exception:
            self.backend = "none"

    def refresh(self):
        self._detect(); return self.backend

    @property
    def available(self) -> bool:
        if self.backend == "ollama":
            return self._ollama_up() or self._restart_ollama()
        return self.backend == "llama_cpp"

    @property
    def vision_available(self) -> bool:
        return self.backend == "ollama" and bool(self.vision_model)

    def describe_status(self) -> str:
        g = self.gpu
        gpu_txt = f"{g['name']} ({g['vram_gb']} GB)" if g.get("name") else "no GPU (CPU mode)"
        base = f"RAM {self.ram_gb} GB • context {self.num_ctx} tokens (auto-slimmed)"
        if self.backend == "none":
            st = self.setup_state
            if st["stage"] not in ("idle", "done"):
                return f"Brain setting itself up: {st['detail']} ({st['progress']}%) — voice commands work meanwhile. {base}"
            return (f"Brain: OFF — rule-based commands still work. GPU: {gpu_txt}. {base}. "
                    f"I can install my free AI myself — say 'set up your brain' or it happens automatically.")
        return (f"Brain: {self.backend} • model {self.text_model} • vision {self.vision_model} • "
                f"GPU: {gpu_txt} • {base} • offline • fallback ladder ready")

    # ---------------- watchdog: Ollama crashed/hung -> restart it ----------------
    def _restart_ollama(self) -> bool:
        try:
            if shutil.which("ollama"):
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                self._ollama_proc = subprocess.Popen(["ollama", "serve"],
                                                     creationflags=flags,
                                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                for _ in range(10):
                    time.sleep(1)
                    if self._ollama_up():
                        print("[brain] Ollama was down — restarted it ✔")
                        return True
        except Exception as e:
            print(f"[brain] could not restart ollama: {e}")
        return False

    # ---------------- RAM relief valves ----------------
    def shrink_context(self):
        """Stage 1 RAM relief: halve the context budget immediately."""
        try:
            self.ctx.max_chars = max(2000, self.ctx.max_chars // 2)
            self.ctx._trim()
            self.num_ctx = max(2048, self.num_ctx // 2)
            print(f"[ram-guard] context shrunk to {self.num_ctx} tokens / {self.ctx.max_chars} chars")
        except Exception:
            pass

    def unload_models(self):
        """Stage 2 RAM relief: evict models from RAM/VRAM (keep_alive=0 frees memory instantly)."""
        try:
            for m in {self.text_model, self.vision_model} - {None, ""}:
                payload = {"model": m, "messages": [], "keep_alive": 0}
                req = urllib.request.Request(self.s.ollama_host + "/api/chat",
                                             data=json.dumps(payload).encode(),
                                             headers={"Content-Type": "application/json"})
                urllib.request.urlopen(req, timeout=15).read()
            print("[ram-guard] models unloaded from memory — will reload on demand ✔")
        except Exception:
            pass

    def step_down_model(self) -> str | None:
        """Stage 3 RAM relief: switch to the next smaller model in the ladder."""
        try:
            if self.text_ladder:
                old, self.text_model = self.text_model, self.text_ladder[0]
                self.text_ladder = self.text_ladder[1:]
                print(f"[ram-guard] stepping down: {old} -> {self.text_model} (keeps running on less RAM)")
                return self.text_model
            # nothing smaller left -> rule-based mode (Nerv still 100% alive)
            self.backend = "none"
            print("[ram-guard] LLM paused to protect your RAM — voice commands still fully work ✔")
        except Exception:
            pass
        return None

    def maybe_idle_unload(self):
        """Free RAM when idle: after N unused minutes the model leaves memory until needed again."""
        idle_limit = float(getattr(self.s, "model_idle_unload_seconds", 300) or 0)
        if idle_limit and self._last_used and time.time() - self._last_used > idle_limit:
            self.unload_models()
            self._last_used = 0.0

    # ---------------- generation (timeouts, retries, fallback ladder) ----------------
    def chat(self, messages: list[dict], images_b64: list[str] | None = None,
             json_mode: bool = False, max_tokens: int = 400) -> str:
        """One chat turn with full resilience: trimmed context, timeout, retry, model fallback.
        Never raises, never hangs, never returns garbage — worst case returns ''."""
        if self.backend == "none" or (self.backend == "ollama" and not self.available):
            return ""
        # hard context budget on every request — this is what keeps RAM flat forever
        messages = _fit_to_budget(messages, self.ctx.max_chars)
        if images_b64 and messages:
            messages = [dict(m) for m in messages]
            messages[-1] = dict(messages[-1]); messages[-1]["images"] = images_b64
        self._last_used = time.time()
        use_model = self.vision_model if images_b64 else self.text_model
        ladder = list(self.vision_ladder if images_b64 else self.text_ladder)
        for attempt in range(3 + len(ladder)):
            try:
                out = self._chat_once(messages, use_model, json_mode, max_tokens, bool(images_b64))
                if out is not None:
                    return out
            except _MemoryErr:
                # out-of-memory / model too big for available RAM -> step down instantly
                if ladder:
                    use_model = ladder.pop(0)
                    print(f"[brain] low memory — falling back to {use_model}")
                    continue
                self.step_down_model()
                return ""
            except Exception as e:
                print(f"[brain] attempt {attempt+1} failed: {e}")
                if not self._ollama_up() and not self._restart_ollama():
                    self.backend = "none"
                    return ""   # graceful: rule-based mode, Nerv stays alive
                time.sleep(min(2.0, 0.4 * (attempt + 1)))
        return ""

    def _chat_once(self, messages, model, json_mode, max_tokens, is_vision) -> str | None:
        if self.backend == "ollama":
            keep = f"{int(getattr(self.s, 'model_idle_unload_seconds', 300) or 300)}s"
            payload = {"model": model, "messages": messages, "stream": False,
                       "keep_alive": keep,
                       "options": {"num_predict": max_tokens, "temperature": 0.2, "num_ctx": self.num_ctx}}
            if json_mode:
                payload["format"] = "json"
            req = urllib.request.Request(self.s.ollama_host + "/api/chat",
                                         data=json.dumps(payload).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                body = json.loads(r.read())
            if "error" in body:
                err = str(body["error"]).lower()
                if any(k in err for k in ("memory", "mlock", "alloc", "cuda", "vram")):
                    raise _MemoryErr(err)
                if "not found" in err:      # model missing -> try next rung
                    if not is_vision and self.text_ladder:
                        raise _MemoryErr("model missing")
                    return ""
                return ""
            return body.get("message", {}).get("content", "")
        if self.backend == "llama_cpp" and self._llm:
            with self._lock:
                out = self._llm.create_chat_completion(messages=messages, max_tokens=max_tokens,
                                                       temperature=0.2)
            return out["choices"][0]["message"]["content"]
        return None

    def ask(self, prompt: str, system: str = "") -> str:
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        return self.chat(msgs)

    def ask_json(self, prompt: str, system: str = "", images_b64: list[str] | None = None) -> dict:
        raw = self.chat(([{"role": "system", "content": system}] if system else []) +
                        [{"role": "user", "content": prompt}], images_b64=images_b64, json_mode=True)
        try:
            m = re.search(r"\{.*\}", raw, re.S)
            return json.loads(m.group(0)) if m else {}
        except Exception:
            return {}

    # persistent conversation that never grows RAM (used by 'ask' / assistant chat)
    def converse(self, user_text: str, system: str = "You are Nerv, a concise helpful offline assistant.") -> str:
        self.ctx.add("user", user_text)
        msgs = self.ctx.build(system)
        ans = self.chat(msgs)
        if ans:
            self.ctx.add("assistant", ans)
        return ans

    # ---------------- first-run AUTO-SETUP: installs everything by itself ----------------
    def auto_setup(self, progress=print) -> bool:
        """Fully automatic: install Ollama (free) + download the right models for THIS machine.
        Safe to call repeatedly — skips what's already done. Never raises."""
        try:
            want = (self.s.brain_backend or "auto").lower()
            if want == "none":
                progress("[setup] brain disabled in config — skipping.")
                return False
            self.setup_state = {"stage": "check", "detail": "checking GPU & RAM", "progress": 5}
            vram = self.gpu.get("vram_gb") or 0.0
            progress(f"[setup] GPU: {self.gpu.get('name') or 'none'} ({vram} GB) • RAM: {self.ram_gb} GB")

            if not self._ollama_up():
                if shutil.which("ollama") is None:
                    self.setup_state = {"stage": "install", "detail": "installing free Ollama", "progress": 15}
                    progress("[setup] installing Ollama (free local AI runner, no account, no key)…")
                    if not self._install_ollama(progress):
                        return False
                self.setup_state = {"stage": "start", "detail": "starting Ollama", "progress": 35}
                if not self._restart_ollama():
                    progress("[setup] could not start Ollama — will retry later; voice commands work meanwhile.")
                    self.setup_state = {"stage": "retry", "detail": "will retry", "progress": 0}
                    return False

            self.backend = "ollama"
            self._pick_models()
            have = self._installed_models()
            wanted = [self.text_model, self.vision_model]
            todo = [m for m in wanted if m and not any(m.split(":")[0] in h for h in have)]
            done = 0
            for m in wanted:
                if not m: continue
                if m in todo:
                    self.setup_state = {"stage": "download", "detail": f"downloading {m} (one-time)",
                                        "progress": 40 + 50 * done // max(1, len(todo))}
                    progress(f"[setup] downloading FREE model {m} — one-time, then 100% offline…")
                    if not self.pull_model(m):
                        progress(f"[setup] download of {m} failed — will retry automatically later.")
                        self.setup_state = {"stage": "retry", "detail": "will retry", "progress": 0}
                        return False
                else:
                    progress(f"[setup] {m} already installed ✔")
                done += 1
            self.setup_state = {"stage": "done", "detail": "ready", "progress": 100}
            self._build_ladders(self._installed_models())
            progress(f"[setup] ✅ Brain ready: {self.text_model} + {self.vision_model} — fully offline on your hardware.")
            return True
        except Exception as e:
            progress(f"[setup] unexpected problem: {e} — voice commands still fully work.")
            self.setup_state = {"stage": "retry", "detail": "will retry", "progress": 0}
            return False

    def _install_ollama(self, progress=print) -> bool:
        """Install Ollama by itself: winget first, silent installer fallback. Free, no account."""
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            r = subprocess.run(["winget", "install", "--id", "Ollama.Ollama", "-e", "--silent",
                                "--accept-package-agreements", "--accept-source-agreements"],
                               capture_output=True, text=True, timeout=900, creationflags=flags)
            if r.returncode == 0 or shutil.which("ollama"):
                progress("[setup] Ollama installed ✔")
                return True
        except Exception as e:
            progress(f"[setup] winget path failed ({e}) — trying direct installer…")
        try:  # fallback: download official free installer directly
            import tempfile
            url = "https://ollama.com/download/OllamaSetup.exe"
            dst = Path(tempfile.gettempdir()) / "OllamaSetup.exe"
            progress("[setup] downloading official free Ollama installer…")
            urllib.request.urlretrieve(url, dst)
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.run([str(dst), "/VERYSILENT", "/NORESTART"], timeout=900, creationflags=flags)
            for _ in range(20):
                if shutil.which("ollama"): 
                    progress("[setup] Ollama installed ✔"); return True
                time.sleep(2)
        except Exception as e:
            progress(f"[setup] direct install failed: {e}")
        progress("[setup] Automatic install didn't work — install free from https://ollama.com/download "
                 "and I'll take it from there automatically on next start.")
        self.setup_state = {"stage": "retry", "detail": "waiting for Ollama", "progress": 0}
        return False

    # ---------------- setup helpers (used by setup_brain.bat / download_model.py) ----------------
    def pull_model(self, name: str) -> bool:
        try:
            req = urllib.request.Request(self.s.ollama_host + "/api/pull",
                                         data=json.dumps({"name": name, "stream": False}).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=3600) as r:
                return r.status == 200
        except Exception as e:
            print(f"[brain] pull {name} failed: {e}")
            return False

    def ensure_models(self, progress=print) -> bool:
        """Pull the free text + vision models that fit this GPU. One-time internet, then offline forever."""
        return self.auto_setup(progress)

class _MemoryErr(Exception):
    pass

def _fit_to_budget(messages: list[dict], max_chars: int) -> list[dict]:
    """Final safety net: guarantee the payload we send is under the character budget.
    Pins system messages, keeps newest turns, drops oldest. RAM can never blow up here."""
    if not messages:
        return messages
    systems = [m for m in messages if m.get("role") == "system"]
    rest = [m for m in messages if m.get("role") != "system"]
    def total(ms): return sum(len(str(m.get("content", ""))) for m in ms)
    while rest and total(systems) + total(rest) > max_chars:
        if len(rest) > 1:
            rest.pop(0)
        else:
            rest[0] = dict(rest[0])
            rest[0]["content"] = str(rest[0].get("content", ""))[-max(500, max_chars - total(systems)):]
            break
    return systems + rest

def image_to_b64(img) -> str:
    """PIL.Image -> base64 PNG string (in memory only — never written to disk)."""
    import io
    buf = io.BytesIO(); img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")
