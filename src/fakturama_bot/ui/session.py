"""Interaction primitives: every write is read back before the flow continues.

Input goes through BotCity (real mouse and keyboard events). That is deliberate:
Fakturama's icon buttons are SWT labels with a mouseDown listener and its money
fields commit on focus loss, so UIA's Invoke/SetValue patterns would either do
nothing or bypass the application's own validation.
"""
from __future__ import annotations

import logging
import sys
import time
from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from typing import TypeVar

from botcity.core import DesktopBot
from botcity.core import config as botcity_config
from PIL import Image

from ..errors import ControlNotFound, ManualReview
from ..money import parse_number
from . import grounding as g
from . import node as n
from .node import Node, Rect

log = logging.getLogger(__name__)
R = TypeVar("R")

MAIN_TITLE = "Fakturama - "
DATE_FORMATS = ("%b %d, %Y", "%d.%m.%Y", "%d %b %Y", "%m/%d/%Y", "%d/%m/%Y", "%Y-%m-%d")


def make_provider():
    if sys.platform == "win32":
        from .uia import UiaProvider
        return UiaProvider()
    from .atspi import AtspiProvider
    return AtspiProvider()


def parse_ui_date(text: str) -> date:
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            continue
    raise ManualReview(f"Unknown date format in Fakturama: {text!r}")


