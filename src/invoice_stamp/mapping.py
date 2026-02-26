from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd


@dataclass
class GLDecision:
    gl_code: str | None
    reason: str


def load_coa(path: str | None) -> tuple[pd.DataFrame, pd.DataFrame]:
    if not path:
        return pd.DataFrame(), pd.DataFrame()
    p = Path(path)
    if p.suffix.lower() in {".xlsx", ".xls"}:
        vendor_df = pd.read_excel(path, sheet_name="vendor_to_gl") if "vendor_to_gl" in pd.ExcelFile(path).sheet_names else pd.DataFrame()
        keyword_df = pd.read_excel(path, sheet_name="keyword_to_gl") if "keyword_to_gl" in pd.ExcelFile(path).sheet_names else pd.DataFrame()
        return vendor_df, keyword_df
    df = pd.read_csv(path)
    cols = {c.lower(): c for c in df.columns}
    if {"vendorname", "glcode"}.issubset(set(cols)):
        return df[[cols["vendorname"], cols["glcode"]]].rename(columns={cols["vendorname"]: "VendorName", cols["glcode"]: "GLCode"}), pd.DataFrame()
    if {"keyword", "glcode"}.issubset(set(cols)):
        return pd.DataFrame(), df[[cols["keyword"], cols["glcode"]]].rename(columns={cols["keyword"]: "Keyword", cols["glcode"]: "GLCode"})
    return pd.DataFrame(), pd.DataFrame()


def choose_gl_code(vendor: str | None, text: str, manual_gl: str | None, vendor_df: pd.DataFrame, keyword_df: pd.DataFrame) -> GLDecision:
    if manual_gl:
        return GLDecision(gl_code=manual_gl, reason="Using manual --gl override")

    if vendor and not vendor_df.empty:
        norm_vendor = vendor.strip().lower()
        for _, row in vendor_df.iterrows():
            v = str(row.get("VendorName", "")).strip().lower()
            if v and v == norm_vendor:
                return GLDecision(gl_code=str(row.get("GLCode", "")).strip(), reason=f"Vendor exact mapping matched: {row.get('VendorName')}")

    if not keyword_df.empty:
        matches: list[tuple[int, int, str, str]] = []
        lower_text = text.lower()
        for i, row in keyword_df.iterrows():
            kw = str(row.get("Keyword", "")).strip()
            gl = str(row.get("GLCode", "")).strip()
            if kw and kw.lower() in lower_text:
                matches.append((len(kw), i, kw, gl))
        if matches:
            matches.sort(key=lambda x: (-x[0], x[1]))
            _, _, kw, gl = matches[0]
            return GLDecision(gl_code=gl, reason=f"Keyword mapping matched (longest keyword wins): {kw}")

    return GLDecision(gl_code=None, reason="No GL code mapping found")
