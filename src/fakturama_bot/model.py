"""The normalized order: the only contract between extraction and the UI flow."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from .money import cents, percent_label


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)


class Address(Frozen):
    name: str
    street: str
    zip: str
    city: str
    country: str
    specification: str = ""


class Debtor(Frozen):
    company: str
    first_name: str
    last_name: str
    alias: str
    email: str
    phone: str
    billing: Address
    delivery: Address

    @property
    def same_address(self) -> bool:
        return self.billing == self.delivery


class Payment(Frozen):
    method: str
    status: str
    paid_on: date | None = None

    @property
    def is_paid(self) -> bool:
        # Exact comparison on purpose: 'UNPAID' and 'NOT PAID' contain 'PAID'.
        return self.status.strip().upper() == "PAID"


class Item(Frozen):
    sku: str
    description: str
    quantity: Decimal
    unit_net: Decimal
    vat_percent: Decimal
    discount_percent: Decimal
    line_net: Decimal

    @property
    def expected_line_net(self) -> Decimal:
        return cents(self.quantity * self.unit_net * (1 - self.discount_percent / 100))

    @property
    def master_gross_price(self) -> Decimal:
        """Product master price. The line discount is deliberately excluded."""
        return cents(self.unit_net * (1 + self.vat_percent / 100))

    @property
    def vat_name(self) -> str:
        return f"VAT {percent_label(self.vat_percent)}%"


class Totals(Frozen):
    net: Decimal
    vat: Decimal
    gross: Decimal


class Order(Frozen):
    reference: str
    order_date: date
    currency: str
    debtor: Debtor
    payment: Payment
    items: tuple[Item, ...]
    totals: Totals
