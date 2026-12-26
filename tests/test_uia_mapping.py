"""The Windows provider's tree translation, with a stand-in for the UIA library.

This proves our mapping rules, not the behaviour of Windows or Fakturama there.
"""
import importlib
import sys
from types import ModuleType, SimpleNamespace as NS

import pytest

from fakturama_bot.ui import node as n

KINDS = ("Window Pane TabItem Tab Text Hyperlink Image Button SplitButton CheckBox Edit ComboBox List "
         "ListItem TreeItem MenuItem Menu MenuBar Document Group ScrollBar TitleBar Thumb").split()


class Control:
    HelpText, IsEnabled, ProcessId = "", True, 7

    def __init__(self, kind, name="", box=(0, 0, 100, 20), *children, cls="", off=False, **patterns):
        self.ControlType, self.Name, self.ClassName, self.IsOffscreen = kind, name, cls, off
        self.BoundingRectangle = NS(**dict(zip(("left", "top", "right", "bottom"), box)))
        self.children, self.patterns = children, patterns

    def GetChildren(self):
        return list(self.children)

    def GetPattern(self, pattern_id):
        return self.patterns.get(pattern_id)


@pytest.fixture
def uia(monkeypatch):
    auto, com = ModuleType("uiautomation"), ModuleType("comtypes")
    auto.ControlType = NS(**{f"{k}Control": k for k in KINDS})
    auto.PatternId = NS(**{f"{p}Pattern": p for p in
                           ("Value", "Toggle", "SelectionItem", "LegacyIAccessible", "ExpandCollapse")})
    auto.ToggleState, auto.ExpandCollapseState = NS(On=1), NS(Expanded=1)
    auto.AccessibleState = NS(Selected=2)
    auto.SetProcessDpiAwareness = lambda _: None
    com.COMError = type("COMError", (Exception,), {})
    monkeypatch.setitem(sys.modules, "uiautomation", auto)
    monkeypatch.setitem(sys.modules, "comtypes", com)
    monkeypatch.delitem(sys.modules, "fakturama_bot.ui.uia", raising=False)
    module = importlib.import_module("fakturama_bot.ui.uia")

    def read(*children):
        main = Control("Window", "Fakturama - C:\\data", (0, 0, 800, 600), *children)
        auto.GetRootControl = lambda: Control("Pane", "", (0, 0, 800, 600), main)
        return module.UiaProvider().windows()

    yield read
    sys.modules.pop("fakturama_bot.ui.uia", None)


def roles(window):
    return [(x.role, x.name) for x in window.walk()][1:]


def test_owned_dialog_becomes_its_own_window(uia):
    windows = uia(Control("Window", "Select a product", (100, 100, 400, 300), Control("Button", "OK")),
                  Control("Text", "Items"))
    assert [w.name for w in windows] == ["Select a product", "Fakturama - C:\\data"]
    assert roles(windows[1]) == [(n.LABEL, "Items")]


def test_furniture_is_not_descended_into(uia):
    [main] = uia(Control("TitleBar", "", (0, 0, 800, 20), Control("Button", "Close")),
                 Control("Pane", "", (0, 20, 800, 600), Control("ScrollBar", "", (780, 20, 800, 600), Control("Button"))))
    assert roles(main) == [(n.OTHER, ""), (n.PANE, ""), (n.OTHER, "")]


def test_labels_icons_and_menu_accelerators(uia):
    [main] = uia(Control("Text", ""), Control("MenuItem", "Close\tCtrl+W"),
                 Control("Document", "", cls="Edit", Value=NS(Value="a\r\nb")))
    assert roles(main) == [(n.ICON, ""), (n.MENU, "Close"), (n.TEXT, "")]
    assert main.children[2].value == "a\nb"


@pytest.mark.parametrize("patterns, front", [
    ({"SelectionItem": NS(IsSelected=True)}, True), ({"LegacyIAccessible": NS(State=2 | 4)}, True),
    ({"LegacyIAccessible": NS(State=4)}, False), ({}, False)])
def test_tab_in_front(uia, patterns, front):
    [main] = uia(Control("TabItem", "PO000001", **patterns))
    assert main.children[0].checked is front


def test_combo_shows_entries_only_while_open(uia):
    def combo(state):
        entries = [Control("ListItem", "Austria"), Control("ListItem", "Germany", off=True)]
        return Control("ComboBox", "", (0, 0, 100, 20), Control("Edit", "inner"),
                       Control("List", "", (0, 20, 100, 90), *entries),
                       Value=NS(Value="Credit transfer "), ExpandCollapse=NS(ExpandCollapseState=state))

    [closed] = uia(combo(0))
    assert roles(closed) == [(n.COMBO, "")] and closed.children[0].value == "Credit transfer"
    [opened] = uia(combo(1))
    austria, germany = [x for x in opened.walk() if x.role == n.LISTITEM]
    assert not austria.visible_rect.empty and germany.visible_rect.empty
