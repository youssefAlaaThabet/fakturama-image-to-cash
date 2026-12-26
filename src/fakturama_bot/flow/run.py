"""The whole image-to-cash flow, in the order of the brief."""
from __future__ import annotations

from ..errors import ManualReview
from ..model import Order
from ..report import Report
from .app import Fakturama
from .debtor import confirm_addresses, create_debtor, select_debtor
from .document import OPEN_ORDER, PAID_INVOICE, UNPAID_INVOICE, complete_line, confirm_saved
from .invoice import complete_invoice
from .order import open_follow_up_invoice, open_order, refuse_duplicate, save_order
from .product import create_product, select_product


def enter_order(app: Fakturama, report: Report, order: Order, allow_duplicate: bool = False) -> dict:
    """Returns the generated document numbers. Raises ManualReview on any doubt."""
    if not allow_duplicate:
        refuse_duplicate(app, report, order)
    editor = open_order(app, report, order)

    if not select_debtor(app, report, editor, order.debtor):
        create_debtor(app, report, order.debtor, order.payment.method)
        if not select_debtor(app, report, editor, order.debtor):
            raise ManualReview("The new Debtor does not appear in the Order's selector")
    confirm_addresses(app, report, editor, order.debtor)

    for position, item in enumerate(order.items, start=1):
        if not select_product(app, report, editor, item):
            create_product(app, report, item)
            if not select_product(app, report, editor, item):
                raise ManualReview(f"The new Product {item.sku} does not appear in the selector")
        complete_line(app, report, editor, position, item)

    save_order(app, report, editor, order)
    invoice = open_follow_up_invoice(app, editor)
    complete_invoice(app, report, invoice, order)

    state = PAID_INVOICE if order.payment.is_paid else UNPAID_INVOICE
    confirm_saved(app, report, invoice.title, state, order)
    confirm_saved(app, report, editor.title, OPEN_ORDER, order, on=order.order_date)
    return {"order": editor.title, "invoice": invoice.title}
