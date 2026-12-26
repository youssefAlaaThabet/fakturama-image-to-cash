"""Exact decimal arithmetic and locale-tolerant number parsing."""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def parse_number(text: str) -> Decimal:
    """Parse '$1,234.50', 'EUR 1.234,50', '-10.00 %', '19%' or '2'.

    The right-most separator is the decimal point, unless it is followed by
    exactly three digits and is the only kind of separator ('1,000' -> 1000).
    """
    cleaned = re.sub(r"[^\d.,\-]", "", text.replace("\u2212", "-"))
    negative = cleaned.startswith("-") or text.strip().startswith("(")
    digits = cleaned.replace("-", "").strip(".,")
    if not re.search(r"\d", digits):
        raise ValueError(f"no number in {text!r}")
    last = max(digits.rfind("."), digits.rfind(","))
    if last >= 0:
        sep, fraction = digits[last], digits[last + 1:]
        other = "," if sep == "." else "."
        grouping = len(fraction) == 3 and other not in digits and digits[:last] != "0"
        if grouping or digits.count(sep) > 1:
            digits = re.sub(r"[.,]", "", digits)
        else:
            digits = re.sub(r"[.,]", "", digits[:last]) + "." + fraction
    value = Decimal(digits)
    return -value if negative else value


def percent_label(rate: Decimal) -> str:
    """Decimal('19.00') -> '19', Decimal('7.5') -> '7.5'."""
    return format(rate.normalize(), "f")
