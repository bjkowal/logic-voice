"""Command line. `python -m logic_voice`."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from logic_voice import __version__
from logic_voice.app import Application
from logic_voice.config import load_runtime
from logic_voice.errors import AudioUnavailable, ConfigError
from logic_voice.listen import list_input_devices
from logic_voice.midi_io import list_midi_ports
from logic_voice.status_text import cheat_sheet, doctor_report, explain_phrase

_COMMANDS = {"listen", "parse", "doctor", "cheat", "devices", "ports", "learn", "learn-pedal"}


def _normalize_argv(argv: list[str]) -> list[str]:
    """Accept `logic-voice --dry-run listen` and `logic-voice listen --dry-run`."""
    if argv and argv[0] in {"-h", "--help", "--version"}:
        return argv
    command = None
    rest: list[str] = []
    for arg in argv:
        if command is None and arg in _COMMANDS:
            command = arg
        else:
            rest.append(arg)
    return [command or "listen", *rest]


def main(argv: list[str] | None = None) -> int:
    argv = _normalize_argv(list(sys.argv[1:] if argv is None else argv))
    parser = argparse.ArgumentParser(
        prog="logic-voice",
        description="Hands-free Logic Pro control. Offline unless the AI brain is enabled.",
    )
    parser.add_argument("--version", action="version", version=f"Logic Voice {__version__}")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", type=Path, default=None)
    common.add_argument("--dry-run", action="store_true", help="Print MIDI. Do not open the mic or a port.")
    common.add_argument("--ui", choices=("auto", "cli", "tk", "menu"), default=None)
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("listen", parents=[common], help="Run the menu bar, window, or terminal")
    parse_cmd = sub.add_parser("parse", parents=[common], help="Show what a phrase would do, with no MIDI")
    parse_cmd.add_argument("phrase")
    sub.add_parser("doctor", parents=[common], help="Show config, grammar size, and whether AI is off")
    sub.add_parser("cheat", parents=[common], help="Print the command list")
    sub.add_parser("devices", parents=[common], help="List audio inputs")
    sub.add_parser("ports", parents=[common], help="List MIDI inputs and outputs")
    sub.add_parser("learn", parents=[common], help="MIDI Learn wizard, one CC at a time")
    sub.add_parser("learn-pedal", parents=[common], help="Use the next pedal press as the listening toggle")
    args = parser.parse_args(argv)
    try:
        config = load_runtime(args.config)
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 2
    logging.basicConfig(level=getattr(logging, config.log_level, logging.INFO), format="%(levelname)s %(message)s")
    if args.command == "doctor":
        print(doctor_report(config, os.environ))
        return 0
    if args.command == "cheat":
        print(cheat_sheet())
        return 0
    if args.command == "parse":
        print(explain_phrase(config, args.phrase))
        return 0
    if args.command == "devices":
        return _devices()
    if args.command == "ports":
        return _ports()
    application = Application(config, dry_run=args.dry_run, ui=args.ui)
    if args.command == "learn":
        application.run_learn()
        return 0
    if args.command == "learn-pedal":
        application.prepare()
        application.engine.begin_pedal_learn()
        print("Move the pedal once, then press Enter to quit.")
        try:
            input()
        except EOFError:
            pass
        learned = application.engine.pedal.config.describe() if application.engine.pedal_enabled else "unchanged"
        print(f"Pedal: {learned}")
        print("Add that CC or note to config.json if you want it next time. The file is not rewritten.")
        application.shutdown()
        return 0
    application.run()
    return 0


def _devices() -> int:
    try:
        devices = list_input_devices()
    except AudioUnavailable as exc:
        print(exc, file=sys.stderr)
        return 1
    for device in devices:
        print(f"{device['index']:>3}  {device['name']}")
    return 0


def _ports() -> int:
    try:
        inputs, outputs = list_midi_ports()
    except Exception as exc:
        print(f"MIDI ports are unavailable ({exc}).", file=sys.stderr)
        return 1
    print("Inputs:")
    for name in inputs:
        print(f"  {name}")
    print("Outputs:")
    for name in outputs:
        print(f"  {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
