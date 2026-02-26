from __future__ import annotations

import json
import re
from dataclasses import asdict
from pathlib import Path
from typing import Any

import fitz
import pandas as pd
import yaml

from .date_utils import compute_due_monday, format_mmddyyyy
from .detect import detect_fields
from .extract import collect_page_text_with_fallback, image_blocks, text_blocks
from .mapping import choose_gl_code, load_coa
from .models import InvoiceResult
from .placement import find_blank_stamp_rect


INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*]+')


def safe_filename(name: str) -> str:
    name = INVALID_FILENAME_CHARS.sub("_", name).strip()
    return re.sub(r"\s+", " ", name)


def load_config(path: str | None) -> dict[str, Any]:
    if not path:
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def collect_input_pdfs(input_path: str) -> list[Path]:
    p = Path(input_path)
    if p.is_file() and p.suffix.lower() == ".pdf":
        return [p]
    if p.is_dir():
        return sorted([x for x in p.iterdir() if x.is_file() and x.suffix.lower() == ".pdf"])
    return []


def ensure_output_dirs(base: Path) -> tuple[Path, Path]:
    processed = base / "processed"
    review = base / "needs_review"
    processed.mkdir(parents=True, exist_ok=True)
    review.mkdir(parents=True, exist_ok=True)
    return processed, review


def stamp_pdf(doc: fitz.Document, rect: fitz.Rect, gl_code: str, date_text: str) -> None:
    page = doc[0]
    text = f"GL: {gl_code}\nDATE: {date_text}"
    page.insert_textbox(rect, text, fontsize=10, fontname="helv", color=(0, 0, 0), align=fitz.TEXT_ALIGN_LEFT)


def process_one_pdf(
    pdf_path: Path,
    processed_dir: Path,
    review_dir: Path,
    config: dict[str, Any],
    vendor_df: pd.DataFrame,
    keyword_df: pd.DataFrame,
    manual_gl: str | None,
    dry_run: bool,
) -> InvoiceResult:
    result = InvoiceResult(input_path=str(pdf_path))
    due = compute_due_monday()
    date_text = format_mmddyyyy(due)
    result.date_stamp = date_text

    with fitz.open(pdf_path) as doc:
        text, source, notes = collect_page_text_with_fallback(doc)
        result.text_source = source
        result.confidence_notes.extend(notes)

        detected = detect_fields(text, config)
        result.vendor_name = detected.vendor_name
        result.invoice_number = detected.invoice_number
        result.confidence_notes.extend(detected.notes)

        gl_decision = choose_gl_code(result.vendor_name, text, manual_gl, vendor_df, keyword_df)
        result.gl_code = gl_decision.gl_code
        result.confidence_notes.append(gl_decision.reason)

        t_rects = text_blocks(doc)
        i_rects = image_blocks(doc)
        placement = find_blank_stamp_rect(doc[0].rect, t_rects, i_rects)
        result.placement = {
            "strategy": placement.strategy,
            "reason": placement.reason,
            "rect": [placement.rect.x0, placement.rect.y0, placement.rect.x1, placement.rect.y1] if placement.rect else None,
        }

        if not result.vendor_name or not result.invoice_number:
            result.status = "needs_review"
            result.confidence_notes.append("Missing vendor or invoice number")
        elif not result.gl_code:
            result.status = "needs_review"
            result.confidence_notes.append("Missing GL code")
        elif placement.rect is None:
            result.status = "needs_review"
            result.confidence_notes.append("No blank area large enough for stamp")
        else:
            out_name = safe_filename(f"{result.vendor_name} - {result.invoice_number}.pdf")
            out_path = processed_dir / out_name
            result.output_path = str(out_path)
            result.status = "processed"
            if not dry_run:
                stamp_pdf(doc, placement.rect, result.gl_code, date_text)
                doc.save(out_path)

        if result.status != "processed":
            review_path = review_dir / pdf_path.name
            result.output_path = str(review_path)
            if not dry_run:
                doc.save(review_path)

    result.detection = {
        "text_source": result.text_source,
        "notes": result.confidence_notes,
    }
    return result


def process_invoices(input_path: str, output_base: str, coa_path: str | None, config_path: str | None, manual_gl: str | None, dry_run: bool) -> list[InvoiceResult]:
    output_dir = Path(output_base)
    processed_dir, review_dir = ensure_output_dirs(output_dir)
    config = load_config(config_path)
    vendor_df, keyword_df = load_coa(coa_path)
    pdfs = collect_input_pdfs(input_path)

    results = [
        process_one_pdf(pdf, processed_dir, review_dir, config, vendor_df, keyword_df, manual_gl, dry_run)
        for pdf in pdfs
    ]

    rows = [
        {
            "input_path": r.input_path,
            "output_path": r.output_path,
            "status": r.status,
            "vendor_name": r.vendor_name,
            "invoice_number": r.invoice_number,
            "gl_code": r.gl_code,
            "date_stamp": r.date_stamp,
        }
        for r in results
    ]
    pd.DataFrame(rows).to_csv(output_dir / "report.csv", index=False)
    with open(output_dir / "report.json", "w", encoding="utf-8") as f:
        json.dump([asdict(r) for r in results], f, indent=2)

    return results
