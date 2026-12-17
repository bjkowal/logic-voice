# Logic Voice

Hands-free control for Logic Pro on an Apple Silicon Mac. You talk, Logic hears a controller on the IAC Driver. Guitar and vocals stay on the MOTU M6. The command microphone is whichever input you pick, usually the MacBook Pro mic.

Speech recognition is offline. Nothing is sent off the Mac unless you turn on the optional AI brain.

## What this app will not do

- It does not phone home, and it has no telemetry.
- It does not open a network connection while the AI brain is off, which is the default.
- It never reads or writes `~/Library/Preferences/com.apple.logic.pro.cs`. Controller assignments are learned by you, one message at a time.
- It does not log keystrokes. The optional global hotkey compares one chord and discards everything else.
- It does not change the system default audio device, so Logic can keep the MOTU M6.
- The optional AI planner can only return allowlisted Logic actions. It cannot run shell commands or invent keystrokes.

## Setup

You need macOS on Apple Silicon, Python 3.11 or newer, Logic Pro, and an IAC bus. The MOTU M6 is the recording interface. It is not required for the voice engine itself.

```bash
./setup.sh
./scripts/download_vosk_model.sh   # if you skipped the download during setup
./run.sh doctor
./run.sh
```

`setup.sh` creates `.venv`, installs the Python packages, and copies `config.example.json` to `config.json` only when that file is missing. It will not overwrite a config you already edited. The speech model is downloaded only by `scripts/download_vosk_model.sh`, from `https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip`.

On a Mac, setup also installs `rumps` (menu bar) and `pynput` (global hotkey). Both are optional. The terminal UI works without them.

### IAC Driver

1. Open Audio MIDI Setup, then Window, MIDI Studio.
2. Double-click IAC Driver and enable Device is online.
3. Leave Bus 1 in the port list.
4. In Logic, Settings, MIDI, enable the IAC Driver Bus 1 input.
5. In the project synchronization settings, enable Listen to MMC Input. The wording moves between Logic versions. Look for MMC. Bar commands use MMC Locate. Transport commands use ordinary controller messages and work without MMC.

Logic Voice sends on channel 16. CC numbers below are decimal.

### Teach Logic the commands

Run `./run.sh learn`. In Logic, press Option-K and choose Learn New Assignment. Press Enter in the terminal to send one controller message, learn it, then go to the next. Skip with `s`, quit with `q`.

The wizard never writes a Logic preference file. If a command already belongs to a hardware controller on a different port, this does not replace it. IAC is a separate MIDI port from the MOTU.

### Microphone

Pick the MacBook Pro microphone for commands. Record guitar and vocals on the MOTU M6 in Logic. Logic Voice only opens the input you select, and only while Listening is on.

`./run.sh devices` lists inputs. In the terminal session, `mic 1` or `mic MacBook` selects one. The menu bar lists the same inputs when `rumps` is installed.

If you would rather use a talkback mic on a spare M6 input, select that device. Do not arm that input on the track you are recording.

### Foot pedal

Plug the pedal into the M6 MIDI input, or use a USB pedal. `./run.sh ports` prints the port name. Set `pedal.enabled` to true and `pedal.port` to that exact name in `config.json`. Leave `midi.out_port` on IAC Bus 1 so transport messages are not sent back out of the MOTU.

`./run.sh learn-pedal` waits for one press and prints the CC or note. It does not rewrite `config.json`. Paste the values yourself. A press toggles listening. A release does not.

## Running it

`./run.sh` starts the menu bar on a Mac when `rumps` is installed, and the terminal otherwise.

```bash
./run.sh --ui cli
./run.sh --ui tk
./run.sh --ui menu
./run.sh --dry-run
./run.sh cheat
./run.sh parse "hey logic play"
```

`--dry-run` prints MIDI and does not open the microphone or a MIDI port.

The default global hotkey is Control-Option-L (`ctrl+alt+l` in `config.json`). Set `"hotkey": ""` if you do not want a keyboard hook at all. The menu bar and the pedal still work.

