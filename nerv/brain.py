"""Nerv Brain — a FREE, FULLY OFFLINE LLM that runs on YOUR GPU. No API keys, no cloud, ever.

Backends (all free software):
  1) ollama      — https://ollama.com  (free). One-time model download, then 100% offline,
                   runs on your NVIDIA/AMD/Intel GPU automatically.
  2) llama_cpp   — llama-cpp-python + a GGUF file on disk. Fully local, GPU offload supported.
  3) none        — no LLM: rule-based voice commands still work 100%.

The Brain powers the computer-use agent (agent.py): it sees the live screen, plans actions,
clicks/types for you. Text model + optional vision model, chosen by your GPU's VRAM.
"""
from __future__ import annotations
import base64, json, re, shutil, subprocess, threading, time, urllib.request
from pathlib import Path

# ---- free model catalogue (Ollama library, Apache/MIT-style free licenses) ----
# text tiers by VRAM (GB): pick the smartest model that fits comfortably on the GPU
TEXT_TIERS = [(4, "qwen2.5:3b"), (8, "qwen2.5:7b"), (16, "qwen2.5:14b"), (24, "qwen2.5:32b"), (999, "qwen3:32b")]
FAST_TEXT_TIERS = [(4, "qwen2.5:1.5b"), (8, "qwen2.5:3b"), (16, "qwen2.5:7b"), (999, "qwen2.5:7b")]  # "fastest" tier
VISION_TIERS = [(4, "moondream"), (8, "moondream"), (16, "qwen2.5vl:7b"), (999, "qwen2.5vl:7b")]

SPEEDS = {
    # speed tier -> (cursor move secs, typing interval secs, pause between agent actions)
    "deliberate": (0.50, 0.040, 0.35),
    "balanced":   (0.20, 0.010, 0.12),
    "fast":       (0.04, 0.002, 0.02),
}

def detect_gpu() -> dict:
    """Detect GPU + VRAM. nvidia-smi -> NVIDIA; WMI/rocm -> fallbacks. Never raises."""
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

def pick_model(tiers, vram_gb: float) -> str:
    for limit, model in tiers:
        if vram_gb <= limit:
            return model
    return tiers[-1][1]

class Brain:
    """Offline LLM access. `available` tells you if a model is ready."""

    def __init__(self, settings):
        self.s = settings
        self.backend = "none"
        self.gpu = detect_gpu() if settings.gpu_auto else {"vendor": None, "name": None, "vram_gb": 0.0}
        self.text_model = settings.llm_model
        self.vision_model = settings.vision_model
        self._lock = threading.Lock()
        self._llm = None  # llama_cpp handle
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
        if self.backend == "ollama":
            self._pick_models()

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
        cpu_only = vram <= 0.1
        text_tiers = FAST_TEXT_TIERS if self.s.model_speed == "fastest" else TEXT_TIERS
        if cpu_only:  # no GPU detected -> small & snappy model still works on CPU
            text_tiers = [(4, "qwen2.5:3b")]
            vram = 3
        if not self.text_model:
            self.text_model = pick_model(text_tiers, vram)
        if not self.vision_model:
            self.vision_model = pick_model(VISION_TIERS, vram)
        # if an installed model matches better, prefer what's already downloaded
        have = self._installed_models()
        if have:
            if not any(self.text_model in m for m in have):
                for m in have:
                    if any(k in m for k in ("qwen", "llama", "mistral", "gemma", "phi")):
                        self.text_model = m; break
            if not any(self.vision_model in m for m in have):
                for m in have:
                    if any(k in m for k in ("vl", "llava", "moondream", "vision", "minicpm-v")):
                        self.vision_model = m; break

    def _try_llama_cpp(self):
        try:
            from llama_cpp import Llama  # free, local, GPU layers if built with CUDA
            ggufs = sorted(Path(__file__).resolve().parent.parent.glob("models/*.gguf"))
            if ggufs:
                layers = -1 if (self.gpu.get("vendor") == "nvidia") else 0
                self._llm = Llama(model_path=str(ggufs[0]), n_gpu_layers=layers, n_ctx=8192, verbose=False)
                self.backend = "llama_cpp"
                self.text_model = ggufs[0].name
        except Exception:
            self.backend = "none"

    def refresh(self):
        self._detect(); return self.backend

    @property
    def available(self) -> bool:
        if self.backend == "ollama":
            return self._ollama_up()
        return self.backend == "llama_cpp"

    @property
    def vision_available(self) -> bool:
        return self.backend == "ollama" and bool(self.vision_model)

    def describe_status(self) -> str:
        g = self.gpu
        gpu_txt = f"{g['name']} ({g['vram_gb']} GB)" if g.get("name") else "no GPU detected (CPU mode)"
        if self.backend == "none":
            return (f"Brain: OFF — rule-based commands only. GPU: {gpu_txt}. "
                    f"Run setup_brain.bat once to install the free offline AI.")
        return f"Brain: {self.backend} • model {self.text_model} • vision {self.vision_model} • GPU: {gpu_txt} • offline"

    # ---------------- generation ----------------
    def chat(self, messages: list[dict], images_b64: list[str] | None = None,
             json_mode: bool = False, max_tokens: int = 400) -> str:
        """One chat turn. images_b64 (for vision models) goes on the last user message."""
        if not self.available:
            return ""
        if images_b64 and messages:
            messages = [dict(m) for m in messages]
            messages[-1] = dict(messages[-1]); messages[-1]["images"] = images_b64
        try:
            if self.backend == "ollama":
                payload = {"model": self.vision_model if images_b64 else self.text_model,
                           "messages": messages, "stream": False,
                           "options": {"num_predict": max_tokens, "temperature": 0.2}}
                if json_mode:
                    payload["format"] = "json"
                req = urllib.request.Request(self.s.ollama_host + "/api/chat",
                                             data=json.dumps(payload).encode(),
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=120) as r:
                    return json.loads(r.read()).get("message", {}).get("content", "")
            if self.backend == "llama_cpp" and self._llm:
                with self._lock:
                    out = self._llm.create_chat_completion(messages=messages, max_tokens=max_tokens,
                                                           temperature=0.2)
                return out["choices"][0]["message"]["content"]
        except Exception as e:
            print(f"[brain] {e}")
        return ""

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
        if not self._ollama_up():
            progress("[brain] Ollama not running. Install it free from https://ollama.com (or run setup_brain.bat)")
            return False
        self._pick_models()
        have = self._installed_models()
        ok = True
        for m in (self.text_model, self.vision_model):
            if not m:
                continue
            if any(m in h for h in have):
                progress(f"[brain] {m} already installed — offline ready ✔")
            else:
                progress(f"[brain] downloading FREE model {m} (one-time, then 100% offline)…")
                ok = self.pull_model(m) and ok
        return ok

def image_to_b64(img) -> str:
    """PIL.Image -> base64 PNG string (in memory only — never written to disk)."""
    import io
    buf = io.BytesIO(); img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")
