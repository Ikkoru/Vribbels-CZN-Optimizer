"""The Checklist's models: one per column, and one for Expiring Items.

**A row is a model row, keyed**, and a refresh never resets a model.
`KeyedRows.sync` brings the rows to a new list in place:

- a row whose key is gone is removed, a contiguous run at a time;
- a row that changed place is MOVED (`beginMoveRows`), and only as
  many as must: the rows already in order relative to each other (the
  longest increasing run of their old places) stay, the rest move once
  each, so ticking a product moves that product and nothing else;
- a row new to the list is inserted where it belongs;
- a row whose drawn form changed gets one `dataChanged` of its own.

A view over such a model keeps every row it does not have to touch:
its persistent indexes stay valid and point at the same keys, nothing
repaints that did not change, and nothing is ever drawn half-built. The
Tk tab rebuilt a column to change one row and patched readings into its
Text; neither has a successor here.

**The blink is a role.** `set_blink` flips the phase every row reads
through `BLINK_ROLE` and emits `dataChanged` with that role for the
rows that blink, and for no other.
"""

from bisect import bisect_left

from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt

from views.checklist import _is_shop
from views.checklist_record import blinks

KEY_ROLE = Qt.UserRole + 1
# The row's drawn form, as `views.checklist_record.draw` gives it, with
# the marks the tab adds (which parts carry a tip).
FORM_ROLE = Qt.UserRole + 2
# Which of a blinking state's two inks shows now.
BLINK_ROLE = Qt.UserRole + 3


def steady(sequence):
    """The positions in `sequence` of a longest strictly increasing
    subsequence of it: the rows that can stay where they are."""
    tails, tail_at, before = [], [], [None] * len(sequence)
    for at, value in enumerate(sequence):
        place = bisect_left(tails, value)
        if place:
            before[at] = tail_at[place - 1]
        if place == len(tails):
            tails.append(value)
            tail_at.append(at)
        else:
            tails[place] = value
            tail_at[place] = at
    out, at = [], tail_at[-1] if tail_at else None
    while at is not None:
        out.append(at)
        at = before[at]
    return set(out)


