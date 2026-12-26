# Fakturama Image-to-Cash Automation

Reads one order image and enters it into Fakturama 2.2.1 through its user interface: a saved Order, its linked Invoice with the payment status, and any missing Debtor, payment method, VAT rate or Product. Every value is read back and checked. If something is ambiguous, the run stops for manual review.

| Deliverable | |
|---|---|
| Design document | [docs/design.pdf](docs/design.pdf) |
| Annotated screenshots | [docs/walkthrough.md](docs/walkthrough.md) |
| Recording | [docs/recording.mp4](docs/recording.mp4) |
| Written question | [docs/written-question.md](docs/written-question.md) |

![Saved and paid Invoice in Fakturama](docs/screenshots/14.png)

## Setup

Requirements: Windows, Python 3.10 or newer, and [Fakturama 2.2.1](https://www.fakturama.info/download/).

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -e .[dev]
```

| Main dependency | Used for |
|---|---|
| [uiautomation](https://github.com/yinkaisheng/Python-UIAutomation-for-Windows) | Reading the screen through Microsoft UI Automation |
| [BotCity](https://github.com/botcity-dev/botcity-framework-core-python) | Mouse, keyboard, clipboard, screenshots |
| RapidOCR | Local OCR, no cloud service or key |

## Run

1. Start Fakturama in English and close all editor tabs.
2. Run the command below and leave mouse and keyboard alone until it ends.

```powershell
python -m fakturama_bot samples\order_WEB-2026-0714-A17.png
```

The result is printed, and annotated screenshots and a `report.json` are saved in `runs`.

| Option | Effect |
|---|---|
| `--extract-only` | Print the extracted data without touching Fakturama |
| `--allow-duplicate` | Enter an order whose reference already exists |

Exit codes: `0` done, `1` unexpected error, `2` stopped for manual review.

Unit tests: `python -m pytest`

## Code structure

| Path in `src/fakturama_bot` | Content |
|---|---|
| `extract/` | Image to validated order data |
| `ui/` | Finding controls, input with read-back, reading tables |
| `flow/` | The steps of the brief. Start with `run.py` |
| `report.py` | Log, screenshots, report |

`dev/` holds the test environments: a [GitHub Actions workflow](.github/workflows/windows.yml) for Windows, and a Docker setup for Linux.

## Test results

Run against real Fakturama 2.2.1. Windows runs used a GitHub Actions desktop with Windows Server 2025.

| Test | Windows | Linux |
|---|---|---|
| Sample order, empty database | Passed | Passed |
| [Nine-line order](samples/order_WEB-2026-0815-C09.png), two VAT rates | Passed | Passed |
| [Unpaid order](samples/order_WEB-2026-0802-B04.png), other image layout | Not run | Passed after a fix during the run |
| Same order again is refused | Passed | Passed |

The sample order takes 9 to 13 minutes on Windows and about 6½ on Linux.

## Differences from the brief

| Step | Difference | Reason |
|---|---|---|
| 2.10 | The payment method is created before the Debtor editor is opened | The open editor does not refresh its payment list |
| 2.8 | Roles are "Invoice addr." and "Delivery addr." | These are the labels in 2.2.1 |
| 3.3 | OK is not always clicked | The dialog closes by itself when one Product is left. The SKU is checked on the order line |

**The sample's e-mail address is not stored.** Fakturama rejects `marta.klein@example.test` because of its `.test` ending, and saves the Debtor without it. The bot reports this as a warning.

## Skipped and known limits

- Only the English user interface is supported.
- Images need the same field labels as the sample. Skewed photos are not corrected.
- Order-level discount and shipping are checked to be zero, not read from the image.
- Only VAT code S (standard rate) is supported, as in the brief.
- The currency is not set in Fakturama. Amounts are compared without it.
- Fakturama can round a total differently from the image by one cent. The run then stops for review.
- A stopped run is not resumed. Close the open editors and start again. Saved master data is reused.
- Ordinary Windows 10 and 11 desktops and display scaling above 100 % are untested.
