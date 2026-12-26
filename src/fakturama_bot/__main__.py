"""Command line: `python -m fakturama_bot order.png`."""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

from .errors import ManualReview
from .extract import extract_order
from .report import Report

DONE, FAILED, REVIEW = 0, 1, 2  # exit codes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="fakturama_bot", description="Turn an order image into a saved Order and Invoice in Fakturama.")
    parser.add_argument("image", type=Path, help="scan or screenshot of the order")
    parser.add_argument("--extract-only", action="store_true",
                        help="read and validate the image, print the data, do not touch Fakturama")
    parser.add_argument("--allow-duplicate", action="store_true",
                        help="enter the order even if its external reference already exists")
    parser.add_argument("--output", type=Path, default=Path("runs"),
                        help="folder for annotated screenshots and report.json (default: runs)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    try:
        order = extract_order(args.image)
    except ManualReview as exc:
        print(f"MANUAL REVIEW: {exc}", file=sys.stderr)
        return REVIEW
    if args.extract_only:
        print(order.model_dump_json(indent=2))
        return DONE

    # Imported late so that extraction also works on a machine without a desktop.
    from .flow.app import Fakturama
    from .flow.run import enter_order
    from .ui.session import Session

    report = Report(args.output / f"{datetime.now():%Y%m%d-%H%M%S}-{order.reference}")
    session = Session()
    session.provider.activate()
    try:
        numbers = enter_order(Fakturama(session), report, order, args.allow_duplicate)
    except ManualReview as exc:
        # Nothing is rolled back or closed: a person continues from this screen.
        report.step("Stopped for manual review", session.screenshot(), reason=exc)
        report.save_tree(session.provider.windows())
        report.write("manual review", reason=str(exc))
        print(f"MANUAL REVIEW: {exc}\nReport: {report.folder}", file=sys.stderr)
        return REVIEW
    except Exception:
        report.step("Failed", session.screenshot())
        report.save_tree(session.provider.windows())
        report.write("failed")
        raise
    report.write("done", **numbers)
    for warning in report.warnings:
        print(f"WARNING: {warning}", file=sys.stderr)
    print(f"Order {numbers['order']} and Invoice {numbers['invoice']} saved.\nReport: {report.folder}")
    return DONE


if __name__ == "__main__":
    sys.exit(main())
