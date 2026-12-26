"""Runs the real OCR on both sample images."""
from datetime import date
from decimal import Decimal

import pytest
from conftest import SAMPLES
from PIL import Image

from fakturama_bot.errors import ManualReview
from fakturama_bot.extract import extract_order
from fakturama_bot.extract.validate import find_problems


@pytest.fixture(scope="module")
def order():
    return extract_order(SAMPLES / "order_WEB-2026-0714-A17.png")


def test_header_and_payment(order):
    assert (order.reference, order.order_date, order.currency) == ("WEB-2026-0714-A17", date(2026, 7, 14), "EUR")
    assert (order.payment.method, order.payment.is_paid, order.payment.paid_on) == (
        "Bank Transfer", True, date(2026, 7, 18))


def test_debtor(order):
    d = order.debtor
    assert (d.company, d.first_name, d.last_name, d.alias) == (
        "Northstar Office GmbH", "Marta", "Klein", "NORTHSTAR-BERLIN")
    assert (d.email, d.phone) == ("marta.klein@example.test", "+49 30 5550 1420")
    assert (d.billing.street, d.billing.zip, d.billing.city, d.billing.country) == (
        "Friedrichstrasse 88", "10117", "Berlin", "Germany")
    assert (d.delivery.name, d.delivery.street, d.delivery.zip) == (
        "Northstar Office Warehouse", "Beusselstrasse 44", "10553")
    assert not d.same_address


def test_items_and_totals(order):
    assert [(i.sku, i.description, i.quantity, i.unit_net, i.discount_percent, i.line_net) for i in order.items] == [
        ("CHR-ERG-01", "Ergonomic Desk Chair", 2, Decimal("250.00"), 10, Decimal("450.00")),
        ("MAT-DESK-02", "Anti-Fatigue Desk Mat", 3, Decimal("40.00"), 0, Decimal("120.00"))]
    assert [i.master_gross_price for i in order.items] == [Decimal("297.50"), Decimal("47.60")]
    assert (order.totals.net, order.totals.vat, order.totals.gross) == (
        Decimal("570.00"), Decimal("108.30"), Decimal("678.30"))


def test_other_layout_unpaid_same_address_two_vat_rates():
    order = extract_order(SAMPLES / "order_WEB-2026-0802-B04.png")
    assert not order.payment.is_paid and order.payment.paid_on is None  # 'UNPAID' contains 'PAID'
    assert order.debtor.same_address
    assert [i.vat_name for i in order.items] == ["VAT 19%", "VAT 19%", "VAT 7%", "VAT 19%", "VAT 19%"]
    assert order.items[2].discount_percent == Decimal("12.5")


def test_smaller_image_gives_the_same_order(order, tmp_path):
    """No rule depends on the pixel size of the image."""
    with Image.open(SAMPLES / "order_WEB-2026-0714-A17.png") as image:
        image.resize((image.width * 3 // 4, image.height * 3 // 4), Image.LANCZOS).save(tmp_path / "small.png")
    assert extract_order(tmp_path / "small.png") == order


def test_one_misread_amount_is_detected(order):
    item = order.items[0].model_copy(update={"unit_net": Decimal("260.00")})
    broken = order.model_copy(update={"items": (item, order.items[1])})
    assert any("CHR-ERG-01" in p for p in find_problems(broken))
    totals = order.totals.model_copy(update={"gross": Decimal("673.80")})
    assert any("gross" in p for p in find_problems(order.model_copy(update={"totals": totals})))


def test_image_without_an_order_needs_review(tmp_path):
    Image.new("RGB", (800, 600), "white").save(tmp_path / "blank.png")
    with pytest.raises(ManualReview):
        extract_order(tmp_path / "blank.png")
