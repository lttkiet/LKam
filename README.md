# LKam

Turn any connected camera into a cross-platform virtual webcam on **Linux** and **Windows** — use a laptop webcam, USB webcam, camera/capture card, stream URL, or an Android phone camera over **USB (ADB)**, **Wi-Fi**, or **Bluetooth** (Linux desktop only). Every source passes through a middle processing layer for zooming, framing, overlays, and image adjustments before output to the virtual webcam.

## Architecture

- **Phone companion app (`android/`)**: Camo-style companion app that captures the phone camera with `Camera2`, encodes H.264 with `MediaCodec`, and transmits frames to the PC host over USB (`adb reverse`), Wi-Fi, or Bluetooth RFCOMM.
- **PC host (`src/`)**: receives phone streams or captures a local camera source, passes frames through the shared processing middleware (zoom, pan, framing, overlays, color/effects), and outputs the result to the virtual webcam (with preview, snapshot, and recording).
- **Output**: the processed stream is exposed as a virtual camera for Zoom, Meet, Discord, OBS, and other apps — via our own native Media Foundation virtual camera source on Windows 11, and a direct V4L2 output writer on Linux (`v4l2loopback`). No OBS Virtual Camera, Unity Capture, or `pyvirtualcam` package is needed.

## Features

- **Native Android App (`android/`)**:
  - Uses Android `Camera2` + hardware `MediaCodec` (`video/avc`) streaming Annex-B H.264 over TCP (`:9000`) or Bluetooth RFCOMM (`ch 4`).
  - Supports **USB (`127.0.0.1` via `adb reverse`)**, **Wi-Fi (UDP auto-discovery + mutual confirmation, approved phones only)**, and **Bluetooth Fast Mode (`360p`, `650 kbps` CBR)**.
  - Three-tab phone UI: **Share**, **Devices**, and **Details**. The Share tab shows a linked-desktop card, stream quality selector, camera permission flow, and live session overlay; Devices lists desktops on the network with a Wi-Fi pairing sheet verified by the desktop; Details shows live transport and encoder telemetry.
  - **Screen Off** mode dims the display into a session status view while streaming continues; tap to wake.
  - Camera choice, resolution, torch, and image controls are driven from the desktop host over the control channel; streaming starts and stops from the desktop app.
- **Native Desktop App (`PySide6`)**:
  - Redesigned dark dashboard with sidebar navigation, top action bar, quick-control chips, recording and virtual-camera cards, live preview HUD, and scrollable source/telemetry rails.
  - **Any camera source**: choose the Android phone app, auto-detected local/USB cameras, or a custom camera index/device path/stream URL (e.g. `/dev/video0` or `rtsp://...`).
  - Fixed live video preview with **drag-to-pan** and **scroll-wheel zoom**, snapshot/record/fullscreen actions, and optional grid and safe-area overlays.
  - Right-rail controls split into **Camera**, **Image**, and **Overlay** tabs, including exposure, white balance, and focus modes (hardware auto, software auto, or manual) with face-priority software focus.
  - Middle processing layer in OpenCV: **Brightness, Contrast, Saturation, Digital Zoom + Pan X/Y, Sharpness, Grayscale, Flip H/V, Rotate, Framing (Fit letterbox / Fill crop), and text overlays with 9 anchor positions, adjustable opacity, and `{time}` substitution**.
  - **Settings overlay** with General, Capture, Virtual camera, Overlays, Devices, Privacy, and About pages; General defaults apply immediately to the current session, and Devices shows the phone pairing code flow verified over UDP.
  - **Built-in Virtual Webcam Output**: native Media Foundation virtual camera (`MFCreateVirtualCamera` + custom media source DLL) on Windows 11; direct V4L2 YUYV output on Linux `v4l2loopback`.
  - **Snapshot & Recording**: Save `.jpg` snapshots and `.mp4` video recordings to `~/Videos/LKam`.
  - Keyboard shortcuts: `P` start/stop streaming, `S` snapshot, `R` record, `Esc` leave fullscreen or close advanced controls.

> **Bluetooth note:** the desktop RFCOMM listener uses Python's `AF_BLUETOOTH` socket API, which is available on Linux only (Windows Python does not support it). The PC must expose an SPP/RFCOMM service on channel 4 (for example via BlueZ `sdptool`, possibly requiring root permissions) and be paired with the phone.

## Prerequisites

### 1. Python dependencies

```bash
uv venv
uv pip install -r requirements.txt
```

### 2. Virtual Camera Output

- **Windows 11 (build 22000+) — built-in native virtual camera**:
  Build the custom Media Foundation media source DLL once, then run the installer once (it requests UAC elevation automatically, writes HKLM COM registration, and copies the DLL to `C:\ProgramData\LKam`):
  ```bat
  native\windows\build_vcam.bat
  native\windows\install_vcam.bat
  ```
  Requires Visual Studio C++ build tools. The camera appears as **LKam Virtual Camera** in Windows apps. Uninstall with `native\windows\uninstall_vcam.bat`, which also requests elevation automatically.
- **Linux (`v4l2loopback` device)**:
  ```bash
  # Ubuntu / Debian
  sudo apt install v4l2loopback-dkms
  # openSUSE
  # sudo zypper install v4l2loopback-kmp-default v4l2loopback-utils
  sudo modprobe v4l2loopback devices=1 video_nr=2 card_label="LKam" exclusive_caps=1
  ```
  LKam writes YUYV frames directly to `/dev/video2` (or `--vcam-device`).

### 3. Build & Install Native Android APK

Requires Android SDK (`platforms;android-34`, `build-tools;35.0.0` or `34.0.0`) and JDK 11+:

```bash
cd android
./build_apk.sh
adb install -r lkam.apk
```

## Usage

```bash
python run.py --adb
```

Options:

- `--adb` — set up `adb reverse` tunnels (`:9000`, `:9001`) and launch the Android app automatically.
- `--camera SOURCE` — use a local camera index, device path (e.g. `/dev/video0`), or stream URL as the video source: `python run.py --camera 0`.
- `--headless` — run the H.264/Bluetooth/Discovery receiver without opening the PySide6 desktop window.
- `--vcam-device /dev/video2` — target a specific `v4l2loopback` device on Linux.
- `--no-vcam` — run in preview & recording mode without a virtual camera.
- `--output-dir /path/to/saves` — customize snapshot/recording folder.

## Live Reload While Developing

Run the app through the stdlib-only reloader; it restarts whenever `run.py` or a file under `src/` changes:

```bash
uv run python dev.py --no-vcam --camera 0
```

Pass the same flags you would pass to `run.py`. The reloader prefers the project `.venv` interpreter (`Scripts\python.exe` on Windows, `bin/python` elsewhere); set `LKAM_PYTHON` to override it. Saving a file restarts the whole app, so in-app state resets. For breakpoints, launch `run.py` directly from your IDE's Python debugger (in VS Code, use the Python Debugger extension with `program` set to `run.py`).

## Building the Desktop Executable

Install PyInstaller in the virtual environment, then run the build script from a Bash shell (Git Bash or WSL on Windows):

```bash
pip install pyinstaller
./build_desktop.sh
```

The executable is written to `dist/` (`lkam` on Linux, `lkam.exe` on Windows).

## Running Tests

```bash
uv run python -m unittest discover -s tests -v
```
