"""Audit trail: one log line and one annotated screenshot per verified step."""
from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .ui.node import Node, Rect

log = logging.getLogger("fakturama_bot")
ACCENT = (214, 40, 40)


class Report:
    def __init__(self, folder: Path):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.started = time.monotonic()
        self.steps: list[dict] = []
        self.warnings: list[str] = []

    def step(self, title: str, image: Image.Image | None = None,
             highlight: list[Rect] | None = None, **facts) -> None:
        entry = {"step": len(self.steps) + 1, "title": title,
                 "seconds": round(time.monotonic() - self.started, 1),
                 **{k: str(v) for k, v in facts.items()}}
        if image is not None:
            slug = re.sub(r"[^a-z0-9]+", "-", title.casefold()).strip("-")[:50]
            name = f"{entry['step']:02d}-{slug}.png"
            _annotate(image, f"{entry['step']}. {title}", highlight or []).save(self.folder / name)
            entry["screenshot"] = name
        self.steps.append(entry)
        log.info("%5.1fs  %s  %s", entry["seconds"], title,
                 " ".join(f"{k}={v}" for k, v in facts.items()))
        self.write("running")

    def warn(self, message: str) -> None:
        """Something a person should know, although the run can continue."""
        self.warnings.append(message)
        log.warning("WARNING  %s", message)

    def save_tree(self, windows: list[Node]) -> None:
        """What the accessibility API showed when the run stopped, for diagnosis."""
        (self.folder / "controls.txt").write_text(
            "\n\n".join(window.dump() for window in windows), encoding="utf-8")

    def write(self, status: str, **extra) -> None:
        data = {"status": status, **extra, "warnings": self.warnings, "steps": self.steps}
        (self.folder / "report.json").write_text(
            json.dumps(data, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def _annotate(image: Image.Image, caption: str, boxes: list[Rect]) -> Image.Image:
    band = 40
    out = Image.new("RGB", (image.width, image.height + band), ACCENT)
    out.paste(image, (0, band))
    draw = ImageDraw.Draw(out)
    draw.text((14, 8), caption, fill="white", font=ImageFont.load_default(size=22))
    for box in boxes:
        draw.rectangle((box.left - 3, box.top + band - 3, box.right + 3, box.bottom + band + 3),
                       outline=ACCENT, width=3)
    return out
