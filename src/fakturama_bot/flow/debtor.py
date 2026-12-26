"""Select the Debtor from the open Order, or create it and return (brief 2.x)."""
from __future__ import annotations

from collections.abc import Callable

from ..errors import ManualReview
from ..model import Address, Debtor
from ..report import Report
from ..ui import grounding as g
from ..ui import node as n
from ..ui.grid import ADDRESSES, DEBTORS, Row
from ..ui.node import Rect
from .app import Editor, Fakturama, SelectorDialog
from .payment import ensure_payment_method

DIALOG = "Select the address"
# The brief calls these 'Invoice address' / 'Delivery address'; 2.2.1 prints:
INVOICE_ROLE, DELIVERY_ROLE = "Invoice addr.", "Delivery addr."


def match(rows: list[Row], debtor: Debtor) -> Row | None:
    """The single exact row, None if absent, ManualReview if it is not clear."""
    def person(row: Row) -> tuple[str, ...]:
        return row["Company"], row["First Name"], row["Name"]

    wanted = (debtor.company, debtor.first_name, debtor.last_name)
    billing = (debtor.billing.zip, debtor.billing.city)
    exact = [r for r in rows if person(r) == wanted and (r["ZIP"], r["City"]) == billing]
    if len(exact) == 1:
        return exact[0]
    if exact:
        raise ManualReview(f"{len(exact)} identical Debtors named {debtor.company!r}")
    same_person = [r for r in rows if person(r) == wanted]
    if same_person:
        # Creating a second record here would silently duplicate the customer.
        raise ManualReview(f"{debtor.company!r} exists with another address: {same_person}")
    return None


def select_debtor(app: Fakturama, report: Report, order: Editor, debtor: Debtor) -> bool:
    """Try to pick the Debtor in the Order. Returns False if it does not exist."""
    order.activate()
    # First icon below 'Addresses' opens the selector, the second (+) creates.
    dialog = SelectorDialog(app, DIALOG, ADDRESSES).open(
        lambda: g.icons_below(order.page(), "Addresses")[0])
    row = match(dialog.search(debtor.company) or [], debtor)
    if row is None:
        report.step("Debtor not found in the Order's selector", app.s.screenshot(),
                    [dialog.window().rect], searched=debtor.company)
        dialog.close("Cancel")
        return False
    dialog.grid.click_row(row, "No.")
    report.step("Exact Debtor selected", app.s.screenshot(), [dialog.window().rect], no=row["No."])
    dialog.close("OK")
    return True


def create_debtor(app: Fakturama, report: Report, debtor: Debtor, method: str) -> None:
    # The Debtor editor loads its payment list once, when it opens, and never
    # refreshes it. The method must therefore exist before New Contact is clicked.
    ensure_payment_method(app, report, method)
    s = app.s
    editor = app.open_editor(lambda: app.navigate("New Contact"), "New Debtor")
    number = editor.field("Customer ID")().value
    s.set_text(editor.field("Company"), debtor.company, tab=False)  # multi-line: Tab is a character
    s.set_text(editor.field("First Name Last Name", 0), debtor.first_name)
    s.set_text(editor.field("First Name Last Name", 1), debtor.last_name)

    editor.open_inner_tab("Addresses")
    page = _address_page(editor, "Main address")
    _fill_address(app, editor, page, debtor.billing, name=None)
    s.set_text(editor.field("E-Mail", within=page), debtor.email)
    s.set_text(editor.field("Telephone", within=page), debtor.phone)
    roles = [INVOICE_ROLE] + ([DELIVERY_ROLE] if debtor.same_address else [])
    _assign_roles(app, editor, page, roles)
    report.step("Main address with Invoice role", s.screenshot(), [page()])

    if not debtor.same_address:
        s.click(s.reveal(lambda: g.find(s.main(), n.BUTTON, "+", page())))
        page = _address_page(editor, "additional address #1")
        extra = debtor.delivery.name if debtor.delivery.name != debtor.company else None
        _fill_address(app, editor, page, debtor.delivery, name=extra)
        _assign_roles(app, editor, page, [DELIVERY_ROLE])
        report.step("Separate address with Delivery role", s.screenshot(), [page()])

    page = editor.open_inner_tab("Miscellaneous")
    s.set_text(editor.field("Alias name", within=page), debtor.alias)
    s.set_number(editor.field("Discount", within=page), 0)
    if not s.choose(editor.field("Net or Gross", within=page), "Net"):
        raise ManualReview("Debtor has no 'Net' price mode")
    if not s.choose(editor.field("Payment", within=page), method):
        raise ManualReview(f"Payment method {method!r} is not selectable in the Debtor")
    report.step("Debtor alias, price mode and payment method", s.screenshot(), [page()])
    editor.save()
    report.step("Debtor saved", number=number)
    title = editor.title
    editor.close()
    _check_email_stored(app, report, number, title, debtor)


