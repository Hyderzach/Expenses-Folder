#!/usr/bin/env python3
"""Watch a directory for PDFs, process them, and persist durable state.

This entrypoint provides:
- `--once` single-pass processing
- default long-running watch mode (polling)
- stable-file checks so in-progress writes are skipped
- JSON-backed status tracking for restart safety
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import signal
import sys
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_STATE_FILE = "pdf_gl_annotator_state.json"


@dataclass(frozen=True)
class FileFingerprint:
    size: int
    mtime_ns: int


class JsonStateStore:
    def __init__(self, state_path: Path) -> None:
        self.state_path = state_path
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self._state: dict[str, Any] = {
            "version": 1,
            "updated_at": None,
            "files": {},
        }
        self._load()

    def _load(self) -> None:
        if not self.state_path.exists():
            return
        try:
            self._state = json.loads(self.state_path.read_text(encoding="utf-8"))
            self._state.setdefault("files", {})
            self._state.setdefault("version", 1)
            self._state.setdefault("updated_at", None)
        except json.JSONDecodeError:
            logging.warning("State file %s is invalid JSON; starting fresh", self.state_path)

    def _save(self) -> None:
        self._state["updated_at"] = now_iso()
        temp_path = self.state_path.with_suffix(self.state_path.suffix + ".tmp")
        temp_path.write_text(json.dumps(self._state, indent=2, sort_keys=True), encoding="utf-8")
        temp_path.replace(self.state_path)

    def get_record(self, source_path: Path) -> dict[str, Any] | None:
        return self._state["files"].get(str(source_path.resolve()))

    def set_status(
        self,
        source_path: Path,
        status: str,
        *,
        error: str | None = None,
        output_path: Path | None = None,
        processed_path: Path | None = None,
        fingerprint: FileFingerprint | None = None,
    ) -> None:
        key = str(source_path.resolve())
        record = self._state["files"].setdefault(
            key,
            {
                "source": key,
                "status": None,
                "attempts": 0,
                "history": [],
            },
        )

        if status == "processing":
            record["attempts"] = int(record.get("attempts", 0)) + 1

        record["status"] = status
        record["updated_at"] = now_iso()
        if error is not None:
            record["error"] = error
        if output_path is not None:
            record["output_path"] = str(output_path.resolve())
        if processed_path is not None:
            record["processed_path"] = str(processed_path.resolve())
        if fingerprint is not None:
            record["fingerprint"] = {
                "size": fingerprint.size,
                "mtime_ns": fingerprint.mtime_ns,
            }

        record.setdefault("history", []).append(
            {
                "status": status,
                "timestamp": now_iso(),
                "error": error,
            }
        )

        self._save()


def now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Watch for and process dropped PDF files.")
    parser.add_argument("--watch-dir", type=Path, required=True, help="Directory to watch for new .pdf files")
    parser.add_argument(
        "--processed-dir",
        type=Path,
        required=True,
        help="Where successfully processed source PDFs should be moved",
    )
    parser.add_argument("--output-dir", type=Path, required=True, help="Where outputs are written")
    parser.add_argument(
        "--state-file",
        type=Path,
        default=Path(DEFAULT_STATE_FILE),
        help="Path to JSON state file used for restart-safe processing",
    )
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=2.0,
        help="Seconds between scans in watch mode",
    )
    parser.add_argument(
        "--stability-interval",
        type=float,
        default=1.0,
        help="Seconds between file stat checks to confirm a PDF is stable",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single scan + process pass and exit",
    )
    parser.add_argument("--log-level", default="INFO", help="Python logging level")
    return parser.parse_args(argv)


def file_fingerprint(path: Path) -> FileFingerprint:
    stat = path.stat()
    return FileFingerprint(size=stat.st_size, mtime_ns=stat.st_mtime_ns)


def is_stable(path: Path, interval: float) -> tuple[bool, FileFingerprint | None]:
    try:
        first = file_fingerprint(path)
    except FileNotFoundError:
        return False, None

    time.sleep(max(interval, 0.0))

    try:
        second = file_fingerprint(path)
    except FileNotFoundError:
        return False, None

    return first == second, second


def discover_pdfs(watch_dir: Path) -> list[Path]:
    return sorted([p for p in watch_dir.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"])


def build_output_path(output_dir: Path, source_path: Path) -> Path:
    return output_dir / f"{source_path.stem}_annotated{source_path.suffix}"


def build_processed_path(processed_dir: Path, source_path: Path) -> Path:
    candidate = processed_dir / source_path.name
    if not candidate.exists():
        return candidate

    timestamp = datetime.now(tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return processed_dir / f"{source_path.stem}_{timestamp}{source_path.suffix}"


def process_pdf(source_path: Path, output_dir: Path) -> Path:
    """Placeholder PDF handler.

    Replace this with real annotation logic. For now, it copies the PDF to output
    with an `_annotated` suffix.
    """
    output_path = build_output_path(output_dir, source_path)
    shutil.copy2(source_path, output_path)
    return output_path


def run_cycle(
    *,
    watch_dir: Path,
    processed_dir: Path,
    output_dir: Path,
    state: JsonStateStore,
    queue: deque[Path],
    stability_interval: float,
) -> None:
    for pdf_path in discover_pdfs(watch_dir):
        if pdf_path in queue:
            continue

        existing = state.get_record(pdf_path)
        if existing and existing.get("status") == "done":
            logging.debug("Skipping already done file from state: %s", pdf_path)
            continue

        stable, fingerprint = is_stable(pdf_path, stability_interval)
        if not stable or fingerprint is None:
            logging.debug("File not stable yet, skipping for now: %s", pdf_path)
            continue

        queue.append(pdf_path)
        state.set_status(pdf_path, "queued", fingerprint=fingerprint)
        logging.info("queued: %s", pdf_path)

    while queue:
        source_path = queue.popleft()
        if not source_path.exists():
            state.set_status(source_path, "failed", error="Source file disappeared before processing")
            logging.error("failed: %s (source disappeared)", source_path)
            continue

        try:
            state.set_status(source_path, "processing")
            logging.info("processing: %s", source_path)

            output_path = process_pdf(source_path, output_dir)
            processed_path = build_processed_path(processed_dir, source_path)
            shutil.move(str(source_path), processed_path)

            state.set_status(
                source_path,
                "done",
                output_path=output_path,
                processed_path=processed_path,
            )
            logging.info("done: %s", source_path)
        except Exception as exc:  # deliberate runtime protection for one-file failure isolation
            state.set_status(source_path, "failed", error=str(exc))
            logging.exception("failed: %s", source_path)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(message)s",
    )

    watch_dir = args.watch_dir.resolve()
    processed_dir = args.processed_dir.resolve()
    output_dir = args.output_dir.resolve()

    watch_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    state = JsonStateStore(args.state_file.resolve())
    queue: deque[Path] = deque()

    stop = False

    def _handle_signal(_signum: int, _frame: Any) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    if args.once:
        run_cycle(
            watch_dir=watch_dir,
            processed_dir=processed_dir,
            output_dir=output_dir,
            state=state,
            queue=queue,
            stability_interval=args.stability_interval,
        )
        return 0

    logging.info("Starting watch mode (poll interval: %ss)", args.poll_interval)
    while not stop:
        run_cycle(
            watch_dir=watch_dir,
            processed_dir=processed_dir,
            output_dir=output_dir,
            state=state,
            queue=queue,
            stability_interval=args.stability_interval,
        )
        time.sleep(max(args.poll_interval, 0.1))

    logging.info("Shutting down gracefully")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
