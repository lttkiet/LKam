"""Built-in virtual camera backend.

Windows 11 uses the native Media Foundation virtual camera API with our own
custom media source DLL (no OBS / Unity Capture / pyvirtualcam dependency).
"""

from __future__ import annotations

import contextlib
import ctypes
import os
import struct
import sys
import threading
from ctypes import wintypes
from pathlib import Path
from typing import Any

try:
    import cv2  # type: ignore
    import numpy as np  # type: ignore
except ImportError:  # pragma: no cover
    cv2 = None
    np = None

VCAM_WIDTH = 1280
VCAM_HEIGHT = 720
VCAM_FPS = 30
PIPE_NAME = r"\\.\pipe\lkam_vcam_frames"
PIPE_HEADER = struct.pack("<IIII", VCAM_WIDTH, VCAM_HEIGHT, VCAM_FPS, 0)
_DRIVER_ERRORS: tuple[type[Exception], ...] = (
    AttributeError,
    OSError,
    RuntimeError,
    TypeError,
    ValueError,
    ctypes.ArgumentError,
)
VALID_INSTALL_HINT = (
    "Native LKam virtual camera is not installed. "
    "Run native\\windows\\install_vcam.bat as administrator once, then restart LKam."
)


class VirtualCameraError(RuntimeError):
    pass


def _find_vcam_dll() -> Path:
    candidates: list[Path] = []
    env_path = os.environ.get("LKAM_VCAM_DLL")
    if env_path:
        candidates.append(Path(env_path))
    program_data = os.environ.get("ProgramData", r"C:\ProgramData")
    candidates.append(Path(program_data) / "LKam" / "lkam_vcam_source.dll")
    project_root = Path(__file__).resolve().parent.parent
    candidates.extend(
        [
            project_root
            / "native"
            / "windows"
            / "build"
            / "Release"
            / "lkam_vcam_source.dll",
            project_root
            / "native"
            / "windows"
            / "build"
            / "Debug"
            / "lkam_vcam_source.dll",
        ]
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise VirtualCameraError(
        "lkam_vcam_source.dll not found; build it with native\\windows\\build_vcam.bat. "
        + VALID_INSTALL_HINT
    )


if sys.platform == "win32":
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

    class _SecurityAttributes(ctypes.Structure):
        _fields_ = [
            ("nLength", wintypes.DWORD),
            ("lpSecurityDescriptor", ctypes.c_void_p),
            ("bInheritHandle", wintypes.BOOL),
        ]

    class _Overlapped(ctypes.Structure):
        _fields_ = [
            ("Internal", ctypes.c_void_p),
            ("InternalHigh", ctypes.c_void_p),
            ("Offset", wintypes.DWORD),
            ("OffsetHigh", wintypes.DWORD),
            ("hEvent", wintypes.HANDLE),
        ]

    _kernel32.CreateNamedPipeW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(_SecurityAttributes),
    ]
    _kernel32.CreateNamedPipeW.restype = wintypes.HANDLE
    _kernel32.ConnectNamedPipe.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(_Overlapped),
    ]
    _kernel32.ConnectNamedPipe.restype = wintypes.BOOL
    _kernel32.WriteFile.argtypes = [
        wintypes.HANDLE,
        ctypes.c_char_p,
        wintypes.DWORD,
        ctypes.c_void_p,
        ctypes.POINTER(_Overlapped),
    ]
    _kernel32.WriteFile.restype = wintypes.BOOL
    _kernel32.CreateEventW.argtypes = [
        ctypes.c_void_p,
        wintypes.BOOL,
        wintypes.BOOL,
        wintypes.LPCWSTR,
    ]
    _kernel32.CreateEventW.restype = wintypes.HANDLE
    _kernel32.SetEvent.argtypes = [wintypes.HANDLE]
    _kernel32.SetEvent.restype = wintypes.BOOL
    _kernel32.ResetEvent.argtypes = [wintypes.HANDLE]
    _kernel32.ResetEvent.restype = wintypes.BOOL
    _kernel32.WaitForMultipleObjects.argtypes = [
        wintypes.DWORD,
        ctypes.POINTER(wintypes.HANDLE),
        wintypes.BOOL,
        wintypes.DWORD,
    ]
    _kernel32.WaitForMultipleObjects.restype = wintypes.DWORD
    _kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _kernel32.WaitForSingleObject.restype = wintypes.DWORD
    _kernel32.CancelIoEx.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Overlapped)]
    _kernel32.CancelIoEx.restype = wintypes.BOOL
    _kernel32.GetOverlappedResult.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(_Overlapped),
        ctypes.POINTER(wintypes.DWORD),
        wintypes.BOOL,
    ]
    _kernel32.GetOverlappedResult.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL
    _advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(wintypes.ULONG),
    ]
    _advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = (
        wintypes.BOOL
    )
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p

    _INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
    _PIPE_ACCESS_OUTBOUND = 0x00000002
    _FILE_FLAG_OVERLAPPED = 0x40000000
    _PIPE_TYPE_BYTE = 0x00000000
    _PIPE_READMODE_BYTE = 0x00000000
    _PIPE_WAIT = 0x00000000
    _PIPE_UNLIMITED_INSTANCES = 255
    _ERROR_IO_PENDING = 997
    _ERROR_PIPE_CONNECTED = 535
    _WAIT_OBJECT_0 = 0


