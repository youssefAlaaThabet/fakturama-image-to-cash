"""Order image -> validated `Order`."""
from __future__ import annotations

from pathlib import Path

from ..errors import ManualReview
from ..model import Order
from . import ocr
from .parser import parse_order
from .validate import ensure_valid

SCALES = (1.5, 2.0)


def extract_order(image: Path) -> Order:
    """Read the image twice and accept it only if both readings agree.

    Amounts are protected by arithmetic (`validate`), but names, streets, SKUs
    and phone numbers have no checksum. Upscaling changes what the OCR sees, so
    an uncertain character tends to be read differently the second time.
    """
    first, second = (parse_order(ocr.read(image, scale)) for scale in SCALES)
    if first != second:
        raise ManualReview("Two OCR readings disagree: " + "; ".join(_differences(first, second)))
    ensure_valid(first)
    return first


def _differences(first: Order, second: Order) -> list[str]:
    def flat(value, path=""):
        if isinstance(value, dict):
            for key, item in value.items():
                yield from flat(item, f"{path}.{key}" if path else key)
        elif isinstance(value, (list, tuple)):
            for index, item in enumerate(value, start=1):
                yield from flat(item, f"{path}[{index}]")
        else:
            yield path, value

    a, b = dict(flat(first.model_dump())), dict(flat(second.model_dump()))
    return [f"{key}: {a.get(key)} / {b.get(key)}" for key in a | b if a.get(key) != b.get(key)]
