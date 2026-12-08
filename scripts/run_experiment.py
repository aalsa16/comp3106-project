#!/usr/bin/env python3
"""
Run the full benchmark and save the results to a CSV.

Usage:
    python scripts/run_experiment.py [--seeds N] [--time-limit S] [--out PATH]

The defaults match the proposal: 20 seeds x {small, large} x
{uniform, weighted} x {2 slot, 4 slot closure} = 160 scenarios, with a
5 second limit per solve.
"""
from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.experiment import run_experiment


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=20, help="seeds per cell (default 20)")
    parser.add_argument("--time-limit", type=float, default=5.0, help="seconds per solve")
    parser.add_argument(
        "--out",
        default=os.path.join(os.path.dirname(__file__), "..", "results", "results.csv"),
        help="output CSV path",
    )
    args = parser.parse_args()
    out = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)

    print(f"Running benchmark: {args.seeds} seeds, {args.time_limit}s limit")
    start = time.time()
    rows = run_experiment(seeds=range(args.seeds), time_limit=args.time_limit, csv_path=out)
    elapsed = time.time() - start
    print(f"\nDone: {len(rows)} rows in {elapsed:.1f}s -> {out}")


if __name__ == "__main__":
    main()
