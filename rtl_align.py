"""Align Right: right-to-left lines start from the right edge of the window.

Sublime has no text alignment at all; every line starts at the left margin.
This pushes each right-to-left line over with an inline phantom -- a piece of
HTML drawn before the line's first character -- whose width is whatever the
window has to spare. A phantom is drawing, not text, so nothing about it can
reach the buffer, the clipboard or the disk.

It acts only where this package is already rendering: a file in the RTL view,
or the mirror of the split view. Elsewhere right-to-left text is still drawn
backwards, and lining it up on the right would only make that harder to read.

Which lines go right is decided on the real text, by each line's paragraph
direction, so an English line with a Hebrew comment at the end stays put.
How far each one goes is measured on screen rather than assumed from a
character count, so letters a font draws wider or narrower than the rest
still end up flush.

This module imports nothing from rtl_inplace or rtl_split. Sublime loads every
module at the package root as a plugin of its own, so importing one from
another would load it twice; the two settings they leave on a view are read
here instead.
"""

import sublime
import sublime_plugin

from .lib.rtl_shaper import paragraph_directions

ALIGN_SETTING = "rtl_align_right"
SETTINGS_FILE = "RTLAssistant.sublime-settings"

# set by rtl_inplace on a rendered view, and the real text it parks there
INPLACE_FLAG = "rtl_inplace"
SHADOW_SETTING = "rtl_shadow"
# set by rtl_split on a mirror; the id of the view it reflects
SOURCE_ID = "rtl_source_id"

PHANTOM_KEY = "rtl_align"

# room left free at the right edge, in character widths, so a line never
# touches the scroll bar and the caret after its last letter stays visible
MARGIN_EMS = 2

# the window can be resized, and the view scrolled, without an event saying
# so; this is how often the alignment checks whether it still fits
POLL_MS = 400

# Above this many lines only the part of the file on screen, and a screen's
# height either side of it, is aligned, so a long file costs no more than a
# short one. Scrolling further brings the rest into line on the next check.
FULL_ALIGN_LINES = 2000

_drawn = {}         # view id -> view, for every view that has phantoms
_last = {}          # view id -> the inputs the phantoms were last built from
_alive = [False]    # cleared on unload, which stops the polling


def setting(view, key, default=None):
    """A view setting wins, so the toggle can act on one view; otherwise the
    package's own settings file, which is where the default is configured."""
    value = view.settings().get(key)
    if value is not None:
        return value
    return sublime.load_settings(SETTINGS_FILE).get(key, default)


def is_enabled(view):
    return bool(setting(view, ALIGN_SETTING, False))


def is_rendered(view):
    settings = view.settings()
    return bool(settings.get(INPLACE_FLAG)) or settings.get(SOURCE_ID) is not None


def logical_text(view):
    """The real text behind what this view shows, or None if there is none."""
    settings = view.settings()
    if settings.get(INPLACE_FLAG):
        return settings.get(SHADOW_SETTING)
    source_id = settings.get(SOURCE_ID)
    if source_id is not None:
        source = sublime.View(source_id)
        if source.is_valid():
            return source.substr(sublime.Region(0, source.size()))
    return None


def _rows(view):
    """One region per line of the buffer, counted the way str.split counts.

    view.lines() leaves out the empty line after a final newline, so it would
    disagree with the real text about how many lines there are in almost
    every file, and nothing would ever be aligned.
    """
    rows = []
    start = 0
    for line in view.substr(sublime.Region(0, view.size())).split('\n'):
        rows.append(sublime.Region(start, start + len(line)))
        start += len(line) + 1
    return rows


def _rows_to_align(view, rows):
    """All rows of a short file; those near the screen in a long one."""
    if len(rows) <= FULL_ALIGN_LINES:
        return range(len(rows))
    visible = view.visible_region()
    first = view.rowcol(visible.begin())[0]
    last = view.rowcol(visible.end())[0]
    height = last - first + 1
    return range(max(0, first - height), min(len(rows), last + height + 1))


def _visible_key(view, rows):
    if len(rows) <= FULL_ALIGN_LINES:
        return None
    visible = view.visible_region()
    return (visible.begin(), visible.end())


