"""Bound-window client capture and color/size validation."""

import ctypes as c
from ctypes import wintypes as w
from io import BytesIO
import os
import struct
import sys
import zlib

import win32gui
from win_primitives import native, physical_pixels


def native_function(dll, name, result, *args):
    function = getattr(dll, name)
    function.restype = result
    function.argtypes = args
    return function


def session(pid):
    kernel = c.WinDLL("kernel32", use_last_error=True)
    get = native_function(kernel, "ProcessIdToSessionId", w.BOOL, w.DWORD, c.POINTER(w.DWORD))
    value = w.DWORD()
    if not get(pid, c.byref(value)):
        raise c.WinError(c.get_last_error())
    return value.value


def desktop_state():
    user = c.WinDLL("user32", use_last_error=True)
    kernel = c.WinDLL("kernel32", use_last_error=True)
    station = native_function(user, "GetProcessWindowStation", w.HANDLE)()
    active = native_function(user, "OpenInputDesktop", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)(0, False, 1)
    close = native_function(user, "CloseDesktop", w.BOOL, w.HANDLE)
    thread_id = native_function(kernel, "GetCurrentThreadId", w.DWORD)()
    desktop = native_function(user, "GetThreadDesktop", w.HANDLE, w.DWORD)(thread_id)
    info = native_function(user, "GetUserObjectInformationW", w.BOOL,
                           w.HANDLE, c.c_int, w.LPVOID, w.DWORD, c.POINTER(w.DWORD))

    def name(handle):
        storage = c.create_unicode_buffer(128)
        required = w.DWORD()
        if handle and info(handle, 2, storage, c.sizeof(storage), c.byref(required)):
            return storage.value.casefold()
        return None

    try:
        sid = session(os.getpid())
        interactive = bool(sid and name(station) == "winsta0" and name(desktop) == "default"
                           and name(active) == "default")
        return {"session": sid, "interactive": interactive, "input_desktop_accessible": bool(active)}
    finally:
        if active:
            close(active)


def screenshot(hwnd, *, max_width=960, max_height=520, fit=False):
    # PrintWindow renders the specified window, not neighbouring desktop pixels.
    import win32gui as gui
    import win32ui

    _, _, width, height = gui.GetClientRect(hwnd)
    if not (1 <= width <= max_width and 1 <= height <= max_height):
        raise ValueError("Unexpected fixture screenshot dimensions.")
    user = c.WinDLL("user32", use_last_error=True)
    printer = native_function(user, "PrintWindow", w.BOOL, w.HWND, w.HDC, w.UINT)
    raw_dc = gui.GetDC(hwnd)
    try:
        source = win32ui.CreateDCFromHandle(raw_dc)
        destination = source.CreateCompatibleDC()
        bitmap = win32ui.CreateBitmap()
        try:
            bitmap.CreateCompatibleBitmap(source, width, height)
            old = destination.SelectObject(bitmap)
            try:
                if not printer(hwnd, destination.GetSafeHdc(), 1):
                    raise OSError("Window rendering failed.")
                info = bitmap.GetInfo()
                pixels = bitmap.GetBitmapBits(True)
            finally:
                destination.SelectObject(old)
        finally:
            destination.DeleteDC()
    finally:
        gui.ReleaseDC(hwnd, raw_dc)
    stride = info["bmWidthBytes"]
    if info["bmBitsPixel"] != 32 or len(pixels) != stride * height:
        raise ValueError("Unexpected fixture pixel format.")
    if fit:
        from PIL import Image
        return bounded_view_png(Image.frombytes("RGB", (width, height), pixels, "raw", "BGRX", stride, 1))
    rows = bytearray()
    for y in range(height):
        row = pixels[y * stride:y * stride + width * 4]
        rows.extend(b"\x00")
        for b, g, r in zip(row[0::4], row[1::4], row[2::4]):
            rows.extend((r, g, b))

    def chunk(tag, payload):
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")
    if not any(channel != rows[1] for channel in rows[1:width * 3 + 1]) and all(
        rows[y * (width * 3 + 1) + 1:(y + 1) * (width * 3 + 1)] ==
        rows[1:width * 3 + 1] for y in range(1, height)
    ):
        raise OSError("Window rendering was blank.")
    if len(png) > 192 * 1024:
        raise ValueError("Fixture screenshot is too large.")
    return png, width, height


