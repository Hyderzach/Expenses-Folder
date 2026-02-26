from __future__ import annotations

from io import BytesIO
from typing import Any

import fitz


def extract_page_text(doc: fitz.Document, page_index: int = 0) -> str:
    page = doc[page_index]
    return page.get_text("text") or ""


def text_blocks(doc: fitz.Document, page_index: int = 0) -> list[tuple[float, float, float, float]]:
    page = doc[page_index]
    blocks = page.get_text("blocks")
    rects: list[tuple[float, float, float, float]] = []
    for block in blocks:
        if len(block) >= 5:
            x0, y0, x1, y1, text = block[:5]
            if str(text).strip():
                rects.append((x0, y0, x1, y1))
    return rects


def image_blocks(doc: fitz.Document, page_index: int = 0) -> list[tuple[float, float, float, float]]:
    page = doc[page_index]
    rects: list[tuple[float, float, float, float]] = []
    for img in page.get_images(full=True):
        xref = img[0]
        try:
            for rect in page.get_image_rects(xref):
                rects.append((rect.x0, rect.y0, rect.x1, rect.y1))
        except Exception:
            continue
    return rects


def ocr_first_page(doc: fitz.Document, dpi: int = 200) -> str:
    import os
    import pytesseract
    from PIL import Image

    tesseract_cmd = os.getenv("TESSERACT_CMD")
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    page = doc[0]
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    image = Image.open(BytesIO(pix.tobytes("png")))
    return pytesseract.image_to_string(image) or ""


def has_low_text_signal(text: str, min_chars: int = 40) -> bool:
    cleaned = "".join(ch for ch in text if not ch.isspace())
    return len(cleaned) < min_chars


def collect_page_text_with_fallback(doc: fitz.Document) -> tuple[str, str, list[str]]:
    notes: list[str] = []
    text = extract_page_text(doc, 0)
    source = "pdf"
    if has_low_text_signal(text):
        notes.append("Low PDF text signal on page 1; attempting OCR fallback")
        try:
            ocr_text = ocr_first_page(doc)
            if ocr_text.strip():
                text = ocr_text
                source = "ocr"
                notes.append("OCR fallback succeeded")
            else:
                notes.append("OCR fallback returned empty text")
        except Exception as exc:
            notes.append(f"OCR unavailable/failed: {exc}")
    return text, source, notes
