"""Native Windows activation for an already authorized AppUserModelID."""
from contextlib import contextmanager
import ctypes as c
from ctypes import wintypes as w
from uuid import UUID

CLS = UUID("45ba127d-10a8-46ea-8ab7-56ea9078943c")
INTERFACE = UUID("2e941141-7f97-4756-ba1d-9decde894a3d")
HRESULT = c.c_int32


def _com_result(result):
    if result < 0:
        raise OSError(f"application_activation_hresult_{result & 0xffffffff:08x}")


@contextmanager
def activation_manager():
    ole = c.WinDLL("ole32")
    ole.CoInitializeEx.argtypes = [c.c_void_p, w.DWORD]
    ole.CoInitializeEx.restype = HRESULT
    ole.CoUninitialize.argtypes = []
    ole.CoUninitialize.restype = None
    ole.CoCreateInstance.argtypes = [c.c_void_p, c.c_void_p, w.DWORD, c.c_void_p, c.POINTER(c.c_void_p)]
    ole.CoCreateInstance.restype = HRESULT
    manager = c.c_void_p()
    result = ole.CoInitializeEx(None, 2)
    initialized = result >= 0
    if not initialized and result & 0xffffffff != 0x80010106:
        _com_result(result)
    try:
        cls = (c.c_ubyte * 16).from_buffer_copy(CLS.bytes_le)
        interface = (c.c_ubyte * 16).from_buffer_copy(INTERFACE.bytes_le)
        _com_result(ole.CoCreateInstance(c.byref(cls), None, 4, c.byref(interface), c.byref(manager)))
        vtable = c.cast(manager, c.POINTER(c.POINTER(c.c_void_p)))[0]
        release = c.WINFUNCTYPE(w.ULONG, c.c_void_p)(vtable[2])
        try:
            yield manager, vtable
        finally:
            release(manager)
    finally:
        if initialized:
            ole.CoUninitialize()


def activate(aumid):
    with activation_manager() as (manager, vtable):
        call = c.WINFUNCTYPE(HRESULT, c.c_void_p, w.LPCWSTR, w.LPCWSTR, w.DWORD,
                             c.POINTER(w.DWORD))(vtable[3])
        pid = w.DWORD()
        _com_result(call(manager, aumid, None, 2, c.byref(pid)))
        if not pid.value:
            raise OSError("application_activation_pid_unavailable")
        return pid.value
