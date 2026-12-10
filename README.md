# RTL Assistant

Read and edit right-to-left text in Sublime Text.

Sublime draws every character as a separate glyph, left to right. It implements
neither the Unicode Bidirectional Algorithm nor Arabic contextual shaping, and
exposes no API to change how buffer text is drawn. Arabic-script text therefore
appears as disconnected letters in reverse order, and Hebrew appears backwards.

This package renders the text correctly and lets you edit it there, while your
file keeps its original characters.

```
file on disk    سلام دنیا
without this    ﺱ ﻝ ﺍ ﻡ   ﺩ ﻥ ﯼ ﺍ      disconnected, reversed
with this       ﺳﻼﻡ ﺩﻧﯿﺎ                joined, right to left
```

This is a fork of [RTL Assistant](https://github.com/jd1378/sublime_rtl_assistant)
that adds fuller Hebrew support — niqqud, cantillation, currency signs and
direction controls (see *Hebrew*) — and **Align Right**, which lines
right-to-left text up against the right edge of the window.

## Install

Requires Sublime Text 4.

Clone into your `Packages` directory, which you can locate with
*Preferences → Browse Packages*:

```sh
git clone https://github.com/doriav20/sublime_rtl_hebrew_assistant RTLAssistant
```

Use that folder name. The plugin code itself does not care — its imports are
relative — but the *Preferences → Package Settings* entry resolves a path
under `Packages/RTLAssistant`, so a different name leaves that menu item
pointing nowhere.

Package Control's **RTLAssistant** is the original package, without this
fork's changes. If you already have it installed, the clone above takes its
place: Sublime prefers a folder in `Packages` over an installed package of the
same name.

## Use

Command Palette → **RTL: Toggle View on This File**. Also on the **View** menu,
and on right-click for the tab.

Two modes:

| mode | what it does |
| --- | --- |
| **Toggle** (`rtl_toggle`) | Renders the file in its own tab. One tab, no split. |
| **Split** (`rtl_split_open`) | Opens a second pane showing the rendering, with the real text beside it. |

Both are editable, and both write ordinary characters to disk. Choose the split
view if you want to see the real text as well, or if you want Sublime's native
undo — see *Trade-offs* below.

Editing works as you would expect. Typing, Backspace, Delete, Ctrl+Backspace,
arrow keys and Ctrl+Arrow all operate on the text rather than on screen
positions, so a word runs in the direction it reads.

Command Palette → **RTL: Toggle Align Right** lines right-to-left text up
against the right edge of the window, in either mode. See *Align Right* below.

**Ctrl+Right Shift** and **Ctrl+Left Shift** set the direction the way they
do in Windows edit boxes. Ctrl+Right Shift makes the file read right to left:
the RTL view, aligned right. Ctrl+Left Shift puts it back to left to right.
A chord counts when you let go of it, and only if you pressed no other key
with it, so Ctrl+Shift+P and the like work as before. The keys work on
Windows; anywhere, the Command Palette has **RTL: Right to Left** and
**RTL: Left to Right**.

## Settings

Preferences → Package Settings → RTLAssistant → Settings.

```json
{
    // render right-to-left files automatically on open
    "rtl_auto_render": false,

    // never render a file larger than this, in characters
    "rtl_max_file_size": 1048576,

    // line right-to-left text up against the right edge of the window
    "rtl_align_right": false,

    // font for a file with Hebrew in it: "auto", a font name, or false
    "rtl_hebrew_font": "auto",

    // Windows: draw a file with Hebrew in it with GDI, so the caret and the
    // selection line up with the letters
    "rtl_hebrew_gdi": true,

    // Windows: Ctrl+Right Shift for right to left, Ctrl+Left Shift for left
    // to right
    "rtl_direction_keys": true
}
```

`rtl_hebrew_font` is `"auto"` by default: a file with Hebrew in it gets a
monospace font with Hebrew letters if yours has none (see *Hebrew*). Name a
font, such as `"Miriam Fixed"`, to use that one instead, or set `false` to
leave the font alone.

`rtl_auto_render` needs two things to be true: the setting is on, *and* the
file actually contains right-to-left letters. Files without any are untouched,
so enabling it costs nothing on a codebase that has none.

### Align Right

Sublime starts every line at the left margin; it has no text alignment. With
`rtl_align_right` on, each right-to-left line in a rendered view — the RTL view
or the split pane — is pushed over so it starts at the right edge of the
window, the way it is read. **RTL: Toggle Align Right**, also on the **View**
menu, switches it for the current view without changing the default.

- A line goes right when its paragraph reads right to left, judged by its first
  letter. An English line with a Hebrew comment in it stays on the left. A line
  with no letters at all, such as a date, follows the line above it.
- The space is drawn, not typed. Nothing is added to the file, the undo history
  or the clipboard.
- It follows the window: resize it or split the pane and the lines move to the
  new edge within half a second.
- A line too long for the window is left where it is, and so is every row of a
  line that word wrap has already broken.
- Clicking in the empty space to the left of a line puts the caret at the left
  end of the line, which in a right-to-left line is its logical end.

## Scripts

| script | shaping | reordering |
| --- | --- | --- |
| Arabic | yes | yes |
| Persian | yes | yes |
| Urdu | yes | yes |
| Sindhi | yes | yes |
| Uyghur | yes | yes |
| Hebrew | not needed | yes |
| Kurdish, Pashto, Jawi | partial | yes |

Shaping tables are generated from Unicode's own decomposition data, and cover
every Arabic-script letter for which Unicode encodes presentation forms.

Some letters — `ټ ځ څ ډ ړ ږ ښ ګ ڼ` in Pashto, `ڕ ڵ ێ` in Kurdish, `ڠ ڬ ڽ` in
Jawi — have **no presentation forms anywhere in Unicode**, so there is nothing
to map them to. Text using them still reads in the right order; only the joined
shapes are unavailable. Supporting those properly needs a real OpenType shaping
engine, which is out of scope here.

### Hebrew

Hebrew needs no shaping, only reordering, and gets these details right:

- **Niqqud and cantillation** stay on the letter they belong to, and the caret
  steps over a letter together with its marks (`שָׁלוֹם` is five stops, not eight).
- **Maqaf, geresh and gershayim** keep words together: `תל־אביב`, `צה"ל`.
- **Currency** such as `₪` and `€` stays with its amount, on either side of it.
- **Numbers, dates and English** inside a Hebrew line keep their own order.
- **Invisible direction controls** (RLE, PDF, RLI, PDI and the rest) do not
  push the text around them.

**The font is chosen for you.** Sublime draws every character in a fixed-width
cell. A font with no Hebrew letters of its own — Consolas, the Windows default,
for instance — makes the editor borrow each Hebrew letter from another font,
and the letters then overlap or leave gaps. So a file with Hebrew in it is
given a monospace font that has them: `Courier New` on Windows and macOS (or
`Miriam Fixed` if that is what is installed), `DejaVu Sans Mono` on Linux.

Only that file's view changes, and only while it has Hebrew in it. Your
preferences, and every other file, keep the font you chose; if that font
already has Hebrew letters, nothing changes at all. To pick the font yourself,
or to turn this off, see `rtl_hebrew_font` under *Settings*.

**On Windows the letters are drawn where the caret expects them.** Sublime's
usual renderer, DirectWrite, draws each run of Hebrew letters one cell to the
right of where the editor places it: the caret and the selection end up a
letter away from the text, and a space before a number seems to vanish. A file
with Hebrew in it is drawn with GDI instead, which puts every letter in its
cell. Like the font, this is set on that view alone; set `rtl_hebrew_gdi` to
`false` to leave the renderer alone.

**Select All leaves the caret where the text ends.** In the RTL view a line of
Hebrew ends at its left, so that is where `Ctrl+A` puts the caret, not at the
right where the line starts.

To have Hebrew lines start from the right edge of the window, turn on
**Align Right** (see *Settings*).

## Trade-offs

Worth knowing before you pick a mode.

**Undo.** In toggle mode the real text does not live in a buffer of its own, so
Sublime's history has nothing meaningful to undo and this package keeps its own.
It steps back a word at a time, which is coarser than Sublime's native history.
The split view keeps native undo intact.

**Selections.** A contiguous selection on screen can cover a non-contiguous run
of the underlying text where direction changes. Deleting, copying and cutting
all do the right thing; the highlight is just an imperfect picture of it.
Copying always yields the real characters, never the rendering, so what you
paste elsewhere is ordinary text.

**Multiple cursors** are not supported in the rendered view. An edit with more
than one cursor is refused and the view resynced rather than guessed at.

**Clicking on a direction boundary** is ambiguous by nature: one position on
screen can stand for two positions in the text. The caret binds to whichever
run the surrounding letters put it in. If that is not the one you wanted, click
one position over.

## Your file is never rewritten

The rendering uses Arabic Presentation Forms, a legacy compatibility encoding.
That form is for display only and must never reach disk — a file written that
way would look fine on screen and be wrong everywhere else.

Three things guarantee it does not:

- the real text is kept beside the rendering and is always the authority
- saving swaps the real characters in before the write, whichever view you save
  from, and restores the rendering afterwards
- closing restores the real text, so a restored session never comes back
  holding presentation forms

Any edit that cannot be translated confidently is refused and the view
resynced, so the file never receives a guess.

## How it works

`lib/rtl_shaper.py` is pure Python with no Sublime imports, and does the real
work:

1. **Shaping** — each letter becomes the presentation form its neighbours call
   for, including the lam-alef ligatures.
2. **Reordering** — a simplified Unicode Bidirectional Algorithm, including
   rule N0 for bracket pairs, so `foo(x)` inside a right-to-left line stays
   intact.

The inverse is not computed, because it does not exist: many different logical
strings render to the same visual string. Instead the permutation that produced
the rendering is kept, and each edit is carried back through it.

Rendering is cached per line, so re-rendering after a keystroke costs a dictionary
lookup for every line you did not touch.

| file | first render | per keystroke |
| --- | --- | --- |
| 1,000 lines | 74 ms | 0.14 ms |
| 5,000 lines (400 KB) | 374 ms | 0.92 ms |
| 5,000 lines, no RTL | 2 ms | 0.42 ms |

Measured on CPython 3.13; Sublime's plugin host is slower, so expect roughly
1.5–2× for the first render. Typing stays imperceptible either way.

Align Right lives in `rtl_align.py`. Each right-to-left line gets an inline
phantom before its first character, as wide as the room the window has to
spare. That room is measured on screen, from where Sublime actually draws the
line's two ends, so a font that draws some letters wider than others still
lines up. Above 2,000 lines only the part of the file near the screen is
aligned, so a long file costs no more than a short one.

The Hebrew font is set in `rtl_font.py`, as a `font_face` on the one view and
never in your preferences. Sublime cannot say which letters a font has, so
`lib/hebrew_font.py` keeps a short list of monospace fonts known to have Hebrew
letters, and picks the first of them that is installed. On Windows the same
module adds `"gdi"` to that view's `font_options`, next to any you already have.

Ctrl+Right Shift and Ctrl+Left Shift are in `rtl_direction.py`. Sublime's key
bindings cannot tell the two Shift keys apart or bind modifiers on their own,
so on Windows a background thread reads the key states every 25 ms and acts
only while a Sublime window is in front; `lib/direction_keys.py` decides when
a chord was pressed and let go with nothing else.

## Tests

The shaping and editing logic runs outside Sublime:

```sh
python3 tests/run.py
```

Covers presentation forms against expected codepoints, bidi reordering, bracket
pairing, mark placement, edit translation, the in-place editing state machine
driven through a fake view, Align Right against a fake layout, and the choice
of font for Hebrew.

## Bidirectional text support

This project has been written from scratch, because [Bidirectional text support](https://github.com/praveenvijayan/Sublime-Text-2-BIDI) package was no longer maintained and it was written for sublime 2. So this package replaces that in the package repository.

## Licence

MIT. See `LICENSE`.
