"""Unit tests for Nerv — run: python -m pytest tests/ -v  (works on any OS, no Windows needed)"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from nerv.config import Settings
from nerv.commands import Router

class FakeSpeaker:
    def __init__(self): self.said = []
    def say(self, t): self.said.append(t)

class FakeHUD:
    def __init__(self): self.logs = []; self.grid = False
    def log(self, m): self.logs.append(m)
    def set_status(self, m): pass
    def show_grid(self): self.grid = True
    def hide_grid(self): self.grid = False
    def grid_click(self, n): pass
    def focus_input(self): pass
    def flash_mode(self, m): pass

def make(**kw):
    s = Settings(); s.wake_word_enabled = True; s.always_listening = True
    sp = FakeSpeaker(); hud = FakeHUD()
    return Router(sp, s, hud=hud, **kw), sp, hud

# ---------------- core router ----------------
def test_wake_word_gating():
    r, sp, _ = make()
    _, handled = r.handle("open notepad")          # no wake word -> ignored
    assert handled is False
    _, handled = r.handle("hey nerv open notepad") # wake word -> handled
    assert handled is True

def test_open_app():
    r, sp, _ = make()
    _, handled = r.handle("hey nerv open calculator")
    assert handled is True and any("calculator" in s.lower() for s in sp.said)

def test_calculator():
    r, sp, _ = make()
    _, handled = r.handle("hey nerv calculate 12 plus 8")
    assert handled is True and any("20" in s for s in sp.said)

def test_volume_and_window():
    r, _, _ = make()
    assert r.handle("hey nerv volume up")[1] is True
    assert r.handle("hey nerv minimize")[1] is True
    assert r.handle("hey nerv snap left")[1] is True

def test_dictation_and_keys():
    r, _, _ = make()
    assert r.handle("hey nerv type hello world")[1] is True
    assert r.handle("hey nerv press enter")[1] is True
    assert r.handle("hey nerv press control and c")[1] is True

def test_grid():
    r, _, hud = make()
    assert r.handle("hey nerv show numbers")[1] is True and hud.grid is True

def test_timer_and_weather_routing():
    r, _, _ = make()
    assert r.handle("hey nerv set a timer for 5 minutes")[1] is True
    assert r.handle("hey nerv weather in london")[1] is True

def test_unknown():
    r, sp, _ = make()
    _, handled = r.handle("hey nerv blorp zorp")
    assert handled is False

# ---------------- Skydive-style: early action execution ----------------
def test_early_action_execution():
    r, sp, _ = make()
    assert r.handle_early("hey nerv open notepad") is True
    assert r.handle_early("vol") is False   # too short -> no premature action

# ---------------- offline GPU brain ----------------
def test_brain_model_picking():
    from nerv.brain import pick_model, TEXT_TIERS, FAST_TEXT_TIERS
    assert pick_model(TEXT_TIERS, 3) == "qwen2.5:3b"     # small GPU
    assert pick_model(TEXT_TIERS, 8) == "qwen2.5:7b"     # mid GPU
    assert pick_model(TEXT_TIERS, 16) == "qwen2.5:14b"   # big GPU
    assert pick_model(TEXT_TIERS, 48) == "qwen3:32b"     # monster GPU
    assert pick_model(FAST_TEXT_TIERS, 8) == "qwen2.5:3b"  # fastest tier = smaller model

def test_brain_offline_fallback():
    from nerv.brain import Brain
    s = Settings(); s.brain_backend = "none"
    b = Brain(s)
    assert b.available is False
    assert b.ask("hello") == ""        # safe no-op without a model

def test_brain_status_command():
    r, sp, _ = make()
    reply, handled = r.handle("hey nerv brain status")
    assert handled is True and reply

# ---------------- agent: safety features ----------------
def test_sensitive_action_detection():
    from nerv.agent import sensitive_reason
    assert sensitive_reason("send an email to bob") is not None
    assert sensitive_reason("delete the report file") is not None
    assert sensitive_reason("buy this laptop now") is not None
    assert sensitive_reason("close notepad") is None

class FakeStream:
    def start(self): pass
    def stop(self): pass
    def latest(self): return None
    changes_seen = 0

def make_agent():
    from nerv.agent import TaskAgent
    s = Settings(); s.human_yield = False
    sp = FakeSpeaker()
    ag = TaskAgent(s, brain=None, stream=FakeStream(), speaker=sp)
    return ag, sp, s

def test_agent_emergency_stop():
    ag, sp, _ = make_agent()
    ag.running = True
    ag.emergency_stop()
    assert ag.running is False
    assert any("Stopped" in x for x in sp.said)

def test_agent_steering_and_confirm():
    ag, sp, _ = make_agent()
    ag.steer("actually use the blue folder")
    assert ag.steer_msgs == ["actually use the blue folder"]
    ag.waiting_confirm = True
    ag.confirm(True)
    assert ag._confirm_answer is True

def test_agent_rule_based_fallback():
    ag, sp, _ = make_agent()
    ag._rule_based_task("open notepad")
    assert any("Done" in x or "setup_brain" in x for x in sp.said)

# ---------------- interpretation ----------------
def test_language_codes():
    from nerv.translate import lang_code
    assert lang_code("spanish") == "es"
    assert lang_code("Tamil") == "ta"
    assert lang_code("french") == "fr"

def test_interpret_commands():
    r, sp, _ = make()
    reply, handled = r.handle("hey nerv interpret to spanish")
    assert handled is True
    reply, handled = r.handle("hey nerv stop interpreting")
    assert handled is True

# ---------------- triggers ----------------
def test_voice_triggers():
    from nerv import triggers
    s = Settings()
    triggers.add_voice_trigger(s, "good morning", "open chrome")
    assert triggers.match_voice_trigger(s, "Good Morning!") == "open chrome"
    assert triggers.match_voice_trigger(s, "unrelated phrase") is None

def test_snap_trigger_commands():
    r, sp, _ = make()
    assert r.handle("hey nerv enable snap trigger")[1] is True
    assert r.handle("hey nerv disable snap trigger")[1] is True

# ---------------- speed tiers / overlay / misc commands ----------------
def test_speed_tiers():
    r, sp, _ = make()
    reply, handled = r.handle("hey nerv set speed to fast")
    assert handled is True and reply == "fast"
    r2, _, _ = make()
    reply, handled = r2.handle("hey nerv set speed to deliberate")
    assert handled is True

def test_overlay_color_command():
    r, sp, _ = make()
    reply, handled = r.handle("hey nerv set overlay color to red")
    assert handled is True and reply == "#ef4444"

def test_stop_command():
    r, sp, _ = make()
    reply, handled = r.handle("hey nerv emergency stop")
    assert handled is True and reply == "stop"

def test_privacy_statement():
    r, sp, _ = make()
    reply, handled = r.handle("hey nerv do you record me")
    assert handled is True and "never" in reply.lower()

def test_default_settings_skydive_parity():
    s = Settings()
    assert s.launch_key == "ctrl+space"     # global summon shortcut
    assert s.mode_switch_key == "ctrl+d"    # seamless talk<->type
    assert s.human_yield is True            # automatic human yield
    assert s.esc_double_stop is True        # Esc x2 emergency stop
    assert s.confirm_sensitive is True      # sensitive action confirmations
    assert s.retain_media is False          # zero media retention
    assert s.speed_mode == "balanced"       # Deliberate/Balanced/Fast tiers
    assert s.gpu_auto is True               # auto GPU detection for free offline model
    assert s.brain_backend == "auto"        # free offline LLM backend

# ---------------- hardware-aware model choice (GPU VRAM + system RAM) ----------------
def test_model_choice_for_8gb_gpu_24gb_ram():
    from nerv.brain import pick_text_model, pick_vision_model, pick_num_ctx
    # an 8 GB VRAM / 24 GB RAM machine gets the 7B model that fits fully on the GPU
    assert pick_text_model(8, 24) == "qwen2.5:7b"
    assert pick_vision_model(8, 24) == "qwen2.5vl:3b"
    assert pick_num_ctx(8, 24) == 8192

def test_model_choice_cpu_only_uses_ram_budget():
    from nerv.brain import pick_text_model
    assert pick_text_model(0, 24) == "qwen2.5:7b"   # no GPU but lots of RAM -> CPU 7B
    assert pick_text_model(0, 4) == "qwen2.5:1.5b"  # tiny RAM -> tiny model, still runs

def test_model_choice_never_chokes_small_ram():
    from nerv.brain import pick_text_model
    # big GPU but tiny system RAM -> capped to small model so the machine never dies
    assert pick_text_model(16, 6) == "qwen2.5:3b"

# ---------------- context management: RAM stays flat forever ----------------
def test_context_manager_bounded():
    from nerv.brain import ContextManager
    cm = ContextManager(max_chars=4000, keep_recent=4)
    for i in range(200):   # long and long conversation
        cm.add("user", f"question number {i} " + "x" * 200)
        cm.add("assistant", f"answer number {i} " + "y" * 200)
    assert cm.size() <= cm.max_chars          # memory can NEVER exceed the budget
    assert cm.summary                          # old turns folded into rolling summary
    msgs = cm.build("system prompt")
    assert msgs[0]["role"] == "system"         # system prompt pinned
    assert len(msgs) <= 2 + 8                  # sliding window, not 400 turns

def test_fit_to_budget():
    from nerv.brain import _fit_to_budget
    msgs = [{"role": "system", "content": "s" * 100}] + \
           [{"role": "user", "content": "u" * 500} for _ in range(50)]
    out = _fit_to_budget(msgs, 2000)
    assert sum(len(m["content"]) for m in out) <= 2100   # hard cap enforced
    assert out[0]["role"] == "system"                   # system pinned

# ---------------- RAM guard stages ----------------
def test_ram_guard_escalates_and_relieves():
    from nerv.brain import RamGuard
    class FakeBrain:
        def __init__(self): self.calls = []
        def shrink_context(self): self.calls.append("shrink")
        def unload_models(self): self.calls.append("unload")
        def step_down_model(self): self.calls.append("stepdown")
    fb = FakeBrain()
    s = Settings(); s.ram_limit_percent = 50
    g = RamGuard(s, fb); g.limit = 50
    import nerv.brain as B
    orig = B.ram_percent_used
    try:
        B.ram_percent_used = lambda: 99.0   # simulate RAM pressure

        g.last_action = 0
        g.check(); g.last_action = 0; g.check(); g.last_action = 0; g.check()
        assert fb.calls == ["shrink", "unload", "stepdown"]   # staged relief, never death
        B.ram_percent_used = lambda: 10.0   # recovered
        assert g.check() == 0               # relaxes back automatically
    finally:
        B.ram_percent_used = orig

# ---------------- fallback ladders ----------------
def test_fallback_ladder_steps_down():
    from nerv.brain import fallback_models_for, TEXT_FALLBACK_LADDER
    below = fallback_models_for("qwen2.5:7b", TEXT_FALLBACK_LADDER)
    assert "qwen2.5:3b" in below            # 7B fails -> 3B
    assert below[-1] == "qwen2.5:1.5b"      # ends at tiny model, never empty

def test_brain_chat_never_raises_without_backend():
    from nerv.brain import Brain
    s = Settings(); s.brain_backend = "none"
    b = Brain(s)
    assert b.chat([{"role": "user", "content": "hi"}]) == ""   # safe, empty, no crash
    assert b.converse("hello") == ""                           # safe too
    assert b.ask_json("x") == {}                               # safe too

def test_speaker_survives_without_engine():
    from nerv.speaker import Speaker
    sp = Speaker(enabled=True)
    sp._init_engine()          # on Linux/CI: no pyttsx3, no powershell -> text-only, no crash
    assert sp.backend in ("pyttsx3 (SAPI offline)", "powershell-sapi (offline fallback)", "text-only")

def test_agent_falls_back_when_brain_dies():
    from nerv.agent import TaskAgent
    class DyingBrain:
        available = False
        def ask_json(self, *a, **k): raise RuntimeError("brain dead")
        class ctx: max_chars = 4000
    s = Settings(); s.human_yield = False
    sp = FakeSpeaker()
    ag = TaskAgent(s, brain=DyingBrain(), stream=FakeStream(), speaker=sp)
    ag._llm_loop("open notepad")     # must NOT raise — falls back to rule-based mode
    assert any("simple way" in x or "Done" in x or "setup_brain" in x for x in sp.said)

def test_auto_setup_disabled_is_safe():
    from nerv.brain import Brain
    s = Settings(); s.brain_backend = "none"
    b = Brain(s)
    msgs = []
    assert b.auto_setup(progress=msgs.append) is False   # graceful, explains itself
    assert any("disabled" in m for m in msgs)

def test_config_has_memory_safety_defaults():
    s = Settings()
    assert s.auto_setup is True              # installs its own AI by itself
    assert s.ram_limit_percent == 85         # RAM guard threshold
    assert s.model_idle_unload_seconds == 300  # frees RAM when idle
    assert s.fallback_enabled is True        # fallback ladders on

# ---------------- real-world multi-step commands ----------------
def test_compound_open_and_do():
    import time
    r, sp, _ = make()
    reply, handled = r.handle("hey nerv open spotify and play rathinamo")
    assert handled is True and reply == "compound"
    time.sleep(3.0)   # second half runs after the app opens
    assert any("rathinamo" in s.lower() for s in sp.said)   # both halves executed

def test_play_song():
    r, sp, _ = make()
    reply, handled = r.handle("hey nerv play rathinamo")
    assert handled is True and "rathinamo" in reply

def test_play_song_on_youtube():
    r, sp, _ = make()
    reply, handled = r.handle("hey nerv play believer on youtube")
    assert handled is True

def test_whatsapp_video_call():
    r, sp, _ = make()
    reply, handled = r.handle("hey nerv video call mom")
    assert handled is True and "mom" in reply

def test_show_research_papers_in_chrome():
    r, sp, _ = make()
    reply, handled = r.handle("hey nerv show me the research papers for app development in chrome")
    assert handled is True
    assert "scholar.google.com" in reply and "app+development" in reply

def test_search_in_specific_browser():
    r, sp, _ = make()
    reply, handled = r.handle("hey nerv search dogs in firefox")
    assert handled is True and "google.com/search?q=dogs" in reply

# ---------------- general natural-language layer ----------------
def test_politeness_stripping():
    r, sp, _ = make()
    assert r.handle("hey nerv can you please open notepad")[1] is True
    assert r.handle("hey nerv i want you to open calculator")[1] is True

def test_cleanup_retry_could_you_weather():
    r, sp, _ = make()
    assert r.handle("hey nerv could you tell me the time")[1] is True   # filler stripped -> routes

def test_generic_compound_with_context():
    import time
    r, sp, _ = make()
    reply, handled = r.handle("hey nerv open youtube and search lofi")
    assert handled is True and reply == "compound"
    time.sleep(3.0)
    # second half searched ON youtube (context carry), not plain google
    assert any("youtube" in s.lower() for s in sp.said)

def test_three_step_compound():
    import time
    r, sp, _ = make()
    assert r.handle("hey nerv open notepad and type hello")[1] is True
    time.sleep(3.0)
    assert any("hello" in s.lower() for s in sp.said)

def test_turn_on_word_order():
    r, sp, _ = make()
    assert r.handle("hey nerv turn on wifi")[1] is True
    assert r.handle("hey nerv turn off bluetooth")[1] is True

def test_whatsapp_message():
    r, sp, _ = make()
    reply, handled = r.handle("hey nerv text mom saying i will be late")
    assert handled is True and "mom" in reply

def test_type_into_app():
    r, sp, _ = make()
    reply, handled = r.handle("hey nerv type hello world in notepad")
    assert handled is True and reply == "hello world"

def test_bare_search_is_web_and_search_for_is_files():
    r, sp, _ = make()
    assert r.handle("hey nerv search cheap flights to delhi")[1] is True   # web search
    r2, sp2, _ = make()
    # 'search for report' still routes to file search (Finder parity preserved)
    assert r2.handle("hey nerv search for report")[1] is True

# ---------------- checkup regression tests (bugs found & fixed in full audit) ----------------
def test_move_mouse_and_drag_no_crash():
    r, sp, _ = make()
    assert r.handle("hey nerv move mouse up 200")[1] is True     # was crashing: str.group()
    assert r.handle("hey nerv move mouse to 300 400")[1] is True
    assert r.handle("hey nerv drag from 100,100 to 500,500")[1] is True  # was crashing: str.groups()

def test_cancel_shutdown_never_crashes():
    r, sp, _ = make()
    assert r.handle("hey nerv cancel shutdown")[1] is True      # was crashing on non-Windows

def test_brain_always_picks_models_before_setup():
    from nerv.brain import Brain
    s = Settings(); s.brain_backend = "none"                    # Ollama not installed/running
    b = Brain(s)
    assert b.text_model != "" and b.vision_model != ""         # hardware fit known BEFORE setup
    assert b.text_ladder != []

def test_custom_commands_skip_comment_keys():
    from nerv.config import load_custom_commands
    c = load_custom_commands()
    assert all(not k.startswith("_") for k in c)               # _comment is not a voice command

def test_agent_does_not_yield_to_its_own_input():
    import time as _time
    from nerv.agent import TaskAgent
    s = Settings(); s.human_yield = True
    ag = TaskAgent(s, brain=None, stream=FakeStream(), speaker=FakeSpeaker())
    ag._last_agent_input = _time.time()                        # agent just clicked itself
    assert ag._check_human_yield() is False                    # our own input must NOT pause us

def test_sleep_and_wake_commands():
    r, sp, _ = make()
    assert r.handle("hey nerv stop listening")[1] is True      # now actually stops the mic (wired in main)
    assert r.handle("hey nerv wake up")[1] is True             # and wakes it again
