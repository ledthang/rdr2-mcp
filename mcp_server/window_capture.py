"""Bounded, foreground window-only capture. No screen-read fallback."""
import ctypes as C
from ctypes import wintypes as W
from io import BytesIO
from pathlib import Path, PureWindowsPath
import subprocess
import sys
from threading import Lock

from PIL import Image
from telemetry_http import fetch_status
from telemetry_state import TelemetryReader

MAX_PNG_BYTES = 2 * 1024 * 1024
MAX_SOURCE_PIXELS = 4096 * 2160
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_CAPTURE_SLOT = Lock()


def story_producer(port: int, pid: int) -> str | None:
    # Request a fresh authenticated envelope each time, rather than a cached UI status.
    box = fetch_status(port)
    if box is None:
        return None
    health, _ = TelemetryReader(lambda: box).read()
    if health["state"] != "connected":
        return None
    producer = box["producer_id"]
    return producer if producer.split("-", 1)[0] == str(pid) else None


def capture_diagnostic(pid: int) -> tuple[bytes | None, str]:
    if not _CAPTURE_SLOT.acquire(blocking=False):
        return None, "busy"
    try:
        # PrintWindow can block in the window owner. Limit it to one disposable worker.
        result = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), str(pid)],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=4,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if (result.returncode == 0 and len(result.stdout) <= MAX_PNG_BYTES
                and result.stdout.startswith(PNG_SIGNATURE)):
            return result.stdout, "ok"
        return None, {2: "foreground_or_window_invalid", 3: "render_failed", 4: "frame_rejected"}.get(result.returncode, "worker_failed")
    except subprocess.TimeoutExpired:
        return None, "timeout"
    except OSError:
        return None, "worker_start_failed"
    finally:
        _CAPTURE_SLOT.release()
    return None, "worker_failed"


def capture_png(pid: int) -> bytes | None:
    return capture_diagnostic(pid)[0]


def encode_png(frame: Image.Image) -> bytes | None:
    # A uniform frame is generally a failed DirectX capture or an unpainted DIB.
    if all(lo == hi for lo, hi in frame.getextrema()):
        return None
    frame.thumbnail((1280, 720), Image.Resampling.LANCZOS)
    with BytesIO() as data:
        frame.save(data, format="PNG", compress_level=1)
        png = data.getvalue()
    return png if len(png) <= MAX_PNG_BYTES else None


def _capture(pid: int) -> bytes | None:
    def bind(dll, name, result, *args):
        func = getattr(dll, name)
        func.restype = result
        func.argtypes = args
        return func

    ptr = C.c_void_p
    u, k, g = C.WinDLL("user32"), C.WinDLL("kernel32"), C.WinDLL("gdi32")
    active = bind(u, "GetForegroundWindow", W.HWND)
    owner = bind(u, "GetWindowThreadProcessId", W.DWORD, W.HWND, C.POINTER(W.DWORD))
    visible = bind(u, "IsWindowVisible", W.BOOL, W.HWND)
    minimized = bind(u, "IsIconic", W.BOOL, W.HWND)
    title = bind(u, "GetWindowTextW", C.c_int, W.HWND, W.LPWSTR, C.c_int)
    client = bind(u, "GetClientRect", W.BOOL, W.HWND, C.POINTER(W.RECT))
    render = bind(u, "PrintWindow", W.BOOL, W.HWND, W.HDC, W.UINT)
    open_process = bind(k, "OpenProcess", W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
    query_path = bind(k, "QueryFullProcessImageNameW", W.BOOL,
                      W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD))
    close = bind(k, "CloseHandle", W.BOOL, W.HANDLE)
    wait = bind(k, "WaitForSingleObject", W.DWORD, W.HANDLE, W.DWORD)
    hwnd = active()

    def valid_target():
        window_pid = W.DWORD()
        name = C.create_unicode_buffer(128)
        return (hwnd and hwnd == active() and visible(hwnd) and not minimized(hwnd)
                and owner(hwnd, C.byref(window_pid)) and window_pid.value == pid
                and title(hwnd, name, len(name)) == len("Red Dead Redemption 2")
                and name.value.casefold() == "red dead redemption 2")

    if not valid_target():
        raise SystemExit(2)

    # Hold the game process handle (SYNCHRONIZE | QUERY_LIMITED_INFORMATION)
    # through the capture, and reject a closed/replaced target.
    process = open_process(0x00101000, False, pid)
    if not process:
        return None
    try:
        path = C.create_unicode_buffer(32768)
        count = W.DWORD(len(path))
        if (not query_path(process, 0, path, C.byref(count))
                or PureWindowsPath(path.value).name.casefold() != "rdr2.exe"):
            return None
        rect = W.RECT()
        if not client(hwnd, C.byref(rect)):
            return None
        width, height = rect.right, rect.bottom
        if not (0 < width <= 8192 and 0 < height <= 8192
                and width * height <= MAX_SOURCE_PIXELS):
            return None

        class BitmapHeader(C.Structure):
            _fields_ = [("size", W.DWORD), ("width", W.LONG), ("height", W.LONG),
                        ("planes", W.WORD), ("bpp", W.WORD), ("compress", W.DWORD),
                        ("image_size", W.DWORD), ("xppm", W.LONG), ("yppm", W.LONG),
                        ("colors", W.DWORD), ("important", W.DWORD)]

        make_dc = bind(g, "CreateCompatibleDC", W.HDC, W.HDC)
        drop_dc = bind(g, "DeleteDC", W.BOOL, W.HDC)
        make_dib = bind(g, "CreateDIBSection", W.HBITMAP, W.HDC, C.POINTER(BitmapHeader),
                        W.UINT, C.POINTER(ptr), W.HANDLE, W.DWORD)
        select = bind(g, "SelectObject", W.HGDIOBJ, W.HDC, W.HGDIOBJ)
        delete = bind(g, "DeleteObject", W.BOOL, W.HGDIOBJ)
        flush = bind(g, "GdiFlush", W.BOOL)
        dc = make_dc(None)
        if not dc:
            return None
        try:
            bits = ptr()
            header = BitmapHeader(C.sizeof(BitmapHeader), width, -height, 1, 32)
            bitmap = make_dib(dc, C.byref(header), 0, C.byref(bits), None, 0)
            if not bitmap:
                return None
            try:
                size = width * height * 4
                if not bits:
                    return None
                C.memset(bits, 0, size)
                old = select(dc, bitmap)
                if not old or old == ptr(-1).value:
                    return None
                try:
                    # PW_CLIENTONLY | PW_RENDERFULLCONTENT; no desktop DC or pixels.
                    if (not valid_target() or not render(hwnd, dc, 3) or not flush()
                            or wait(process, 0) != 258 or not valid_target()):
                        raise SystemExit(3)
                    if not client(hwnd, C.byref(rect)) or (rect.right, rect.bottom) != (width, height):
                        return None
                    raw = C.string_at(bits, size)
                finally:
                    select(dc, old)
            finally:
                delete(bitmap)
        finally:
            drop_dc(dc)
    finally:
        close(process)
    png = encode_png(Image.frombytes("RGB", (width, height), raw, "raw", "BGRX"))
    if png is None:
        raise SystemExit(4)
    return png


if __name__ == "__main__":
    if sys.platform == "win32" and len(sys.argv) == 2:
        png = _capture(int(sys.argv[1]))
        if png is not None:
            sys.stdout.buffer.write(png)
        else:
            raise SystemExit(2)
