"""Read actual WM state and activate only isolated test-owned X11/XWayland windows."""

import ctypes
import os


class _X11:
    def __enter__(self):
        self.lib = lib = ctypes.CDLL("libX11.so.6")
        lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
        lib.XOpenDisplay.restype = ctypes.c_void_p
        lib.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        lib.XDefaultRootWindow.restype = ctypes.c_ulong
        lib.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        lib.XInternAtom.restype = ctypes.c_ulong
        lib.XGetWindowProperty.argtypes = [
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.c_ulong,
            ctypes.c_long,
            ctypes.c_long,
            ctypes.c_int,
            ctypes.c_ulong,
            ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.POINTER(ctypes.c_ubyte)),
        ]
        lib.XFree.argtypes = [ctypes.c_void_p]
        lib.XSendEvent.argtypes = [
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.c_int,
            ctypes.c_long,
            ctypes.c_void_p,
        ]
        lib.XFlush.argtypes = [ctypes.c_void_p]
        lib.XCloseDisplay.argtypes = [ctypes.c_void_p]
        lib.XSetErrorHandler.argtypes = [ctypes.c_void_p]
        lib.XSetErrorHandler.restype = ctypes.c_void_p
        self.display = lib.XOpenDisplay(None)
        if not self.display:
            raise RuntimeError("An X11/XWayland display is required for native WM validation.")
        self.ignore_error = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(lambda *_: 0)
        self.previous = lib.XSetErrorHandler(self.ignore_error)
        self.root = lib.XDefaultRootWindow(self.display)
        return self

    def __exit__(self, *_):
        self.lib.XSetErrorHandler(self.previous)
        self.lib.XCloseDisplay(self.display)

    def atom(self, name):
        return self.lib.XInternAtom(self.display, name.encode(), 0)

    def property(self, window, name):
        kind, count, remaining = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_ulong()
        format_ = ctypes.c_int()
        data = ctypes.POINTER(ctypes.c_ubyte)()
        status = self.lib.XGetWindowProperty(
            self.display,
            window,
            self.atom(name),
            0,
            4096,
            0,
            0,
            ctypes.byref(kind),
            ctypes.byref(format_),
            ctypes.byref(count),
            ctypes.byref(remaining),
            ctypes.byref(data),
        )
        try:
            if status or not data:
                return []
            if format_.value == 32:
                words = ctypes.cast(data, ctypes.POINTER(ctypes.c_ulong))
                return [words[i] for i in range(count.value)]
            return ctypes.string_at(data, count.value)
        finally:
            if data:
                self.lib.XFree(data)

    def owned(self, process_group, title):
        windows = []
        for window in self.property(self.root, "_NET_CLIENT_LIST_STACKING"):
            owners = self.property(window, "_NET_WM_PID")
            if not owners:
                continue
            try:
                if os.getpgid(owners[0]) != process_group:
                    continue
            except ProcessLookupError:
                continue
            if self.property(window, "_NET_WM_NAME") == title.encode():
                windows.append(window)
        return windows

    def activate(self, window):
        class Data(ctypes.Union):
            _fields_ = [("l", ctypes.c_long * 5)]

        class ClientMessage(ctypes.Structure):
            _fields_ = [
                ("type", ctypes.c_int),
                ("serial", ctypes.c_ulong),
                ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p),
                ("window", ctypes.c_ulong),
                ("message_type", ctypes.c_ulong),
                ("format", ctypes.c_int),
                ("data", Data),
            ]

        class Event(ctypes.Union):
            _fields_ = [("client", ClientMessage), ("padding", ctypes.c_long * 24)]

        event = Event()
        event.client.type = 33
        event.client.window = window
        event.client.message_type = self.atom("_NET_ACTIVE_WINDOW")
        event.client.format = 32
        event.client.data.l[0] = 2  # Explicit pager-style activation, never used by the product.
        self.lib.XSendEvent(self.display, self.root, 0, (1 << 19) | (1 << 20), ctypes.byref(event))
        self.lib.XFlush(self.display)


def owned_windows(process_group: int, title: str) -> list[int]:
    with _X11() as desktop:
        return desktop.owned(process_group, title)


def activate_window(process_group: int, window: int, title: str) -> None:
    with _X11() as desktop:
        if window not in desktop.owned(process_group, title):
            raise RuntimeError("Activation is restricted to the isolated test's matching windows.")
        desktop.activate(window)


def window_state(window: int) -> dict:
    with _X11() as desktop:
        states = desktop.property(window, "_NET_WM_STATE")
        return {
            "above": desktop.atom("_NET_WM_STATE_ABOVE") in states,
            "focused": window in desktop.property(desktop.root, "_NET_ACTIVE_WINDOW"),
        }
