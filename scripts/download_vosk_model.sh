#!/usr/bin/env bash
# Download the small US English Vosk model. Logic Voice never does this by itself.
set -euo pipefail
cd "$(dirname "$0")/.."
MODEL="vosk-model-small-en-us-0.15"
URL="https://alphacephei.com/vosk/models/${MODEL}.zip"
DEST="models/${MODEL}"

if [[ -d "${DEST}" ]]; then
  echo "Already installed: ${DEST}"
  exit 0
fi

mkdir -p models
tmp="$(mktemp -d)"
trap 'rm -rf "${tmp}"' EXIT
echo "Downloading ${URL}"
echo "This download runs only because you started this script."
curl -fL --output "${tmp}/${MODEL}.zip" "${URL}"
unzip -q "${tmp}/${MODEL}.zip" -d models
if [[ ! -d "${DEST}" ]]; then
  echo "The archive did not contain ${DEST}." >&2
  exit 1
fi
echo "Installed ${DEST}"
