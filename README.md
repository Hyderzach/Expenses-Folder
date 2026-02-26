# invoice_stamp

Runnable Python program to process invoice PDFs and:

1. Detect vendor + invoice number
2. Determine GL code (manual override or chart-of-accounts mapping)
3. Compute date as `(today + 14 days)` moved forward to next Monday (inclusive)
4. Stamp page 1 with:
   ```
   GL: <GL_CODE>
   DATE: <MM/DD/YYYY>
   ```
5. Place stamp only in a blank area (no overlap with existing text blocks; images avoided when detectable)
6. Rename processed output as `<Vendor Name> - <Invoice Number>.pdf`

## Install

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### OCR dependency (optional fallback)
Install Tesseract OCR and ensure `tesseract` is on PATH.

- Ubuntu: `sudo apt-get install tesseract-ocr`
- Windows: install from UB Mannheim/Tesseract installer, then set PATH or `TESSERACT_CMD` in env.

If unavailable, processing still runs but OCR fallback is skipped with a note in `report.json`.

## Usage

```bash
python -m invoice_stamp --input <file_or_folder> [--coa <path>] [--config <path>] [--gl <glcode>] [--dry-run]
```

Examples:

```bash
python -m invoice_stamp --input ./invoices --gl 6025
python -m invoice_stamp --input ./one.pdf --coa ./coa.xlsx --config ./sample_config.yaml
python -m invoice_stamp --input ./invoices --coa ./vendor_to_gl.csv --dry-run
```

## Outputs

Under `./output` (or `--output`):

- `processed/` - successfully stamped and renamed PDFs
- `needs_review/` - invoices needing manual review (missing fields, missing GL, or no blank stamp area)
- `report.csv` - one row per invoice
- `report.json` - detailed trace (reasoning, placement coordinates, notes)

## Chart of Accounts format

Supports CSV or Excel.

- Vendor mapping columns: `VendorName, GLCode`
- Keyword mapping columns: `Keyword, GLCode` (longest keyword wins; ties keep first file order)

For Excel, use sheet names:
- `vendor_to_gl`
- `keyword_to_gl`

## Config

Use `sample_config.yaml` for vendor-specific regex and extra invoice patterns.

## Windows notes

- Windows paths are supported by `pathlib`.
- If OCR fails on Windows, set:
  - `TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe`

## Troubleshooting

- **No renamed output**: check `output/needs_review` and `report.json` notes.
- **No stamp placed**: page likely has no blank area large enough for stamp; tool intentionally avoids stamping over text.
- **Missing OCR**: install Tesseract or rely on text-based PDFs.
