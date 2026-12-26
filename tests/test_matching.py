"""Business decisions: reuse, create, or stop for a person."""
from datetime import date
from decimal import Decimal

import pytest

pytest.importorskip("botcity.core", reason="flow modules need BotCity")

from fakturama_bot.errors import ManualReview  # noqa: E402
from fakturama_bot.flow import debtor as debtors  # noqa: E402
from fakturama_bot.flow import product as products  # noqa: E402
from fakturama_bot.flow.document import line_problems, parse_java_date  # noqa: E402
from fakturama_bot.model import Address, Debtor, Item  # noqa: E402

HOME = Address(name="Northstar Office GmbH", street="Friedrichstrasse 88", zip="10117", city="Berlin", country="Germany")
DEBTOR = Debtor(company="Northstar Office GmbH", first_name="Marta", last_name="Klein", alias="N",
                email="a@example.com", phone="1", billing=HOME, delivery=HOME)
CHAIR = Item(sku="CHR-ERG-01", description="Ergonomic Desk Chair", quantity=2, unit_net=Decimal("250"),
             vat_percent=19, discount_percent=10, line_net=Decimal("450"))


def address(**change):
    return {"No.": "CUST000001", "First Name": "Marta", "Name": "Klein", "Company": "Northstar Office GmbH",
            "ZIP": "10117", "City": "Berlin", **change}


def test_debtor_match():
    assert debtors.match([], DEBTOR) is None
    assert debtors.match([address(Company="Northstar Office GmbH & Co")], DEBTOR) is None
    assert debtors.match([address(), address(Name="Kleinert")], DEBTOR) == address()


@pytest.mark.parametrize("rows", [[address(), address()], [address(ZIP="10553")]])
def test_ambiguous_or_conflicting_debtor(rows):
    with pytest.raises(ManualReview):
        debtors.match(rows, DEBTOR)


def test_product_match():
    row = {"Item No.": "CHR-ERG-01", "Name": "Ergonomic Desk Chair"}
    assert products.match([{**row, "Item No.": "CHR-ERG-010"}], CHAIR) is None
    assert products.match([row], CHAIR) == row
    for rows in ([row, row], [{**row, "Name": "Bar Stool"}]):
        with pytest.raises(ManualReview):
            products.match(rows, CHAIR)


def test_line_check_uses_the_values_fakturama_copies():
    row = {"Qty.": "2.00", "Item No.": "CHR-ERG-01", "Name": "Ergonomic Desk Chair",
           "VAT": "VAT taxValue: [0.19] code: [S] name: [VAT 19%]",
           "U.Price": "USD 250", "Discount": "-0.1", "Price": "USD 450"}
    assert line_problems(row, CHAIR) == []
    assert line_problems({**row, "Price": "USD 450.02"}, CHAIR) == ["line price is 450.02, expected 450.00"]
    assert line_problems({**row, "Item No.": "CHR-ERG-010"}, CHAIR)


def test_java_date():
    assert parse_java_date("Tue Jul 14 00:00:00 UTC 2026") == date(2026, 7, 14)
