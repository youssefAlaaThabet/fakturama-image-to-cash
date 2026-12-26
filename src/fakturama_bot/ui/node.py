"""A neutral snapshot of an accessibility tree.

Providers (`uia.py` on Windows, `atspi.py` on Linux) translate their native tree
into these nodes. All grounding logic works on snapshots, so it is identical on
both platforms and can be unit-tested against recorded trees.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterator

# Normalized roles used by the grounding rules.
WINDOW, PANE, GROUP, TAB, TABLIST = "window", "pane", "group", "tab", "tablist"
LABEL, ICON, BUTTON, CHECKBOX = "label", "icon", "button", "checkbox"
TEXT, COMBO, LISTITEM, MENU = "text", "combo", "listitem", "menu"
TREEITEM, DOCUMENT, OTHER = "treeitem", "document", "other"


@dataclass(frozen=True)
class Rect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def cx(self) -> int:
        return (self.left + self.right) // 2

    @property
    def cy(self) -> int:
        return (self.top + self.bottom) // 2

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    @property
    def area(self) -> int:
        return max(self.width, 0) * max(self.height, 0)

    @property
    def empty(self) -> bool:
        return self.width <= 0 or self.height <= 0

    def contains(self, x: float, y: float) -> bool:
        return self.left <= x < self.right and self.top <= y < self.bottom

    def intersect(self, other: "Rect") -> "Rect":
        return Rect(max(self.left, other.left), max(self.top, other.top),
                    min(self.right, other.right), min(self.bottom, other.bottom))


@dataclass(eq=False)
class Node:
    role: str
    name: str
    rect: Rect
    hint: str = ""       # tooltip / help text
    value: str = ""
    enabled: bool = True
    checked: bool = False
    children: list["Node"] = field(default_factory=list)
    parent: "Node | None" = None
    raw: Any = None      # native element, only touched by the provider

    def add(self, child: "Node") -> None:
        child.parent = self
        self.children.append(child)

    def walk(self) -> Iterator["Node"]:
        yield self
        for child in self.children:
            yield from child.walk()

    @property
    def visible_rect(self) -> Rect:
        """The part of the node not clipped away by scrolled ancestors."""
        rect, node, popup = self.rect, self.parent, False
        while node is not None:
            popup = popup or node.role == MENU  # hangs below its opener, not inside it
            if not node.rect.empty and (not popup or node.role == WINDOW):
                rect = rect.intersect(node.rect)
            node = node.parent
        return rect

    def dump(self, depth: int = 0) -> str:
        r = self.rect
        line = (f"{'  ' * depth}{self.role} {self.name!r} hint={self.hint!r} "
                f"value={self.value!r} [{r.left},{r.top},{r.right},{r.bottom}]"
                f"{'' if self.enabled else ' disabled'}{' checked' if self.checked else ''}")
        return "\n".join([line, *(c.dump(depth + 1) for c in self.children)])
