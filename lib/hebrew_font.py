"""Which font to draw Hebrew in, when the one configured has no Hebrew letters.

Sublime lays text out in a fixed-width cell per character. A font with no
Hebrew letters of its own -- Consolas, the Windows default, is one -- leaves
the system to borrow each letter from some other font, drawn at that font's
own width, and the letters overlap their neighbours or leave gaps between
them. No amount of reordering fixes that; only a font that has the letters
does.

Sublime cannot pick a font per character, but it can per view. So a view
whose text has Hebrew in it is given a monospace font that covers Hebrew,
and every other view keeps the font the user chose.

Whether a font has Hebrew letters cannot be asked of Sublime, so it is
looked up here instead: a font known to have them is kept as it is, and any
other is replaced by the first installed font from a short list per
platform. Only fonts known to cover Hebrew are on either list.

No sublime imports: this is plain Python, checked by tests/run.py.
"""

# Monospace fonts with Hebrew letters of their own, lower-cased. Keeping one
# of these means the user already chose well and nothing is changed.
HEBREW_MONOSPACE = frozenset((
    "courier new",
    "miriam fixed",
    "dejavu sans mono",
    "liberation mono",
    "freemono",
))

# What to switch to, best first, per sublime.platform().
PREFERRED = {
    "windows": ("Courier New", "Miriam Fixed", "DejaVu Sans Mono"),
    "osx": ("Courier New", "DejaVu Sans Mono"),
    "linux": ("DejaVu Sans Mono", "Liberation Mono", "FreeMono"),
}

HEBREW_SCAN_LIMIT = 65536


def is_hebrew(ch):
    cp = ord(ch)
    return 0x0590 <= cp <= 0x05FF or 0xFB1D <= cp <= 0xFB4F


def has_hebrew(text, limit=HEBREW_SCAN_LIMIT):
    """Whether the text has a Hebrew letter or mark in its first `limit`
    characters. A file with Hebrew in it has some near the top in every
    realistic case, and this runs on every pause in typing."""
    for ch in text[:limit]:
        if is_hebrew(ch):
            return True
    return False


def _family(font_face):
    """'Consolas Bold' and ' consolas ' both name the Consolas family as far
    as this module cares; an empty setting means the platform default."""
    return " ".join((font_face or "").split()).lower()


def covers_hebrew(font_face):
    """Is this a font known to have Hebrew letters?"""
    family = _family(font_face)
    return any(family == known or family.startswith(known + " ")
               for known in HEBREW_MONOSPACE)


def choose(font_face, platform, installed):
    """The font a Hebrew view should use instead of `font_face`, or None to
    leave it alone: because it already covers Hebrew, or because nothing
    better is installed. `installed` answers whether a family is present."""
    if covers_hebrew(font_face):
        return None
    for candidate in PREFERRED.get(platform, ()):
        if installed(candidate):
            return candidate
    return None


def windows_families(registry_names):
    """Font families from the names Windows lists under its Fonts registry
    key, such as 'Courier New Bold (TrueType)' or a collection's
    'Cambria & Cambria Math (TrueType)'. Lower-cased, styles left on: a
    family is matched against these by prefix."""
    families = set()
    for name in registry_names:
        name = name.split(" (")[0]
        for part in name.split(" & "):
            families.add(_family(part))
    return families


def family_in(family, families):
    """Whether `family` is among `families`, allowing for a style after it."""
    wanted = _family(family)
    return any(name == wanted or name.startswith(wanted + " ")
               for name in families)
