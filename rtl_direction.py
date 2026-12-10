"""Set a file's direction: Ctrl+Right Shift for RTL, Ctrl+Left Shift for LTR.

The command, rtl_direction, works anywhere: right to left turns the RTL
view on and lines the text up on the right; left to right puts the file
back. On Windows the two chords that Windows edit boxes use for the same
thing run it too. Sublime's key bindings cannot tell the left Shift from
the right one, nor bind modifiers on their own, so a thread samples the key
states every few milliseconds, only acting while a Sublime window is in
front; lib/direction_keys.py decides when a chord was pressed.

Like rtl_align, this imports nothing from the package's other plugin
modules, which Sublime would then load twice: it drives them through their
commands and the view settings they keep.
"""

import os
import threading

import sublime
import sublime_plugin

from .lib.direction_keys import LTR, RTL, ChordWatcher

KEYS_SETTING = "rtl_direction_keys"
SETTINGS_FILE = "RTLAssistant.sublime-settings"

INPLACE_FLAG = "rtl_inplace"            # set by rtl_inplace on a rendered view
SOURCE_ID = "rtl_source_id"             # set by rtl_split on a mirror view
ALIGN_SETTING = "rtl_align_right"

POLL_SECONDS = 0.025

VK_SHIFT, VK_CONTROL, VK_MENU = 0x10, 0x11, 0x12
VK_LSHIFT, VK_RSHIFT = 0xA0, 0xA1
_MODIFIERS = {VK_SHIFT, VK_CONTROL, VK_MENU, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4,
              0xA5, 0x5B, 0x5C}
# every other key, mouse buttons included (a Ctrl+Shift+click is no chord)
_OTHER_KEYS = [vk for vk in range(0x01, 0xFF)
               if vk not in _MODIFIERS and vk not in (0x07, 0xFF)]


def aligned(view):
    value = view.settings().get(ALIGN_SETTING)
    if value is None:
        value = sublime.load_settings(SETTINGS_FILE).get(ALIGN_SETTING, False)
    return bool(value)


def keys_enabled():
    return bool(sublime.load_settings(SETTINGS_FILE).get(KEYS_SETTING, True))


# --------------------------------------------------------------------------
# what the chords do
# --------------------------------------------------------------------------

def set_direction(view, direction):
    """Make the view read right to left, or put it back to left to right."""
    settings = view.settings()
    rendered = bool(settings.get(INPLACE_FLAG))
    if direction == RTL:
        if not rendered and settings.get(SOURCE_ID) is None:
            view.run_command("rtl_toggle")
        if not aligned(view):
            view.run_command("rtl_align_right_toggle")
    else:
        if aligned(view):
            view.run_command("rtl_align_right_toggle")
        if rendered:
            view.run_command("rtl_toggle")


class RtlDirectionCommand(sublime_plugin.TextCommand):
    """direction: "rtl" or "ltr"."""

    def run(self, edit, direction=RTL):
        set_direction(self.view, direction)


def _on_chord(direction):
    window = sublime.active_window()
    view = window.active_view() if window is not None else None
    if view is not None and not view.settings().get("is_widget"):
        view.run_command("rtl_direction", {"direction": direction})


# --------------------------------------------------------------------------
# watching the keyboard (Windows only)
# --------------------------------------------------------------------------

class _KeyWatch(threading.Thread):

    def __init__(self):
        threading.Thread.__init__(self, name="RTLAssistant direction keys")
        self.daemon = True
        self.stop = threading.Event()
        import ctypes
        from ctypes import wintypes
        self.user32 = ctypes.windll.user32
        self.user32.GetAsyncKeyState.restype = ctypes.c_short
        self.user32.GetForegroundWindow.restype = wintypes.HWND
        self.ctypes = ctypes
        self.wintypes = wintypes
        # The plugin host is a child of the editor, so a window of the
        # editor is one whose process is this one's parent.
        self.editor_pid = os.getppid()

    def _down(self, vk):
        return self.user32.GetAsyncKeyState(vk) & 0x8000 != 0

    def _editor_in_front(self):
        hwnd = self.user32.GetForegroundWindow()
        if not hwnd:
            return False
        pid = self.wintypes.DWORD()
        self.user32.GetWindowThreadProcessId(hwnd, self.ctypes.byref(pid))
        return pid.value == self.editor_pid

    def _sample(self):
        down = set()
        if self._down(VK_CONTROL):
            down.add("ctrl")
        if self._down(VK_LSHIFT):
            down.add("lshift")
        if self._down(VK_RSHIFT):
            down.add("rshift")
        if self._down(VK_MENU):
            down.add("alt")
        # the other keys only matter while a chord could be forming
        if down and any(self._down(vk) for vk in _OTHER_KEYS):
            down.add("other")
        return down

    def run(self):
        watcher = ChordWatcher()
        while not self.stop.wait(POLL_SECONDS):
            try:
                fired = watcher.step(self._sample())
                if fired and self._editor_in_front() and keys_enabled():
                    sublime.set_timeout(lambda d=fired: _on_chord(d), 0)
            except Exception:           # never let the watcher die noisily
                pass


_watch = []


def plugin_loaded():
    if sublime.platform() != "windows":
        return
    try:
        watch = _KeyWatch()
    except Exception:
        return
    watch.start()
    _watch.append(watch)


def plugin_unloaded():
    while _watch:
        _watch.pop().stop.set()
