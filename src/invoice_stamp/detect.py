from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


INVOICE_PATTERNS = [
    r"(?im)\bInvoice\s*(?:#|No\.?|Number)?\s*[:\-]?\s*([A-Z0-9\-\/]{3,})",
    r"(?im)\bInv\s*No\.?\s*[:\-]?\s*([A-Z0-9\-\/]{3,})",
    r"(?im)\bBill\s*No\.?\s*[:\-]?\s*([A-Z0-9\-\/]{3,})",
]


@dataclass
class DetectionResult:
    vendor_name: str | None
    invoice_number: str | None
    notes: list[str]


def detect_invoice_number(text: str, extra_patterns: list[str] | None = None) -> tuple[str | None, list[str]]:
    notes: list[str] = []
    patterns = list(INVOICE_PATTERNS)
    if extra_patterns:
        patterns.extend(extra_patterns)
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            inv = m.group(1).strip().rstrip(".,;")
            notes.append(f"Invoice number matched pattern: {pat}")
            return inv, notes
    notes.append("Invoice number not confidently detected")
    return None, notes


def _title_case_guess(line: str) -> bool:
    words = [w for w in re.split(r"\s+", line.strip()) if w]
    if not words or len("".join(words)) < 4:
        return False
    alpha_words = [w for w in words if any(c.isalpha() for c in w)]
    if not alpha_words:
        return False
    good = sum(1 for w in alpha_words if w[0].isupper())
    return good / len(alpha_words) >= 0.6


def detect_vendor_name(text: str, config: dict[str, Any] | None = None) -> tuple[str | None, list[str]]:
    notes: list[str] = []
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    vendor_cfg = (config or {}).get("vendor_detection", {})
    for entry in vendor_cfg.get("vendor_regex", []) or []:
        pattern = entry.get("pattern")
        name = entry.get("name")
        if pattern and name and re.search(pattern, text):
            notes.append(f"Vendor matched configured regex: {pattern}")
            return name, notes

    top_lines = lines[:12]
    banned = re.compile(r"(?i)(invoice|bill\s*to|ship\s*to|date|page\s*\d|statement|remit)")
    for ln in top_lines:
        if banned.search(ln):
            continue
        if len(ln) > 60:
            continue
        if _title_case_guess(ln):
            notes.append("Vendor inferred from top section line")
            return re.sub(r"\s+", " ", ln), notes

    notes.append("Vendor name not confidently detected")
    return None, notes


def detect_fields(text: str, config: dict[str, Any] | None = None) -> DetectionResult:
    inv, inv_notes = detect_invoice_number(
        text,
        ((config or {}).get("invoice_detection", {}) or {}).get("invoice_regex", []),
    )
    vendor, vendor_notes = detect_vendor_name(text, config)
    return DetectionResult(vendor_name=vendor, invoice_number=inv, notes=[*inv_notes, *vendor_notes])
