"""Read file change times and check for shared disks on local Windows volumes.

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


class _Extent(ct.Structure):
    _fields_ = [
        ("disk", wt.DWORD),
        ("offset", ct.c_longlong),
        ("length", ct.c_longlong),
    ]


class _Extents(ct.Structure):
    # A large or unsupported mapping is unknown, never evidence of disjoint disks.
    _fields_ = [("count", wt.DWORD), ("items", _Extent * 32)]


_volume_path = _kernel.GetVolumePathNameW
_volume_name = _kernel.GetVolumeNameForVolumeMountPointW
for _lookup in (_volume_path, _volume_name):
    _lookup.argtypes = (wt.LPCWSTR, wt.LPWSTR, wt.DWORD)
    _lookup.restype = wt.BOOL
_drive_type = _kernel.GetDriveTypeW
_drive_type.argtypes = (wt.LPCWSTR,)
_drive_type.restype = wt.UINT
_ioctl = _kernel.DeviceIoControl
_ioctl.argtypes = (
    wt.HANDLE,
    wt.DWORD,
    wt.LPVOID,
    wt.DWORD,
    wt.LPVOID,
    wt.DWORD,
    ct.POINTER(wt.DWORD),
    wt.LPVOID,
)
_ioctl.restype = wt.BOOL
_VOLUME_DISK_EXTENTS = 0x00560000  # IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS


def _disk_numbers(path):
    if str(path).startswith("\\\\"):
        return set()
    root = ct.create_unicode_buffer(512)
    volume = ct.create_unicode_buffer(64)
    if not _volume_path(str(path), root, len(root)):
        return set()
    if _drive_type(root.value) not in (2, 3):  # removable or fixed
        return set()
    if not _volume_name(root.value, volume, len(volume)):
        return set()
    # Zero desired access. Ask only for the mapping of the OS-resolved volume.
    handle = _open(volume.value.rstrip("\\"), 0, 3, None, _OPEN_EXISTING, 0, None)
    if handle == _INVALID_HANDLE:
        return set()
    try:
        data = _Extents()
        size = wt.DWORD()
        ok = _ioctl(
            handle,
            _VOLUME_DISK_EXTENTS,
            None,
            0,
            ct.byref(data),
            ct.sizeof(data),
            ct.byref(size),
            None,
        )
        if not ok or not 0 < data.count <= len(data.items):
            return set()
        if size.value < _Extents.items.offset + data.count * ct.sizeof(_Extent):
            return set()
        numbers = {item.disk for item in data.items[: data.count]}
        return set() if 0xFFFFFFFF in numbers else numbers
    finally:
        _close(handle)


def shared_disks(source, destination):
    """Report an intersection only. Disjoint disk numbers do not prove independence."""
    try:
        first, second = _disk_numbers(source), _disk_numbers(destination)
    except OSError:
        return None
    if not first or not second:
        return None
    return sorted(first & second)
