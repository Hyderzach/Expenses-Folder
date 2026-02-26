from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class PlacementResult:
    rect: tuple[float, float, float, float] | None
    strategy: str
    reason: str


@dataclass
class InvoiceResult:
    input_path: str
    output_path: str | None = None
    status: str = "needs_review"
    vendor_name: str | None = None
    invoice_number: str | None = None
    gl_code: str | None = None
    date_stamp: str | None = None
    text_source: str = "pdf"
    confidence_notes: list[str] = field(default_factory=list)
    placement: dict[str, Any] = field(default_factory=dict)
    detection: dict[str, Any] = field(default_factory=dict)
