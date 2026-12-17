"""Config, learn wizard, doctor output, and the offline import boundary."""

import ast
import io
import os
import subprocess
import sys
from pathlib import Path

import pytest

from logic_voice.audio_gate import EnergyGate
from logic_voice.config import AppConfig, load_runtime
from logic_voice.engine import Engine
from logic_voice.errors import ConfigError
from logic_voice.learn import LEARN_INTRO, learn_steps, run_learn_wizard
from logic_voice.midi_map import CC
from logic_voice.status_text import cheat_sheet, doctor_report, explain_phrase, format_status
from logic_voice.__main__ import main

ROOT = Path(__file__).resolve().parents[1]


def test_defaults_and_example_are_offline():
    config = AppConfig.defaults({})
    assert config.ai.enabled is False
    assert config.wake.enabled is True
    assert "hey logic" in config.wake.words
    assert config.wake.stop_words == ("stop",)
    assert config.recording_guard is True
    assert config.listening_on_launch is False
    assert config.midi.channel == 16
    assert config.midi.fps == 25
    assert config.midi.smpte_offset_hours == 1
    assert config.redo.discard_mode == "discard_cc"
    assert config.hotkey == "ctrl+alt+l"
    example = AppConfig.load(ROOT / "config.example.json", env={})
    assert example.ai.enabled is False
    assert example.recording_guard is True


def test_env_overrides_and_unknown_keys(tmp_path):
    forced = AppConfig.defaults({"LOGIC_VOICE_AI": "on", "LOGIC_VOICE_AI_MODEL": "demo"})
    assert forced.ai.enabled is True
    assert forced.ai.model == "demo"
    path = tmp_path / "config.json"
    path.write_text('{"ai": {"enabled": true}, "recording_guard": false}', encoding="utf-8")
    loaded = AppConfig.load(path, env={"LOGIC_VOICE_AI": "0"})
    assert loaded.ai.enabled is False
    assert loaded.recording_guard is False
    path.write_text('{"telemetry": true}', encoding="utf-8")
    with pytest.raises(ConfigError):
        AppConfig.load(path, env={})
    path.write_text('{"midi": {"fps": 29}}', encoding="utf-8")
    with pytest.raises(ConfigError):
        AppConfig.load(path, env={})
    assert load_runtime(None, env={}).ai.enabled is False


def test_doctor_hides_secrets_and_states_no_network():
    quiet = doctor_report(AppConfig.defaults({}), {})
    assert "AI brain: off" in quiet
    assert "No network" in quiet
    assert "com.apple.logic.pro.cs" in quiet
    assert "never" in quiet.lower()
    secret = "super-secret-value"
    enabled = AppConfig.defaults({"LOGIC_VOICE_AI": "1"})
    report = doctor_report(enabled, {"LOGIC_VOICE_AI_API_KEY": secret})
    assert secret not in report
    assert "set" in report
    assert secret not in explain_phrase(AppConfig.defaults({}), "hey logic play")


def test_cheat_sheet_and_explain_show_take_fix():
    text = cheat_sheet()
    previous = next_take = None
    for line in text.splitlines():
        if line.startswith("previous take"):
            previous = line
        if line.startswith("next take"):
            next_take = line
    assert previous is not None and "CC 38" in previous
    assert next_take is not None and "CC 39" in next_take
    explained = explain_phrase(AppConfig.defaults({}), "hey logic previous take")
    assert "cc 38" in explained.lower()
    status = format_status(Engine(AppConfig.defaults()).snapshot())
    assert "Listening: OFF" in status
    assert "microphone closed" in status


