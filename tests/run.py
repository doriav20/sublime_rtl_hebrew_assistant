"""Tests for RTL Assistant.

    python3 tests/run.py

Runs outside Sublime. The shaping module is plain Python; the editor-facing
modules are imported against a stub of the Sublime API, and the in-place
editing mode is driven through a fake view.
"""

import importlib
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
PKG_DIR = os.path.dirname(HERE)
PKG_NAME = os.path.basename(PKG_DIR)
sys.path.insert(0, os.path.dirname(PKG_DIR))


# --------------------------------------------------------------------------
# enough of the Sublime API to import the editor-facing modules
# --------------------------------------------------------------------------

class Region(object):
    def __init__(self, a, b=None):
        self.a = a
        self.b = a if b is None else b

    def empty(self):
        return self.a == self.b

    def begin(self):
        return min(self.a, self.b)

    def end(self):
        return max(self.a, self.b)


class Phantom(object):
    def __init__(self, region, content, layout):
        self.region = region
        self.content = content
        self.layout = layout


_sublime = types.ModuleType("sublime")
_sublime.Region = Region
_sublime.Phantom = Phantom
_sublime.LAYOUT_INLINE = 1
_sublime.platform = lambda: "windows"
_views_by_id = {}
_sublime.View = lambda view_id: _views_by_id[view_id]
_sublime.set_timeout = lambda fn, ms=0: fn()
_sublime.windows = lambda: []
_sublime.load_settings = lambda name: {}
_clipboard = [""]
_sublime.set_clipboard = lambda text: _clipboard.__setitem__(0, text)
_sublime.get_clipboard = lambda: _clipboard[0]
_sublime.CLASS_WORD_START = 1
_sublime.CLASS_WORD_END = 2
_sublime.CLASS_PUNCTUATION_START = 4
_sublime.CLASS_PUNCTUATION_END = 8
_sublime.CLASS_LINE_START = 64
_sublime.CLASS_LINE_END = 128
sys.modules["sublime"] = _sublime

_plugin = types.ModuleType("sublime_plugin")


class _Base(object):
    def __init__(self, view=None):
        self.view = view

    def is_visible(self):
        return True


_plugin.TextCommand = _Base
_plugin.WindowCommand = _Base
_plugin.EventListener = _Base
sys.modules["sublime_plugin"] = _plugin

shaper = importlib.import_module(PKG_NAME + ".lib.rtl_shaper")
inplace = importlib.import_module(PKG_NAME + ".rtl_inplace")
align = importlib.import_module(PKG_NAME + ".rtl_align")
font = importlib.import_module(PKG_NAME + ".rtl_font")
hfont = importlib.import_module(PKG_NAME + ".lib.hebrew_font")
split = importlib.import_module(PKG_NAME + ".rtl_split")
dkeys = importlib.import_module(PKG_NAME + ".lib.direction_keys")
direction = importlib.import_module(PKG_NAME + ".rtl_direction")


# --------------------------------------------------------------------------
# harness
# --------------------------------------------------------------------------

_failures = []
_count = [0]


def check(label, got, want):
    _count[0] += 1
    if got != want:
        _failures.append((label, got, want))
        print("   FAIL %-46s %r  want %r" % (label, got, want))
    else:
        print("   ok   %-46s %r" % (label, got))


def section(title):
    print("\n=== %s ===" % title)


def cps(text):
    return " ".join("%04X" % ord(ch) for ch in text)


def diff(old, new):
    limit = min(len(old), len(new))
    prefix = 0
    while prefix < limit and old[prefix] == new[prefix]:
        prefix += 1
    suffix = 0
    while suffix < limit - prefix and old[-1 - suffix] == new[-1 - suffix]:
        suffix += 1
    return prefix, old[prefix:len(old) - suffix], new[prefix:len(new) - suffix]


class Editor(object):
    """The buffer as the plugin models it: real text plus a caret."""

    def __init__(self, text=""):
        self.text = text
        self.caret = len(text)

    def visual(self):
        return shaper.to_visual_text(self.text)

    def anchor(self):
        return shaper.buffer_visual_caret(self.text, self.caret), self.caret

    def type(self, typed):
        at_visual, at_logical = self.anchor()
        old = self.visual()
        new = old[:at_visual] + typed + old[at_visual:]
        grew = len(new) - len(old)
        exact = (grew > 0
                 and new[:at_visual] == old[:at_visual]
                 and new[at_visual + grew:] == old[at_visual:])
        if exact:                       # plain typing at the caret
            logical = shaper.to_logical(new[at_visual:at_visual + grew])
            self.text = (self.text[:at_logical] + logical
                         + self.text[at_logical:])
            self.caret = at_logical + len(logical)
            return
        prefix, removed, inserted = diff(old, new)
        text, caret = shaper.apply_visual_buffer_edit(
            self.text, old, prefix, removed, inserted)
        self.text, self.caret = text, caret

    def backspace(self):
        if self.caret > 0:
            self.text = self.text[:self.caret - 1] + self.text[self.caret:]
            self.caret -= 1


# --------------------------------------------------------------------------
# 1. shaping
# --------------------------------------------------------------------------

