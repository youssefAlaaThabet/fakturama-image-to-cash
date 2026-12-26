# Fakturama Image-to-Cash: design

## 1. Goal and priorities

One order image goes in. A saved Order, a linked Invoice and any missing master data (Debtor, payment method, VAT rate, Products) come out, all entered through Fakturama's own UI.

These are accounting records, so a wrong record costs more than an unfinished run. That decides most of what follows:

1. **Prove, then continue.** Every value written is read back from the application before the next step.
2. **Stop on doubt.** Two similar customers, an unreadable amount or an unexpected dialog ends the run for manual review, with the screen left as it is. The system never guesses.
3. **Reuse before create.** A record is created only after Fakturama's own selector shows that no exact match exists.

## 2. Structure

| Layer | Responsibility | Knows about |
|---|---|---|
| Extraction | Image to a validated order | OCR, arithmetic |
| Flow | The business steps of the brief | Fakturama's words ("Cust.Ref.", "New Contact") |
| Grounding | Turning "the field labelled X" into a control | Geometry and roles |
| Input and read-back | Clicking, typing, waiting, verifying | Mouse, keyboard, clipboard |
| Provider | Reading the native accessibility tree | Microsoft UIA |

Extraction finishes, including validation, before Fakturama is touched. A bad scan therefore never leaves a half-entered order.

The provider is deliberately thin. It turns the native tree into plain snapshots (role, name, value, rectangle, state), and everything above works on snapshots. That makes the grounding rules testable without a desktop. It also allows a second provider for Linux accessibility (AT-SPI), which lets the same flow run against the real Linux build of Fakturama in a container.

**Libraries.** `uiautomation` (Python-UIAutomation-for-Windows) reads the UI. BotCity supplies mouse, keyboard, clipboard and screenshots. RapidOCR runs locally, so customer data stays on the machine.

## 3. Control discovery and grounding

Fakturama is an Eclipse/SWT application, and this shapes the strategy. Its controls carry no stable automation IDs. Most input fields have no accessible name. Important icons are unnamed images. All tables are one opaque canvas. Finding a control by ID or name alone would fail on most screens.

So a control is found by the way a person would describe it, in this order of preference:

| Rule | Example |
|---|---|
| Role and exact name | Toolbar button "Save", tab "Miscellaneous" |
| Role and name inside a region | "Invoice" in the follow-up area, not in the top toolbar |
| Field to the right of a label, on the same line | Text field beside "Cust.Ref." |
| Icons below a label, ordered from the top | Upper icon under "Addresses" is select, the next is create |
| Largest unfilled pane in a region | The table beside "Items" |

- **Coordinates are only ever results.** Each rule produces a rectangle from the live tree at that moment. No position is stored, and nothing refers to a screen size.
- **A rule must match exactly one control.** Zero or several matches is an error, never "take the first".
- **Controls are located again for each use,** because editors rebuild themselves and old references go stale.
- **Clipped controls are scrolled into view** before they are clicked.

**Tables.** The canvas has no accessible rows, but it supports select-all and copy. The clipboard then holds every row exactly, including truncated cells and rows that are scrolled out of view. This is more reliable than OCR of the table, so OCR is limited to two jobs: finding the row and column to click, and confirming that a table is empty. The second matters because copying from an empty table crashes Fakturama 2.2.1.

**Why real mouse and keyboard input and not UIA's Invoke and SetValue?** The icons react only to mouse-down events, and money fields commit when they lose focus. Pattern calls would do nothing in the first case and could skip the application's own validation in the second. UIA is therefore used to see, and input events are used to act.

**Waiting.** Steps wait for a condition (dialog open, list stable for consecutive reads, unsaved marker gone) with a time limit, and not for a fixed delay.

## 4. Image extraction

1. **OCR** returns text fragments with positions.
2. **Layout reading** uses relationships, not positions: a value belongs to the nearest label above or beside it, table cells belong to the header whose column they overlap. Another page size, font or spacing gives the same result.
3. **Normalisation** produces dates, decimals (never floating point) and trimmed text.
4. **Validation** has two independent parts:

    - *Arithmetic.* Quantity × price × (1 − discount) must equal each line total. Lines must add up to the net total, VAT must agree per rate, and net plus VAT must equal gross. A single misread digit almost always breaks at least one of these.
    - *Double reading.* Names, streets and SKUs have no checksum. The image is read at two scales, and the readings must be identical.

If either part fails, the run stops before Fakturama is opened, and the message names the fields involved.

**Why not a vision LLM first?** An LLM copes better with unknown layouts, but it can return a plausible wrong value with no sign of uncertainty, and it sends customer data to a third party. For one known family of documents, OCR with arithmetic checks is cheaper, repeatable and easy to explain. An LLM fits well as a fallback: it would fill the same data structure and face the same validation.

## 5. Flow and verification

| Step | Check before moving on |
|---|---|
| Duplicate guard | The external reference is not in Documents yet |
| New Order | Date, reference, Net and With VAT read back |
| Debtor | Exact match on company, first name, name, ZIP, city. One row: select. None: create. Several or partial: stop |
| Addresses | Invoice and delivery address in the Order equal the image |
| Each Product | Exact SKU. VAT rate must match in name, value and code. Line price equals the calculation |
| Save Order | Totals equal the image. Exactly one row in Documents: number, date, reference, open, total |
| Linked Invoice | Copied reference, addresses, lines and totals equal the image |
| Payment | Paid, date and full value only when the image says PAID, otherwise untouched |
| Final | Invoice has the expected state, and the Order is still open with the same total |

Each step writes a log line and an annotated screenshot. Together with a machine-readable report, this gives an operator the evidence for a finished run and the exact point of a stopped one.

**Restarting.** The flow does not roll back, because deleting accounting records automatically is riskier than leaving them. A second run is safe: existing master data is found and reused, and the duplicate guard refuses an order that was already saved.

## 6. Tradeoffs

| Decision | Gain | Cost |
|---|---|---|
| Label geometry instead of IDs | Works although Fakturama has no IDs, and survives resizing and moving | Depends on English label text. Another UI language needs a word list |
| Clipboard for tables | Exact values, all rows | Uses the clipboard, so nobody can work on the machine during a run |
| Reading back everything | Errors surface where they happen | Slower: minutes per order, not seconds |
| Stopping on ambiguity | No wrong records | Some orders need a person although a guess would have been right |
| Local OCR with rules | Private, repeatable, no running cost | A completely different document needs new label names |
| UI only, no database access | Fakturama's own rules always apply | Exposed to its UI defects |

## 7. Main risks

- **Fakturama's own behaviour.** It drops some invalid input silently and reports internal errors in a side panel and not in a dialog. The panel is watched after every step, and a new Debtor is reopened after saving to see what was really stored.
- **Provider differences.** Windows and Linux describe the same screen differently, for example in where dialogs and drop-down lists sit in the tree. The differences are confined to the provider, which is also the first place to look when a control is not found.
- **Rounding.** Fakturama stores a Product's gross price, so its net price can differ from the source by fractions of a cent. The unit price is therefore always entered again on the order line.
