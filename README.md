# Fakturama Image-to-Cash

Reads one order image and enters it into [Fakturama](https://www.fakturama.info/) 2.2.1 through its user interface: Order, linked Invoice, payment status, and any missing Debtor, payment method, VAT rate and Products. Every step is read back and verified. If something is ambiguous, the run stops for manual review.

![Saved and paid Invoice in Fakturama](docs/screenshots/14.png)

- [Design document](docs/design.md) ([PDF, 3 pages](docs/design.pdf))
- [Written question: 3 more hours](docs/written-question.md)
- [Annotated screenshots](docs/walkthrough.md) and [recording](docs/recording.mp4)

## Status: please read first

| | |
|---|---|
| Full flow against **real Fakturama 2.2.1 on Linux** | Works, see [Tested](#tested) |
| Full flow on **Windows with Microsoft UIA** | **Written, but never run.** I had no Windows machine |

The Windows provider ([`uia.py`](src/fakturama_bot/ui/uia.py)) only translates the UIA tree into the same neutral snapshot that the Linux provider produces. The rest of the code, meaning grounding, input, flow and verification, is shared and is what the Linux runs exercised. The translation has unit tests against a stand-in for the library, which cannot show how Windows itself describes Fakturama. Expect to adjust `uia.py` on the first Windows run. The Linux provider is a development aid, not a replacement for the UIA approach you asked for.

## Setup on Windows

You need Windows 10 or 11, Python 3.10 or newer, and [Fakturama 2.2.1](https://www.fakturama.info/download/).

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -e .[dev]
```

This installs [`uiautomation`](https://github.com/yinkaisheng/Python-UIAutomation-for-Windows) (reads the UI), [BotCity](https://github.com/botcity-dev/botcity-framework-core-python) (mouse, keyboard, clipboard, screenshots) and RapidOCR (local OCR, no cloud service or key).

## Run

1. Start Fakturama **in English**, choose a workspace, and close all editor tabs.
2. Leave mouse, keyboard and clipboard alone during the run.

```powershell
python -m fakturama_bot samples\order_WEB-2026-0714-A17.png
```

| Option | Effect |
|---|---|
| `--extract-only` | Read and validate the image, print JSON, do not touch Fakturama |
| `--allow-duplicate` | Enter the order although its reference already exists |
| `--output FOLDER` | Where to put screenshots and `report.json` (default `runs`) |

Exit codes: `0` done, `1` unexpected failure, `2` stopped for manual review. After a stop, the screen stays as it was. Finish by hand, or close the open editors and start again. Master data that was already saved is reused.

## Run on Linux or macOS (how it was developed)

Real Fakturama runs on a virtual display in Docker, and the flow drives it through the Linux accessibility API.

```bash
docker build -t fakturama-dev dev/linux
```
```bash
dev/linux/dev.sh up
```
```bash
dev/linux/dev.sh run python -m fakturama_bot samples/order_WEB-2026-0714-A17.png
```

`up` starts with an empty database each time. `dev/linux/dev.sh shot screen.png` shows what is on the display.

## Tests

```bash
python -m pytest
```

They cover OCR on both sample images, validation, grounding rules under moving and scaling, match decisions, and the UIA translation. No Fakturama is needed.

## Code

```
src/fakturama_bot/
  extract/    image -> OCR -> parsed -> validated Order
  ui/         node.py snapshot, uia.py Windows, atspi.py Linux,
              grounding.py finding controls, session.py input and read-back, grid.py tables
  flow/       run.py (start here), order, debtor, payment, product, vat, document, invoice
  report.py   log, annotated screenshots, report.json
dev/          Linux test environment, generator for the second sample
```

## Tested

All against real Fakturama 2.2.1 (Linux build). The first and fourth order started from an empty database:

| Order | Covers | Result |
|---|---|---|
| Sample from the brief | Creates payment method, Debtor with two addresses, VAT rate, two Products. PAID | Order and paid Invoice, 678.30 |
| Same image again | Duplicate guard | Stops with exit code 2, enters nothing |
| Same image, `--allow-duplicate` | Reuse | Second Order and Invoice, no new master data |
| [Second sample](samples/order_WEB-2026-0802-B04.png), 1366 × 820 window | Other image layout, five lines, 7 % and 19 % VAT, Credit Card, one shared address, UNPAID | Order and unpaid Invoice, 576.26. Finished in two parts, see below |
| [Nine-line order](samples/order_WEB-2026-0815-C09.png), 1366 × 820 window | More lines than the table shows, existing Debtor, mixed existing and new Products, PAID | Order and paid Invoice, 929.72, in one run |

After the first run I also compared the stored records in Fakturama's database file with the image. Everything matched except the e-mail address, see [below](#differences-from-the-brief).

The second sample stopped at the Invoice because its item table was scrolled out of view in the small window. I fixed that and completed the same open Invoice. The nine-line order then ran through without interruption on the fixed code.

A run takes about 6½ minutes for the sample and up to a minute per line that needs a new Product. Most of that is spent reading values back.

## Differences from the brief

Behaviour of Fakturama 2.2.1 that required a decision:

| Brief | What happens | What the bot does |
|---|---|---|
| 2.10: create the payment method while the Debtor editor is open, then select it there | The editor loads its payment list only when it opens, so the new method never appears | Ensures the method just before opening New Contact. Same result, Debtor still saved once |
| 2.8: roles "Invoice address" and "Delivery address" | They are labelled "Invoice addr." and "Delivery addr." | Uses the labels on screen |
| 2.10: "Payment" | It is a field on the Miscellaneous tab, and the payment-code label is an untranslated key | Finds both by the text shown |
| 3.3: select the Product and click OK | The dialog accepts by itself once a single row is left | Pastes the SKU in one go, accepts either outcome, and verifies the SKU on the line |
| 3.14: set or confirm U.Price | Products store the gross price, so 34.50 net comes back as 34.5042 but is displayed as 34.50 | Always enters the unit price |

Fakturama defects the bot works around:

- **The sample's e-mail is not stored.** Fakturama's validator rejects `marta.klein@example.test`, because `.test` is a reserved domain. It saves the Debtor without the address and shows only a small marker. The bot reopens the new Debtor and prints a warning.
- Copying from an empty table crashes, so emptiness is checked first.
- Saving a document while its "Delivery addr." tab is in front fails, so the invoice tab is brought to the front.
- Documents opens with a filter such as "Invoices/unpaid". The bot sets the category explicitly, otherwise duplicates would be missed.

## Not done and known limits

- **No Windows run**, as described above.
- **English UI only.** Controls are found by their visible text.
- **One document family.** Other layouts work if they use the same field labels.
- **Currency is not set.** Fakturama shows its configured currency. The test installation displays `$` although the order is in EUR. Only amounts are compared.
- **Order-level discount and shipping** are confirmed as zero, not read from the image.
- **VAT code S only**, as in the brief. Tax-free or reverse-charge orders are not handled.
- **Rounding.** Fakturama can differ from the source by one cent when a line's exact net has fractions of a cent. The bot then stops for review.
- **The Debtor's delivery name** ("Northstar Office Warehouse") is stored but not printed in Fakturama's address block, so the check on the documents covers company, street, ZIP and city.
