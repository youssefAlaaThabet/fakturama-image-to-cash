"""Draw a second synthetic order image that exercises the other branches:
unpaid, Credit Card, identical addresses, five lines, 7 % and 19 % VAT,
fractional discount, prices whose gross value does not divide back evenly.
It uses another page size, font and spacing than the sample from the brief.

    python dev/make_sample.py samples/order_WEB-2026-0802-B04.png
"""
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS = ("arial.ttf", "Arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
ITEMS = [  # sku, description, qty, unit net, discount %, VAT %
    ("LMP-LED-07", "LED Desk Lamp", "4", "34.50", "0", "19"),
    ("PAP-A4-500", "Copy Paper A4 500 Sheets", "20", "4.15", "5", "19"),
    ("BKS-ERG-11", "Handbook Office Ergonomics", "4", "20.10", "12.5", "7"),
    ("CBL-USB-03", "USB-C Cable 2 m", "6", "7.25", "0", "19"),
    ("DRW-STL-02", "Steel Drawer Unit", "1", "189.00", "15", "19"),
]


def cents(value):
    return value.quantize(Decimal("0.01"), ROUND_HALF_UP)


def font(size):
    for name in FONTS:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    raise SystemExit("No TrueType font found")


def main(target: Path) -> None:
    img = Image.new("RGB", (1240, 1754), "white")
    draw = ImageDraw.Draw(img)
    small, body, bold = font(15), font(23), font(38)

    def pair(x, y, label, value):
        draw.text((x, y), label, font=small, fill="#555")
        draw.text((x, y + 26), value, font=body, fill="#111")

    draw.text((70, 60), "SALES ORDER", font=bold, fill="#222")
    pair(70, 150, "EXTERNAL REFERENCE", "WEB-2026-0802-B04")
    pair(430, 150, "ORDER DATE", "2026-08-02")
    pair(700, 150, "CUSTOMER ID", "CUST-2210")
    pair(960, 150, "CURRENCY", "EUR")
    pair(70, 250, "COMPANY", "Alder & Finch Studio KG")
    pair(70, 330, "CUSTOMER ALIAS", "ALDER-WIEN")
    pair(640, 250, "CONTACT NAME", "Jonas Adler")
    pair(640, 330, "EMAIL", "office@example.com")
    pair(640, 410, "PHONE", "+43 1 5550 7731")
    for x, label in ((70, "BILLING ADDRESS"), (640, "DELIVERY ADDRESS")):
        draw.text((x, 510), label, font=small, fill="#555")
        for i, line in enumerate(("Alder & Finch Studio KG", "Lindengasse 12", "1070 Wien", "Austria")):
            draw.text((x, 540 + 30 * i), line, font=body, fill="#111")
    pair(70, 710, "PAYMENT METHOD", "Credit Card")
    pair(430, 710, "PAID STATUS", "UNPAID")
    pair(700, 710, "PAYMENT DATE", "-")

    edges = (70, 230, 620, 700, 820, 910, 990, 1170)
    heads = ("SKU", "Description", "Qty", "Unit net", "Disc.", "VAT", "Line net")
    draw.rectangle((70, 820, 1170, 862), fill="#333")
    for left, right, head in zip(edges, edges[1:], heads):
        draw.text(((left + right) / 2, 841), head, font=small, fill="white", anchor="mm")
    net, tax = Decimal(0), {}
    for i, (sku, name, qty, price, disc, vat) in enumerate(ITEMS):
        y = 895 + 52 * i
        line = cents(Decimal(qty) * Decimal(price) * (1 - Decimal(disc) / 100))
        net += line
        tax[vat] = tax.get(vat, 0) + line
        for j, text in enumerate((sku, name, qty, price, f"{disc}%", f"{vat}%", str(line))):
            if j == 1:
                draw.text((edges[1] + 12, y), text, font=font(20), fill="#111", anchor="lm")
            else:
                draw.text(((edges[j] + edges[j + 1]) / 2, y), text, font=font(20), fill="#111", anchor="mm")
    vat_total = sum(cents(base * Decimal(rate) / 100) for rate, base in tax.items())
    for x, label, value in ((250, "NET TOTAL", net), (620, "VAT TOTAL", vat_total),
                            (990, "GROSS TOTAL", net + vat_total)):
        draw.text((x, 1220), label, font=small, fill="#555", anchor="mm")
        draw.text((x, 1256), f"EUR {value}", font=font(27), fill="#111", anchor="mm")
    img.save(target)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
