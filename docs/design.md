# Fakturama Image-to-Cash: Design

## 1. Approach

One order image becomes a saved Order and a linked Invoice, entered through Fakturama's own user interface. These are accounting records, so a wrong record is worse than an unfinished run. Three rules follow:

1. **Verify each step.** Every value is read back from Fakturama before the next step.
2. **Stop on doubt.** An ambiguous match, a failed check or an unexpected dialog ends the run for manual review.
3. **Reuse before create.** A record is created only when Fakturama's selector shows no exact match.

| Layer | Responsibility |
|---|---|
| Extraction | Turns the image into validated order data, before Fakturama is touched |
| Flow | Performs the business steps |
| Grounding | Finds the control for "the field labelled X" |
| Input | Clicks, types, waits and reads back |
| Provider | Reads the screen through Microsoft UI Automation (UIA) |

UIA reads the screen through the `uiautomation` library. BotCity provides mouse, keyboard, clipboard and screenshots. OCR runs locally with RapidOCR.

## 2. Control discovery and grounding

Fakturama is an Eclipse application. Its controls have no stable IDs, most fields have no accessible name, and important icons are unnamed images. Controls are therefore found the way a person would describe them:

| Rule | Example |
|---|---|
| Role and name | Tab "Miscellaneous" |
| Role and name within an area | "Invoice" in the follow-up area, not in the toolbar |
| Field to the right of a label | Field beside "Cust.Ref." |
| Icon below a label, counted from the top | Upper icon under "Addresses" |
| Largest empty pane beside a label | Table beside "Items" |

- **No stored coordinates.** Positions are calculated from the live screen each time, so moving or resizing the window does not matter.
- **Exactly one match.** No match or several matches stop the run. The first match is never simply taken.
- **Scrolling.** A control outside the visible area is scrolled into view first.
- **Waiting.** Steps wait for a condition, such as a dialog opening or a list becoming stable, with a time limit.

**Tables.** Each table is one drawn surface, and UIA sees no rows or cells. The bot selects all rows and copies them, which returns the exact values, including hidden rows. OCR is used only to locate the cell to click and to confirm that a table is empty.

**Input.** The bot uses real mouse and keyboard events, not UIA's Invoke and SetValue. Fakturama's icons react only to mouse clicks, and its amount fields are validated only when they lose focus.

## 3. Image extraction

1. **OCR** returns text with positions.
2. **Layout reading** assigns values to the nearest label and table cells to their column header. It does not depend on page size or fixed positions.
3. **Arithmetic check.** Line totals, net, VAT and gross must agree with each other.
4. **Second reading.** Names, addresses and SKUs cannot be calculated, so the image is read at two sizes and both results must be identical.

If a check fails, the run stops and names the fields concerned.

## 4. Flow and verification

| Step | Check before continuing |
|---|---|
| Start | The external reference has not been entered before |
| New Order | Date, reference, Net and With VAT |
| Debtor | Exact company, first name, name, ZIP and city. Invoice and delivery address equal the image |
| Products | Exact SKU, matching VAT rate, correct line price |
| Save Order | Totals equal the image. One open Order in Documents with the right date, reference and total |
| Invoice | Reference, addresses, lines and totals were copied from the Order |
| Payment | Paid, date and full value are set only if the image says PAID |
| Final check | Invoice has the expected state and total. The Order is still open |

Each step writes a log entry and an annotated screenshot. Nothing is rolled back automatically, because deleting accounting records is riskier than leaving them for a person to review.

## 5. Tradeoffs

| Decision | Benefit | Cost |
|---|---|---|
| Labels and positions instead of IDs | Works without IDs and with any window size | Tied to the English labels |
| Copying tables through the clipboard | Exact values | The computer cannot be used during a run |
| Reading back every value | Errors are found where they occur | A run takes minutes |
| Stopping on ambiguity | No guessed records | Some orders need a person |
| Local OCR with rules instead of an LLM | Private, repeatable, no running cost | Unfamiliar layouts are not read |
| User interface only, no database access | Fakturama's own rules always apply | Exposed to its interface defects |

**Why not an LLM first?** It handles unfamiliar layouts better, but it can return a plausible wrong value, and it may send customer data to a third party. It fits as a fallback for images the rules cannot read, with the same checks applied to its result.
