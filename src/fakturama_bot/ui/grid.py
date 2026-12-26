"""Read and edit Fakturama's tables.

All tables are Eclipse NatTables: one custom-painted canvas. UIA sees a single
empty pane, no rows and no cells. Two facts make them reliable anyway:

* NatTable copies the selected rows as tab-separated text on Ctrl+C. Values are
  therefore read exactly, from the application itself, never from pixels.
* OCR is only used to answer "where is it?" (header columns, row to click), and
  every row click is confirmed by copying the selection again.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from difflib import SequenceMatcher

from PIL import Image, ImageChops

from ..errors import ControlNotFound, ManualReview
from ..extract import ocr
from ..extract.ocr import Word
from . import grounding as g
from . import node as n
from .node import Rect
from .session import Session

Row = dict[str, str]
_NOTHING = "\u2205 nothing copied"

# Column order of each table, as in Fakturama's *ListDescriptor classes.
# `Grid.headers` checks it against the visible header before it is trusted.
ADDRESSES = ("No.", "First Name", "Name", "Company", "ZIP", "City", "address type",
             "additional name", "local consultant")
DEBTORS = ("No.", "First Name", "Name", "Company", "ZIP", "City")
PRODUCTS = ("Item No.", "Name", "Description", "Stock", "Price", "VAT")
VATS = ("Standard", "Name", "Description", "Value")
PAYMENTS = ("Standard", "Name", "Description", "Discount", "Disc. Days", "Net Days")
DOCUMENTS = ("Type", "Document", "Date", "Name", "Cust.Ref.", "State", "Total", "Printed")
ITEMS = ("Qty.", "Item No.", "Picture", "Name", "Description", "VAT",
         "U.Price", "Discount", "Price")


def _similar(a: str, b: str) -> bool:
    a, b = (x.replace(" ", "").replace(".", "").casefold() for x in (a, b))
    return a == b or SequenceMatcher(None, a, b).ratio() >= 0.75


class Grid:
    def __init__(self, session: Session, area: Callable[[], Rect], columns: tuple[str, ...],
                 editable: bool = False):
        self.s = session
        self.editable = editable
        self.area = area          # visible canvas rectangle, re-evaluated on use
        self.columns = columns

    # ---- where things are (OCR) --------------------------------------------
    def _words(self) -> tuple[Rect, list[Word]]:
        rect = self.area()
        self.s.bot.mouse_move(rect.left + 2, rect.top - 4)  # no tooltip over the table
        return rect, ocr.read(self.s.screenshot(rect), scale=3)

    def headers(self) -> dict[str, Word]:
        """Visible header cells. Fails if the user re-arranged the columns."""
        _, words = self._words()
        if not words:
            raise ControlNotFound("Table header is not readable")
        first = min(words, key=lambda w: w.cy)
        line = sorted((w for w in words if abs(w.cy - first.cy) < first.height), key=lambda w: w.left)
        found, position = {}, 0
        for word in line:
            for index in range(position, len(self.columns)):
                if self.columns[index] and _similar(word.text, self.columns[index]):
                    found[self.columns[index]] = word
                    position = index + 1
                    break
        needed = [c for c in self.columns if c]
        if len(found) < 0.6 * len(needed):
            raise ManualReview(f"Table columns {[w.text for w in line]} do not match {needed}")
        return found

    # ---- what they contain (clipboard) ---------------------------------------
    def _copy(self) -> list[Row]:
        self.s.bot.copy_to_clipboard(_NOTHING)
        self.s.bot.control_c()
        deadline = time.monotonic() + 3  # a busy machine needs a moment
        while (text := self.s.bot.get_clipboard()) == _NOTHING and time.monotonic() < deadline:
            time.sleep(0.05)
        if text == _NOTHING or not text.strip():
            return []
        rows = []
        for line in text.replace("\r\n", "\n").rstrip("\n").split("\n"):
            cells = line.split("\t")
            if len(cells) != len(self.columns):
                raise ManualReview(f"Table has {len(cells)} columns, expected {len(self.columns)}")
            rows.append({c: "" if v == "null" else v.strip() for c, v in zip(self.columns, cells)})
        return rows

    def focus(self) -> None:
        rect = self.area()
        # Low in the table but clear of the scrollbar, which would flicker.
        self.s.click_at(rect.cx, rect.bottom - 0.15 * rect.height)
        if self.editable:
            self.s.bot.key_esc()  # a click on a cell opened its editor

    def _row_pixels(self) -> Image.Image:
        """The part where the first rows are drawn, without the scrollbars."""
        r = self.area()
        return self.s.screenshot(Rect(r.left, r.top, r.right - 24, r.top + round(0.6 * r.height)))

    def rows(self) -> list[Row]:
        """Every row of the table, including those scrolled out of view."""
        self.focus()
        before = self._row_pixels()
        self.s.bot.control_a()
        time.sleep(0.15)
        after = self._row_pixels()
        if ImageChops.difference(before, after).getbbox() is None and not self._has_text():
            return []
        rows = self._copy()
        if not rows:  # never report a table with content as empty
            raise ControlNotFound("The table shows rows but does not copy them")
        return rows

    def _has_text(self) -> bool:
        """Is anything printed below the header?

        Ctrl+C on an empty NatTable crashes inside Fakturama ("copiedCells is
        null"), so emptiness must be known first. A false "empty" would create
        duplicate master data, hence two independent signals: selecting all
        rows changes no pixel, and OCR sees no text.
        """
        _, words = self._words()
        if not words:
            raise ControlNotFound("Table header is not readable")
        header = min(words, key=lambda w: w.cy)
        return any(w.cy > header.bottom + 0.3 * header.height for w in words)

    def stable_rows(self) -> list[Row]:
        """Rows once two consecutive reads agree (the search filter is async)."""
        previous = None
        for _ in range(20):
            current = self.rows()
            if current == previous:
                return current
            previous = current
            time.sleep(0.3)
        raise ControlNotFound("Table content does not settle")

    def click_row(self, row: Row, key: str) -> tuple[float, float]:
        """Select one row by its content, confirm it, and return the clicked point.

        OCR only proposes where to click, best match first. The copied selection
        decides, so a misread can cost a click but never select the wrong row.
        """
        rect, words = self._words()
        column = self.headers().get(key)
        if column is None:
            raise ControlNotFound(f"Column {key!r} is not visible")
        cells = [w for w in words if w.cy > column.bottom
                 and abs(w.left - column.left) < 4 * column.height]
        for cell in sorted(cells, key=lambda w: -_likeness(w.text, row[key])):
            point = rect.left + column.left + 4, rect.top + cell.cy
            self.s.click_at(*point)
            if self._copy() == [row]:
                return point
        raise ManualReview(f"Cannot select row {row[key]!r} in the table")

    def edit_last(self, key: str, value: str, column: str, text: str) -> None:
        """Type into a cell of the last row whose `key` column shows `value`."""
        headers = self.headers()
        if key not in headers or column not in headers:
            raise ControlNotFound(f"Column {key!r} or {column!r} is not visible")
        anchor, target = headers[key], headers[column]
        for scrolled in (False, True):
            rect, words = self._words()
            shown = [w for w in words if w.cy > anchor.bottom and _likeness(w.text, value) >= 0.75
                     and abs(w.left - anchor.left) < 4 * anchor.height]
            if shown:
                break
            if scrolled:
                raise ControlNotFound(f"Row {value!r} is not visible")
            # More lines than fit: the last one is at the end of the table.
            self.s.bot.mouse_move(round(rect.cx), round(rect.cy))
            self.s.bot.scroll_down(30)
            time.sleep(0.3)
        x, y = rect.left + target.left + target.height / 2, rect.top + max(w.cy for w in shown)
        self.s.click_at(x, y)
        # The open editor is a real text control, so the tree confirms the cell.
        self.s.wait(lambda: g.find_all(self.s.main(), n.TEXT, where=lambda t:
                    t.rect.contains(round(x), round(y)) and t.rect.height < 3 * target.height),
                    f"cell editor {column!r}", timeout=4)
        self.s.bot.control_a()
        self.s.bot.kb_type(text)
        self.s.bot.enter()


def _likeness(shown: str, value: str) -> float:
    """Cells are clipped with an ellipsis, so compare the visible beginning."""
    shown = shown.rstrip(".\u2026 ").replace(" ", "").casefold()
    full = value.replace(" ", "").casefold()
    return SequenceMatcher(None, shown, full[:len(shown)]).ratio()
