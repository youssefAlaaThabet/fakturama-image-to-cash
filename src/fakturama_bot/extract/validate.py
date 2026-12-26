"""Cross-check the extracted order against itself before touching Fakturama.

A purchase order is redundant: line totals, VAT and the grand total can all be
recomputed. One misread digit in any amount breaks at least one equation.
"""
from __future__ import annotations

import re
from collections import defaultdict
from decimal import Decimal

from ..errors import ManualReview
from ..model import Order
from ..money import CENT, cents

PAYMENT_CODES = {
    "Bank Transfer": "Credit transfer",
    "Credit Card": "Credit card",
    "SEPA Direct Debit": "SEPA direct debit",
}


def find_problems(order: Order) -> list[str]:
    problems: list[str] = []

    def check(ok: bool, message: str) -> None:
        if not ok:
            problems.append(message)

    check(bool(order.items), "no item rows found")
    skus = [item.sku for item in order.items]
    check(len(set(skus)) == len(skus), f"duplicate SKU in {skus}")

    vat_base: dict[Decimal, Decimal] = defaultdict(Decimal)
    for item in order.items:
        check(item.quantity > 0, f"{item.sku}: quantity {item.quantity}")
        check(0 <= item.discount_percent <= 100, f"{item.sku}: discount {item.discount_percent}")
        check(abs(item.expected_line_net - item.line_net) <= CENT,
              f"{item.sku}: line is {item.line_net}, expected {item.expected_line_net}")
        vat_base[item.vat_percent] += item.line_net

    net = sum((item.line_net for item in order.items), Decimal(0))
    vat = sum((cents(base * rate / 100) for rate, base in vat_base.items()), Decimal(0))
    totals = order.totals
    check(net == totals.net, f"net total is {totals.net}, lines add up to {net}")
    check(abs(vat - totals.vat) <= CENT, f"VAT total is {totals.vat}, expected {vat}")
    check(totals.net + totals.vat == totals.gross,
          f"gross total is {totals.gross}, expected {totals.net + totals.vat}")

    check(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", order.debtor.email) is not None,
          f"invalid e-mail {order.debtor.email!r}")
    check(order.payment.method in PAYMENT_CODES,
          f"payment method {order.payment.method!r} has no payment code mapping")
    check(not order.payment.is_paid or order.payment.paid_on is not None,
          "status is PAID but there is no payment date")
    return problems


def ensure_valid(order: Order) -> None:
    problems = find_problems(order)
    if problems:
        raise ManualReview("Extraction failed validation: " + "; ".join(problems))
