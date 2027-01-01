#!/usr/bin/env python3
"""Collect washer and dryer status across Tsinghua University dorms on Haile (海乐生活).

Zero third-party dependencies (Python 3.10+ stdlib only).
"""

from __future__ import annotations

import argparse
import csv
import json
import ssl
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

BASE_URL = "https://yshz-user.haier-ioc.com"
HEADERS = {
    "Content-Type": "application/json",
    "appType": "2",
    "appVersion": "1.8.9",
    "authorization": "",
}

TSINGHUA_ORG_ID = 146
TSINGHUA_LNG = 116.3257
TSINGHUA_LAT = 40.0103
EXCLUDED_POSITION_IDS = {497}  # 200号 (Changping campus)

CATEGORY_MAP = {
    "00": "washer",
    "02": "dryer",
}

BJT = ZoneInfo("Asia/Shanghai")

# Static fallback list of the 28 main-campus Tsinghua buildings (used if nearPosition fails).
FALLBACK_POSITIONS: list[dict[str, Any]] = [
    {"id": 440, "shopId": 2000000156, "name": "清华大学红杉学生公寓", "categoryCodeList": ["00", "01", "02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路89号"},
    {"id": 516, "shopId": 2000000077, "name": "清华大学紫荆19号楼", "categoryCodeList": ["00", "01", "02"], "workTime": "06:00-23:00", "address": "0"},
    {"id": 31921, "shopId": 2000004119, "name": "清华大学紫荆17号楼", "categoryCodeList": ["00", "01", "02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路30号"},
    {"id": 39832, "shopId": 2000008698, "name": "清华大学紫荆21号楼", "categoryCodeList": ["00", "02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 39890, "shopId": 2000008716, "name": "清华大学紫荆16号楼", "categoryCodeList": ["00", "01", "02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43711, "shopId": 2000010632, "name": "清华大学双清北楼", "categoryCodeList": ["00", "01", "02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43721, "shopId": 2000010645, "name": "清华大学紫荆23号楼", "categoryCodeList": ["00", "02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43729, "shopId": 2000010650, "name": "清华大学紫荆6号楼", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43730, "shopId": 2000010651, "name": "清华大学紫荆4号楼", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43731, "shopId": 2000010652, "name": "清华大学南区16号楼", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43733, "shopId": 2000010653, "name": "清华大学南区18号楼", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43734, "shopId": 2000010654, "name": "清华大学南区30号楼", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43735, "shopId": 2000010655, "name": "清华大学南区12号楼", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43736, "shopId": 2000010656, "name": "清华大学紫荆5号楼", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43745, "shopId": 2000010659, "name": "清华大学紫荆18号楼", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43750, "shopId": 2000010662, "name": "清华大学南区9号楼", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43751, "shopId": 2000010663, "name": "清华大学南区10号楼", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43752, "shopId": 2000010664, "name": "清华大学南区11号楼", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43754, "shopId": 2000010666, "name": "清华大学南区27号楼", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43759, "shopId": 2000010671, "name": "清华大学南区29号楼", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43761, "shopId": 2000010673, "name": "清华大学南区22号楼", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43762, "shopId": 2000010674, "name": "清华大学南区21号楼", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43763, "shopId": 2000010675, "name": "清华大学南区19号楼", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43764, "shopId": 2000010676, "name": "清华大学新斋", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43768, "shopId": 2000010680, "name": "清华大学南区31号楼", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 43772, "shopId": 2000010684, "name": "清华大学清智公寓", "categoryCodeList": ["02"], "workTime": "00:00-23:59", "address": "北京市海淀区双清路清华大学"},
    {"id": 47319, "shopId": 2000012752, "name": "清华大学紫荆15号楼", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
    {"id": 48929, "shopId": 2000013382, "name": "学生公寓32号楼", "categoryCodeList": ["02"], "workTime": "06:00-23:00", "address": "北京市海淀区双清路清华大学"},
]

BUILDINGS_HEADER = ["position_id", "shop_id", "name", "group", "categories", "work_time", "address"]
DEVICES_HEADER = ["device_id", "position_id", "category", "name", "floor"]
DAILY_HEADER = ["ts_bjt", "position_id", "category", "device_id", "floor", "state", "finish_time"]
SUMMARY_HEADER = ["ts_bjt", "position_id", "category", "total", "idle", "busy", "fault"]


def build_ssl_context() -> ssl.SSLContext:
    paths = ssl.get_default_verify_paths()
    if paths.cafile or paths.capath:
        return ssl.create_default_context()
    for candidate in ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt"):
        if Path(candidate).is_file():
            return ssl.create_default_context(cafile=candidate)
    return ssl.create_default_context()


SSL_CONTEXT = build_ssl_context()


def post_json(path: str, payload: dict[str, Any], timeout: int = 15, retries: int = 2) -> dict[str, Any]:
    url = f"{BASE_URL}{path}"
    data_bytes = json.dumps(payload).encode("utf-8")
    last_err: Exception | None = None

    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data_bytes, headers=HEADERS, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=SSL_CONTEXT) as resp:
                raw = resp.read().decode("utf-8")
            parsed = json.loads(raw)
            if not isinstance(parsed, dict) or "code" not in parsed:
                raise RuntimeError(f"Unexpected response envelope from {path}: {raw[:200]}")
            if int(parsed["code"]) != 0:
                raise RuntimeError(f"API error code={parsed['code']} msg={parsed.get('message')} on {path}")
            return parsed["data"]
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError, RuntimeError) as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(0.5 * (attempt + 1))
    assert last_err is not None
    raise last_err


def building_group(name: str) -> str:
    if "紫荆" in name:
        return "zijing"
    if "南区" in name:
        return "nanqu"
    return "other_thu"


def discover_positions() -> list[dict[str, Any]]:
    """Discover Tsinghua dorms via nearPosition with deduplication (API returns pageSize+1 overlapping items)."""
    seen: dict[int, dict[str, Any]] = {}
    total: int | None = None
    page_size = 50
    max_pages = 3

    try:
        for page in range(1, max_pages + 1):
            data = post_json(
                "/position/nearPosition",
                {"lng": TSINGHUA_LNG, "lat": TSINGHUA_LAT, "page": page, "pageSize": page_size},
            )
            items = data.get("items") or []
            if total is None and data.get("total") is not None:
                total = int(data["total"])
            if not items:
                break
            for item in items:
                pid = int(item["id"])
                seen[pid] = item
            if total is not None and len(seen) >= total:
                break
    except Exception as exc:
        print(f"[WARN] discover_positions failed ({exc}); using FALLBACK_POSITIONS", file=sys.stderr)
        return list(FALLBACK_POSITIONS)

    filtered: list[dict[str, Any]] = []
    for pid, item in seen.items():
        if item.get("organizationId") != TSINGHUA_ORG_ID:
            continue
        if pid in EXCLUDED_POSITION_IDS:
            continue
        cats = [c for c in (item.get("categoryCodeList") or []) if c in CATEGORY_MAP]
        if not cats:
            continue
        filtered.append(item)

    if not filtered:
        print("[WARN] discover_positions returned 0 Tsinghua buildings; using FALLBACK_POSITIONS", file=sys.stderr)
        return list(FALLBACK_POSITIONS)

    filtered.sort(key=lambda x: int(x["id"]))
    return filtered


def fetch_devices(position_id: int, category_code: str) -> list[dict[str, Any]]:
    """Fetch all devices of a category for a position, deduplicating by deviceId across pages."""
    seen: dict[int, dict[str, Any]] = {}
    total: int | None = None
    page_size = 50
    max_pages = 5

    for page in range(1, max_pages + 1):
        data = post_json(
            "/position/deviceDetailPage",
            {
                "positionId": position_id,
                "categoryCode": category_code,
                "page": page,
                "floorCode": "",
                "pageSize": page_size,
            },
        )
        items = data.get("items") or []
        if total is None and data.get("total") is not None:
            total = int(data["total"])
        if not items:
            break
        for item in items:
            raw_did = item.get("deviceId") if item.get("deviceId") is not None else item.get("id")
            did = int(raw_did)
            seen[did] = item
        if total is not None and len(seen) >= total:
            break

    devices = list(seen.values())
    devices.sort(key=lambda d: int(d.get("deviceId") if d.get("deviceId") is not None else d.get("id")))
    return devices


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv_if_changed(path: Path, fieldnames: list[str], rows: list[list[Any]]) -> bool:
    import io

    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(fieldnames)
    writer.writerows(rows)
    new_content = buf.getvalue()

    if path.exists() and path.read_text(encoding="utf-8") == new_content:
        return False

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(new_content, encoding="utf-8", newline="")
    return True


def append_csv_rows(path: Path, fieldnames: list[str], rows: list[list[Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not path.exists() or path.stat().st_size == 0
    with path.open("a", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        if write_header:
            writer.writerow(fieldnames)
        writer.writerows(rows)


def upsert_buildings(path: Path, positions: list[dict[str, Any]]) -> None:
    existing: dict[int, dict[str, Any]] = {}
    for row in read_csv_rows(path):
        pid = int(row["position_id"])
        existing[pid] = row

    for pos in positions:
        pid = int(pos["id"])
        name = str(pos.get("name") or "")
        cats = sorted(c for c in (pos.get("categoryCodeList") or []) if c in CATEGORY_MAP)
        existing[pid] = {
            "position_id": str(pid),
            "shop_id": "" if pos.get("shopId") is None else str(pos["shopId"]),
            "name": name,
            "group": building_group(name),
            "categories": "|".join(cats),
            "work_time": str(pos.get("workTime") or ""),
            "address": str(pos.get("address") or ""),
        }

    ordered_rows = [
        [existing[pid][col] for col in BUILDINGS_HEADER]
        for pid in sorted(existing)
    ]
    write_csv_if_changed(path, BUILDINGS_HEADER, ordered_rows)


def upsert_devices(path: Path, observed_devices: dict[tuple[int, str, int], dict[str, str]]) -> None:
    existing: dict[tuple[int, str, int], dict[str, str]] = {}
    for row in read_csv_rows(path):
        key = (int(row["position_id"]), row["category"], int(row["device_id"]))
        existing[key] = row

    existing.update(observed_devices)

    ordered_rows = [
        [existing[key][col] for col in DEVICES_HEADER]
        for key in sorted(existing)
    ]
    write_csv_if_changed(path, DEVICES_HEADER, ordered_rows)


def collect(data_dir: Path, max_workers: int = 4) -> int:
    now_bjt = datetime.now(BJT)
    ts_bjt = now_bjt.strftime("%Y-%m-%dT%H:%M:%S+08:00")
    date_str = now_bjt.strftime("%Y-%m-%d")

    positions = discover_positions()

    tasks: list[tuple[dict[str, Any], str]] = []
    for pos in positions:
        for cat_code in sorted(set(pos.get("categoryCodeList") or [])):
            if cat_code in CATEGORY_MAP:
                tasks.append((pos, cat_code))

    results: dict[tuple[int, str], list[dict[str, Any]]] = {}
    failures: list[str] = []

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        future_map = {
            pool.submit(fetch_devices, int(pos["id"]), cat_code): (pos, cat_code)
            for pos, cat_code in tasks
        }
        for future in as_completed(future_map):
            pos, cat_code = future_map[future]
            pid = int(pos["id"])
            cat_name = CATEGORY_MAP[cat_code]
            try:
                results[(pid, cat_code)] = future.result()
            except Exception as exc:
                failures.append(f"{pid} ({pos.get('name')}) {cat_name}: {exc}")

    daily_rows: list[list[Any]] = []
    summary_rows: list[list[Any]] = []
    observed_devices: dict[tuple[int, str, int], dict[str, str]] = {}

    total_washers = 0
    total_dryers = 0
    zijing21_dryer_summary: str | None = None

    for pos, cat_code in sorted(tasks, key=lambda pair: (int(pair[0]["id"]), pair[1])):
        pid = int(pos["id"])
        key = (pid, cat_code)
        if key not in results:
            continue
        cat_name = CATEGORY_MAP[cat_code]
        devices = results[key]

        idle = 0
        busy = 0
        fault = 0

        for dev in devices:
            raw_did = dev.get("deviceId") if dev.get("deviceId") is not None else dev.get("id")
            did = int(raw_did)
            floor = "" if dev.get("floorCode") is None else str(dev["floorCode"])
            state = int(dev.get("state") or 0)
            finish_time = "" if dev.get("finishTime") is None else str(dev["finishTime"])
            name = "" if dev.get("name") is None else str(dev["name"])

            if state == 1:
                idle += 1
            elif state == 2:
                busy += 1
            else:
                fault += 1

            observed_devices[(pid, cat_name, did)] = {
                "device_id": str(did),
                "position_id": str(pid),
                "category": cat_name,
                "name": name,
                "floor": floor,
            }
            daily_rows.append([ts_bjt, pid, cat_name, did, floor, state, finish_time])

        count = len(devices)
        if cat_name == "washer":
            total_washers += count
        elif cat_name == "dryer":
            total_dryers += count

        summary_rows.append([ts_bjt, pid, cat_name, count, idle, busy, fault])

        if pid == 39832 and cat_name == "dryer":
            zijing21_dryer_summary = f"idle={idle}, busy={busy}, fault={fault}, total={count}"

    total_devices = total_washers + total_dryers
    if total_devices == 0:
        print(f"[ERROR] {ts_bjt} collected 0 devices across {len(positions)} buildings.", file=sys.stderr)
        for msg in failures:
            print(f"  - {msg}", file=sys.stderr)
        return 1

    meta_dir = data_dir / "metadata"
    daily_path = data_dir / "daily" / f"{date_str}.csv"
    summary_path = data_dir / "summary.csv"

    upsert_buildings(meta_dir / "buildings.csv", positions)
    upsert_devices(meta_dir / "devices.csv", observed_devices)
    append_csv_rows(daily_path, DAILY_HEADER, daily_rows)
    append_csv_rows(summary_path, SUMMARY_HEADER, summary_rows)

    print(
        f"[{ts_bjt}] buildings={len(positions)} pairs={len(results)}/{len(tasks)} "
        f"washers={total_washers} dryers={total_dryers} total_devices={total_devices} "
        f"failures={len(failures)}"
    )
    if zijing21_dryer_summary is not None:
        print(f"  Zijing 21 (39832) dryers: {zijing21_dryer_summary}")
    if failures:
        print("  Failed calls:", file=sys.stderr)
        for msg in failures:
            print(f"    - {msg}", file=sys.stderr)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect Tsinghua dorm washer/dryer status from Haile API.")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "data",
        help="Directory to store CSV outputs (default: ./data)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=4,
        help="Concurrent request workers (default: 4)",
    )
    args = parser.parse_args()
    return collect(args.data_dir, max_workers=max(1, args.workers))


if __name__ == "__main__":
    raise SystemExit(main())