section("contextual shaping")
for text, want in [
    ("سلام", "FEE1 FEFC FEB3"),              # lam-alef ligature
    ("ایران", "FEE5 FE8D FEAE FBFE FE8D"),
    ("می‌رود", "FEA9 FEED FEAD FBFD FEE3"),  # ZWNJ breaks the join
    ("کتاب", "FE8F FE8E FE98 FB90"),
    ("گلبرگ", "FB92 FEAE FE92 FEE0 FB94"),
    ("الله", "FEEA FEE0 FEDF FE8D"),
    ("مُحَمَّد", "FEAA FEE4 064E 0651 FEA4 064E FEE3 064F"),  # marks stay put
    ("", ""),
]:
    check(repr(text), cps(shaper.to_visual(text)), want)

section("the tables agree with Unicode")
try:
    import unicodedata
    tags = {"<isolated>": 0, "<final>": 1, "<initial>": 2, "<medial>": 3}
    derived = {}
    for low, high in ((0xFB50, 0xFDFF), (0xFE70, 0xFEFF)):
        for cp in range(low, high + 1):
            parts = unicodedata.decomposition(chr(cp)).split()
            if parts and parts[0] in tags and len(parts) == 2:
                base = chr(int(parts[1], 16))
                derived.setdefault(base, [None] * 4)[tags[parts[0]]] = chr(cp)
    wrong = [b for b, f in shaper._FORMS.items()
             if b != "ـ" and list(f) != derived.get(b)]
    check("every letter matches Unicode decomposition", wrong, [])
except ImportError:                      # pragma: no cover
    print("   skipped, no unicodedata")

# --------------------------------------------------------------------------
# 2. reordering
# --------------------------------------------------------------------------

section("bidirectional reordering")
check("brackets stay whole (rule N0)",
      shaper.to_visual("if (شرط) { کار }"), "if (ﻁﺮﺷ) { ﺭﺎﮐ }")
check("a function call inside RTL",
      shaper.to_visual("تابع foo(x) را صدا بزن"),
      "ﻥﺰﺑ ﺍﺪﺻ ﺍﺭ foo(x) ﻊﺑﺎﺗ")
check("digits keep their order",
      shaper.to_visual("سال ۱۴۰۳ بود"), "ﺩﻮﺑ ۱۴۰۳ ﻝﺎﺳ")
check("a pure LTR line is untouched",
      shaper.to_visual("def f(): return 1"), "def f(): return 1")
check("Hebrew reorders without shaping",
      shaper.to_visual("שלום עולם"), "םלוע םולש")

section("script coverage")
check("Arabic", shaper.to_visual("السلام عليكم"), "ﻢﻜﻴﻠﻋ ﻡﻼﺴﻟﺍ")
check("Urdu", shaper.to_visual("ٹماٹر"), "ﺮﭨﺎﻤﭨ")
check("Sindhi", shaper.to_visual("ڀولو"), "ﻮﻟﻮﭜ")
check("Uyghur", shaper.to_visual("ئۇيغۇر"), "ﺭﯘﻐﻳﯘﺋ")
check("no RTL detected in code", shaper.has_rtl("def f(): pass"), False)
check("RTL detected in a comment", shaper.has_rtl("# مقدار"), True)

section("Hebrew")
check("niqqud stays on its own letter",
      cps(shaper.to_visual("שָׁלוֹם")),
      "05DD 05D5 05B9 05DC 05E9 05B8 05C1")
verse = shaper.to_visual("בְּרֵאשִׁ֖ית בָּרָ֣א")
check("cantillation is a mark too: no mark starts a word",
      [i for i, c in enumerate(verse)
       if shaper._is_mark(c) and (i == 0 or verse[i - 1] == " ")], [])
check("a letter is followed by its marks after reordering",
      [shaper._is_mark(c) for c in shaper.to_visual("בְּ")],
      [False, True, True])
check("maqaf joins two words",
      shaper.to_visual("תל־אביב"), "ביבא־לת")
check("gershayim inside an acronym",
      shaper.to_visual('צה"ל'), 'ל"הצ')
check("shekel sign before the amount",
      shaper.to_visual("מחיר ₪45"), "₪45 ריחמ")
check("shekel sign after the amount",
      shaper.to_visual("מחיר 45₪ לזוג"), "גוזל 45₪ ריחמ")
check("English inside Hebrew keeps its order",
      shaper.to_visual("קובץ README.md חדש"), "שדח README.md ץבוק")
check("a date keeps its order",
      shaper.to_visual("תאריך 10/12/2026"), "10/12/2026 ךיראת")
check("punctuation ends the sentence on the left",
      shaper.to_visual("שלום, עולם!"), "!םלוע ,םולש")
check("a direction control does not split the text",
      shaper.to_visual("‫שלום‬ עולם")[:5], "םלוע ")
check("Hebrew detected", shaper.has_rtl("# הערה"), True)
check("a Hebrew line is right-to-left", shaper.base_level("שלום world"), 1)

niqqud_line = "שָׁלוֹם עוֹלָם"
walk_stops = [0]
for _ in range(8):
    walk_stops.append(shaper.step_caret(niqqud_line, walk_stops[-1], True))
check("the caret never stops between a letter and its niqqud",
      [p for p in walk_stops
       if 0 < p < len(niqqud_line) and shaper._is_mark(niqqud_line[p])], [])
check("and still visits every letter", walk_stops,
      [0, 3, 4, 6, 7, 8, 9, 11, 13])

# --------------------------------------------------------------------------
# 3. carets
# --------------------------------------------------------------------------

section("caret mapping")
line = "<html>این یک تست است</html>"
check("just past the opening tag stays there",
      shaper.logical_caret(line, 6, prefer="ltr"), 6)
