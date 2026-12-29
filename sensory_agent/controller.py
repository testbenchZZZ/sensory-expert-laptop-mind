from __future__ import annotations

import ctypes
import threading

import pyautogui
from pynput import keyboard

from .safety import read_state, validate_action


user32 = ctypes.windll.user32
psapi = ctypes.windll.psapi
kernel32 = ctypes.windll.kernel32


def foreground_process_name() -> str:
    hwnd = user32.GetForegroundWindow()
    pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    process = ctypes.c_void_p(kernel32.OpenProcess(0x0400 | 0x0010, False, pid.value))
    if not process:
        return ""
    executable = ctypes.create_string_buffer(260)
    psapi.GetModuleBaseNameA(process, None, executable, len(executable))
    kernel32.CloseHandle(process)
    return executable.value.decode("utf-8", errors="replace")


class BoundedController:
    def __init__(self) -> None:
        self.stopped = threading.Event()
        self._hotkey = keyboard.GlobalHotKeys(
            {"<ctrl>+<shift>+<esc>": self._stop}
        )

    def _stop(self) -> None:
        self.stopped.set()

    def start(self) -> None:
        self._hotkey.start()

    def stop(self) -> None:
        self._hotkey.stop()

    def click(self, x: int, y: int) -> None:
        if self.stopped.is_set():
            raise RuntimeError("Stop switch activated")
        state = read_state()
        validate_action(x, y, pyautogui.size().width, pyautogui.size().height, foreground_process_name(), state)
        pyautogui.click(x, y)