def _usable_width(view):
    """How wide a line may be, in pixels, before it wraps or scrolls."""
    width = view.viewport_extent()[0]
    settings = view.settings()
    wrap_width = settings.get("wrap_width") or 0
    if settings.get("word_wrap") not in (False, None) and wrap_width > 0:
        width = min(width, wrap_width * view.em_width())
    return width - MARGIN_EMS * view.em_width()


def padding(view):
    """-> [(point, pixels)]: where each phantom goes and how wide it is.

    Empty when the feature is off, the view is not rendered, or its text and
    the real text it stands for disagree on how many lines there are.
    """
    if not (is_enabled(view) and is_rendered(view)):
        return []
    text = logical_text(view)
    if text is None:
        return []
    logical = text.split('\n')
    rows = _rows(view)
    if len(rows) != len(logical):
        return []                       # mid-render; the next check catches up

    em = view.em_width()
    usable = _usable_width(view)
    wanted = paragraph_directions(logical)
    result = []
    for index in _rows_to_align(view, rows):
        row = rows[index]
        # An empty line is padded too, when its paragraph reads right to
        # left: it has nothing to show, but the caret on it -- after Ctrl+A,
        # or after Enter -- belongs at the right edge with the text around
        # it, not stranded at the left.
        if not wanted[index]:
            continue
        start_x, start_y = view.text_to_layout(row.a)
        end_x, end_y = view.text_to_layout(row.b)
        if end_y != start_y:
            continue                    # already wrapped: nothing to spare
        # The phantom holds a no-break space, which takes one character
        # width of its own; an empty span with padding is drawn zero wide.
        pad = int(usable - (end_x - start_x) - em)
        if pad > 0:
            result.append((row.a, pad))
    return result


def _html(pad):
    return ('<body style="margin: 0; padding: 0">'
            '<span style="padding-left: {}px">&nbsp;</span></body>').format(pad)


def clear(view):
    if _drawn.pop(view.id(), None) is not None:
        view.erase_phantoms(PHANTOM_KEY)
    _last.pop(view.id(), None)


def refresh(view, force=False):
    if not view.is_valid():
        return
    if not (is_enabled(view) and is_rendered(view)):
        if view.id() in _drawn:
            clear(view)
        return
    rows = _rows(view)
    key = (view.change_count(), view.viewport_extent()[0], view.em_width(),
           _visible_key(view, rows),
           view.settings().get("word_wrap"), view.settings().get("wrap_width"))
    if not force and _last.get(view.id()) == key:
        return
    _last[view.id()] = key

    # Erased and drawn afresh every time, not diffed with a PhantomSet. The
    # RTL view rewrites its whole buffer on every keystroke, which leaves the
    # old phantoms anchored wherever that rewrite collapsed them; a PhantomSet
    # then takes some of those for new ones that are already drawn, and the
    # line they belong to loses its padding.
    view.erase_phantoms(PHANTOM_KEY)
    for point, pad in padding(view):
        view.add_phantom(PHANTOM_KEY, sublime.Region(point), _html(pad),
                         sublime.LAYOUT_INLINE)
    _drawn[view.id()] = view


def _poll():
    if not _alive[0]:
        return
    try:
        for window in sublime.windows():
            for group in range(window.num_groups()):
                view = window.active_view_in_group(group)
                if view is not None:
                    refresh(view)
    finally:
        sublime.set_timeout(_poll, POLL_MS)


def plugin_loaded():
    _alive[0] = True
    sublime.set_timeout(_poll, POLL_MS)


def plugin_unloaded():
    _alive[0] = False
    for view in _drawn.values():
        if view.is_valid():
            view.erase_phantoms(PHANTOM_KEY)
    _drawn.clear()
    _last.clear()


class RtlAlignRightToggleCommand(sublime_plugin.TextCommand):
    """Align right-to-left lines to the right in this view, or stop."""

    def run(self, edit):
        self.view.settings().set(ALIGN_SETTING, not is_enabled(self.view))
        refresh(self.view, force=True)

    def is_checked(self):
        return is_enabled(self.view)


class RtlAlignListener(sublime_plugin.EventListener):

    def on_activated(self, view):
        refresh(view)

    def on_modified(self, view):
        # After the rendering modules have reacted to the same edit: they
        # rewrite the buffer from a zero timeout, and the phantoms are
        # measured against what they write.
        sublime.set_timeout(lambda: refresh(view), 1)

    def on_close(self, view):
        _drawn.pop(view.id(), None)
        _last.pop(view.id(), None)
