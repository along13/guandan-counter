"""Windows 全局快捷键（基于 Win32 RegisterHotKey，不需要额外依赖）。

使用 Alt + 点数键（如 Alt+3~9、Alt+J/Q/K/A/2、Alt+X/D/S）避免抢占平时打字按键；
按住 Shift 再加 1（Alt+Shift+...）。Alt+Z 撤销，Alt+C 收起/展开，Alt+R 识别手牌。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
from typing import Callable

from PySide6.QtCore import QAbstractNativeEventFilter

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000

_user32 = ctypes.windll.user32


class _HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, on_id: Callable[[int], None]) -> None:
        super().__init__()
        self._on_id = on_id

    def nativeEventFilter(self, eventType, message):
        if bytes(eventType) == b"windows_generic_MSG":
            msg = ctypes.wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY:
                self._on_id(int(msg.wParam))
                return True, 0
        return False, 0


class GlobalHotkeys:
    """管理一批 Win32 全局快捷键。"""

    def __init__(self, app) -> None:
        self._app = app
        self._callbacks: dict[int, Callable[[], None]] = {}
        self._next_id = 100
        self._filter = _HotkeyFilter(self._dispatch)
        self._installed = False

    def register(self, mods: int, vk: int, cb: Callable[[], None]) -> bool:
        if not self._installed:
            self._app.installNativeEventFilter(self._filter)
            self._installed = True
        hid = self._next_id
        self._next_id += 1
        if _user32.RegisterHotKey(None, hid, mods | MOD_NOREPEAT, vk):
            self._callbacks[hid] = cb
            return True
        return False

    def clear(self) -> None:
        for hid in list(self._callbacks):
            _user32.UnregisterHotKey(None, hid)
        self._callbacks.clear()
        if self._installed:
            self._app.removeNativeEventFilter(self._filter)
            self._installed = False

    def _dispatch(self, hid: int) -> None:
        cb = self._callbacks.get(hid)
        if cb is not None:
            cb()
