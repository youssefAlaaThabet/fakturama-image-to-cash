"""Grounding rules on small hand-made trees shaped like Fakturama's."""
import pytest

from fakturama_bot.errors import ControlNotFound
from fakturama_bot.ui import grounding as g
from fakturama_bot.ui import node as n
from fakturama_bot.ui.node import Node, Rect


def make(role, name, left, top, right, bottom, *children, **kw):
    node = Node(role, name, Rect(left, top, right, bottom), **kw)
    for child in children:
        node.add(child)
    return node


def scaled(node, factor, dx=0, dy=0):
    r = node.rect
    copy = Node(node.role, node.name, Rect(*(round(v * factor + d) for v, d in
                zip((r.left, r.top, r.right, r.bottom), (dx, dy, dx, dy)))), value=node.value)
    for child in node.children:
        copy.add(scaled(child, factor, dx, dy))
    return copy


@pytest.fixture
def order_editor():
    """Two 'VAT' labels (mode and total), unnamed icons, a table beside 'Items'."""
    return make(n.PANE, "", 390, 170, 1900, 700,
                make(n.LABEL, "Date", 861, 190, 892, 206), make(n.TEXT, "", 899, 183, 1019, 213, value="Jul 14, 2026"),
                make(n.COMBO, "Net", 1076, 181, 1371, 215, value="Net"),
                make(n.LABEL, "Addresses", 398, 292, 465, 309),
                make(n.ICON, "", 445, 318, 465, 338), make(n.ICON, "", 445, 346, 465, 366),
                make(n.LABEL, "VAT", 1024, 330, 1048, 347),
                make(n.COMBO, "With VAT", 1054, 322, 1377, 356, value="With VAT"),
                make(n.LABEL, "Items", 392, 385, 429, 402),
                make(n.PANE, "", 437, 386, 1895, 508, make(n.PANE, "", 477, 426, 576, 445,
                                                           make(n.TEXT, "", 477, 426, 576, 445))),
                make(n.PANE, "", 1897, 170, 1903, 497),
                make(n.LABEL, "VAT", 1548, 620, 1572, 637), make(n.TEXT, "", 1577, 614, 1898, 644, value="$108.30"))


@pytest.mark.parametrize("factor, dx, dy", [(1, 0, 0), (1.5, 0, 0), (0.75, 120, 90), (2, -300, 40)])
def test_rules_survive_moving_and_scaling(order_editor, factor, dx, dy):
    root = scaled(order_editor, factor, dx, dy)
    assert g.field_right_of(root, "Date").value == "Jul 14, 2026"
    assert g.field_right_of(root, "Date", nth=1).value == "Net"
    assert g.field_right_of(root, "VAT", roles=(n.COMBO,)).value == "With VAT"
    assert g.field_right_of(root, "VAT", roles=(n.TEXT,)).value == "$108.30"
    icons = g.icons_below(root, "Addresses")
    assert len(icons) == 2 and icons[0].rect.top < icons[1].rect.top
    table = g.canvas(root, beside="Items")
    assert table.rect.width > 10 * table.rect.height  # the table, not the cell or a scrollbar


def test_ambiguity_and_absence_are_errors(order_editor):
    with pytest.raises(ControlNotFound):
        g.find(order_editor, n.LABEL, "VAT")
    with pytest.raises(ControlNotFound):
        g.field_right_of(order_editor, "Due Days")


def test_scrolled_out_popup_entry_is_not_visible():
    entry = make(n.LISTITEM, "Germany", 570, 2400, 760, 2430)
    make(n.WINDOW, "", 564, 0, 769, 1080, make(n.MENU, "", 564, 0, 769, 7000, entry))
    assert entry.visible_rect.empty


def test_menu_entry_is_not_clipped_by_the_menu_title():
    entry = make(n.LISTITEM, "Close", 6, 65, 270, 90)
    make(n.WINDOW, "", 5, 20, 1900, 1075, make(n.PANE, "", 6, 40, 1900, 65, make(n.MENU, "File", 6, 40, 45, 65, entry)))
    assert entry.visible_rect == entry.rect


def test_table_is_found_even_when_scrolled_out_of_view():
    items = make(n.LABEL, "Items", 400, 518, 437, 535)
    table = make(n.PANE, "", 445, 519, 1476, 670)
    page = make(n.PANE, "", 400, 240, 1484, 487, make(n.PANE, "", 400, 240, 1484, 671, items, table))
    assert g.canvas(page, beside="Items") is table
    assert table.visible_rect.height < 0  # the caller scrolls before using it