class WindowsNativeVirtualCamera:
    """Feeds processed BGR frames to the native Windows 11 virtual camera."""

    @staticmethod
    def output_spec(width: int, height: int, fps: int) -> tuple[int, int, int]:
        return (VCAM_WIDTH, VCAM_HEIGHT, VCAM_FPS)

    def __init__(
        self,
        width: int,
        height: int,
        fps: int,
        device: str | None = None,
    ) -> None:
        self.width = VCAM_WIDTH
        self.height = VCAM_HEIGHT
        self.fps = VCAM_FPS
        self.device = device or "LKam Virtual Camera"
        self._dll: Any = None
        self._stop = threading.Event()
        self._cond = threading.Condition()
        self._init_event = threading.Event()
        self._init_error: Exception | None = None
        self._latest_frame: Any = None
        self._frame_seq = 0
        self._security_descriptor: int | None = None
        self._stop_handle: int | None = None
        self._io_event: int | None = None
        self._thread: threading.Thread | None = None
        self._error = ""

        version = sys.getwindowsversion()
        if version.major < 10 or (version.major == 10 and version.build < 22000):
            raise VirtualCameraError(
                "Windows 11 (build 22000+) is required for the native virtual camera"
            )

        self._start_pipe_thread()
        if not self._init_event.wait(timeout=10.0):
            self._init_error = VirtualCameraError(
                "Timed out starting the native virtual camera"
            )
        if self._init_error is not None:
            self._stop.set()
            if self._stop_handle:
                _kernel32.SetEvent(self._stop_handle)
            with self._cond:
                self._cond.notify_all()
            if self._thread is not None:
                self._thread.join(timeout=3.0)
                self._thread = None
            self._close_handles()
            raise self._init_error

    def _start_pipe_thread(self) -> None:
        sd = ctypes.c_void_p()
        if not _advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
            "D:(A;;GA;;;WD)(A;;GA;;;AC)", 1, ctypes.byref(sd), None
        ):
            raise VirtualCameraError("Failed to create named pipe security descriptor")
        self._security_descriptor = sd.value
        self._stop_handle = _kernel32.CreateEventW(None, True, False, None)
        self._io_event = _kernel32.CreateEventW(None, True, False, None)
        if not self._stop_handle or not self._io_event:
            raise VirtualCameraError(
                "Failed to create named pipe synchronization events"
            )
        self._thread = threading.Thread(
            target=self._pipe_loop, name="LKamVCamPipe", daemon=True
        )
        self._thread.start()

    def _wait_io(self, handle: int, ov: _Overlapped) -> bool:
        handles = (wintypes.HANDLE * 2)(self._io_event, self._stop_handle)
        result = _kernel32.WaitForMultipleObjects(2, handles, False, 0xFFFFFFFF)
        if result == _WAIT_OBJECT_0 and not self._stop.is_set():
            return True
        _kernel32.CancelIoEx(handle, ctypes.byref(ov))
        _kernel32.WaitForSingleObject(self._io_event, 5000)
        return False

    def _write_all(self, handle: int, data: bytes) -> bool:
        view = memoryview(data)
        offset = 0
        while offset < len(view):
            chunk = bytes(view[offset:])
            ov = _Overlapped()
            ov.hEvent = self._io_event
            _kernel32.ResetEvent(self._io_event)
            ok = _kernel32.WriteFile(handle, chunk, len(chunk), None, ctypes.byref(ov))
            if not ok:
                if ctypes.get_last_error() != _ERROR_IO_PENDING:
                    return False
                if not self._wait_io(handle, ov):
                    return False
            transferred = wintypes.DWORD(0)
            if not _kernel32.GetOverlappedResult(
                handle, ctypes.byref(ov), ctypes.byref(transferred), True
            ):
                return False
            if transferred.value == 0:
                return False
            offset += transferred.value
        return True

    def _load_and_start_camera(self) -> None:
        dll_path = _find_vcam_dll()
        try:
            dll = ctypes.WinDLL(str(dll_path), use_last_error=True)
        except OSError as exc:
            raise VirtualCameraError(f"Failed to load {dll_path}: {exc}") from exc
        start = dll.LkamVCamStart
        start.argtypes = [wintypes.LPCWSTR]
        start.restype = ctypes.c_long
        stop = dll.LkamVCamStop
        stop.argtypes = []
        stop.restype = None
        self._dll = dll
        hr = start(self.device)
        if hr < 0:
            code = hr & 0xFFFFFFFF
            raise VirtualCameraError(
                f"Failed to start native virtual camera (HRESULT 0x{code:08X}). {VALID_INSTALL_HINT}"
            )

    def _stop_dll_camera(self) -> None:
        if self._dll is not None:
            with contextlib.suppress(_DRIVER_ERRORS):
                self._dll.LkamVCamStop()
            self._dll = None

    def _close_handles(self) -> None:
        if self._io_event:
            _kernel32.CloseHandle(self._io_event)
            self._io_event = None
        if self._stop_handle:
            _kernel32.CloseHandle(self._stop_handle)
            self._stop_handle = None
        if self._security_descriptor:
            _kernel32.LocalFree(self._security_descriptor)
            self._security_descriptor = None

    def _pipe_loop(self) -> None:
        if sys.platform != "win32":
            self._init_error = VirtualCameraError(
                "Windows native virtual camera is only available on Windows"
            )
            self._init_event.set()
            return
        try:
            self._load_and_start_camera()
        except _DRIVER_ERRORS as exc:
            self._stop_dll_camera()
            self._init_error = exc
            self._init_event.set()
            return
        self._init_event.set()
        sa = _SecurityAttributes(
            ctypes.sizeof(_SecurityAttributes),
            self._security_descriptor,
            False,
        )
        while not self._stop.is_set():
            handle = _kernel32.CreateNamedPipeW(
                PIPE_NAME,
                _PIPE_ACCESS_OUTBOUND | _FILE_FLAG_OVERLAPPED,
                _PIPE_TYPE_BYTE | _PIPE_READMODE_BYTE | _PIPE_WAIT,
                _PIPE_UNLIMITED_INSTANCES,
                4 * 1024 * 1024,
                4 * 1024 * 1024,
                0,
                ctypes.byref(sa),
            )
            if handle == _INVALID_HANDLE_VALUE or not handle:
                self._error = f"CreateNamedPipe failed ({ctypes.get_last_error()})"
                self._stop.wait(0.1)
                continue
            connect_ov = _Overlapped()
            connect_ov.hEvent = self._io_event
            _kernel32.ResetEvent(self._io_event)
            connected = _kernel32.ConnectNamedPipe(handle, ctypes.byref(connect_ov))
            if not connected:
                err = ctypes.get_last_error()
                if err == _ERROR_PIPE_CONNECTED:
                    connected = True
                elif err == _ERROR_IO_PENDING:
                    connected = self._wait_io(handle, connect_ov)
                    if connected:
                        transferred = wintypes.DWORD(0)
                        connected = bool(
                            _kernel32.GetOverlappedResult(
                                handle,
                                ctypes.byref(connect_ov),
                                ctypes.byref(transferred),
                                True,
                            )
                        )
            if not connected:
                _kernel32.CloseHandle(handle)
                if not self._stop.is_set():
                    self._stop.wait(0.05)
                continue
            last_seq = 0
            while not self._stop.is_set():
                frame, seq = self._wait_frame(last_seq)
                if frame is None:
                    break
                last_seq = seq
                try:
                    if cv2 is not None:
                        bgra = cv2.cvtColor(frame, cv2.COLOR_BGR2BGRA)
                        payload = bgra.tobytes()
                    else:  # pragma: no cover
                        payload = frame.tobytes()
                    if not self._write_all(handle, PIPE_HEADER):
                        break
                    if not self._write_all(handle, payload):
                        break
                except OSError:
                    break
            _kernel32.CloseHandle(handle)
        self._stop_dll_camera()

    def _wait_frame(self, last_seq: int) -> tuple[Any | None, int]:
        with self._cond:
            while not self._stop.is_set() and self._frame_seq == last_seq:
                self._cond.wait(0.05)
            if self._stop.is_set():
                return None, last_seq
            return self._latest_frame, self._frame_seq

    def send(self, frame_bgr: Any) -> None:
        if frame_bgr is None or self._stop.is_set():
            return
        frame = frame_bgr
        if frame.shape[0] != VCAM_HEIGHT or frame.shape[1] != VCAM_WIDTH:
            frame = cv2.resize(
                frame, (VCAM_WIDTH, VCAM_HEIGHT), interpolation=cv2.INTER_LINEAR
            )
        if frame.ndim == 2:
            frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
        elif frame.shape[2] == 4:
            frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
        copy = frame.copy()
        with self._cond:
            self._latest_frame = copy
            self._frame_seq += 1
            self._cond.notify_all()

    def close(self) -> None:
        self._stop.set()
        if self._stop_handle:
            _kernel32.SetEvent(self._stop_handle)
        with self._cond:
            self._cond.notify_all()
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None
        self._close_handles()


