#!/usr/bin/env bash
# Create a local virtualenv and install Logic Voice.
# This script does not download the speech model unless you say yes
# or set LOGIC_VOICE_DOWNLOAD_MODEL=1. It never edits Logic Pro preferences.
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 is required (3.11 or newer)." >&2
  exit 1
fi

python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -r requirements-dev.txt
if [[ "$(uname -s)" == "Darwin" ]]; then
  pip install -r requirements-mac.txt
fi

if [[ ! -f config.json ]]; then
  cp config.example.json config.json
  echo "Created config.json from config.example.json."
else
  echo "Kept the existing config.json. Setup does not overwrite it."
fi

download_answer="n"
if [[ "${LOGIC_VOICE_DOWNLOAD_MODEL:-}" == "1" ]]; then
  download_answer="y"
elif [[ -t 0 ]]; then
  read -r -p "Download the offline Vosk English model now? [y/N] " download_answer || download_answer="n"
fi

if [[ "${download_answer}" == "y" || "${download_answer}" == "Y" ]]; then
  ./scripts/download_vosk_model.sh
else
  echo "Skipped the speech model. When you want it: ./scripts/download_vosk_model.sh"
fi

echo
echo "Next: enable the IAC Driver, then start with ./run.sh"
echo "The MIDI Learn wizard is ./run.sh learn"