def test_learn_wizard_sends_one_cc_and_keeps_take_order(tmp_path, monkeypatch):
    steps = learn_steps()
    labels = [step.label for step in steps]
    previous = next(step for step in steps if step.label == "Previous Take")
    nxt = next(step for step in steps if step.label == "Next Take")
    assert previous.cc == 38 and nxt.cc == 39
    assert labels.index("Previous Take") < labels.index("Next Take")
    assert CC["previous_take"] == 38
    marker_1 = next(step for step in steps if step.label == "Go to Marker 1")
    marker_20 = next(step for step in steps if step.label == "Go to Marker 20")
    assert marker_1.cc == 56 and marker_20.cc == 75
    assert "never" in LEARN_INTRO.lower()
    assert "com.apple.logic.pro.cs" in LEARN_INTRO
    monkeypatch.chdir(tmp_path)
    answers = iter(["", "s", "q"])
    sent = []
    run_learn_wizard(
        sent.append,
        input_fn=lambda _prompt: next(answers),
        output_fn=lambda *_args, **_kwargs: None,
        steps=steps[:3],
        channel=16,
    )
    assert [step.cc for step in sent] == [steps[0].cc]
    assert list(tmp_path.iterdir()) == []


def test_energy_gate_drops_quiet_audio():
    quiet = (80).to_bytes(2, "little", signed=True) * 8
    loud = (20000).to_bytes(2, "little", signed=True) * 8
    gate = EnergyGate(0.2)
    assert gate.process(quiet) == bytes(len(quiet))
    assert gate.process(loud) == loud
    assert EnergyGate.rms((32767).to_bytes(2, "little", signed=True) * 4) == pytest.approx(1, abs=0.001)


def test_cli_parse_and_doctor(capsys):
    assert main(["parse", "hey logic stop"]) == 0
    parsed = capsys.readouterr().out
    assert "stop" in parsed.lower()
    assert main(["doctor"]) == 0
    assert "No network" in capsys.readouterr().out


def test_dry_run_listen_toggles_and_sends_nothing_remote(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO("toggle\nhey logic play\nquit\n"))
    assert main(["--ui", "cli", "--dry-run"]) == 0
    output = capsys.readouterr().out
    assert "Listening ON" in output
    assert "bf 28 7f" in output.lower() or "cc 40" in output.lower()


def test_package_imports_do_not_open_network_libraries():
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)
    script = """
import sys
from logic_voice.ai_brain import AIBrain
from logic_voice.errors import AIDisabled
import logic_voice.app
import logic_voice.engine
brain = AIBrain(enabled=False, transport=lambda request: (_ for _ in ()).throw(RuntimeError("called")))
try:
    brain.interpret("hello")
except AIDisabled:
    pass
banned = ["urllib.request", "vosk", "mido", "sounddevice", "rumps", "pynput", "requests", "httpx", "socket"]
found = [name for name in banned if name in sys.modules]
if found:
    raise SystemExit("imported " + ",".join(found))
"""
    completed = subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr + completed.stdout


def test_source_is_auditable():
    stdlib = {
        "__future__",
        "argparse",
        "ast",
        "collections",
        "dataclasses",
        "fractions",
        "json",
        "logging",
        "os",
        "pathlib",
        "queue",
        "re",
        "subprocess",
        "sys",
        "threading",
        "time",
    }
    third_party = {
        "ai_transport.py": {"urllib"},
        "audio_gate.py": {"webrtcvad"},
        "hotkey.py": {"pynput"},
        "listen.py": {"sounddevice", "vosk"},
        "menubar.py": {"rumps"},
        "midi_io.py": {"mido"},
        "panel.py": {"tkinter"},
    }
    package = ROOT / "logic_voice"
    for path in package.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules = [node.module]
            else:
                continue
            for module in modules:
                root_name = module.split(".", 1)[0]
                if root_name in {"logic_voice", *stdlib}:
                    if root_name == "subprocess" and path.name != "applescript.py":
                        raise AssertionError(f"{path.name} imports subprocess")
                    continue
                allowed = third_party.get(path.name, set())
                assert root_name in allowed, f"{path.name} imports {module}"
        lowered = text.lower()
        assert "shell=true" not in lowered
        assert "os.system" not in text
        assert "eval(" not in text
        assert "exec(" not in text
        assert "keylog" not in lowered
        assert "telemetry" not in lowered
        if "com.apple.logic.pro.cs" in text:
            assert path.name in {"learn.py", "status_text.py"}
            assert "never" in lowered
        if path.name == "applescript.py":
            assert "key code" not in lowered
