"""Turn OCR boxes into an Order using layout relationships, not pixel positions.

Every value is found relative to its printed label ("the text directly below
ORDER DATE"), and distances are measured in multiples of the label's own height.
The same rules therefore hold for another resolution, crop or margin.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from difflib import SequenceMatcher

from ..errors import ManualReview
from ..model import Address, Debtor, Item, Order, Payment, Totals
from ..money import parse_number
from .ocr import Word

MIN_CONFIDENCE = 0.80
DATE_FORMATS = ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y")
NUMERIC_COLUMNS = {
    "quantity": "qty", "unit_net": "unitnet", "discount": "disc",
    "vat": "vat", "line_net": "linenet",
}


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.casefold())


class Page:
    def __init__(self, words: list[Word]):
        self.words = words

    def label(self, text: str) -> Word:
        """The best box for a printed label, tolerating small OCR slips."""
        wanted = _key(text)
        scored = [(SequenceMatcher(None, _key(w.text), wanted).ratio(), w) for w in self.words]
        best = max((s for s, _ in scored), default=0)
        if best < 0.85:
            raise ManualReview(f"Label {text!r} not found on the order image")
        # Same text twice (section title and label): prefer the topmost.
        return min((w for s, w in scored if s == best), key=lambda w: w.top)

    def _below(self, label: Word, centered: bool) -> list[Word]:
        h = label.height
        aligned = (
            (lambda w: abs(w.cx - label.cx) < 3 * h) if centered
            else (lambda w: abs(w.left - label.left) < 1.2 * h)
        )
        found = [w for w in self.words if w is not label and w.cy > label.bottom and aligned(w)]
        return sorted(found, key=lambda w: w.top)

    def value(self, label_text: str, centered: bool = False) -> str:
        label = self.label(label_text)
        below = self._below(label, centered)
        if not below or below[0].top - label.bottom > 3 * label.height:
            raise ManualReview(f"No value printed below {label_text!r}")
        if below[0].score < MIN_CONFIDENCE:
            raise ManualReview(
                f"Low OCR confidence for {label_text!r}: {below[0].text!r} ({below[0].score:.2f})")
        return below[0].text

    def block(self, label_text: str) -> list[str]:
        """Consecutive lines below a label, ending at the first large gap."""
        label = self.label(label_text)
        lines, bottom = [], label.bottom
        for word in self._below(label, centered=False):
            if word.top - bottom > 2 * label.height:
                break
            if word.score < MIN_CONFIDENCE:
                raise ManualReview(f"Low OCR confidence in {label_text!r}: {word.text!r}")
            lines.append(word.text)
            bottom = word.bottom
        return lines


def parse_date(text: str) -> date:
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            continue
    raise ManualReview(f"Unrecognized date {text!r}")


def parse_address(lines: list[str]) -> Address:
    """name / street / [extra lines] / 'ZIP City' / country."""
    if len(lines) < 4:
        raise ManualReview(f"Incomplete address: {lines}")
    match = re.fullmatch(r"([A-Z]{0,2}-?\d[\d\- ]*)\s+(\D.*)", lines[-2])
    if not match:
        raise ManualReview(f"Cannot split ZIP and city in {lines[-2]!r}")
    return Address(name=lines[0], street=lines[1], specification=", ".join(lines[2:-2]),
                   zip=match[1], city=match[2], country=lines[-1])


def _table_items(page: Page) -> list[Item]:
    sku_head = page.label("SKU")
    header = [w for w in page.words if abs(w.cy - sku_head.cy) < 1.2 * sku_head.height]

    def column(name: str) -> Word:
        hits = [w for w in header if _key(w.text).startswith(name)]
        if not hits:
            raise ManualReview(f"Items table has no {name!r} column")
        return hits[0]

    columns = {field: column(name) for field, name in NUMERIC_COLUMNS.items()}
    table_end = page.label("NET TOTAL").top
    body = [w for w in page.words if sku_head.bottom + 0.5 * sku_head.height < w.cy < table_end]

    # The SKU cell defines a row. Everything else joins the vertically nearest row.
    skus = [w for w in body if w.left < sku_head.cx < w.right]
    rows: dict[Word, list[Word]] = {s: [] for s in skus}
    for word in body:
        if skus and word not in rows:
            rows[min(skus, key=lambda s: abs(s.cy - word.cy))].append(word)

    items = []
    for sku, cells in rows.items():
        def numeric(field: str) -> str:
            head = columns[field]
            hits = [c for c in cells if abs(c.cx - head.cx) < 1.5 * head.height]
            if len(hits) != 1 or hits[0].score < MIN_CONFIDENCE:
                raise ManualReview(f"Item {sku.text}: cannot read column {field!r}")
            return hits[0].text

        text = [c for c in cells if c.left > sku.right and c.right < columns["quantity"].left]
        text.sort(key=lambda w: (round(w.cy / w.height), w.left))
        if not text or min(c.score for c in [sku, *text]) < MIN_CONFIDENCE:
            raise ManualReview(f"Item {sku.text}: SKU or description is not readable")
        items.append((sku.cy, Item(
            sku=sku.text, description=" ".join(c.text for c in text),
            quantity=parse_number(numeric("quantity")),
            unit_net=parse_number(numeric("unit_net")),
            vat_percent=parse_number(numeric("vat")),
            discount_percent=abs(parse_number(numeric("discount"))),
            line_net=parse_number(numeric("line_net")))))
    return [item for _, item in sorted(items, key=lambda pair: pair[0])]


def parse_order(words: list[Word]) -> Order:
    page = Page(words)
    contact = page.value("CONTACT NAME").split()
    if len(contact) < 2:
        raise ManualReview(f"Cannot split contact name {contact}")
    status = page.value("PAID STATUS")
    is_paid = status.strip().upper() == "PAID"
    return Order(
        reference=page.value("EXTERNAL REFERENCE"),
        order_date=parse_date(page.value("ORDER DATE")),
        currency=page.value("CURRENCY"),
        debtor=Debtor(
            company=page.value("COMPANY"),
            first_name=" ".join(contact[:-1]), last_name=contact[-1],
            alias=page.value("CUSTOMER ALIAS"),
            email=page.value("EMAIL"), phone=page.value("PHONE"),
            billing=parse_address(page.block("BILLING ADDRESS")),
            delivery=parse_address(page.block("DELIVERY ADDRESS"))),
        payment=Payment(
            method=page.value("PAYMENT METHOD"), status=status,
            paid_on=parse_date(page.value("PAYMENT DATE")) if is_paid else None),
        items=tuple(_table_items(page)),
        totals=Totals(
            net=parse_number(page.value("NET TOTAL", centered=True)),
            vat=parse_number(page.value("VAT TOTAL", centered=True)),
            gross=parse_number(page.value("GROSS TOTAL", centered=True))))