class Session:
    def __init__(self, timeout: float = 15.0):
        self.provider = make_provider()
        self.bot = DesktopBot()
        # Default is 300 ms after every event. Reliability comes from read-back, not sleeps.
        botcity_config.DEFAULT_SLEEP_AFTER_ACTION = 60
        self.timeout = timeout

    # ---- observing ---------------------------------------------------------
    def main(self) -> Node:
        for window in self.provider.windows():
            if window.name.startswith(MAIN_TITLE):
                return window
        raise ControlNotFound("Fakturama main window is not open")

    def dialog(self, title: str) -> Node:
        return g.one([w for root in self.provider.windows() for w in root.walk()
                      if w.role == n.WINDOW and g.norm(w.name) == g.norm(title)],
                     f"dialog {title!r}")

    def dialog_titles(self) -> list[str]:
        return [w.name for w in self.provider.windows()
                if w.role == n.WINDOW and w.name and not w.name.startswith(MAIN_TITLE)]

    def wait(self, probe: Callable[[], R], what: str, timeout: float | None = None) -> R:
        """Poll until `probe` returns something truthy instead of sleeping."""
        deadline = time.monotonic() + (timeout or self.timeout)
        reason = ""
        while time.monotonic() < deadline:
            try:
                result = probe()
                if result:
                    return result
            except ControlNotFound as exc:
                reason = f" ({exc})"
            time.sleep(0.2)
        raise ControlNotFound(f"Timed out waiting for {what}{reason}")

    def wait_dialog_closed(self, title: str) -> None:
        self.wait(lambda: title not in self.dialog_titles(), f"dialog {title!r} to close")

    def screenshot(self, rect: Rect | None = None) -> Image.Image:
        image = self.bot.get_screenshot()
        return image.crop((rect.left, rect.top, rect.right, rect.bottom)) if rect else image

    # ---- acting ------------------------------------------------------------
    def click(self, node: Node) -> None:
        rect = node.visible_rect
        if rect.empty:
            raise ControlNotFound(f"{node.role} {node.name!r} is scrolled out of view")
        if not node.enabled:
            raise ManualReview(f"{node.role} {node.name!r} is disabled")
        self.click_at(rect.cx, rect.cy)

    def click_at(self, x: float, y: float) -> None:
        self.bot.click_at(round(x), round(y))

    def double_click_at(self, x: float, y: float) -> None:
        # BotCity's double_click() only works on elements found by image matching.
        self.click_at(x, y)
        self.click_at(x, y)

    def reveal(self, locate: Callable[[], Node]) -> Node:
        """Return the node, scrolling its panel with the wheel if it is clipped."""
        for _ in range(12):
            node = locate()
            enough = 0.6 * node.rect.height
            if not node.visible_rect.empty and node.visible_rect.height >= enough:
                return node
            # The panel to scroll is the first ancestor that cuts the node off.
            clip = node.parent
            while clip and (clip.rect.empty or clip.rect.intersect(node.rect).height >= enough):
                clip = clip.parent
            if clip is None:
                break
            # Near the left edge there is no field that would eat the wheel event.
            self.bot.mouse_move(clip.visible_rect.left + 8, clip.visible_rect.cy)
            down = node.rect.cy > clip.rect.cy
            (self.bot.scroll_down if down else self.bot.scroll_up)(3)
            time.sleep(0.2)
        raise ControlNotFound("Control cannot be scrolled into view")

    def set_text(self, locate: Callable[[], Node], text: str, *,
                 tab: bool = True, same: Callable[[str], bool] | None = None) -> None:
        """Type into a field and prove that it holds the value afterwards."""
        same = same or (lambda shown: shown.strip() == text.strip())
        for _attempt in range(2):
            self.click(self.reveal(locate))
            self.bot.control_a()
            self.bot.delete()
            self.bot.kb_type(text)
            if tab:
                self.bot.tab()
            try:
                self.wait(lambda: same(locate().value), f"field to show {text!r}", timeout=3)
                return
            except ControlNotFound:
                log.warning("Field shows %r instead of %r", locate().value, text)
        raise ManualReview(f"Field did not accept {text!r}, shows {locate().value!r}")

    def paste_text(self, locate: Callable[[], Node], text: str) -> None:
        """Replace the content in one step, for fields that react to every key."""
        self.click(self.reveal(locate))
        self.bot.control_a()
        self.bot.paste(text)

    def set_number(self, locate: Callable[[], Node], value: Decimal | int) -> None:
        """For formatted fields: '297.50' may come back as '$297.50'."""
        self.set_text(locate, format(Decimal(value), "f"), same=lambda s: _is_number(s, value))

    def choose(self, locate: Callable[[], Node], option: str) -> bool:
        """Pick an exact combo entry. Returns False if the entry does not exist."""
        if locate().value == option:
            return True
        self.click(self.reveal(locate))

        def entries() -> list[Node]:
            # GTK reports an open popup twice; the fullest group is the popup.
            return max((g.find_all(w, n.LISTITEM) for w in self.provider.windows()), key=len)

        offered = self.wait(entries, "combo entries")
        hits = [i for i, entry in enumerate(offered) if entry.name == option]
        if len(hits) != 1:
            self.bot.key_esc()
            if hits:
                raise ManualReview(f"Combo entry {option!r} exists {len(hits)} times")
            return False
        entry = offered[hits[0]]
        if entry.visible_rect.height >= 0.6 * max(entry.rect.height, 1):
            self.click(entry)
        else:  # scrolled out of a long list, e.g. the countries
            self.bot.type_keys(["home"])
            for _ in range(hits[0]):
                self.bot.type_down()
            self.bot.enter()
        self.wait(lambda: locate().value == option, f"combo to show {option!r}")
        return True

    def set_date(self, locate: Callable[[], Node], target: date) -> None:
        """Drive the segmented date widget with arrow keys only.

        Typing is unreliable there (it once produced the year 1420). Instead:
        press Up, observe which segment moved, step it to the target, go right.
        This needs no knowledge of the segment order or date format.
        """
        def shown() -> date:
            return parse_ui_date(locate().value)

        self.click(self.reveal(locate))
        for _ in range(9):
            if shown() == target:
                break
            before = shown()
            self.bot.type_up()
            after = shown()
            moved = [s for s in ("year", "month", "day") if getattr(before, s) != getattr(after, s)]
            if len(moved) != 1:
                raise ManualReview(f"Date widget jumped from {before} to {after}")
            delta = getattr(target, moved[0]) - getattr(after, moved[0])
            if moved[0] == "year" and abs(delta) > 50:
                raise ManualReview(f"Implausible year in date field: {after}")
            step = self.bot.type_up if delta > 0 else self.bot.type_down
            for _press in range(abs(delta)):
                step()
            self.bot.type_right()
        self.bot.tab()
        if shown() != target:
            raise ManualReview(f"Date field shows {shown()}, expected {target}")

    def set_checkbox(self, locate: Callable[[], Node], checked: bool) -> None:
        if locate().checked != checked:
            self.click(self.reveal(locate))
            self.wait(lambda: locate().checked == checked, "checkbox to change")


def _is_number(text: str, value: Decimal) -> bool:
    try:
        return parse_number(text) == value
    except ValueError:
        return False