check("before the closing tag is reachable",
      shaper.logical_caret(line, 20, prefer="ltr"), 20)
check("rendered just past the tag", shaper.visual_caret(line, 6), 6)
check("one step enters the run at its own start",
      shaper.step_caret(line, 6, True), 7)
check("a ligature has no interior position",
      shaper.step_caret("سلام", 1, True), 3)
check("direction after an English letter",
      shaper.caret_direction("سلام world", 10), "ltr")
check("a space does not drag it back",
      shaper.caret_direction("world سلام", 6), "ltr")

walk = [shaper.visual_caret(line, p) for p in range(len(line) + 1)]
check("every step moves somewhere new",
      [i for i, (a, b) in enumerate(zip(walk, walk[1:])) if a == b], [])

# --------------------------------------------------------------------------
# 4. editing
# --------------------------------------------------------------------------

section("typing")
for start, keys, want in [
    ("", "سلام دنیا", "سلام دنیا"),
    ("", "سلام world", "سلام world"),
    ("hello ", "دنیا", "hello دنیا"),
    ("", "salam دنیا ok", "salam دنیا ok"),
    ("# ", "کد foo() است", "# کد foo() است"),
    ("", "if (شرط) x=1", "if (شرط) x=1"),
    ("کتاب", "", "کتاب"),
]:
    editor = Editor(start)
    for key in keys:
        editor.type(key)
    check("type %r" % (keys or "nothing"), editor.text, want)

section("deleting")
editor = Editor()
for key in "سلام":
    editor.type(key)
editor.type("w")
editor.backspace()
check("backspace takes the English letter", editor.text, "سلام")
editor.backspace()
check("then the Arabic-script one", editor.text, "سلا")

section("edits expressed in visual order")
for text, label, mutate, want in [
    ("سلام دنیا", "delete the leftmost word", lambda v: v[4:], "سلام "),
    ("خط اول\nخط دوم", "edit the second line",
     lambda v: v.replace("ﻡﻭﺩ", "ﻡﻭﺩX"), "خط اول\nخط Xدوم"),
    ("x = 1  # مقدار", "edit the code half",
     lambda v: v.replace("x = 1", "x = 10"), "x = 10  # مقدار"),
    ("متن (test) ادامه", "no change round-trips", lambda v: v,
     "متن (test) ادامه"),
]:
    old = shaper.to_visual_text(text)
    prefix, removed, inserted = diff(old, mutate(old))
    got, _ = shaper.apply_visual_buffer_edit(text, old, prefix, removed,
                                             inserted)
    check(label, got, want)

# --------------------------------------------------------------------------
# 5. the in-place mode, driven through a fake view
# --------------------------------------------------------------------------

class Selection(list):
    def clear(self):
        del self[:]

    def add(self, region):
        self.append(region)


class FakeView(object):
    _next_id = [1]

    def __init__(self, text=""):
        self.text = text
        self._id = FakeView._next_id[0]
        FakeView._next_id[0] += 1
        self._sel = Selection([Region(0, 0)])
        self._settings = {}
        self.scratch = False
        self.dirty = False
        self.history = []

    def id(self):
        return self._id

    def size(self):
        return len(self.text)

    def substr(self, region):
        return self.text[region.a:region.b]

    def sel(self):
        return self._sel

    def show(self, point):
        pass

    def set_status(self, key, value):
        pass

    def erase_status(self, key):
        pass

    def is_scratch(self):
        return self.scratch

    def set_scratch(self, value):
        self.scratch = value

    def is_dirty(self):
        return self.dirty and not self.scratch

    def settings(self):
        owner = self

        class Settings(object):
            def get(self, key, default=None):
                return owner._settings.get(key, default)

            def set(self, key, value):
                owner._settings[key] = value

            def erase(self, key):
                owner._settings.pop(key, None)

        return Settings()

    def run_command(self, name, args=None):
        if name == "rtl_inplace_replace":
            self.history.append((self.text, self.dirty))
            self.text = args["text"]
            self.dirty = True
        elif name == "undo" and self.history:
            # toggling off an untouched file undoes the render, which is what
            # restores Sublime's own saved state as well as the text
            self.text, self.dirty = self.history.pop()

    def type_at_caret(self, typed):
        self.dirty = True
        point = self._sel[0].b
        self.text = self.text[:point] + typed + self.text[point:]
        self._sel.clear()
        self._sel.add(Region(point + len(typed)))
        inplace.handle_edit(self)

    def press_arrow(self, listener, forward, by="characters"):
        point = max(0, min(self._sel[0].b + (1 if forward else -1),
                           len(self.text)))
        self._sel.clear()
        self._sel.add(Region(point))
        listener.on_post_text_command(self, "move",
                                      {"by": by, "forward": forward})


section("in-place mode")
view = FakeView("سلام دنیا")
inplace.turn_on(view)
state = inplace.state_of(view)
check("the tab shows the rendering", view.text,
      shaper.to_visual_text("سلام دنیا"))
check("the real text is kept beside it", state.logical, "سلام دنیا")

view = FakeView("")
inplace.turn_on(view)
state = inplace.state_of(view)
for key in "سلام world":
    view.type_at_caret(key)
check("typing lands in the real text", state.logical, "سلام world")

check("undo steps back a word", (inplace._undo(view, state),
                                 state.logical)[1], "سلام ")
