"""Lines and totals: shared by the Order and the Invoice, which use one editor."""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal

from ..errors import ManualReview
from ..model import Item, Order
from ..money import cents, parse_number, percent_label
from ..report import Report
from ..ui import grounding as g
from ..ui import node as n
from ..ui.grid import DOCUMENTS, ITEMS, Grid, Row
from ..ui.node import Rect
from .app import Editor, Fakturama

FREE_SHIPPING = "Free of shipping costs"


def items_grid(app: Fakturama, editor: Editor) -> Grid:
    def area() -> Rect:
        return app.s.reveal(lambda: g.canvas(editor.page(), beside="Items")).visible_rect

    return Grid(app.s, area, ITEMS, editable=True)


def vat_percent(cell: str) -> Decimal:
    """The VAT cell copies the whole record: '... taxValue: [0.19] ...'."""
    stored = re.search(r"taxValue: \[([\d.E-]+)\]", cell)
    if not stored:
        raise ManualReview(f"Unreadable VAT cell: {cell!r}")
    return Decimal(stored.group(1)) * 100


def line_problems(row: Row, item: Item) -> list[str]:
    """Everything on a document line that differs from the source image."""
    checks = (
        ("SKU", row["Item No."], item.sku),
        ("name", row["Name"], item.description),
        ("quantity", parse_number(row["Qty."]), item.quantity),
        ("unit price", parse_number(row["U.Price"]), item.unit_net),
        ("VAT", vat_percent(row["VAT"]), item.vat_percent),
        # Fakturama stores a discount as a negative fraction: 10 % is '-0.1'.
        ("discount", abs(parse_number(row["Discount"])) * 100, item.discount_percent),
        ("line price", cents(parse_number(row["Price"])), item.expected_line_net),
    )
    return [f"{what} is {shown}, expected {wanted}" for what, shown, wanted in checks if shown != wanted]


def complete_line(app: Fakturama, report: Report, order: Editor, position: int, item: Item) -> None:
    """Fill the line that was just added as number `position` (brief 3.13 - 3.16)."""
    grid = items_grid(app, order)

    def line() -> Row:
        rows = grid.stable_rows()
        if len(rows) != position or rows[-1]["Item No."] != item.sku:
            raise ManualReview(f"Line {position} should be {item.sku!r}, "
                               f"the Order has {[r['Item No.'] for r in rows]}")
        return rows[-1]

    # Quantity first: changing it later could re-derive the unit price.
    cells = (("Qty.", item.quantity, lambda r: parse_number(r["Qty."])),
             ("U.Price", item.unit_net, lambda r: parse_number(r["U.Price"])),
             ("Discount", item.discount_percent, lambda r: abs(parse_number(r["Discount"])) * 100))
    row = line()
    for column, wanted, read in cells:
        # Always type the price: the product's net price is derived from its rounded
        # gross price (34.50 -> 41.06 -> 34.5042), yet it is shown and copied as 34.50.
        if column == "U.Price" or read(row) != wanted:
            grid.edit_last("Item No.", item.sku, column, percent_label(wanted))
            row = line()
            if read(row) != wanted:
                raise ManualReview(f"{column} of {item.sku} is {row[column]!r}, expected {wanted}")
    problems = line_problems(row, item)
    if problems:
        raise ManualReview(f"Line {item.sku}: {'; '.join(problems)}")
    report.step(f"Line {position} {item.sku} complete", app.s.screenshot(), [grid.area()],
                quantity=item.quantity, net=item.expected_line_net)


def confirm_lines(app: Fakturama, editor: Editor, order: Order) -> Rect:
    grid = items_grid(app, editor)
    rows = grid.stable_rows()
    if len(rows) != len(order.items):
        raise ManualReview(f"{editor.title} has {len(rows)} lines, expected {len(order.items)}")
    problems = [p for row, item in zip(rows, order.items) for p in line_problems(row, item)]
    if problems:
        raise ManualReview(f"{editor.title}: {'; '.join(problems)}")
    return grid.area()


def confirm_totals(app: Fakturama, editor: Editor, order: Order) -> list[Rect]:
    """Overall discount and shipping stay at zero, the totals equal the image."""
    s = app.s
    shipping = editor.field("Shipping", 0)
    if shipping().value != FREE_SHIPPING:
        raise ManualReview(f"Shipping is {shipping().value!r}, expected {FREE_SHIPPING!r}")
    fields = (("Discount", editor.field("Discount"), Decimal(0)),
              ("Shipping", editor.field("Shipping", 1), Decimal(0)),
              ("Total Net", editor.field("Total Net"), order.totals.net),
              ("VAT", editor.field("VAT", roles=(n.TEXT,)), order.totals.vat),
              ("Total", editor.field("Total"), order.totals.gross))
    for label, field, wanted in fields:
        try:
            s.wait(lambda: parse_number(field().value) == wanted, label, timeout=4)
        except ManualReview:
            raise ManualReview(f"{editor.title}: {label} is {field().value!r}, "
                               f"expected {wanted}") from None
    return [field().visible_rect for _, field, _ in fields if not field().visible_rect.empty]


# (type icon, state icon) as the Documents table copies them.
OPEN_ORDER = ("ICON_ORDER", "COMMAND_ORDER_PENDING")      # shown as 'open'
PAID_INVOICE = ("ICON_INVOICE", "COMMAND_CHECKED")        # shown as 'paid'
UNPAID_INVOICE = ("ICON_INVOICE", "COMMAND_ERROR")        # shown as 'unpaid'


def confirm_saved(app: Fakturama, report: Report, number: str, expected: tuple[str, str],
                  order: Order, on: date | None = None) -> None:
    """Exactly one row in Data > Documents, with the right type, state and total."""
    documents = app.open_list("Documents", DOCUMENTS)
    # The search covers name, address and reference, but not the document number.
    category = "Orders" if expected == OPEN_ORDER else "Invoices"
    app.s.wait(lambda: documents.categories(category), f"document category {category!r}")
    rows = [r for r in documents.search(order.reference, category) if r["Document"] == number]
    if len(rows) != 1:
        raise ManualReview(f"{len(rows)} documents are numbered {number!r}, expected one")
    row = rows[0]
    checks = (("type and state", (row["Type"], row["State"]), expected),
              ("Cust.Ref.", row["Cust.Ref."], order.reference),
              ("total", cents(parse_number(row["Total"])), order.totals.gross),
              *([("date", parse_java_date(row["Date"]), on)] if on else []))
    problems = [f"{what} is {shown}, expected {wanted}" for what, shown, wanted in checks if shown != wanted]
    if problems:
        raise ManualReview(f"Saved document {number}: {'; '.join(problems)}")
    report.step(f"{number} saved and listed", app.s.screenshot(), [documents.grid.area()],
                state=row["State"], total=row["Total"])


def parse_java_date(text: str) -> date:
    """'Tue Jul 14 00:00:00 UTC 2026': java.util.Date.toString, always English."""
    _, month, day, _, _, year = text.split()
    return datetime.strptime(f"{month} {day} {year}", "%b %d %Y").date()
