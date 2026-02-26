from __future__ import annotations

import argparse
from pathlib import Path



def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Stamp invoices with GL code + due Monday date")
    parser.add_argument("--input", required=True, help="Input PDF file or folder path")
    parser.add_argument("--coa", help="Optional chart-of-accounts CSV/Excel path")
    parser.add_argument("--config", help="Optional YAML config path for regex rules")
    parser.add_argument("--gl", help="Manual GL code override")
    parser.add_argument("--dry-run", action="store_true", help="Do not write PDFs; still generate reports")
    parser.add_argument("--output", default="./output", help="Output base directory")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    from .processor import process_invoices

    results = process_invoices(
        input_path=args.input,
        output_base=args.output,
        coa_path=args.coa,
        config_path=args.config,
        manual_gl=args.gl,
        dry_run=args.dry_run,
    )

    processed = sum(1 for r in results if r.status == "processed")
    review = len(results) - processed
    print(f"Processed={processed}, NeedsReview={review}, Output={Path(args.output).resolve()}")
    if args.dry_run:
        print("Dry run complete. No PDFs were written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
