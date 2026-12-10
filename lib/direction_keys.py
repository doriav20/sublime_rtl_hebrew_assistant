"""Ctrl+Right Shift and Ctrl+Left Shift, recognised from key states.

Windows edit boxes use these two chords to set a paragraph's direction:
Ctrl with the right Shift makes it right to left, Ctrl with the left Shift
left to right. Sublime's key bindings cannot express them -- they cannot
tell the two Shift keys apart, and cannot bind modifiers pressed alone --
so rtl_direction.py samples the keyboard and feeds what it sees to this.

As in Windows, the chord counts when it is let go, and only if nothing else
was pressed while it was held: Ctrl+Shift+Z is an undo, not a direction.

Plain Python, no Sublime: the tests drive it directly.
"""

RTL = "rtl"
LTR = "ltr"


class ChordWatcher(object):
    """Feed it the keys held down at each sample; it says when a chord ends.

    `step` takes a set holding any of "ctrl", "lshift", "rshift" and "other"
    (any key that is not Ctrl, Shift or Alt) and returns RTL, LTR or None.
    """

    def __init__(self):
        self._armed = None      # RTL or LTR while a clean chord is held
        self._spoiled = False   # something else was pressed during it

    def step(self, down):
        ctrl = "ctrl" in down
        left = "lshift" in down
        right = "rshift" in down
        other = "other" in down or "alt" in down

        if ctrl and (left or right) and not self._spoiled:
            if other or (left and right):
                self._armed, self._spoiled = None, True
            elif self._armed is None:
                self._armed = RTL if right else LTR
            elif self._armed != (RTL if right else LTR):
                # switched Shift keys mid-chord: ambiguous, ignore it
                self._armed, self._spoiled = None, True
            return None

        fired = None
        if self._armed is not None and not other:
            fired = self._armed         # the chord was let go cleanly
        self._armed = None
        if not (ctrl or left or right or other):
            self._spoiled = False       # everything up: ready for the next
        return fired
