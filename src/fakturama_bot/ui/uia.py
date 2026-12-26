"""Microsoft UI Automation provider: the production backend (Windows)."""
from __future__ import annotations

import comtypes
import uiautomation as auto

from . import node as n
from .node import Node, Rect

T = auto.ControlType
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
NOWHERE = Rect(0, 0, 0, 0)


class UiaProvider:
    def __init__(self, title_prefix: str = "Fakturama - "):
        # Without this, element rectangles, screenshots and mouse coordinates
        # disagree on any display that is not scaled to 100 %.
        auto.SetProcessDpiAwareness(2)
        self.title_prefix = title_prefix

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
            node = self._snapshot(top, found) if pid == process else None
            if node:
                found.append(node)
        return [node for node in found if not node.rect.empty]

    def _snapshot(self, control, dialogs: list[Node]) -> Node | None:
        try:
            role = self._role(control)
            name = (control.Name or "").split("\t")[0].strip()  # 'Close\tCtrl+W'
            if role == n.LABEL and not name:
                role = n.ICON  # an SWT Label showing only an image
            box = control.BoundingRectangle
            rect = Rect(box.left, box.top, box.right, box.bottom)
            if role == n.LISTITEM and control.IsOffscreen:
                rect = NOWHERE  # scrolled out of a drop-down, but it still counts
            if rect.empty and role not in CONTAINERS:
                return None
            node = Node(role=role, name=name, rect=rect, hint=control.HelpText or "",
                        value=self._value(control, role), enabled=bool(control.IsEnabled),
                        checked=self._checked(control, role), raw=control)
            if role in LEAVES or (role == n.COMBO and not self._expanded(control)):
                return node
            for child in control.GetChildren():
                child_node = self._snapshot(child, dialogs)
                if child_node is None:
                    continue
                if child_node.role == n.WINDOW:
                    dialogs.append(child_node)
                elif role != n.COMBO or child_node.role == n.MENU:
                    node.add(child_node)  # of a combo only its list, not its inner edit
            return node
        except comtypes.COMError:
            return None  # element vanished while we were reading it

    @staticmethod
    def _role(control) -> str:
        kind = control.ControlType
        if kind == T.DocumentControl and (control.ClassName or "").lower().startswith(("edit", "richedit")):
            return n.TEXT  # Windows may report a multi-line text field as a document
        if kind == T.ListControl:
            return n.MENU  # hangs below its combo box and is not clipped by it
        return ROLES.get(kind, n.PANE)

    @staticmethod
    def _value(control, role: str) -> str:
        if role not in (n.TEXT, n.COMBO):
            return ""
        pattern = control.GetPattern(auto.PatternId.ValuePattern)
        value = (pattern.Value or "").replace("\r\n", "\n") if pattern else ""
        return value.strip() if role == n.COMBO else value

    @staticmethod
    def _checked(control, role: str) -> bool:
        """Ticked (checkbox) or in front (tab)."""
        if role == n.CHECKBOX:
            pattern = control.GetPattern(auto.PatternId.TogglePattern)
            return bool(pattern and pattern.ToggleState == auto.ToggleState.On)
        if role == n.TAB:
            pattern = control.GetPattern(auto.PatternId.SelectionItemPattern)
            if pattern and pattern.IsSelected:
                return True
            # Eclipse draws its own tabs and publishes them through the older MSAA.
            legacy = control.GetPattern(auto.PatternId.LegacyIAccessiblePattern)
            return bool(legacy and legacy.State & auto.AccessibleState.Selected)
        return False

    @staticmethod
    def _expanded(control) -> bool:
        pattern = control.GetPattern(auto.PatternId.ExpandCollapsePattern)
        return bool(pattern and pattern.ExpandCollapseState == auto.ExpandCollapseState.Expanded)
