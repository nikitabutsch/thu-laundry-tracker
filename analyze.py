#!/usr/bin/env python3
"""Summarize collected Tsinghua dorm laundry data (stdlib only; optional matplotlib heatmap)."""

from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def load_buildings(meta_path: Path) -> dict[str, dict[str, str]]:
    if not meta_path.exists():
        return {}
    with meta_path.open("r", encoding="utf-8", newline="") as f:
        return {row["position_id"]: row for row in csv.DictReader(f)}


def load_summary(summary_path: Path) -> list[dict[str, str]]:
    if not summary_path.exists():
        return []
    with summary_path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def pct_bar(frac: float, width: int = 12) -> str:
    filled = round(max(0.0, min(1.0, frac)) * width)
    return "#" * filled + "." * (width - filled)


def print_latest_zijing(rows: list[dict[str, str]], buildings: dict[str, dict[str, str]]) -> None:
    if not rows:
        return
    latest_ts = max(r["ts_bjt"] for r in rows)
    latest_rows = [
        r for r in rows
        if r["ts_bjt"] == latest_ts and buildings.get(r["position_id"], {}).get("group") == "zijing"
    ]
    latest_rows.sort(key=lambda r: (buildings.get(r["position_id"], {}).get("name", r["position_id"]), r["category"]))

    print(f"=== Latest Zijing Status ({latest_ts}) ===")
    print(f"{'Building':<24} {'ID':>6} {'Cat':<7} {'Idle':>4} {'Busy':>4} {'Fault':>5} {'Total':>5}")
    print("-" * 62)
    for r in latest_rows:
        name = buildings.get(r["position_id"], {}).get("name", r["position_id"])
        print(
            f"{name:<24} {r['position_id']:>6} {r['category']:<7} "
            f"{r['idle']:>4} {r['busy']:>4} {r['fault']:>5} {r['total']:>5}"
        )
    print()


def print_utilization_summary(
    rows: list[dict[str, str]],
    buildings: dict[str, dict[str, str]],
    category: str,
) -> None:
    stats: dict[str, dict[str, float]] = defaultdict(lambda: {"n": 0, "busy": 0, "idle": 0, "total": 0})
    for r in rows:
        if r["category"] != category:
            continue
        pid = r["position_id"]
        stats[pid]["n"] += 1
        stats[pid]["busy"] += int(r["busy"])
        stats[pid]["idle"] += int(r["idle"])
        stats[pid]["total"] += int(r["total"])

    if not stats:
        print(f"No summary rows found for category={category}.")
        return

    print(f"=== Per-Building Utilization ({category}) ===")
    print(f"{'Building':<24} {'Group':<10} {'ID':>6} {'Snaps':>5} {'AvgBusy%':>9} {'P(any free)':>12}")
    print("-" * 72)

    any_free: dict[str, int] = defaultdict(int)
    for r in rows:
        if r["category"] == category and int(r["idle"]) > 0:
            any_free[r["position_id"]] += 1

    def sort_key(pid: str) -> tuple[int, str]:
        grp = buildings.get(pid, {}).get("group", "other_thu")
        order = {"zijing": 0, "nanqu": 1, "other_thu": 2}.get(grp, 3)
        name = buildings.get(pid, {}).get("name", pid)
        return (order, name)

    for pid in sorted(stats, key=sort_key):
        s = stats[pid]
        info = buildings.get(pid, {})
        name = info.get("name", pid)
        grp = info.get("group", "?")
        util = (s["busy"] / s["total"] * 100.0) if s["total"] > 0 else 0.0
        p_free = (any_free[pid] / s["n"] * 100.0) if s["n"] > 0 else 0.0
        print(f"{name:<24} {grp:<10} {pid:>6} {int(s['n']):>5} {util:>8.1f}% {p_free:>11.1f}%")
    print()


def compute_time_buckets(rows: list[dict[str, str]], building_id: str, category: str):
    by_hour: dict[int, list[int]] = defaultdict(list)
    by_wh: dict[tuple[int, int], list[int]] = defaultdict(list)

    for r in rows:
        if r["position_id"] != building_id or r["category"] != category:
            continue
        dt = datetime.fromisoformat(r["ts_bjt"])
        is_free = 1 if int(r["idle"]) > 0 else 0
        by_hour[dt.hour].append(is_free)
        by_wh[(dt.weekday(), dt.hour)].append(is_free)

    return by_hour, by_wh