Listening starts off. The app can sit in the menu bar. Turn listening on with the menu item, the hotkey, or the pedal. Turning it off closes the microphone. `sleep` is different: the mic stays open so `wake up` can be heard, and every other phrase is ignored.

## Commands

Wake word is on by default. The words are `hey logic` and `computer`. Say the wake word, then the command, or both in one breath: "hey logic record". `stop` always works, including while the app is waiting for the wake word.

While a take is recording, the recording guard accepts only `stop`, `abort`, `again`, `go again`, `redo take`, and `discard take`. Other phrases, including ones that start with the wake word, are dropped. Sung lyrics are much less likely to punch you out of a take. The guard is on by default.

`again`, `go again`, and `redo take` are one macro:

1. Stop.
2. Discard the take. The default sends Discard Recording on CC 80. Set `redo.discard_mode` to `undo` if you would rather Stop and then Undo (Command-Z).
3. Rewind. `auto` returns to the cycle start when a cycle is on, otherwise to the last punch bar, otherwise to the top.
4. Record.

A short gap sits between those messages so Logic can finish each step. `redo.event_gap_s` is 0.15 seconds by default.

`./run.sh cheat` prints every phrase. The groups are:

- Transport: play, stop, record, go to beginning, start, undo, again, go again, redo take
- Click and cycle: metronome, click, count in, loop on, loop off, cycle
- Navigation: go to bar N, loop N to M, loop N bars
- Markers: create marker, delete marker, next marker, previous marker, go to marker 1 through 20
- Tracks: new audio track, delete track, next track, previous track, mute, solo, arm, record enable, input monitoring, louder, much louder, quieter, much quieter
- Takes: next take, previous take, flatten takes, delete take, discard take, discard recording

`loop N to M` puts the left locator on bar N and the right locator on bar M, enables cycle if it is off, and parks the playhead back on bar N. Bar numbers assume 4/4 until you change `midi.beats_per_bar`.

Vosk is given a closed grammar: the command list, the wake words, and `[unk]`. Guitar, singing, and playback that are not an exact command come back as `[unk]` and are ignored. Quiet audio is replaced with silence by an energy gate before it reaches the recognizer. `webrtcvad` is used only when it is already installed. You do not need a C compiler.

The same phrase is ignored if it repeats inside `debounce_s` (0.45 seconds). `stop` is never debounced.

## MIDI map

IAC Bus 1, channel 16, value 127, except relative volume. CC numbers are fixed in `logic_voice/midi_map.py` so this table, the learn wizard, and the tests stay the same.

| Command | CC | Value |
| --- | --- | --- |
| Metronome | 28 | 127 |
| Input monitoring | 29 | 127 |
| Create marker | 30 | 127 |
| Delete marker | 31 | 127 |
| New audio track | 32 | 127 |
| Go to beginning | 33 | 127 |
| Relative volume | 35 | louder 10, much louder 20, quieter 118, much quieter 108 |
| Select all regions | 36 | 127 |
| Previous take | 38 | 127 |
| Next take | 39 | 127 |
| Play | 40 | 127 |
| Mute | 41 | 127 |
| Solo | 42 | 127 |
| Record enable | 43 | 127 |
| Delete track | 44 | 127 |
| Record | 45 | 127 |
| Stop | 47 | 127 |
| Previous track | 48 | 127 |
| Next track | 49 | 127 |
| Cycle | 52 | 127 |
| Previous marker | 53 | 127 |
| Next marker | 54 | 127 |
| Locators by marker | 55 | 127 |
| Go to marker 1–20 | 56–75 | 127 |
| Left locator | 76 | 127 |
| Right locator | 77 | 127 |
| Flatten takes | 78 | 127 |
| Delete take | 79 | 127 |
| Discard recording | 80 | 127 |
| Count-in | 81 | 127 |

Previous Take is CC 38 and Next Take is CC 39. Some older templates, including SL-REC, swapped those two. This map does not.