if sys.platform.startswith("linux"):
    import fcntl as _fcntl
    import mmap as _mmap

    _VIDIOC_S_FMT = 0xC0D05605
    _VIDIOC_REQBUFS = 0xC0145608
    _VIDIOC_QUERYBUF = 0xC0585609
    _VIDIOC_QBUF = 0xC058560F
    _VIDIOC_DQBUF = 0xC0585611
    _VIDIOC_STREAMON = 0x40045612
    _VIDIOC_STREAMOFF = 0x40045613
    _V4L2_BUF_TYPE_VIDEO_OUTPUT = 2
    _V4L2_MEMORY_MMAP = 1
    _V4L2_FIELD_NONE = 1
    _V4L2_PIX_FMT_YUYV = 0x56595559
    _V4L2_FORMAT_SIZE = 208
    _V4L2_BUFFER_SIZE = 88


class LinuxV4L2VirtualCamera:
    """Direct V4L2 output writer for a Linux v4l2loopback device."""

    @staticmethod
    def output_spec(width: int, height: int, fps: int) -> tuple[int, int, int]:
        return (width, height, fps)

    def __init__(
        self,
        width: int,
        height: int,
        fps: int,
        device: str | None = None,
    ) -> None:
        self.width = width
        self.height = height
        self.fps = fps
        self.device = device or "/dev/video2"
        self._fd = -1
        self._buffers: list[Any] = []
        self._open()

    def _open(self) -> None:
        if not os.path.exists(self.device):
            raise VirtualCameraError(
                f"Virtual camera device {self.device} not found. "
                "Load v4l2loopback with e.g. modprobe v4l2loopback devices=1 video_nr=2"
            )
        if self.width % 2 != 0 or self.height % 2 != 0:
            raise VirtualCameraError("V4L2 YUYV output requires even width and height")
        self._fd = os.open(self.device, os.O_RDWR)
        try:
            fmt = bytearray(_V4L2_FORMAT_SIZE)
            struct.pack_into("<I", fmt, 0, _V4L2_BUF_TYPE_VIDEO_OUTPUT)
            struct.pack_into(
                "<IIIIIIIIIIII",
                fmt,
                8,
                self.width,
                self.height,
                _V4L2_PIX_FMT_YUYV,
                _V4L2_FIELD_NONE,
                self.width * 2,
                self.width * self.height * 2,
                8,
                0,
                0,
                0,
                0,
                0,
            )
            _fcntl.ioctl(self._fd, _VIDIOC_S_FMT, fmt, True)

            req = bytearray(20)
            struct.pack_into(
                "<IIII",
                req,
                0,
                2,
                _V4L2_BUF_TYPE_VIDEO_OUTPUT,
                _V4L2_MEMORY_MMAP,
                0,
            )
            _fcntl.ioctl(self._fd, _VIDIOC_REQBUFS, req, True)
            count = struct.unpack_from("<I", req, 0)[0]
            if count < 1:
                raise VirtualCameraError("V4L2 device returned no output buffers")

            for index in range(count):
                buf = bytearray(_V4L2_BUFFER_SIZE)
                struct.pack_into("<III", buf, 0, index, _V4L2_BUF_TYPE_VIDEO_OUTPUT, 0)
                struct.pack_into("<I", buf, 60, _V4L2_MEMORY_MMAP)
                _fcntl.ioctl(self._fd, _VIDIOC_QUERYBUF, buf, True)
                length = struct.unpack_from("<I", buf, 72)[0]
                offset = struct.unpack_from("<I", buf, 64)[0]
                mapping = _mmap.mmap(
                    self._fd,
                    length,
                    flags=_mmap.MAP_SHARED,
                    prot=_mmap.PROT_READ | _mmap.PROT_WRITE,
                    offset=offset,
                )
                self._buffers.append(mapping)
                queue_buf = bytearray(_V4L2_BUFFER_SIZE)
                struct.pack_into(
                    "<III", queue_buf, 0, index, _V4L2_BUF_TYPE_VIDEO_OUTPUT, 0
                )
                struct.pack_into("<I", queue_buf, 60, _V4L2_MEMORY_MMAP)
                _fcntl.ioctl(self._fd, _VIDIOC_QBUF, queue_buf, True)

            stream = struct.pack("<I", _V4L2_BUF_TYPE_VIDEO_OUTPUT)
            _fcntl.ioctl(self._fd, _VIDIOC_STREAMON, stream)
        except Exception:
            self.close()
            raise

    def send(self, frame_bgr: Any) -> None:
        if self._fd < 0 or frame_bgr is None:
            return
        frame = frame_bgr
        if frame.shape[1] != self.width or frame.shape[0] != self.height:
            frame = cv2.resize(
                frame, (self.width, self.height), interpolation=cv2.INTER_LINEAR
            )
        if frame.ndim == 2:
            frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
        elif frame.shape[2] == 4:
            frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
        yuyv = cv2.cvtColor(frame, cv2.COLOR_BGR2YUV_YUYV)
        data = yuyv.tobytes()
        dq = bytearray(_V4L2_BUFFER_SIZE)
        struct.pack_into("<III", dq, 0, 0, _V4L2_BUF_TYPE_VIDEO_OUTPUT, 0)
        struct.pack_into("<I", dq, 60, _V4L2_MEMORY_MMAP)
        _fcntl.ioctl(self._fd, _VIDIOC_DQBUF, dq, True)
        index = struct.unpack_from("<I", dq, 0)[0]
        length = struct.unpack_from("<I", dq, 72)[0]
        if index >= len(self._buffers):
            return
        payload_len = min(len(data), length)
        self._buffers[index][:payload_len] = data[:payload_len]
        qb = bytearray(_V4L2_BUFFER_SIZE)
        struct.pack_into(
            "<IIII", qb, 0, index, _V4L2_BUF_TYPE_VIDEO_OUTPUT, payload_len, 0
        )
        struct.pack_into("<I", qb, 60, _V4L2_MEMORY_MMAP)
        _fcntl.ioctl(self._fd, _VIDIOC_QBUF, qb, True)

    def close(self) -> None:
        if self._fd >= 0:
            try:
                stream = struct.pack("<I", _V4L2_BUF_TYPE_VIDEO_OUTPUT)
                _fcntl.ioctl(self._fd, _VIDIOC_STREAMOFF, stream)
            except OSError:
                pass
            for mapping in self._buffers:
                with contextlib.suppress(OSError, ValueError, BufferError):
                    mapping.close()
            self._buffers.clear()
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = -1


class VirtualCamera:
    """Cross-platform virtual camera output used by FramePipeline."""

    @staticmethod
    def output_spec(width: int, height: int, fps: int) -> tuple[int, int, int]:
        if sys.platform == "win32":
            return WindowsNativeVirtualCamera.output_spec(width, height, fps)
        if sys.platform.startswith("linux"):
            return LinuxV4L2VirtualCamera.output_spec(width, height, fps)
        return (width, height, fps)

    def __init__(
        self,
        width: int,
        height: int,
        fps: int,
        device: str | None = None,
    ) -> None:
        if cv2 is None or np is None:  # pragma: no cover
            raise VirtualCameraError(
                "opencv-python and numpy are required for virtual camera output"
            )
        if sys.platform == "win32":
            self._impl: Any = WindowsNativeVirtualCamera(width, height, fps, device)
        elif sys.platform.startswith("linux"):
            self._impl = LinuxV4L2VirtualCamera(width, height, fps, device)
        else:
            raise VirtualCameraError(
                "Native virtual camera is currently implemented for Windows and Linux only"
            )
        self.device = self._impl.device

    def send(self, frame_bgr: Any) -> None:
        self._impl.send(frame_bgr)

    def close(self) -> None:
        self._impl.close()
