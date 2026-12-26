"""VAT rates: reuse one exact 'VAT n%' entry or create it (brief 3.4 - 3.6)."""
from __future__ import annotations

from decimal import Decimal

from ..errors import ManualReview
from ..model import Item
from ..money import parse_number
from ..report import Report
from ..ui.grid import VATS
from .app import Fakturama

CODE_LABEL, STANDARD_RATE = "VAT code (E-Invoice)", "S (Standard rate)"


def ensure_vat(app: Fakturama, report: Report, item: Item) -> None:
    s, name, percent = app.s, item.vat_name, item.vat_percent
    vats = app.open_list("VATs", VATS)
    exact = [r for r in vats.search(name) if r["Name"] == name]
    if len(exact) > 1:
        raise ManualReview(f"{len(exact)} VAT rates are named {name!r}")

    if exact:
        # The table copies the stored fraction: 19 % is '0.19'.
        if parse_number(exact[0]["Value"]) * 100 != percent:
            raise ManualReview(f"{name!r} exists with value {exact[0]['Value']}")
        # The e-invoice code is not a table column, only the editor shows it.
        point = vats.grid.click_row(exact[0], "Name")
        editor = app.open_editor(lambda: s.double_click_at(*point), name)
        code = s.wait(lambda: editor.field(CODE_LABEL)().value, "VAT code")
        if code != STANDARD_RATE:
            raise ManualReview(f"{name!r} exists with VAT code {code!r}")
        report.step(f"{name} exists and matches", s.screenshot(), [editor.field(CODE_LABEL)().rect])
        editor.close()
        return

    editor = app.open_editor(vats.add, "New TAX Rate", "New VAT")
    s.set_text(editor.field("Name"), name)
    s.set_text(editor.field("Description"), name)
    if not s.choose(editor.field(CODE_LABEL), STANDARD_RATE):
        raise ManualReview(f"VAT code {STANDARD_RATE!r} is not offered")
    s.set_number(editor.field("Value"), Decimal(percent))
    report.step(f"Create {name}", s.screenshot(),
                [editor.field(x)().rect for x in ("Name", "Description", CODE_LABEL, "Value")])
    editor.save()
    editor.close()
