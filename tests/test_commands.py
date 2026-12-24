"""Unit tests for the command router — run: python -m pytest tests/ -v  (works on any OS)"""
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
    def show_grid(self): self.grid = True
    def hide_grid(self): self.grid = False
    def grid_click(self, n): pass

def make():
    s = Settings(); s.wake_word_enabled = True; s.always_listening = True
    sp = FakeSpeaker(); hud = FakeHUD()
    return Router(sp, s, hud=hud), sp, hud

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
