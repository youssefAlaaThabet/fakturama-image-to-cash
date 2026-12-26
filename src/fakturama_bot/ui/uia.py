"""Microsoft UI Automation provider: the production backend (Windows).

`uiautomation` asks Windows for one property of one control at a time, which
takes seconds for a whole Fakturama window. Its UIA client can also fetch a
complete subtree with all needed properties in a single request, so windows are
read that way.
"""
from __future__ import annotations

import comtypes
import uiautomation as auto

from . import node as n
from .node import Node, Rect

T, P = auto.ControlType, auto.PropertyId
ROLES = {
    T.WindowControl: n.WINDOW, T.TabItemControl: n.TAB, T.TabControl: n.TABLIST,
    T.TextControl: n.LABEL, T.HyperlinkControl: n.LABEL, T.ImageControl: n.ICON,
    T.ButtonControl: n.BUTTON, T.SplitButtonControl: n.BUTTON, T.CheckBoxControl: n.CHECKBOX,
    T.EditControl: n.TEXT, T.ComboBoxControl: n.COMBO, T.ListItemControl: n.LISTITEM,
    T.TreeItemControl: n.TREEITEM, T.MenuItemControl: n.MENU, T.MenuControl: n.MENU,
    T.DocumentControl: n.DOCUMENT, T.GroupControl: n.GROUP,
    # Furniture with children of its own ('Close', 'Line down') that must never be hit.
    T.ScrollBarControl: n.OTHER, T.TitleBarControl: n.OTHER, T.ThumbControl: n.OTHER,
}
CONTAINERS = (n.PANE, n.GROUP, n.WINDOW, n.TABLIST, n.LISTITEM, n.MENU)
LEAVES = (n.OTHER, n.DOCUMENT)
READ = (P.NameProperty, P.ControlTypeProperty, P.ClassNameProperty, P.HelpTextProperty,
        P.BoundingRectangleProperty, P.IsEnabledProperty, P.IsOffscreenProperty,
        P.ValueValueProperty, P.ToggleToggleStateProperty, P.SelectionItemIsSelectedProperty,
        P.LegacyIAccessibleStateProperty, P.ExpandCollapseExpandCollapseStateProperty)
SUBTREE, NO_LIVE_REFERENCE = 7, 0  # TreeScope_Subtree, AutomationElementMode_None
NOWHERE = Rect(0, 0, 0, 0)


class UiaProvider:
    def __init__(self, title_prefix: str = "Fakturama - "):
        # Without this, element rectangles, screenshots and mouse coordinates
        # disagree on any display that is not scaled to 100 %.
        auto.SetProcessDpiAwareness(2)
        self.title_prefix = title_prefix
        client = auto.uiautomation._AutomationClient.instance().IUIAutomation
        self.request = client.CreateCacheRequest()
        self.request.TreeScope = SUBTREE
        self.request.TreeFilter = client.RawViewCondition
        self.request.AutomationElementMode = NO_LIVE_REFERENCE
        for prop in READ:
            self.request.AddProperty(prop)

    def windows(self) -> list[Node]:
        """All windows of the Fakturama process, each as a tree of its own.

        UIA lists a dialog below the window that owns it, so nested windows are
        moved to the top level.
        """
        tops = []
        for top in auto.GetRootControl().GetChildren():
            try:
                tops.append((top, top.Name or "", top.ProcessId))
            except comtypes.COMError:
                pass  # closed while we were listing the windows
        process = next((pid for _, name, pid in tops if name.startswith(self.title_prefix)), None)
        if process is None:
            return []
        found: list[Node] = []
        for top, _, pid in tops:
            if pid != process:
                continue
            try:
                node = self._translate(top.Element.BuildUpdatedCache(self.request), found)
            except comtypes.COMError:
                continue  # closed while we were reading it
            if node:
                found.append(node)
        return [node for node in found if not node.rect.empty]

    def activate(self) -> None:
        """Bring Fakturama in front of whatever covers it."""
        for top in auto.GetRootControl().GetChildren():
            if (top.Name or "").startswith(self.title_prefix):
                top.SetActive()

    def _translate(self, element, dialogs: list[Node]) -> Node | None:
        """One cached UIA element and everything below it."""
        read = element.GetCachedPropertyValue
        role = self._role(read(P.ControlTypeProperty), read(P.ClassNameProperty))
        name = (read(P.NameProperty) or "").split("\t")[0].strip()  # 'Close\tCtrl+W'
        if role == n.LABEL and not name:
            role = n.ICON  # an SWT Label showing only an image
        box = element.CachedBoundingRectangle
        rect = Rect(box.left, box.top, box.right, box.bottom)
        if role == n.LISTITEM and read(P.IsOffscreenProperty):
            rect = NOWHERE  # scrolled out of a drop-down, but it still counts
        if rect.empty and role not in CONTAINERS:
            return None
        node = Node(role=role, name=name, rect=rect, hint=read(P.HelpTextProperty) or "",
                    value=self._value(read, role), checked=self._checked(read, role),
                    enabled=bool(read(P.IsEnabledProperty)))
        closed_combo = (role == n.COMBO and read(P.ExpandCollapseExpandCollapseStateProperty)
                        != auto.ExpandCollapseState.Expanded)
        if role in LEAVES or closed_combo:
            return node
        children = element.GetCachedChildren()
        for i in range(children.Length if children else 0):
            child = self._translate(children.GetElement(i), dialogs)
            if child is None:
                continue
            if child.role == n.WINDOW:
                dialogs.append(child)
            elif role != n.COMBO or child.role == n.MENU:
                node.add(child)  # of a combo only its list, not its inner edit
        return node

    @staticmethod
    def _role(kind: int, class_name: str) -> str:
        if kind == T.DocumentControl and (class_name or "").lower().startswith(("edit", "richedit")):
            return n.TEXT  # Windows may report a multi-line text field as a document
        if kind == T.ListControl:
            return n.MENU  # hangs below its combo box and is not clipped by it
        return ROLES.get(kind, n.PANE)

    @staticmethod
    def _value(read, role: str) -> str:
        if role not in (n.TEXT, n.COMBO):
            return ""
        value = (read(P.ValueValueProperty) or "").replace("\r\n", "\n")
        return value.strip() if role == n.COMBO else value

    @staticmethod
    def _checked(read, role: str) -> bool:
        """Ticked (checkbox) or in front (tab)."""
        if role == n.CHECKBOX:
            return read(P.ToggleToggleStateProperty) == auto.ToggleState.On
        if role == n.TAB:
            # Eclipse draws its own tabs and publishes them through the older MSAA.
            return bool(read(P.SelectionItemIsSelectedProperty)
                        or (read(P.LegacyIAccessibleStateProperty) or 0) & auto.AccessibleState.Selected)
        return False