check("and again", (inplace._undo(view, state), state.logical)[1], "سلام")
check("redo returns it", (inplace._redo(view, state), state.logical)[1],
      "سلام ")

view = FakeView("سلام دنیا")
inplace.turn_on(view)
state = inplace.state_of(view)
state.caret = len(state.logical)
inplace._place_caret(view, state)
inplace.delete(view, state, False, True)
check("ctrl+backspace takes a whole word", state.logical, "سلام ")

listener = inplace.RtlInplaceListener()
view = FakeView("سلام دنیا")
inplace.turn_on(view)
state = inplace.state_of(view)
seen = [state.caret]
for _ in range(5):
    view.press_arrow(listener, True)
    seen.append(state.caret)
check("arrows walk the text", seen, [0, 1, 3, 4, 5, 6])

view = FakeView("سلام دنیا")
inplace.turn_on(view)
state = inplace.state_of(view)
inplace.turn_off(view)
check("toggling off restores the real text", view.text, "سلام دنیا")
check("no state is left behind", inplace.state_of(view), None)

section("the unsaved marker tracks the file, not the rendering")
view = FakeView("سلام دنیا")
inplace.turn_on(view)
state = inplace.state_of(view)
check("a clean file stays clean once rendered", view.is_dirty(), False)
view.type_at_caret("!")
check("a real edit shows as unsaved", view.is_dirty(), True)
inplace._undo(view, state)
check("undoing back to the saved text clears it", view.is_dirty(), False)

view = FakeView("سلام")
view.dirty = True
inplace.turn_on(view)
check("a file that was already modified stays so", view.is_dirty(), True)

section("auto-render reacts to text typed, not only text opened")
_sublime.load_settings = lambda name: {"rtl_auto_render": True}
inplace._states.clear()
inplace._auto_declined.clear()

plain = FakeView("def handler(): pass")
inplace.consider_auto(plain)
check("a file with no RTL is left alone", inplace.state_of(plain), None)

# the same view once right-to-left text is typed into it
plain.text = "def handler(): pass  # مقدار"
inplace.consider_auto(plain)
check("and rendered once such text appears",
      inplace.state_of(plain) is not None, True)

# a deliberate toggle off must outrank the setting
off = FakeView("سلام")
inplace.consider_auto(off)
check("auto-rendered on open", inplace.state_of(off) is not None, True)
inplace.turn_off(off)
inplace.consider_auto(off)
check("stays off after being turned off by hand",
      inplace.state_of(off), None)

_sublime.load_settings = lambda name: {}
inplace._states.clear()
inplace._auto_declined.clear()

section("the right-click entry earns its place; the palette entry is always there")


def context_visible(view):
    return inplace.RtlToggleContextCommand(view).is_visible()


def palette_visible(view):
    return inplace.RtlToggleCommand(view).is_visible()


code = FakeView("def handler(): pass")
check("hidden on a file with no RTL", context_visible(code), False)
check("but the palette still offers it", palette_visible(code), True)

rtl = FakeView("سلام دنیا")
check("shown on a file with RTL", context_visible(rtl), True)

inplace.turn_on(rtl)
check("and still shown once rendered, to turn it off",
      context_visible(rtl), True)
inplace.turn_off(rtl)

# has_rtl reads only the head of a buffer, so this is the case the always-on
# palette entry exists for: the feature is needed and cannot be detected
deep = FakeView("x" * shaper.RTL_SCAN_LIMIT + "سلام")
check("hidden when the RTL text is past the scanned head",
      context_visible(deep), False)
check("and the palette is how you reach it", palette_visible(deep), True)

inplace._states.clear()
inplace._auto_declined.clear()

section("copying yields the real characters")
for text, span, want in [
    ("سلام دنیا", (0, 4), "دنیا"),
    ("سلام دنیا", None, "سلام دنیا"),
    ("سلام world دنیا", (0, 4), "دنیا"),
    ("خط اول\nخط دوم", None, "خط اول\nخط دوم"),
]:
    visual = shaper.to_visual_text(text)
    start, end = span or (0, len(visual))
    got = shaper.visual_span_to_logical(text, start, end)
    check("select %r of %r" % (span or "all", text), got, want)
    check("  and no display forms in it",
          [c for c in got if 0xFB50 <= ord(c) <= 0xFEFF], [])

view = FakeView("سلام دنیا")
inplace.turn_on(view)
state = inplace.state_of(view)
listener_cb = inplace.RtlInplaceListener()
view._sel.clear()
view._sel.add(Region(0, 4))                  # the leftmost word on screen
ret = listener_cb.on_text_command(view, "copy", {})
check("copy is taken over", ret, ("rtl_inplace_noop", {}))
check("the clipboard holds the real text", _sublime.get_clipboard(), "دنیا")

view._sel.clear()
view._sel.add(Region(0, 4))
listener_cb.on_text_command(view, "cut", {})
check("cut removes it from the real text", state.logical, "سلام ")
check("and copies the real text", _sublime.get_clipboard(), "دنیا")

section("toggling off always restores the real text")
restored = FakeView(shaper.to_visual_text("سلام دنیا"))
restored._settings[inplace.INPLACE_FLAG] = True
restored._settings[inplace.SHADOW_SETTING] = "سلام دنیا"
restored.history = []                        # a restored session has no history
_sublime.windows = lambda: [types.SimpleNamespace(views=lambda: [restored])]
inplace._states.clear()
inplace.plugin_loaded()
inplace.turn_off(restored)
check("even with no undo history to fall back on",
      restored.text, "سلام دنیا")
