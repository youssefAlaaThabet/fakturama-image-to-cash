"""AT-SPI provider: used to develop and test the flow on Linux."""
from __future__ import annotations

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, GLib  # noqa: E402

from . import node as n  # noqa: E402
from .node import Node, Rect  # noqa: E402

ROLES = {
    "frame": n.WINDOW, "dialog": n.WINDOW, "window": n.WINDOW, "alert": n.WINDOW,
    "page tab": n.TAB, "page tab list": n.TABLIST, "label": n.LABEL, "icon": n.ICON,
    "push button": n.BUTTON, "toggle button": n.BUTTON, "check box": n.CHECKBOX,
    "text": n.TEXT, "combo box": n.COMBO, "menu item": n.LISTITEM, "list item": n.LISTITEM,
    "menu": n.MENU, "table cell": n.TREEITEM, "document web": n.DOCUMENT, "spin button": n.TEXT, "password text": n.TEXT,
}


class AtspiProvider:
    def __init__(self, app_name: str = "Fakturama"):
        self.app_name = app_name
        Atspi.init()

    def windows(self) -> list[Node]:
        desktop = Atspi.get_desktop(0)
        found = []
        for i in range(desktop.get_child_count()):
            app = desktop.get_child_at_index(i)
            if app is None or app.get_name() != self.app_name:
                continue
            for j in range(app.get_child_count()):
                window = app.get_child_at_index(j)  # None if it closed just now
                node = self._snapshot(window) if window else None
                if node and not node.rect.empty:
                    found.append(node)
        return found

    def activate(self) -> None:
        """Nothing else is open on the virtual display."""

    def _snapshot(self, element) -> Node | None:
        try:
            element.clear_cache()
            states = element.get_state_set()
            if not states.contains(Atspi.StateType.SHOWING):
                return None
            ext = element.get_extents(Atspi.CoordType.SCREEN)
            role = ROLES.get(element.get_role_name(), n.PANE)
            name = element.get_name() or ""
            node = Node(
                role=n.GROUP if role == n.PANE and name else role,
                name=name.strip(), hint=element.get_description() or "",
                rect=Rect(ext.x, ext.y, ext.x + ext.width, ext.y + ext.height),
                value=self._value(element, role, name),
                enabled=states.contains(Atspi.StateType.SENSITIVE),
                checked=states.contains(Atspi.StateType.CHECKED), raw=element)
            if role == n.TAB:
                node.checked = states.contains(Atspi.StateType.SELECTED)
            # The open page is repeated under every tab header: read it only once.
            if role != n.DOCUMENT and (role != n.TAB or node.checked):
                for i in range(element.get_child_count()):
                    child = element.get_child_at_index(i)
                    child_node = self._snapshot(child) if child else None
                    if child_node:
                        node.add(child_node)
            if role == n.TABLIST:
                self._lift_pages(node)
            return node
        except GLib.Error:
            return None  # element vanished while we were reading it

    @staticmethod
    def _lift_pages(tablist: Node) -> None:
        """Make the open page a sibling of its tab, as it is on Windows.

        GTK nests the page inside the tab header.
        """
        for tab in [c for c in tablist.children if c.role == n.TAB]:
            pages, tab.children = tab.children, []
            for page in pages:
                tablist.add(page)

    @staticmethod
    def _value(element, role: str, name: str) -> str:
        if role == n.COMBO:
            return name.strip()  # 'Credit transfer ' really ends with a blank
        if role == n.TEXT:
            iface = element.get_text_iface()
            if iface:
                return Atspi.Text.get_text(iface, 0, Atspi.Text.get_character_count(iface))
        return ""
