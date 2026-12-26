"""Terms of payment: reuse one exact entry or create it (brief 2.10.x)."""
from __future__ import annotations

from ..errors import ManualReview
from ..extract.validate import PAYMENT_CODES
from ..money import parse_number
from ..report import Report
from ..ui.grid import PAYMENTS
from .app import Fakturama

# Fakturama 2.2.1 lacks the English text for this label and prints the raw key.
CODE_LABEL = ("Payment code", "!editorPaymentPaymentcode!")


def ensure_payment_method(app: Fakturama, report: Report, method: str) -> None:
    s = app.s
    payments = app.open_list("terms of payment", PAYMENTS)
    exact = [r for r in payments.search(method) if r["Name"] == method]
    if len(exact) > 1:
        raise ManualReview(f"{len(exact)} payment methods are named {method!r}")
    if exact:
        terms = [exact[0][c] for c in ("Discount", "Disc. Days", "Net Days")]
        if any(parse_number(t) != 0 for t in terms if t):
            raise ManualReview(f"Payment method {method!r} exists with other terms: {terms}")
        # The payment code is not a table column, only the editor shows it.
        point = payments.grid.click_row(exact[0], "Name")
        editor = app.open_editor(lambda: s.double_click_at(*point), method)
        code = s.wait(lambda: editor.field(CODE_LABEL)().value, "payment code")
        if code != PAYMENT_CODES[method]:
            raise ManualReview(f"Payment method {method!r} exists with payment code {code!r}")
        report.step(f"Payment method {method} exists and matches", s.screenshot(),
                    [editor.field(CODE_LABEL)().rect])
        editor.close()
        return

    editor = app.open_editor(payments.add, "New Term of Payment")
    s.set_text(editor.field("Name"), method)
    s.set_text(editor.field("Description"), method)
    if not s.choose(editor.field(CODE_LABEL), PAYMENT_CODES[method]):
        raise ManualReview(f"Payment code {PAYMENT_CODES[method]!r} is not offered")
    for label in ("Cash discount", "Discount Days", "Net Days"):
        s.set_number(editor.field(label), 0)
    report.step(f"Create payment method {method}", s.screenshot(),
                [editor.field(x)().rect for x in ("Name", "Description", CODE_LABEL)])
    editor.save()
    editor.close()