def print_availability_tables(
    rows: list[dict[str, str]],
    buildings: dict[str, dict[str, str]],
    building_id: str,
    category: str,
) -> tuple[dict[int, list[int]], dict[tuple[int, int], list[int]]]:
    by_hour, by_wh = compute_time_buckets(rows, building_id, category)
    bname = buildings.get(building_id, {}).get("name", building_id)

    print(f"=== Hourly Availability: {bname} ({building_id}) [{category}] ===")
    if not by_hour:
        print("No data yet for this building/category.\n")
        return by_hour, by_wh

    print(f"{'Hour':>4} {'n':>4} {'P(free)':>8}  Chart")
    for hour in sorted(by_hour):
        vals = by_hour[hour]
        prob = sum(vals) / len(vals)
        print(f"{hour:02d}:00 {len(vals):>3} {prob * 100:>7.1f}%  [{pct_bar(prob)}]")
    print()

    print(f"=== Weekday x Hour P(>=1 free): {bname} ({building_id}) [{category}] ===")
    hours = sorted({h for _, h in by_wh})
    header = "Day  " + " ".join(f"{h:02d}" for h in hours)
    print(header)
    for wd in range(7):
        cells = []
        for h in hours:
            vals = by_wh.get((wd, h))
            if not vals:
                cells.append(" .")
            else:
                pct = round(sum(vals) / len(vals) * 9)
                cells.append(f" {pct}")
        print(f"{WEEKDAYS[wd]:<4} " + " ".join(cells))
    print("(Scale: 0=never free .. 9=always free, .=no samples yet)\n")
    return by_hour, by_wh


def save_heatmap(
    out_path: Path,
    by_wh: dict[tuple[int, int], list[int]],
    building_name: str,
    building_id: str,
    category: str,
) -> None:
    try:
        import matplotlib.pyplot as plt  # type: ignore
    except ImportError:
        print("[WARN] matplotlib is not installed; skipping heatmap PNG generation.", file=sys.stderr)
        return

    hours = list(range(24))
    matrix: list[list[float]] = []
    for wd in range(7):
        row = []
        for h in hours:
            vals = by_wh.get((wd, h))
            row.append(sum(vals) / len(vals) if vals else float("nan"))
        matrix.append(row)

    fig, ax = plt.subplots(figsize=(12, 4.5))
    im = ax.imshow(matrix, aspect="auto", vmin=0.0, vmax=1.0, cmap="YlGn")
    ax.set_xticks(hours)
    ax.set_xticklabels([f"{h:02d}" for h in hours])
    ax.set_yticks(range(7))
    ax.set_yticklabels(WEEKDAYS)
    ax.set_xlabel("Hour (BJT)")
    ax.set_title(f"P(>=1 {category} free) — {building_name} ({building_id})")
    cbar = fig.colorbar(im, ax=ax)
    cbar.set_label("Probability free")
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=150)
    print(f"Saved heatmap to {out_path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze Tsinghua dorm laundry snapshots.")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "data",
        help="Path to data directory (default: ./data)",
    )
    parser.add_argument(
        "--building",
        default="39832",
        help="Building position_id for hourly table (default: 39832 = Zijing 21)",
    )
    parser.add_argument(
        "--category",
        choices=("dryer", "washer"),
        default="dryer",
        help="Machine category (default: dryer)",
    )
    parser.add_argument(
        "--heatmap",
        type=Path,
        default=None,
        help="Optional output PNG path for weekday x hour heatmap (requires matplotlib)",
    )
    args = parser.parse_args()

    buildings = load_buildings(args.data_dir / "metadata" / "buildings.csv")
    rows = load_summary(args.data_dir / "summary.csv")

    if not rows:
        print("No data found in summary.csv. Run collect.py first.", file=sys.stderr)
        return 1

    timestamps = sorted({r["ts_bjt"] for r in rows})
    print(f"Loaded {len(rows)} summary rows across {len(timestamps)} snapshot(s).")
    print(f"Range: {timestamps[0]} -> {timestamps[-1]}\n")

    print_latest_zijing(rows, buildings)
    print_utilization_summary(rows, buildings, args.category)
    _, by_wh = print_availability_tables(rows, buildings, str(args.building), args.category)

    if args.heatmap is not None:
        bname = buildings.get(str(args.building), {}).get("name", str(args.building))
        save_heatmap(args.heatmap, by_wh, bname, str(args.building), args.category)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