def bounded_view_png(image):
    from PIL import Image

    if all(low == high for low, high in image.getextrema()):
        raise OSError("The capture was blank.")
    image.thumbnail((2560, 1440), Image.Resampling.LANCZOS)
    while True:
        with BytesIO() as buffer:
            image.save(buffer, format="PNG")
            if buffer.tell() <= 2 * 1024 * 1024:
                return buffer.getvalue(), *image.size
        image.thumbnail((max(1, image.width * 3 // 4), max(1, image.height * 3 // 4)),
                        Image.Resampling.LANCZOS)


class BitmapHeader(c.Structure):
    _fields_ = [
        ("size", w.DWORD), ("width", w.LONG), ("height", w.LONG), ("planes", w.WORD),
        ("bit_count", w.WORD), ("compression", w.DWORD), ("size_image", w.DWORD),
        ("x_pixels_per_meter", w.LONG), ("y_pixels_per_meter", w.LONG),
        ("colors_used", w.DWORD), ("colors_important", w.DWORD),
    ]


def client_geometry(hwnd):
    bounds = win32gui.GetWindowRect(hwnd)
    x, y = win32gui.ClientToScreen(hwnd, (0, 0))
    _, _, width, height = win32gui.GetClientRect(hwnd)
    left, top, right, bottom = bounds
    crop = x - left, y - top, x - left + width, y - top + height
    return bounds, crop


def composed_client_capture(hwnd):
    from PIL import Image

    bounds, crop = client_geometry(hwnd)
    width, height = bounds[2] - bounds[0], bounds[3] - bounds[1]
    if (not 0 <= crop[0] < crop[2] <= width <= 8192
            or not 0 <= crop[1] < crop[3] <= height <= 8192
            or width * height > 20_000_000):
        raise ValueError("Unsupported window geometry")
    user, gdi = c.WinDLL("user32"), c.WinDLL("gdi32")
    get_dc = native(user, "GetDC", w.HDC, w.HWND)
    release_dc = native(user, "ReleaseDC", c.c_int, w.HWND, w.HDC)
    create_dc = native(gdi, "CreateCompatibleDC", w.HDC, w.HDC)
    delete_dc = native(gdi, "DeleteDC", w.BOOL, w.HDC)
    create_bitmap = native(gdi, "CreateDIBSection", w.HBITMAP, w.HDC, c.POINTER(BitmapHeader),
                           w.UINT, c.POINTER(c.c_void_p), w.HANDLE, w.DWORD)
    select = native(gdi, "SelectObject", w.HANDLE, w.HDC, w.HANDLE)
    delete_bitmap = native(gdi, "DeleteObject", w.BOOL, w.HANDLE)
    render = native(user, "PrintWindow", w.BOOL, w.HWND, w.HDC, w.UINT)
    flush = native(gdi, "GdiFlush", w.BOOL)
    reference = get_dc(hwnd)
    if not reference:
        raise OSError("Window device context unavailable")
    dc = bitmap = previous = None
    try:
        dc = create_dc(reference)
        if not dc:
            raise OSError("Capture device context unavailable")
        # A negative DIB height requests top-down rows, matching screenshot
        # coordinates. Render the entire target, then discard its nonclient area.
        header = BitmapHeader(c.sizeof(BitmapHeader), width, -height, 1, 32)
        pixels = c.c_void_p()
        bitmap = create_bitmap(dc, c.byref(header), 0, c.byref(pixels), None, 0)
        if not bitmap or not pixels:
            raise OSError("Capture bitmap unavailable")
        previous = select(dc, bitmap)
        if not previous or previous == c.c_void_p(-1).value:
            previous = None
            raise OSError("Could not select capture bitmap")
        if not render(hwnd, dc, 2) or not flush():
            raise OSError("Composed window render failed")
        if client_geometry(hwnd) != (bounds, crop):
            raise OSError("Window moved during capture")
        raw = c.string_at(pixels, width * height * 4)
        image = Image.frombytes("RGB", (width, height), raw, "raw", "BGRX", width * 4, 1)
        return bounded_view_png(image.crop(crop))
    finally:
        if previous:
            select(dc, previous)
        if bitmap:
            delete_bitmap(bitmap)
        if dc:
            delete_dc(dc)
        release_dc(hwnd, reference)


def client_screen_rect(geometry):
    bounds, crop = geometry
    return (bounds[0] + crop[0], bounds[1] + crop[1],
            bounds[0] + crop[2], bounds[1] + crop[3])


def popup_geometry(owner, popup, identity, gui, process, con, read_geometry):
    if (not gui.IsWindowVisible(popup) or gui.IsIconic(popup) or gui.GetClassName(popup) == "#32770"
            or not gui.GetWindowLong(popup, con.GWL_STYLE) & con.WS_POPUP
            or process.GetWindowThreadProcessId(popup) != identity
            or gui.GetAncestor(popup, con.GA_ROOTOWNER) != owner):
        return None
    return read_geometry(popup)


def intersection(first, second):
    left, top = max(first[0], second[0]), max(first[1], second[1])
    right, bottom = min(first[2], second[2]), min(first[3], second[3])
    return (left, top, right, bottom) if left < right and top < bottom else None


def projected_box(bounds, rectangle, width, height):
    left, top, right, bottom = bounds
    return ((rectangle[0] - left) * width // (right - left),
            (rectangle[1] - top) * height // (bottom - top),
            (rectangle[2] - left) * width // (right - left),
            (rectangle[3] - top) * height // (bottom - top))


def paste_popup(image, popup, viewport, bounds, overlap):
    from PIL import Image

    dx, dy, dr, db = projected_box(viewport, overlap, *image.size)
    sx, sy, sr, sb = projected_box(bounds, overlap, *popup.size)
    if dr <= dx or db <= dy or sr <= sx or sb <= sy:
        return
    clipped = popup.crop((sx, sy, sr, sb))
    size = (dr - dx, db - dy)
    if clipped.size != size:
        clipped = clipped.resize(size, Image.Resampling.BILINEAR)
    image.paste(clipped, (dx, dy))


def require_interactive():
    if not desktop_state()["interactive"]:
        raise PermissionError("Interactive desktop unavailable")


def capture_bound_window(hwnd, pid):
    """Render the bound window and owned popup surfaces inside the capture subprocess."""
    import win32con as con
    import win32gui as gui
    import win32process as process
    from PIL import Image

    def verify():
        require_interactive()
        if gui.GetForegroundWindow() != hwnd or process.GetWindowThreadProcessId(hwnd)[1] != pid:
            raise PermissionError("Foreground window changed during capture")

    def geometry(popup, identity):
        return popup_geometry(hwnd, popup, identity, gui, process, con, client_geometry)

    with physical_pixels():
        verify()
        try:
            anchor = client_geometry(hwnd)
            original = composed_client_capture(hwnd)
        except (OSError, ValueError, gui.error):
            verify()
            result = screenshot(hwnd, max_width=8192, max_height=8192, fit=True)
            verify()
            return result
        verify()
        if client_geometry(hwnd) != anchor:
            raise OSError("Client area moved during capture")

        identity = process.GetWindowThreadProcessId(hwnd)
        viewport = client_screen_rect(anchor)
        overlays = []
        seen = {hwnd}
        popup = hwnd
        for _ in range(128):
            try:
                popup = gui.GetWindow(popup, con.GW_HWNDPREV)
            except gui.error:
                break
            if not popup or popup in seen:
                break
            seen.add(popup)
            try:
                before = geometry(popup, identity)
                if not before:
                    continue
                bounds = client_screen_rect(before)
                overlap = intersection(viewport, bounds)
                if not overlap:
                    continue
                verify()
                data, _, _ = composed_client_capture(popup)
                if geometry(popup, identity) != before:
                    continue
                pixels = Image.open(BytesIO(data)).convert("RGB")
                if pixels.getbbox():
                    overlays.append((popup, before, pixels, bounds, overlap))
                    if len(overlays) == 4:
                        break
            except PermissionError:
                raise
            except (OSError, ValueError, gui.error):
                continue

        verify()
        if client_geometry(hwnd) != anchor:
            raise OSError("Client area moved during popup capture")
        if not overlays:
            return original
        image = Image.open(BytesIO(original[0])).convert("RGB")
        pasted = False
        for popup, before, pixels, bounds, overlap in overlays:
            try:
                if geometry(popup, identity) == before:
                    paste_popup(image, pixels, viewport, bounds, overlap)
                    pasted = True
            except gui.error:
                continue
        if not pasted:
            return original
        result = bounded_view_png(image)
        verify()
        if client_geometry(hwnd) != anchor:
            raise OSError("Client area moved while composing popup capture")
        return result


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Expected a window handle and process")
    data, width, height = capture_bound_window(*map(int, sys.argv[1:]))
    sys.stdout.buffer.write(f"{width} {height}\n".encode("ascii") + data)
