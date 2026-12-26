"""Verify the linked Invoice, record the payment and save it (brief 5.1 - 5.7)."""
from __future__ import annotations

from ..errors import ManualReview
from ..model import Order
from ..money import parse_number
from ..report import Report
from ..ui import grounding as g
from ..ui import node as n
from ..ui.session import parse_ui_date
from . import document
from .app import Editor, Fakturama
from .debtor import confirm_addresses


def complete_invoice(app: Fakturama, report: Report, editor: Editor, order: Order) -> None:
    s = app.s
    _confirm_copied(app, report, editor, order)

    method = editor.field("paid", roles=(n.COMBO,))
    if not s.choose(method, order.payment.method):
        raise ManualReview(f"Payment method {order.payment.method!r} is not available in the Invoice")

    paid = lambda: g.find(editor.page(), n.CHECKBOX, "paid")  # noqa: E731
    s.set_checkbox(paid, order.payment.is_paid)
    marked = [paid, method]
    if order.payment.is_paid:
        # These two fields only exist while 'paid' is ticked.
        s.wait(editor.field("at"), "payment date field")
        s.set_date(editor.field("at"), order.payment.paid_on)
        if parse_number(editor.field("Value")().value) != order.totals.gross:
            s.set_number(editor.field("Value"), order.totals.gross)
        marked += [editor.field("at"), editor.field("Value")]
    if method().value != order.payment.method:
        raise ManualReview(f"The payment method changed to {method().value!r}")
    report.step("Invoice payment recorded", s.screenshot(), [f().visible_rect for f in marked],
                method=order.payment.method, status=order.payment.status, on=order.payment.paid_on)
    editor.save()


def _confirm_copied(app: Fakturama, report: Report, editor: Editor, order: Order) -> None:
    """Everything the follow-up action should have carried over from the Order."""
    checks = (
        ("Cust.Ref.", editor.field("Cust.Ref.")().value, order.reference),
        ("Order Date", parse_ui_date(editor.field("Order Date")().value), order.order_date),
        ("price mode", editor.field("Date", roles=(n.COMBO,))().value, "Net"),
        ("VAT mode", editor.field("VAT", roles=(n.COMBO,))().value, "With VAT"),
    )
    problems = [f"{what} is {shown}, expected {wanted}" for what, shown, wanted in checks if shown != wanted]
    if problems:
        raise ManualReview(f"New Invoice: {'; '.join(problems)}")
    lines = document.confirm_lines(app, editor, order)
    totals = document.confirm_totals(app, editor, order)
    confirm_addresses(app, report, editor, order.debtor)
    report.step("Linked Invoice carries the Order's data", app.s.screenshot(),
                [lines, *totals, editor.field("Cust.Ref.")().rect, editor.field("Order Date")().rect],
                number=editor.field("No.")().value)