_sublime.windows = lambda: []

section("a stale mark must not re-enable the mode")
_sublime.windows = lambda: [types.SimpleNamespace(views=lambda: [stale, genuine])]

# a view that was closed and restored: the flag lingers, the text is ordinary
stale = FakeView("سلام دنیا")
stale._settings[inplace.INPLACE_FLAG] = True
stale._settings[inplace.SHADOW_SETTING] = "something else entirely"

# a view that really was rendered when the plugin reloaded
genuine = FakeView(shaper.to_visual_text("سلام دنیا"))
genuine._settings[inplace.INPLACE_FLAG] = True
genuine._settings[inplace.SHADOW_SETTING] = "سلام دنیا"

inplace._states.clear()
inplace.plugin_loaded()
check("a stale mark is not adopted", inplace.state_of(stale), None)
check("and the mark is cleared",
      stale._settings.get(inplace.INPLACE_FLAG), None)
check("the buffer is left as it was", stale.text, "سلام دنیا")
check("a genuine rendering is adopted",
      inplace.state_of(genuine).logical, "سلام دنیا")

# closing must not leave the mark behind for a restored session
view = FakeView("سلام دنیا")
inplace.turn_on(view)
listener_close = inplace.RtlInplaceListener()
listener_close.on_pre_close(view)
check("closing restores the real text", view.text, "سلام دنیا")
check("closing clears the mark",
      view._settings.get(inplace.INPLACE_FLAG), None)

section("nothing display-only can reach disk")
view = FakeView("سلام world")
inplace.turn_on(view)
state = inplace.state_of(view)
listener.on_pre_save(view)
check("what is written is the real text", view.text, "سلام world")
check("with no presentation forms",
      [c for c in view.text if 0xFB50 <= ord(c) <= 0xFEFF], [])

# --------------------------------------------------------------------------
# 6. align right
# --------------------------------------------------------------------------

section("which lines read right to left")
check("each line by its own first letter",
      shaper.paragraph_directions(["שלום world", "hello עולם"]),
      [True, False])
check("a line with no letters follows the one above",
      shaper.paragraph_directions(["שלום", "2024", "hello", "2024"]),
      [True, True, False, False])
check("or the one below when it opens the file",
      shaper.paragraph_directions(["", "12:30", "שלום"]), [True, True, True])
check("a file with no letters at all reads left to right",
      shaper.paragraph_directions(["", "1 + 1"]), [False, False])


