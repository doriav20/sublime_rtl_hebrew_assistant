"""Give a view with Hebrew in it a font that has Hebrew letters.

The choosing is in lib/hebrew_font.py; this module watches views and applies
it. The font is set on the one view, never in the user's preferences, and is
taken off again when the view no longer has Hebrew in it or the setting is
turned off -- so every other file keeps the font the user picked.

On Windows the same view is also drawn with GDI rather than DirectWrite.
DirectWrite draws each run of Hebrew letters one cell to the right of the
cells Sublime places them in, so the caret and the selection come out one
letter off from the text they belong to; GDI draws them in their cells.

Like rtl_align, this imports nothing from the package's other plugin
modules, which Sublime would then load twice.
"""

import glob
import os
import subprocess

import sublime
import sublime_plugin

from .lib.hebrew_font import (choose, family_in, has_hebrew,
                              windows_families)

FONT_SETTING = "rtl_hebrew_font"
SETTINGS_FILE = "RTLAssistant.sublime-settings"

# on a view whose font this module set, the font it set
APPLIED = "rtl_hebrew_font_applied"

GDI_SETTING = "rtl_hebrew_gdi"
# on a view whose font_options this module set
GDI_APPLIED = "rtl_hebrew_gdi_applied"

CHECK_DELAY_MS = 500
SCAN_LIMIT = 65536

_pending = {}       # view id -> latest scheduled check
_families = []      # installed families, found once per session


def setting(view, key, default=None):
    value = view.settings().get(key)
    if value is not None:
        return value
    return sublime.load_settings(SETTINGS_FILE).get(key, default)


# --------------------------------------------------------------------------
# which fonts are installed
# --------------------------------------------------------------------------

def _windows_families():
    import winreg
    names = []
    key_path = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            key = winreg.OpenKey(root, key_path)
        except OSError:
            continue
        with key:
            index = 0
            while True:
                try:
                    names.append(winreg.EnumValue(key, index)[0])
                except OSError:
                    break
                index += 1
    return windows_families(names)


def _osx_families():
    folders = ("/System/Library/Fonts", "/System/Library/Fonts/Supplemental",
               "/Library/Fonts", os.path.expanduser("~/Library/Fonts"))
    families = set()
    for folder in folders:
        for path in glob.glob(os.path.join(folder, "*.tt[fc]")) + \
                glob.glob(os.path.join(folder, "*.otf")):
            families.add(os.path.splitext(os.path.basename(path))[0].lower())
    return families


def _linux_families():
    try:
        out = subprocess.check_output(["fc-list", ":", "family"],
                                      universal_newlines=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return set()
    families = set()
    for line in out.splitlines():
        for name in line.split(","):
            families.add(" ".join(name.split()).lower())
    return families


def installed_families():
    if not _families:
        finder = {"windows": _windows_families, "osx": _osx_families,
                  "linux": _linux_families}.get(sublime.platform())
        try:
            _families.append(finder() if finder else set())
        except Exception:               # never let a font lookup break editing
            _families.append(set())
    return _families[0]


def is_installed(family):
    return family_in(family, installed_families())


# --------------------------------------------------------------------------
# applying it to a view
# --------------------------------------------------------------------------

def restore(view):
    """Take off what this module set, and only that."""
    if view.settings().get(APPLIED) is not None:
        view.settings().erase("font_face")
        view.settings().erase(APPLIED)
    restore_gdi(view)


def restore_gdi(view):
    if view.settings().get(GDI_APPLIED):
        view.settings().erase("font_options")
        view.settings().erase(GDI_APPLIED)


def wants_gdi(view):
    return sublime.platform() == "windows" and bool(
        setting(view, GDI_SETTING, True))


def apply_gdi(view):
    """Add "gdi" to the view's font options, keeping the user's others."""
    if view.settings().get(GDI_APPLIED):
        return
    options = view.settings().get("font_options") or []
    if "gdi" in options:
        return                          # the user draws with GDI already
    view.settings().set("font_options", list(options) + ["gdi"])
    view.settings().set(GDI_APPLIED, True)


def target_font(view):
    """The font this view should be given, or None to leave it as it is."""
    mode = setting(view, FONT_SETTING, "auto")
    if not mode:
        return None
    if mode != "auto":
        return mode                     # a font the user named outright
    applied = view.settings().get(APPLIED)
    if applied is not None:
        return applied                  # already chosen for this view
    return choose(view.settings().get("font_face"), sublime.platform(),
                  is_installed)


def check(view):
    if not view.is_valid() or view.settings().get("is_widget"):
        return
    head = view.substr(sublime.Region(0, min(view.size(), SCAN_LIMIT)))
    hebrew = has_hebrew(head)
    if hebrew and wants_gdi(view):
        apply_gdi(view)
    else:
        restore_gdi(view)
    font = target_font(view) if hebrew else None
    if font is None:
        if view.settings().get(APPLIED) is not None:
            view.settings().erase("font_face")
            view.settings().erase(APPLIED)
        return
    if view.settings().get(APPLIED) == font:
        return
    if view.settings().get(APPLIED) is None and \
            view.settings().get("font_face") == font:
        return                          # the user's own font is already this
    view.settings().set("font_face", font)
    view.settings().set(APPLIED, font)


def _schedule(view):
    """Check after a pause in typing, not on every keystroke."""
    view_id = view.id()
    serial = _pending.get(view_id, 0) + 1
    _pending[view_id] = serial

    def run():
        if _pending.get(view_id) == serial:
            _pending.pop(view_id, None)
            check(view)

    sublime.set_timeout(run, CHECK_DELAY_MS)


def _all_views():
    for window in sublime.windows():
        for view in window.views():
            yield view


def plugin_loaded():
    for view in _all_views():
        check(view)


def plugin_unloaded():
    for view in _all_views():
        restore(view)


class RtlHebrewFontListener(sublime_plugin.EventListener):

    def on_load(self, view):
        check(view)

    def on_activated(self, view):
        check(view)

    def on_modified(self, view):
        _schedule(view)

    def on_close(self, view):
        _pending.pop(view.id(), None)
