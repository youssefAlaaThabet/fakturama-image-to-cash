"""Create, verify and save the Order (brief 1.3 - 1.8 and 4.1 - 4.7)."""
from __future__ import annotations

from ..errors import ManualReview
from ..model import Order
from ..report import Report
from ..ui import grounding as g
from ..ui import node as n
from ..ui.grid import DOCUMENTS
from . import document
from .app import INVOICE_BUTTON, ORDER_BUTTON, Editor, Fakturama
from .debtor import confirm_addresses

NEW_ORDER, NEW_INVOICE = "New Order", "New Invoice"


def refuse_duplicate(app: Fakturama, report: Report, order: Order) -> None:
    """The external reference identifies the order: never enter it twice."""
    documents = app.open_list("Documents", DOCUMENTS)
    known = [r["Document"] for category in ("Orders", "Invoices")
             for r in documents.search(order.reference, category)
             if r["Cust.Ref."] == order.reference]
    if known:
        raise ManualReview(f"{order.reference} was already entered as {', '.join(known)} "
                           "(use --allow-duplicate to enter it again)")
    report.step("No earlier document with this reference")


def open_order(app: Fakturama, report: Report, order: Order) -> Editor:
    s = app.s
    editor = app.open_editor(lambda: s.click(app.toolbar_button(ORDER_BUTTON)), NEW_ORDER)
    s.set_date(editor.field("Date"), order.order_date)
    s.set_text(editor.field("Cust.Ref."), order.reference)
    # The price mode has no label of its own; it is the next control after Date.
    price_mode = editor.field("Date", roles=(n.COMBO,))
    if not s.choose(price_mode, "Net"):
        raise ManualReview("The Order offers no 'Net' price mode")
    vat_mode = editor.field("VAT", roles=(n.COMBO,))
    if vat_mode().value != "With VAT":
        raise ManualReview(f"The Order's VAT mode is {vat_mode().value!r}, expected 'With VAT'")
    report.step("New Order with date, reference and Net prices", s.screenshot(),
                [f().rect for f in (editor.field("Date"), editor.field("Cust.Ref."), price_mode, vat_mode)],
                number=editor.field("No.")().value)
    return editor


def save_order(app: Fakturama, report: Report, editor: Editor, order: Order) -> None:
    editor.activate()
    lines = document.confirm_lines(app, editor, order)
    totals = document.confirm_totals(app, editor, order)
    confirm_addresses(app, report, editor, order.debtor)
    report.step("Order lines and totals match the image", app.s.screenshot(), [lines, *totals],
                net=order.totals.net, vat=order.totals.vat, total=order.totals.gross)
    editor.save()  # renames the tab to the document number
    document.confirm_saved(app, report, editor.title, document.OPEN_ORDER, order, on=order.order_date)


def open_follow_up_invoice(app: Fakturama, editor: Editor) -> Editor:
    """The button inside the Order: the toolbar's Invoice would lose the link."""
    editor.activate()
    button = lambda: g.find(editor.page(), n.BUTTON, INVOICE_BUTTON)  # noqa: E731
    app.s.wait(lambda: button().enabled, "follow-up Invoice button")
    return app.open_editor(lambda: app.s.click(app.s.reveal(button)), NEW_INVOICE)
