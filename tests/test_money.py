from decimal import Decimal

import pytest

from fakturama_bot.money import parse_number, percent_label


@pytest.mark.parametrize("text, expected", [
    ("$678.30", "678.30"), ("EUR 1.234,50", "1234.50"), ("$1,234.50", "1234.50"),
    ("1,000", "1000"), ("0.075", "0.075"), ("0,19", "0.19"), ("-10.00 %", "-10.00"),
    ("USD 251.5", "251.5"), ("19%", "19"), ("2", "2"), ("1.234.567,89", "1234567.89"),
])
def test_parse_number(text, expected):
    assert parse_number(text) == Decimal(expected)


def test_text_without_digits_is_an_error():
    with pytest.raises(ValueError):
        parse_number("n/a")


def test_percent_label():
    assert [percent_label(Decimal(x)) for x in ("19.00", "7.5", "20", "0")] == ["19", "7.5", "20", "0"]
