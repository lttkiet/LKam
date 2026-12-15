#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

PYINSTALLER=""
for candidate in \
  "$SCRIPT_DIR/.venv/bin/pyinstaller" \
  "$SCRIPT_DIR/.venv/Scripts/pyinstaller.exe" \
  "$SCRIPT_DIR/.venv/Scripts/pyinstaller"; do
  if [[ -x "$candidate" ]]; then
    PYINSTALLER="$candidate"
    break
  fi
done
if [[ -z "$PYINSTALLER" ]]; then
  PYINSTALLER="$(command -v pyinstaller || true)"
fi
if [[ -z "$PYINSTALLER" ]]; then
  echo "pyinstaller not found. Install it in .venv first: pip install pyinstaller" >&2
  exit 1
fi

"$PYINSTALLER" \
  --noconfirm \
  --clean \
  --onefile \
  --windowed \
  --name android-webcam \
  --paths "$SCRIPT_DIR" \
  --collect-all pyvirtualcam \
  --collect-all av \
  run.py

OUTPUT="$SCRIPT_DIR/dist/android-webcam"
if [[ "${OS:-}" == "Windows_NT" ]]; then
  OUTPUT="$OUTPUT.exe"
fi

echo "Built executable: $OUTPUT"
