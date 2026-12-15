#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ -n "${ANDROID_SDK_ROOT:-}" ]]; then
  SDK_ROOT="$ANDROID_SDK_ROOT"
elif [[ -n "${ANDROID_HOME:-}" ]]; then
  SDK_ROOT="$ANDROID_HOME"
elif [[ -d "${LOCALAPPDATA:-}/Android/Sdk" ]]; then
  SDK_ROOT="$LOCALAPPDATA/Android/Sdk"
elif [[ -d "$HOME/AppData/Local/Android/Sdk" ]]; then
  SDK_ROOT="$HOME/AppData/Local/Android/Sdk"
else
  SDK_ROOT="$HOME/.local/android-sdk"
fi
if command -v cygpath >/dev/null 2>&1; then
  SDK_ROOT="$(cygpath -u "$SDK_ROOT")"
fi

BUILD_TOOLS=""
for version in 35.0.0 34.0.0; do
  if [[ -d "$SDK_ROOT/build-tools/$version" ]]; then
    BUILD_TOOLS="$SDK_ROOT/build-tools/$version"
    break
  fi
done
if [[ -z "$BUILD_TOOLS" && -d "$SDK_ROOT/build-tools" ]]; then
  BUILD_TOOLS="$(find "$SDK_ROOT/build-tools" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -n1)"
fi

PLATFORM_JAR=""
if [[ -d "$SDK_ROOT/platforms" ]]; then
  PLATFORM_DIR="$(find "$SDK_ROOT/platforms" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -n1)"
  if [[ -n "$PLATFORM_DIR" && -f "$PLATFORM_DIR/android.jar" ]]; then
    PLATFORM_JAR="$PLATFORM_DIR/android.jar"
  fi
fi

find_build_tool() {
  local name="$1"
  local candidate
  for candidate in "$BUILD_TOOLS/$name" "$BUILD_TOOLS/$name.exe" "$BUILD_TOOLS/$name.bat"; do
    if [[ -f "$candidate" ]]; then
      echo "$candidate"
      return 0
    fi
  done
  return 1
}

D8_BIN="$(find_build_tool d8 || true)"
AAPT2_BIN="$(find_build_tool aapt2 || true)"
ZIPALIGN_BIN="$(find_build_tool zipalign || true)"
APKSIGNER_BIN="$(find_build_tool apksigner || true)"

if [[ -z "$BUILD_TOOLS" || -z "$PLATFORM_JAR" || -z "$D8_BIN" || -z "$AAPT2_BIN" || -z "$ZIPALIGN_BIN" || -z "$APKSIGNER_BIN" ]]; then
  echo "Android SDK build-tools/platform not found at $SDK_ROOT" >&2
  exit 1
fi

if [[ -n "${JAVA_HOME:-}" ]]; then
  JAVA_HOME_DIR="$JAVA_HOME"
else
  JAVA_HOME_DIR="$(java -XshowSettings:properties -version 2>&1 | sed -n 's/^[[:space:]]*java.home = //p' | head -n1)"
fi
if command -v cygpath >/dev/null 2>&1; then
  JAVA_HOME_DIR="$(cygpath -u "$JAVA_HOME_DIR")"
fi

resolve_jdk_tool() {
  local tool="$1"
  local candidate
  for candidate in "$JAVA_HOME_DIR/bin/$tool" "$JAVA_HOME_DIR/bin/$tool.exe"; do
    if [[ -x "$candidate" ]]; then
      echo "$candidate"
      return 0
    fi
  done
  command -v "$tool"
}

JAVAC_BIN="$(resolve_jdk_tool javac)"
KEYTOOL_BIN="$(resolve_jdk_tool keytool)"
JAR_BIN="$(resolve_jdk_tool jar)"

OUT_DIR="$SCRIPT_DIR/build"
rm -rf "$OUT_DIR"
mkdir -p "$OUT_DIR/classes" "$OUT_DIR/dex"

"$JAVAC_BIN" -source 1.8 -target 1.8 -Xlint:-options \
  -classpath "$PLATFORM_JAR" \
  -d "$OUT_DIR/classes" \
  "$SCRIPT_DIR/src/com/lkultility/lkam/MainActivity.java"

"$D8_BIN" \
  --min-api 24 \
  --lib "$PLATFORM_JAR" \
  --output "$OUT_DIR/dex" \
  "$OUT_DIR/classes/com/lkultility/lkam/"*.class

"$AAPT2_BIN" link \
  -o "$OUT_DIR/unaligned.apk" \
  --manifest "$SCRIPT_DIR/AndroidManifest.xml" \
  -I "$PLATFORM_JAR" \
  --min-sdk-version 24 \
  --target-sdk-version 34

"$JAR_BIN" uf "$OUT_DIR/unaligned.apk" -C "$OUT_DIR/dex" classes.dex

"$ZIPALIGN_BIN" -f 4 "$OUT_DIR/unaligned.apk" "$OUT_DIR/aligned.apk"

KEYSTORE="$SCRIPT_DIR/debug.keystore"
if [[ ! -f "$KEYSTORE" ]]; then
  "$KEYTOOL_BIN" -genkeypair -v \
    -keystore "$KEYSTORE" \
    -storepass android -keypass android \
    -alias androiddebugkey \
    -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=Android Debug,O=Android,C=US" >/dev/null 2>&1
fi

"$APKSIGNER_BIN" sign \
  --ks "$KEYSTORE" \
  --ks-pass pass:android \
  --key-pass pass:android \
  --out "$SCRIPT_DIR/lkam.apk" \
  "$OUT_DIR/aligned.apk"

echo "Built: $SCRIPT_DIR/lkam.apk"
