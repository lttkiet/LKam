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

BINARY_ARGS=()
if [[ -f "$SCRIPT_DIR/native/windows/build/Release/lkam_vcam_source.dll" ]]; then
  BINARY_ARGS=(--add-binary "$SCRIPT_DIR/native/windows/build/Release/lkam_vcam_source.dll;native/windows/build/Release")
fi

"$PYINSTALLER" \
  --noconfirm \
  --clean \
  --onefile \
  --windowed \
  --name lkam \
  --paths "$SCRIPT_DIR" \
  --collect-all av \
  ${BINARY_ARGS[@]+"${BINARY_ARGS[@]}"} \
  run.py

OUTPUT="$SCRIPT_DIR/dist/lkam"
if [[ "${OS:-}" == "Windows_NT" ]]; then
  OUTPUT="$OUTPUT.exe"
fi

echo "Built executable: $OUTPUT"