class KeyedRows(QAbstractListModel):
    """Rows of (key, form), brought to a new list by `sync` in place."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.keys = []
        self.forms = []
        self.blink_phase = 0

    # ------------------------------------------------------------ reading

    def rowCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() \
            else len(self.keys)

    def row_of(self, key):
        try:
            return self.keys.index(key)
        except ValueError:
            return None

    def form(self, row):
        return self.forms[row]

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self.keys):
            return None
        row = index.row()
        if role == KEY_ROLE:
            return self.keys[row]
        if role == FORM_ROLE:
            return self.forms[row]
        if role == BLINK_ROLE:
            return self.blink_phase
        if role == Qt.DisplayRole:
            return self.display(row)
        return None

    def display(self, row):
        return self.keys[row]

    def blinking(self, row):
        """Whether row `row` holds a state that blinks."""
        return False

    # ------------------------------------------------------------ writing

    def sync(self, rows):
        """Bring the model to `rows`, [(key, form)], in place. Returns
        (removed, moved, inserted, changed) counts."""
        new_keys = [key for key, _form in rows]
        if len(set(new_keys)) != len(new_keys):
            raise ValueError("a model's keys must be unique")
        forms = dict(rows)
        wanted = set(new_keys)
        removed = moved = inserted = changed = 0

        # Gone: removed a contiguous run at a time, from the bottom so
        # the rows above keep their numbers.
        at = len(self.keys) - 1
        while at >= 0:
            if self.keys[at] in wanted:
                at -= 1
                continue
            end = at
            while at > 0 and self.keys[at - 1] not in wanted:
                at -= 1
            self.beginRemoveRows(QModelIndex(), at, end)
            del self.keys[at:end + 1]
            del self.forms[at:end + 1]
            self.endRemoveRows()
            removed += end - at + 1
            at -= 1

        # Out of place: the rows in order among themselves stay, each of
        # the others moves once, to just after the row it follows.
        present = set(self.keys)
        survivors = [key for key in new_keys if key in present]
        old_place = {key: at for at, key in enumerate(self.keys)}
        keep = {survivors[at] for at in steady([old_place[key]
                                                for key in survivors])}
        placed = set(keep)
        for at, key in enumerate(survivors):
            if key in keep:
                continue
            before = next((survivors[j] for j in range(at - 1, -1, -1)
                           if survivors[j] in placed), None)
            source = self.keys.index(key)
            target = 0 if before is None else self.keys.index(before) + 1
            if target not in (source, source + 1):
                self.beginMoveRows(QModelIndex(), source, source,
                                   QModelIndex(), target)
                # `target` counts the rows before the move; once the
                # row is out, a place below it is one less.
                dest = target if target < source else target - 1
                self.keys.insert(dest, self.keys.pop(source))
                self.forms.insert(dest, self.forms.pop(source))
                self.endMoveRows()
                moved += 1
            placed.add(key)

        # New: inserted a contiguous run at a time, after the row each
        # run follows.
        at = 0
        while at < len(new_keys):
            if new_keys[at] in present:
                at += 1
                continue
            end = at
            while end < len(new_keys) and new_keys[end] not in present:
                end += 1
            where = 0 if at == 0 else self.keys.index(new_keys[at - 1]) + 1
            self.beginInsertRows(QModelIndex(), where, where + end - at - 1)
            self.keys[where:where] = new_keys[at:end]
            self.forms[where:where] = [forms[key] for key in new_keys[at:end]]
            self.endInsertRows()
            present.update(new_keys[at:end])
            inserted += end - at
            at = end

        # Changed: one `dataChanged` a row.
        for row, key in enumerate(self.keys):
            if self.forms[row] != forms[key]:
                self.forms[row] = forms[key]
                index = self.index(row)
                self.dataChanged.emit(index, index)
                changed += 1
        return removed, moved, inserted, changed

    def set_blink(self, phase):
        """Show step `phase` of the blink: a `dataChanged` with
        `BLINK_ROLE` for each row that blinks."""
        if phase == self.blink_phase:
            return
        self.blink_phase = phase
        for row in range(len(self.keys)):
            if self.blinking(row):
                index = self.index(row)
                self.dataChanged.emit(index, index, [BLINK_ROLE])

    def any_blinking(self):
        return any(self.blinking(row) for row in range(len(self.keys)))


class ColumnRows(KeyedRows):
    """One Checklist column. A form is `(drawn, marks)`: `drawn` one
    row of `views.checklist_record.draw`, `marks` the frozenset of the
    parts that carry a tip ("label", "total")."""

    def display(self, row):
        (_key, label, *_rest), *_tags = self.forms[row][0]
        return label

    def drawn(self, row):
        return self.forms[row][0]

    def marks(self, row):
        return self.forms[row][1]

    def blinking(self, row):
        (_key, _label, _ticked, segments, _finished), *_r, total = \
            self.forms[row][0]
        return blinks(segments) or blinks((total,) if total else ())

    def flags(self, index):
        flags = Qt.ItemIsEnabled
        if index.isValid() and _is_shop(self.keys[index.row()]):
            flags |= Qt.ItemIsUserCheckable
        return flags

    def data(self, index, role=Qt.DisplayRole):
        if role == Qt.CheckStateRole and index.isValid() \
                and _is_shop(self.keys[index.row()]):
            ticked = self.forms[index.row()][0][0][2]
            return Qt.Checked if ticked else Qt.Unchecked
        return super().data(index, role)


class ExpiringRows(KeyedRows):
    """Expiring Items. A form is `(segments, tip)`: the row's segments
    as `views.checklist.expiring_rows` gives them, and whether its name
    carries a tip."""

    def display(self, row):
        segments = self.forms[row][0]
        return str(segments[0][0]) if segments else ""

    def segments(self, row):
        return self.forms[row][0]

    def tipped(self, row):
        return self.forms[row][1]

    def blinking(self, row):
        return blinks(self.forms[row][0])
