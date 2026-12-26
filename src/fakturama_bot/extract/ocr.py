"""OCR engine wrapper. Runs locally on ONNX: no API key, no data leaves the PC."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image


@dataclass(frozen=True)
class Word:
    """One recognized text box, in image pixels."""
    text: str
    left: float
    top: float
    right: float
    bottom: float
    score: float = 1.0

    @property
    def cx(self) -> float:
        return (self.left + self.right) / 2

    @property
    def cy(self) -> float:
        return (self.top + self.bottom) / 2

    @property
    def height(self) -> float:
        return self.bottom - self.top


@lru_cache(maxsize=1)
def _engine():
    from rapidocr import RapidOCR

    logging.getLogger("RapidOCR").setLevel(logging.WARNING)
    return RapidOCR()


def read(image: Path | Image.Image, scale: float = 1.0) -> list[Word]:
    """Recognize text. `scale` > 1 upsamples first; small UI fonts need it."""
    img = Image.open(image) if isinstance(image, (str, Path)) else image
    img = img.convert("RGB")
    if min(img.size) < 16:  # the detector would blow a thin strip up to gigabytes
        raise ValueError(f"Region of {img.width}x{img.height} pixels is too small to read")
    if scale != 1.0:
        img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    result = _engine()(np.asarray(img)[:, :, ::-1])  # engine expects BGR
    if result.boxes is None:
        return []
    words = []
    for box, text, score in zip(result.boxes, result.txts, result.scores):
        xs, ys = [float(p[0]) / scale for p in box], [float(p[1]) / scale for p in box]
        words.append(Word(text.strip(), min(xs), min(ys), max(xs), max(ys), float(score)))
    return words
