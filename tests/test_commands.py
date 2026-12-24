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
