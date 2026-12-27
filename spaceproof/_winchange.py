"""Read the Windows metadata change time using the same API for paths and open files.

Path.stat() and fstat() can disagree about ctime. Creation time can't detect
an in-place rewrite that preserves size and restores the last-write time.
"""

import ctypes as ct
import msvcrt
from ctypes import wintypes as wt


class _BasicInfo(ct.Structure):
    _fields_ = [
        ("created", ct.c_longlong),
        ("accessed", ct.c_longlong),
        ("written", ct.c_longlong),
        ("changed", ct.c_longlong),
        ("attributes", wt.DWORD),
    ]


_kernel = ct.WinDLL("kernel32", use_last_error=True)
_open = _kernel.CreateFileW
_open.argtypes = (
    wt.LPCWSTR,
    wt.DWORD,
    wt.DWORD,
    wt.LPVOID,
    wt.DWORD,
    wt.DWORD,
    wt.HANDLE,
)
_open.restype = wt.HANDLE
_close = _kernel.CloseHandle
_close.argtypes = (wt.HANDLE,)
_close.restype = wt.BOOL
_info = _kernel.GetFileInformationByHandleEx
_info.argtypes = (wt.HANDLE, ct.c_int, ct.POINTER(_BasicInfo), wt.DWORD)
_info.restype = wt.BOOL

_READ_ATTRIBUTES = 0x80
_SHARE_ALL = 7
_OPEN_EXISTING = 3
_OPEN_REPARSE_POINT = 0x00200000
_INVALID_HANDLE = wt.HANDLE(-1).value


def _stamp(handle):
    record = _BasicInfo()
    if not _info(handle, 0, ct.byref(record), ct.sizeof(record)):  # FileBasicInfo
        code = ct.get_last_error()
        if code in (1, 50, 87):  # Some devices lack this information class.
            return 0
        raise ct.WinError(code)
    return record.changed


def file_stamp(stream):
    return _stamp(msvcrt.get_osfhandle(stream.fileno()))


def path_stamp(path):
    handle = _open(
        str(path),
        _READ_ATTRIBUTES,
        _SHARE_ALL,
        None,
        _OPEN_EXISTING,
        _OPEN_REPARSE_POINT,
        None,
    )
    if handle == _INVALID_HANDLE:
        raise ct.WinError(ct.get_last_error())
    try:
        return _stamp(handle)
    finally:
        _close(handle)
