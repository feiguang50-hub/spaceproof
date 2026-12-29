"""Folder drops and file selection in Windows Explorer."""

import ctypes as c
from ctypes import wintypes as w

WM_DROPFILES = 0x0233
WM_NCDESTROY = 0x0082
Proc = c.WINFUNCTYPE(
    c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM, c.c_size_t, c.c_size_t
)

controls = c.WinDLL("comctl32")
shell = c.WinDLL("shell32")
controls.SetWindowSubclass.argtypes = w.HWND, Proc, c.c_size_t, c.c_size_t
controls.RemoveWindowSubclass.argtypes = w.HWND, Proc, c.c_size_t
controls.DefSubclassProc.argtypes = w.HWND, w.UINT, w.WPARAM, w.LPARAM
controls.DefSubclassProc.restype = c.c_ssize_t
shell.DragAcceptFiles.argtypes = w.HWND, w.BOOL
shell.DragAcceptFiles.restype = None
shell.DragQueryFileW.argtypes = w.HANDLE, w.UINT, w.LPWSTR, w.UINT
shell.DragQueryFileW.restype = w.UINT
shell.DragQueryPoint.argtypes = w.HANDLE, c.POINTER(w.POINT)
shell.DragFinish.argtypes = (w.HANDLE,)
shell.DragFinish.restype = None


def _read(drop):
    point = w.POINT()
    y = point.y if shell.DragQueryPoint(drop, c.byref(point)) else None
    count = shell.DragQueryFileW(drop, 0xFFFFFFFF, None, 0)
    names = []
    if 0 < count <= 2:
        for i in range(count):
            length = shell.DragQueryFileW(drop, i, None, 0)
            if not 0 < length <= 32767:
                return [], y
            name = c.create_unicode_buffer(length + 1)
            if shell.DragQueryFileW(drop, i, name, length + 1) != length:
                return [], y
            names.append(name.value)
    return names, y


def enable(root, active):
    shell.DragAcceptFiles(int(root.wm_frame(), 0), active)


def install(root, receive):
    """Keep the callback alive until the outer HWND is destroyed."""
    root.update_idletasks()
    handle = int(root.wm_frame(), 0)
    if not handle:
        return False
    if getattr(root, "_folder_drop", None):
        root._folder_receive = receive
        return True

    @Proc
    def dispatch(hwnd, message, wp, lp, ident, data):
        if message == WM_DROPFILES:
            try:
                paths, y = _read(wp)
            finally:
                shell.DragFinish(wp)
            # Let Explorer finish the drop before changing the Tk layout.
            root.after_idle(root._folder_receive, paths, y)
            return 0
        if message == WM_NCDESTROY:
            controls.RemoveWindowSubclass(hwnd, dispatch, ident)
            root._folder_drop = root._folder_receive = None
        return controls.DefSubclassProc(hwnd, message, wp, lp)

    if not controls.SetWindowSubclass(handle, dispatch, 1, 0):
        return False
    root._folder_drop, root._folder_receive = dispatch, receive
    shell.DragAcceptFiles(handle, True)
    return True


def reveal(path):
    """Select a single absolute item in Explorer, without opening the item."""
    ole = c.WinDLL("ole32")
    ole.CoInitialize.argtypes = [c.c_void_p]
    ole.CoUninitialize.restype = None
    ole.CoTaskMemFree.argtypes = [c.c_void_p]
    ole.CoTaskMemFree.restype = None
    shell.ILCreateFromPathW.argtypes = [w.LPCWSTR]
    shell.ILCreateFromPathW.restype = c.c_void_p
    shell.SHOpenFolderAndSelectItems.argtypes = c.c_void_p, w.UINT, c.c_void_p, w.DWORD
    if ole.CoInitialize(None) < 0:
        raise OSError("Explorer could not be initialized.")
    try:
        item = shell.ILCreateFromPathW(str(path))
        if not item:
            raise OSError("This item could not be located.")
        try:
            if shell.SHOpenFolderAndSelectItems(item, 0, None, 0) < 0:
                raise OSError("Explorer could not select this item.")
        finally:
            ole.CoTaskMemFree(item)
    finally:
        ole.CoUninitialize()