`go to bar N` and the loop macros send MMC Locate (`F0 7F 7F 06 44 06 01 … F7`). The default timeline is 25 fps with bar 1 at 01:00:00:00. Change `midi.fps`, `midi.smpte_offset_hours`, or `midi.fallback_bpm` if your project uses something else. If Logic is sending MIDI clock to IAC Bus 1, the clock replaces the fallback tempo after a few beats.

Logic Voice remembers cycle state from the commands it sends. `loop on` sends the cycle CC only when that memory says cycle is off, so saying it twice does not turn the cycle off. If you toggle cycle with the mouse, say `cycle` once to resync.

Undo is the only keystroke. It is Command-Z, written as the character `z` with the command modifier. The script checks that Logic Pro is the front app and sends nothing otherwise. It does not use a hardware scan code, so a German layout cannot aim the shortcut at the wrong letter.

## Optional AI brain

Leave this off. With `ai.enabled` false, or with `LOGIC_VOICE_AI=0`, the AI module is not asked to connect anywhere.

Turn it on in `config.json` or with `LOGIC_VOICE_AI=1`. Providers are `ollama`, `openai`, and `anthropic`. Point `base_url` at a local Ollama server or any compatible endpoint. Put the API key in the environment variable named by `api_key_env` (default `LOGIC_VOICE_AI_API_KEY`). The key is not written into `config.json` and is not printed by `./run.sh doctor`.

A phrase is sent only when all of these are true:

- Listening is on.
- The wake word allowed the phrase, or wake word mode is off.
- The offline parser did not recognize it.
- It is not `[unk]`.
- A take is not rolling. The recording guard blocks the network during record.

The reply must be JSON: `{"actions":[{"action":"record"}]}`. Unknown actions, shell commands, keystroke objects, and extra fields are rejected and nothing is sent to Logic.

An example you would say after the wake word: "set a four bar loop starting at bar twelve, turn on the click, and hit record." A valid plan is a loop from bar 12 to bar 16, metronome, then record.

## Security and permissions

macOS will ask for a few permissions. Each one maps to a single feature.

**Microphone.** Logic Voice reads the input you selected, and only while Listening is on. Turning listening off closes that stream. Audio is decoded on the Mac by Vosk. It is not uploaded. The system default input is left alone, so Logic continues to record from the MOTU M6.

**Accessibility, for Undo only.** Command-Z is sent with `osascript` and System Events, and only when you say `undo` or when redo is set to the undo discard mode. The script returns without typing if Logic Pro is not the front app. If you never say undo and you keep the default discard CC, this permission is unused.

**Accessibility or Input Monitoring, for the hotkey.** `pynput` watches for Control-Option-L. It does not store other keys. Set `"hotkey": ""` and this hook is never started. The menu bar and the pedal do not need it.

**MIDI.** Output goes to the named port, IAC Bus 1 unless you change it. If that port is missing, messages are printed and are not aimed at another interface. A foot pedal uses the input port you name. Clock on IAC is used only to estimate tempo.

**Network.** Off unless the AI brain is enabled. The model download is a separate script you run yourself. Doctor mode prints whether the brain is off and whether an API key variable is set. It does not print the key.

**Files.** The app can create `config.json` from the example during setup, and only if you do not already have one. It does not write Logic's preference file, a transcript log, or a key log.

## Tests

```bash
./setup.sh
.venv/bin/python -m pytest
```

The tests cover command parsing, wake word and sleep, debounce, the recording guard, the menu-bar / hotkey / pedal switch, the closed Vosk grammar, CC and MMC bytes (including Previous Take 38 and Next Take 39), the redo sequence, AI allowlist rejection, and the Undo AppleScript. They do not open a microphone, a MIDI port, or a socket.

## Layout

`logic_voice/commands.py` is the phrase table. `grammar.py` builds the Vosk list from it. `session.py` is the listening, wake, debounce, and recording-guard state. `midi_map.py` and `timecode.py` build the bytes. `compile.py` turns an action into MIDI or Undo. `ai_brain.py` is the optional planner, and `ai_transport.py` is the only module that can open a socket. `learn.py` is the MIDI Learn wizard.

MIT license. Read the code. It is the behavior.
