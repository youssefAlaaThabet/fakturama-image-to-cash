"""Select a Product from the open Order, or create it and return (brief 3.1 - 3.12)."""
from __future__ import annotations

from ..errors import ManualReview
from ..model import Item
from ..report import Report
from ..ui import grounding as g
from ..ui.grid import PRODUCTS, Row
from .app import Editor, Fakturama, SelectorDialog
from .vat import ensure_vat

DIALOG = "Select a product"


def match(rows: list[Row], item: Item) -> Row | None:
    """The single row with this exact SKU, None if absent, else ManualReview."""
    exact = [r for r in rows if r["Item No."] == item.sku]
    if not exact:
        return None
    if len(exact) > 1:
        raise ManualReview(f"{len(exact)} Products share the SKU {item.sku!r}")
    if exact[0]["Name"] != item.description:
        raise ManualReview(f"SKU {item.sku!r} is {exact[0]['Name']!r}, "
                           f"but the image says {item.description!r}")
    return exact[0]


def select_product(app: Fakturama, report: Report, order: Editor, item: Item) -> bool:
    """Try to add the Product to the Order. Returns False if it does not exist."""
    order.activate()
    # First icon below 'Items' opens the selector, the second (green +) adds an empty line.
    dialog = SelectorDialog(app, DIALOG, PRODUCTS).open(
        lambda: g.icons_below(order.page(), "Items")[0])
    rows = dialog.search(item.sku)
    if rows is None:
        # Taken automatically: `complete_line` verifies the SKU on the new line.
        report.step(f"Only match for {item.sku} accepted by the selector", app.s.screenshot())
        return True
    row = match(rows, item)
    if row is None:
        report.step(f"{item.sku} not found in the Order's selector", app.s.screenshot(),
                    [dialog.window().rect])
        dialog.close("Cancel")
        return False
    dialog.grid.click_row(row, "Item No.")
    report.step(f"Exact Product {item.sku} selected", app.s.screenshot(), [dialog.window().rect])
    dialog.close("OK")
    return True


def create_product(app: Fakturama, report: Report, item: Item) -> None:
    # The VAT drop-down is filled when the editor opens, so the rate comes first.
    ensure_vat(app, report, item)
    s = app.s
    editor = app.open_editor(lambda: app.navigate("New product"), "New product")
    s.set_text(editor.field("Item Number"), item.sku)
    s.set_text(editor.field("Name"), item.description)
    s.set_text(editor.field("Description"), item.description, tab=False)  # multi-line
    # VAT first: changing it re-derives the stored net price from the gross price.
    if not s.choose(editor.field("VAT"), item.vat_name):
        raise ManualReview(f"{item.vat_name!r} is not selectable in the Product")
    s.set_number(editor.field("Price (gross)"), item.master_gross_price)
    s.set_number(editor.field("cost price (net)"), 0)
    s.set_number(editor.field("Stock"), 0)
    report.step(f"Create Product {item.sku}", s.screenshot(),
                [editor.field(x)().rect for x in
                 ("Item Number", "Name", "Description", "Price (gross)", "cost price (net)", "VAT", "Stock")],
                gross=item.master_gross_price)
    editor.save()
    editor.close()