class LayoutView(FakeView):
    """A view that lays its text out the way Sublime does in a monospace
    font: one cell per character, from a fixed left origin, wrapping at the
    window's width when word wrap is on."""

    EM = 10.0
    ORIGIN = 8.0

    def __init__(self, text="", width=400.0):
        FakeView.__init__(self, text)
        self.width = width
        self.phantoms = []
        _views_by_id[self._id] = self

    def is_valid(self):
        return True

    def viewport_extent(self):
        return (self.width, 300.0)

    def em_width(self):
        return self.EM

    def change_count(self):
        return hash(self.text)

    def visible_region(self):
        return Region(0, self.size())

    def add_phantom(self, key, region, content, layout):
        self.phantoms.append(Phantom(region, content, layout))

    def erase_phantoms(self, key):
        self.phantoms = []

    def lines(self, region):
        # as Sublime does: no row for the empty line after a final newline
        rows, start = [], 0
        for line in self.text.split("\n"):
            rows.append(Region(start, start + len(line)))
            start += len(line) + 1
        if len(rows) > 1 and rows[-1].empty() and self.text.endswith("\n"):
            rows.pop()
        return rows

    def rowcol(self, point):
        row = self.text.count("\n", 0, point)
        return row, point - (self.text.rfind("\n", 0, point) + 1)

    def text_to_layout(self, point):
        row, col = self.rowcol(point)
        wrapped = 0
        if self._settings.get("word_wrap"):
            per_row = int((self.width - self.ORIGIN) // self.EM)
            if col > per_row:
                wrapped = (col - 1) // per_row
                col -= wrapped * per_row
        return (self.ORIGIN + col * self.EM, row * 1000.0 + wrapped * 20.0)


def rendered_view(text, **settings):
    view = LayoutView(text)
    inplace.turn_on(view)
    view._settings.update(settings)
    return view


def pads(view):
    return [(view.rowcol(point)[0], pad) for point, pad in align.padding(view)]


# usable width: 400 wide, less two characters of margin, less the one-character
# no-break space the phantom draws itself
section("align right: which lines move, and how far")
doc = "שלום עולם\n2024\nhello world\n\nשלום world"
view = rendered_view(doc)
check("right-to-left lines are padded to the right edge",
      pads(view), [(0, 400 - 20 - 90 - 10), (1, 400 - 20 - 40 - 10),
                   (4, 400 - 20 - 100 - 10)])
check("every padded line ends at the same point",
      sorted(set(LayoutView.ORIGIN + pad + 10 + len(view.text.split("\n")[row]) * 10
                 for row, pad in pads(view))),
      [LayoutView.ORIGIN + 400 - 20])

check("a file ending in a newline is aligned too, empty last line and all",
      pads(rendered_view("שלום עולם\n")),
      [(0, 400 - 20 - 90 - 10), (1, 400 - 20 - 10)])
check("an empty line inside Hebrew keeps the caret on the right",
      pads(rendered_view("שלום\n\nעולם"))[1],
      (1, 400 - 20 - 10))
check("an empty line after English stays on the left",
      [row for row, _ in pads(rendered_view("שלום\nhello\n"))], [0])

# Ctrl+A puts the caret at the very end of the buffer. In a Hebrew file that
# ends with a newline it is on the empty last line, so that line's padding is
# what decides where the caret is drawn.
view = rendered_view("שלום עולם\nמחיר 45₪\n")
end_row = view.rowcol(view.size())[0]
check("after select-all the caret's line is padded to the right edge",
      dict(pads(view)).get(end_row), 400 - 20 - 10)

plain = LayoutView(doc)
check("nothing moves where the text is not rendered", pads(plain), [])

long_line = "מילה " * 40
view = rendered_view(long_line.strip() + "\nשלום",
                     word_wrap=True)
check("a line that already wraps is left as it is",
      [row for row, _ in pads(view)], [1])

view = rendered_view("שלום", word_wrap=True,
                     wrap_width=20)
check("a wrap width narrower than the window is respected",
      pads(view), [(0, 20 * 10 - 20 - 40 - 10)])

view = rendered_view("שלום\nעולם")
view._settings[inplace.SHADOW_SETTING] = "שלום"
check("nothing moves while the text and its rendering disagree",
      pads(view), [])

section("align right: the split pane")
source = LayoutView("שלום עולם\nhello")
mirror = LayoutView(shaper.to_visual_text(source.text))
mirror._settings[align.SOURCE_ID] = source.id()
check("the mirror is aligned from its source's real text",
      pads(mirror), [(0, 400 - 20 - 90 - 10)])

section("align right: part of the RTL view")
view = rendered_view("שלום עולם")
align.refresh(view, force=True)
check("on as soon as the RTL view is", len(view.phantoms), 1)
check("drawn before the line, inline",
      (view.phantoms[0].region.a, view.phantoms[0].layout), (0, 1))
check("as padding the width of the spare room",
      "padding-left: 280px" in view.phantoms[0].content, True)
check("and nothing is added to the text", view.text,
      shaper.to_visual_text("שלום עולם"))

view._settings["rtl_align_right"] = False
align.refresh(view, force=True)
check("a stale rtl_align_right left on a view changes nothing",
      len(view.phantoms), 1)
check("there is no separate Align Right command any more",
      hasattr(align, "RtlAlignRightToggleCommand"), False)

inplace.turn_off(view)
align.refresh(view)
check("turning the RTL view off takes the padding away", view.phantoms, [])
_sublime.load_settings = lambda name: {}
inplace._states.clear()
inplace._auto_declined.clear()

# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# 7. a font with Hebrew letters for a view with Hebrew text
# --------------------------------------------------------------------------

section("which font draws Hebrew")
check("Hebrew found", hfont.has_hebrew("x = 1  # הערה"), True)
check("niqqud alone counts", hfont.has_hebrew("\u05b8"), True)
check("Arabic is not Hebrew", hfont.has_hebrew("سلام"), False)
check("Consolas has no Hebrew", hfont.covers_hebrew("Consolas"), False)
check("the platform default is not assumed to",
      hfont.covers_hebrew(""), False)
check("Courier New has", hfont.covers_hebrew("Courier New"), True)
check("in any style or spacing", hfont.covers_hebrew(" courier  new Bold"),
      True)
check("a longer family is not the same family",
      hfont.covers_hebrew("Courier Newer"), False)

windows_installed = hfont.windows_families([
    "Consolas (TrueType)", "Courier New Bold (TrueType)",
    "Miriam Fixed (TrueType)", "Cambria & Cambria Math (TrueType)"])
check("registry names become families",
      sorted(windows_installed),
      ["cambria", "cambria math", "consolas", "courier new bold",
       "miriam fixed"])


def on_windows(*families):
    return lambda name: hfont.family_in(name, set(families))


check("Consolas is replaced by Courier New",
      hfont.choose("Consolas", "windows", on_windows("courier new")),
      "Courier New")
check("or Miriam Fixed when that is all there is",
      hfont.choose("Consolas", "windows", on_windows("miriam fixed")),
      "Miriam Fixed")
check("a font that has Hebrew is kept",
      hfont.choose("Courier New", "windows", on_windows("courier new")), None)
check("nothing is changed when nothing better is installed",
      hfont.choose("Consolas", "windows", on_windows("consolas")), None)
check("Linux prefers DejaVu Sans Mono",
      hfont.choose("", "linux",
                   on_windows("dejavu sans mono", "liberation mono")),
      "DejaVu Sans Mono")

section("the font follows the Hebrew in the view")
font._families[:] = [{"consolas", "courier new", "miriam fixed"}]
_sublime.load_settings = lambda name: (
    {"font_face": "Consolas"} if name.startswith("Preferences") else {})


def font_view(text, **settings):
    view = FakeView(text)
    view._settings.update({"font_face": "Consolas"})
    view._settings.update(settings)
    view.is_valid = lambda: True
    return view


view = font_view("שלום עולם")
font.check(view)
check("a Hebrew file gets a font with Hebrew letters",
      view._settings.get("font_face"), "Courier New")

plain = font_view("def main(): pass")
font.check(plain)
check("a file with no Hebrew keeps its font",
      plain._settings.get("font_face"), "Consolas")

view.text = "def main(): pass"
font.check(view)
check("the font comes off when the Hebrew does",
      "font_face" in view._settings, False)

good = font_view("שלום", font_face="Courier New")
font.check(good)
check("a font that already has Hebrew is left alone",
      (good._settings.get("font_face"), font.APPLIED in good._settings),
      ("Courier New", False))

named = font_view("שלום", rtl_hebrew_font="Miriam Fixed")
font.check(named)
check("a font named in the setting is used",
      named._settings.get("font_face"), "Miriam Fixed")

off = font_view("שלום", rtl_hebrew_font=False)
font.check(off)
check("false never changes the font", off._settings.get("font_face"),
      "Consolas")

view = font_view("שלום")
font.check(view)
view._settings["rtl_hebrew_font"] = False
font.check(view)
check("turning the setting off takes the font off",
      "font_face" in view._settings, False)

section("Hebrew is drawn with GDI on Windows")
view = font_view("שלום")
font.check(view)
check("a Hebrew view is drawn with GDI",
      view._settings.get("font_options"), ["gdi"])

view = font_view("שלום", font_options=["no_round"])
font.check(view)
check("the user's other font options are kept",
      view._settings.get("font_options"), ["no_round", "gdi"])

check("a file with no Hebrew is not",
      "font_options" in font_view("hello")._settings, False)

view = font_view("שלום")
font.check(view)
view.text = "hello"
font.check(view)
check("GDI comes off when the Hebrew does",
      "font_options" in view._settings, False)

own = font_view("שלום", font_options=["gdi"])
font.check(own)
own.text = "hello"
font.check(own)
check("the user's own GDI is never taken off",
      own._settings.get("font_options"), ["gdi"])

view = font_view("שלום", rtl_hebrew_gdi=False)
font.check(view)
check("false leaves the renderer alone",
      "font_options" in view._settings, False)

_sublime.platform = lambda: "osx"
view = font_view("שלום")
font.check(view)
check("only on Windows", "font_options" in view._settings, False)
_sublime.platform = lambda: "windows"

_sublime.load_settings = lambda name: {}
font._families[:] = []

# --------------------------------------------------------------------------
# 8. select-all leaves the caret where the text ends
# --------------------------------------------------------------------------

section("select-all: which end holds the caret")
check("a line of Hebrew: the left end, where it ends",
      shaper.select_all_region("שלום עולם"), (9, 0))
check("a line of English: the right end, as usual",
      shaper.select_all_region("hello"), (0, 5))
check("Hebrew ending in a newline: the far end, on the empty last line",
      shaper.select_all_region("שלום\nעולם\n"), (0, 10))
check("several lines: the far end keeps it on the last line",
      shaper.select_all_region("שלום\nעולם"), (0, 9))
check("an empty buffer", shaper.select_all_region(""), (0, 0))
samples = ("שלום עולם", "سلام دنیا", "hello עולם", "שלום\nworld")
check("the selection always covers the whole rendered buffer",
      [sorted(shaper.select_all_region(t)) for t in samples],
      [[0, len(shaper.to_visual_text(t))] for t in samples])

section("select-all in the RTL view")
inplace._states.clear()
listener = inplace.RtlInplaceListener()
view = FakeView("שלום עולם")
inplace.turn_on(view)
state = inplace.state_of(view)
check("Ctrl+A is taken over",
      listener.on_text_command(view, "select_all", {}),
      ("rtl_inplace_select_all", {}))
inplace.RtlInplaceSelectAllCommand(view).run(None)
check("everything is selected, caret at the left",
      [(r.a, r.b) for r in view.sel()], [(9, 0)])
inplace._follow_caret(view)
check("which is the end of the real text",
      state.caret, len("שלום עולם"))
listener.on_text_command(view, "copy", {})
check("and copying it yields the real text",
      _sublime.get_clipboard(), "שלום עולם")
check("other commands are left alone",
      listener.on_text_command(view, "move", {"by": "lines"}), None)
inplace._states.clear()

section("select-all in the split pane")
source = LayoutView("שלום עולם")
mirror = LayoutView(shaper.to_visual_text(source.text))
mirror._settings[split.SOURCE_ID] = source.id()
split_listener = split.RtlSplitListener()
check("Ctrl+A is taken over in the mirror",
      split_listener.on_text_command(mirror, "select_all", {}),
      ("rtl_split_select_all", {}))
check("but not in the source, which holds the real text",
      split_listener.on_text_command(source, "select_all", {}), None)
split.RtlSplitSelectAllCommand(mirror).run(None)
check("the mirror selects everything, caret at the left",
      [(r.a, r.b) for r in mirror.sel()], [(9, 0)])

# --------------------------------------------------------------------------
# 9. Ctrl+Right Shift / Ctrl+Left Shift
# --------------------------------------------------------------------------

section("direction chords")


def chord(*samples):
    """Feed key samples ("ctrl rshift", "", ...); list what fired."""
    watcher = dkeys.ChordWatcher()
    return [f for f in (watcher.step(set(sample.split())) for sample in samples)
            if f]


check("Ctrl+Right Shift: right to left, when let go",
      chord("ctrl", "ctrl rshift", "ctrl rshift", "ctrl", ""), ["rtl"])
check("Ctrl+Left Shift: left to right",
      chord("ctrl", "ctrl lshift", "lshift", ""), ["ltr"])
check("Shift first, then Ctrl, counts too",
      chord("rshift", "ctrl rshift", ""), ["rtl"])
check("nothing fires while the chord is held",
      chord("ctrl", "ctrl rshift", "ctrl rshift"), [])
check("Ctrl+Shift+Z is not a chord",
      chord("ctrl", "ctrl lshift", "ctrl lshift other", "ctrl lshift", ""), [])
check("nor is Ctrl+Shift with Alt",
      chord("ctrl", "ctrl rshift alt", "ctrl rshift", ""), [])
check("both Shift keys at once is not a chord",
      chord("ctrl", "ctrl lshift rshift", "ctrl", ""), [])
check("Shift alone does nothing",
      chord("rshift", "", "lshift", ""), [])
check("one chord after another",
      chord("ctrl", "ctrl rshift", "ctrl", "ctrl lshift", "ctrl", ""),
      ["rtl", "ltr"])
check("a spoiled chord does not spoil the next",
      chord("ctrl lshift other", "", "ctrl rshift", ""), ["rtl"])

section("the direction command")
inplace._states.clear()


def command_view(text):
    view = FakeView(text)
    view.asked = []
    internal = view.run_command

    def run_command(name, args=None):
        if name in ("rtl_toggle", "rtl_split_close"):
            view.asked.append(name)
            if name == "rtl_toggle":
                inplace.RtlToggleCommand(view).run(None)
        else:
            internal(name, args)        # the RTL view's own edits
    view.run_command = run_command
    return view


view = command_view("שלום עולם")
direction.set_direction(view, "rtl")
check("right to left turns the RTL view on",
      bool(view._settings.get("rtl_inplace")), True)
check("the buffer shows the text in screen order", view.text, "םלוע םולש")
direction.set_direction(view, "rtl")
check("pressing it again changes nothing", view.asked, ["rtl_toggle"])
direction.set_direction(view, "ltr")
check("left to right puts the file back",
      (bool(view._settings.get("rtl_inplace")), view.text),
      (False, "שלום עולם"))
direction.set_direction(view, "ltr")
check("and pressing that again changes nothing", len(view.asked), 2)

english = command_view("hello")
direction.set_direction(english, "ltr")
check("left to right on a plain file does nothing", english.asked, [])

mirror = command_view("םולש")
mirror._settings["rtl_source_id"] = 99
direction.set_direction(mirror, "rtl")
check("in the split pane right to left does nothing; it is RTL already",
      mirror.asked, [])
direction.set_direction(mirror, "ltr")
check("and left to right closes the pane", mirror.asked, ["rtl_split_close"])
inplace._states.clear()

# --------------------------------------------------------------------------
# 10. where the split pane opens
# --------------------------------------------------------------------------

section("the split pane opens beside the file")


class FakeWindow(object):
    """Groups of views, with Sublime's habits: set_layout makes the group it
    adds the active one, empty as it is, and new_file opens in the active
    group."""

    def __init__(self, *views):
        self.groups = [list(views)]
        self.active = 0
        self.focused = views[-1] if views else None
        for view in views:
            view.window = lambda w=self: w

    def num_groups(self):
        return len(self.groups)

    def set_layout(self, layout):
        while len(self.groups) < len(layout["cells"]):
            self.groups.append([])
            self.active = len(self.groups) - 1
            self.focused = None

    def active_group(self):
        return self.active

    def focus_group(self, group):
        self.active = group
        self.focused = self.groups[group][-1] if self.groups[group] else None

    def focus_view(self, view):
        self.active = self.get_view_index(view)[0]
        self.focused = view

    def new_file(self):
        view = FakeView("")
        view.name = lambda: ""
        view.set_name = lambda name: None
        view.is_valid = lambda: True
        _views_by_id[view.id()] = view
        self.groups[self.active].append(view)
        self.focused = view
        return view

    def get_view_index(self, view):
        for group, views in enumerate(self.groups):
            if view in views:
                return group, views.index(view)
        return -1, -1

    def views_in_group(self, group):
        return list(self.groups[group])

    def set_view_index(self, view, group, index):
        for views in self.groups:
            if view in views:
                views.remove(view)
        self.groups[group].insert(index, view)


# only where the views go is checked here, so the text is not copied over
saved = (split._push_to_mirror, split._sync_caret_to_mirror,
         split._refresh_name)
split._push_to_mirror = lambda source, mirror: None
split._sync_caret_to_mirror = lambda source, mirror: None
split._refresh_name = lambda source, mirror: None

source = FakeView("שלום עולם")
window = FakeWindow(source)
split.RtlSplitOpenCommand(source).run(None)
mirror = split._mirror_of(source)
check("the mirror opens in the second pane",
      window.get_view_index(mirror)[0], 1)
check("the file stays in the first", window.get_view_index(source)[0], 0)
check("and keeps the focus", window.focused is source, True)

# a file already in the right-hand pane gets its mirror on the left
other = FakeView("hello")
source = FakeView("שלום")
window = FakeWindow(other)
window.groups.append([source])
source.window = lambda: window
window.focus_view(source)
split.RtlSplitOpenCommand(source).run(None)
check("a file in the second pane gets its mirror in the first",
      window.get_view_index(split._mirror_of(source))[0], 0)

(split._push_to_mirror, split._sync_caret_to_mirror,
 split._refresh_name) = saved
split._mirrors.clear()

print("\n%d checks, %d failed" % (_count[0], len(_failures)))
for label, got, want in _failures:
    print("  FAILED %s: %r want %r" % (label, got, want))
sys.exit(1 if _failures else 0)