def _check_email_stored(app: Fakturama, report: Report, number: str, title: str, debtor: Debtor) -> None:
    """Reopen the Debtor: the form shows an e-mail that Fakturama never stored.

    Its validator refuses reserved domains such as '.test' with nothing but a
    small red marker, and saves the record without the address.
    """
    debtors = app.open_list("Debtors", DEBTORS)
    rows = [r for r in debtors.search(debtor.company) if r["No."] == number]
    if len(rows) != 1:
        raise ManualReview(f"{len(rows)} Debtors have the number {number}")
    point = debtors.grid.click_row(rows[0], "No.")
    editor = app.open_editor(lambda: app.s.double_click_at(*point), title)
    folder = editor.open_inner_tab("Addresses")
    pages = [t.name for t in g.find_all(editor.page(), n.TAB, within=folder())
             if t.name.lower().startswith(("main address", "additional address"))]
    stored = {editor.field("E-Mail", within=editor.open_inner_tab(page))().value for page in pages}
    if debtor.email not in stored:
        report.warn(f"Fakturama did not store the e-mail {debtor.email!r} of Debtor {number}: "
                    "its validator rejects the address")
    editor.close()


def _address_page(editor: Editor, tab: str) -> Callable[[], Rect]:
    editor.s.wait(lambda: editor.inner_tab(tab), f"address tab {tab!r}")
    return lambda: editor.inner_tab(tab).parent.rect


def _fill_address(app: Fakturama, editor: Editor, page: Callable[[], Rect],
                  address: Address, name: str | None) -> None:
    s = app.s
    if name:
        s.set_text(editor.field("additional name", within=page), name)
    s.set_text(editor.field("Street", within=page), address.street)
    if address.specification:
        s.set_text(editor.field("Address specification", within=page), address.specification)
    s.set_text(editor.field("ZIP - City", 0, within=page), address.zip)
    s.set_text(editor.field("ZIP - City", 1, within=page), address.city)
    if not s.choose(editor.field("Country", within=page), address.country):
        raise ManualReview(f"Country {address.country!r} is not offered")


def _assign_roles(app: Fakturama, editor: Editor, page: Callable[[], Rect], roles: list[str]) -> None:
    """'address type' is a multi-select: a read-only text plus a drop-down of checkboxes."""
    s = app.s
    field = editor.field("address type", within=page)

    def arrow() -> n.Node:
        box = field().rect
        return min((b for b in g.find_all(s.main(), n.BUTTON, within=page())
                    if box.top <= b.rect.cy <= box.bottom and b.rect.left >= box.right - 2),
                   key=lambda b: b.rect.left)

    def option(role: str) -> n.Node:
        return g.one([c for w in s.provider.windows() for c in g.find_all(w, n.CHECKBOX, role)],
                     f"address role {role!r}")

    s.click(s.reveal(arrow))
    for role in roles:
        s.wait(lambda: option(role), f"address role {role!r}")
        s.set_checkbox(lambda: option(role), True)
    s.bot.key_esc()
    shown = s.wait(lambda: field().value, "address type to be shown")
    if sorted(x.strip().casefold() for x in shown.split(",")) != sorted(r.casefold() for r in roles):
        raise ManualReview(f"Address roles are {shown!r}, expected {roles}")


def confirm_addresses(app: Fakturama, report: Report, order: Editor, debtor: Debtor) -> None:
    """The document must show both addresses exactly as on the source image."""
    shown = {}
    # The invoice tab must be the last one opened: Fakturama 2.2.1 fails to save
    # (NullPointerException in DocumentEditor.doSave) while the delivery tab is in front.
    tabs = [(DELIVERY_ROLE, debtor.delivery), (INVOICE_ROLE, debtor.billing)]
    if debtor.same_address and not g.find_all(order.page(), n.TAB, DELIVERY_ROLE):
        tabs = tabs[1:]  # an Invoice shows a delivery tab only for a different address
    for tab, address in tabs:
        page = order.open_inner_tab(tab)
        text = app.s.wait(lambda: next((t.value for t in g.find_all(
            app.s.main(), n.TEXT, within=page()) if t.value.strip()), None), f"text of {tab!r}")
        for part in (debtor.company, address.street, address.zip, address.city):
            if part not in text:
                raise ManualReview(f"{tab} is {text!r}, but {part!r} is expected")
        shown[tab] = text.replace("\n", " / ")
    report.step("Order addresses match the image", app.s.screenshot(), [page()], **shown)
