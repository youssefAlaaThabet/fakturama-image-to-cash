"""Find controls by what a person would use: labels and relative position.

No absolute coordinates and no child indexes. Distances are only ever compared
with the size of the anchor itself, so the rules survive resizing and DPI.
Every function returns exactly one node or raises: it never picks "the first".
"""
from __future__ import annotations

from collections.abc import Callable, Iterable

from ..errors import ControlNotFound
from . import node as n
from .node import Node, Rect

FIELDS = (n.TEXT, n.COMBO, n.CHECKBOX)


def norm(text: str) -> str:
    return " ".join(text.replace("&", "").split()).rstrip(":").strip().casefold()


def find_all(root: Node, role: str | tuple[str, ...], name: str | tuple[str, ...] | None = None,
             within: Rect | None = None, where: Callable[[Node], bool] | None = None) -> list[Node]:
    """All matches. A tuple of names means "any of these spellings"."""
    roles = (role,) if isinstance(role, str) else role
    names = {norm(x) for x in ((name,) if isinstance(name, str) else name or ())}
    return [x for x in root.walk()
            if x.role in roles
            and (name is None or norm(x.name) in names)
            and (within is None or within.contains(x.rect.cx, x.rect.cy))
            and (where is None or where(x))]


def one(nodes: Iterable[Node], what: str) -> Node:
    nodes = list(nodes)
    if len(nodes) != 1:
        raise ControlNotFound(f"Expected one {what}, found {len(nodes)}")
    return nodes[0]


def find(root: Node, role: str | tuple[str, ...], name: str | tuple[str, ...] | None = None,
         within: Rect | None = None) -> Node:
    return one(find_all(root, role, name, within), f"{role} {name!r}")


def field_right_of(root: Node, label: str | tuple[str, ...],
                   within: Rect | None = None, nth: int = 0,
                   roles: tuple[str, ...] = FIELDS) -> Node:
    """The nth input on the same row, to the right of a printed label."""
    candidates = []
    for anchor in find_all(root, (n.LABEL, n.CHECKBOX), label, within):
        row = [f for f in find_all(root, roles, within=within)
               if f is not anchor
               and f.rect.left >= anchor.rect.right - anchor.rect.height
               and f.rect.top <= anchor.rect.cy <= f.rect.bottom
               # An editable combo contains its own text box: count it once.
               and not (f.parent and f.parent.role == n.COMBO)]
        row.sort(key=lambda f: f.rect.left)
        if len(row) > nth:
            candidates.append((row[nth].rect.left - anchor.rect.right, row[nth]))
    if not candidates:
        raise ControlNotFound(f"No input field to the right of label {label!r}")
    candidates.sort(key=lambda pair: pair[0])
    if len(candidates) > 1 and candidates[1][1] is not candidates[0][1]:
        raise ControlNotFound(f"Label {label!r} is ambiguous in this area")
    return candidates[0][1]


def icons_below(root: Node, label: str, within: Rect | None = None) -> list[Node]:
    """Unnamed image buttons stacked under a label, top to bottom."""
    anchor = find(root, n.LABEL, label, within)
    a = anchor.rect
    # The column is right-aligned with its label, one icon under the other.
    found = [i for i in find_all(root, n.ICON, within=within)
             if i.rect.cy > a.bottom and a.left <= i.rect.cx <= a.right + a.height]
    column, bottom = [], a.bottom
    for icon in sorted(found, key=lambda i: i.rect.top):
        if icon.rect.top - bottom > 2 * a.height:
            break
        column.append(icon)
        bottom = icon.rect.bottom
    if not column:
        raise ControlNotFound(f"No icons below label {label!r}")
    return column


def canvas(root: Node, within: Rect | None = None, beside: str | None = None) -> Node:
    """The largest custom-drawn table (NatTable) in an area.

    To accessibility a NatTable is a pane that nothing fills: at most it holds
    scrollbars and the one cell being edited. `beside`: the label at its left.
    """
    def is_table(pane: Node) -> bool:
        return (not pane.rect.empty
                and all(x.role in (n.PANE, n.TEXT, n.COMBO, n.BUTTON, n.OTHER) for x in pane.walk())
                and all(4 * c.rect.area < pane.rect.area for c in pane.children))

    tables = [p for p in find_all(root, n.PANE, within=within) if is_table(p)]
    if beside is not None:
        label = find(root, n.LABEL, beside, within).rect
        tables = [p for p in tables if p.rect.top <= label.cy <= p.rect.bottom
                  and p.rect.left >= label.right - label.height]
    if not tables:
        raise ControlNotFound("No table found in this area")
    # By full size: in a small window the table may be scrolled out of view.
    return max(tables, key=lambda p: p.rect.area)
