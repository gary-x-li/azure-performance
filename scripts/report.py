"""CSV writing and console summary reporting."""

from __future__ import annotations

import csv
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tabulate import tabulate


RESULTS_DIR = Path(__file__).parent.parent / "results"
CSV_COLUMNS = [
    "timestamp",
    "region",
    "sku",
    "infra_state",
    "cache_state",
    "duration_seconds",
    "status",
    "http_status",
    "error",
    "repetition",
]


def write_results(rows: list[dict[str, Any]], filename: str | None = None) -> Path:
    """
    Write measurement results to a CSV file.

    Args:
        rows: List of dicts with keys matching CSV_COLUMNS.
        filename: Optional filename; defaults to timestamped name.

    Returns:
        Path to the written CSV file.
    """
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    if filename is None:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        filename = f"benchmark_{ts}.csv"

    filepath = RESULTS_DIR / filename
    with open(filepath, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nResults written to {filepath}")
    return filepath


def print_summary(rows: list[dict[str, Any]]) -> None:
    """Print a formatted console summary table."""
    if not rows:
        print("No results to display.")
        return

    # Build summary table
    table_rows = []
    for row in rows:
        table_rows.append([
            row.get("region", ""),
            row.get("sku", ""),
            row.get("infra_state", ""),
            row.get("cache_state", ""),
            row.get("duration_seconds", ""),
            row.get("status", ""),
        ])

    headers = ["Region", "SKU", "Infra State", "Cache State", "Duration (s)", "Status"]
    print("\n" + tabulate(table_rows, headers=headers, tablefmt="grid"))

    # Summary stats
    successes = [r["duration_seconds"] for r in rows if r.get("status") == "success"]
    if successes:
        print(f"\nSuccessful measurements: {len(successes)}/{len(rows)}")
        print(f"  Min: {min(successes):.2f}s")
        print(f"  Max: {max(successes):.2f}s")
        print(f"  Avg: {sum(successes)/len(successes):.2f}s")
    else:
        print(f"\nNo successful measurements out of {len(rows)} attempts.")
