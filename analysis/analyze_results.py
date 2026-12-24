#!/usr/bin/env python3
"""Aggregate Week 3 simulator summaries and optional DynamoDB export records.

Produces:
- CSV summary table (summary_table.csv)
- Markdown table (summary_table.md) ready for Week 3 report
- Optional PNG charts (throughput_and_latency.png) when matplotlib is installed
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any


def parse_iso_utc(value: str) -> datetime:
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 2)
    rank = (p / 100.0) * (len(ordered) - 1)
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    frac = rank - low
    return round(ordered[low] + (ordered[high] - ordered[low]) * frac, 2)


def _unwrap_dynamodb_value(val: Any) -> Any:
    """Unwrap AWS CLI DynamoDB AttributeValue objects like {'S': '...'} or {'N': '...'}."""
    if isinstance(val, dict) and len(val) == 1:
        key, inner = next(iter(val.items()))
        if key == "S":
            return inner
        if key == "N":
            return float(inner) if "." in str(inner) else int(inner)
        if key == "BOOL":
            return bool(inner)
        if key == "NULL":
            return None
        if key == "M" and isinstance(inner, dict):
            return {k: _unwrap_dynamodb_value(v) for k, v in inner.items()}
        if key == "L" and isinstance(inner, list):
            return [_unwrap_dynamodb_value(v) for v in inner]
    return val


def _normalize_dynamodb_record(rec: dict[str, Any]) -> dict[str, Any]:
    return {k: _unwrap_dynamodb_value(v) for k, v in rec.items()}


def compute_end_to_end_latency(dynamodb_records_path: Path) -> dict[str, Any]:
    """Compute unique record count and end-to-end latency from DynamoDB JSON/JSONL or scan export."""
    seen: set[tuple[str, int]] = set()
    duplicates = 0
    latencies_ms: list[float] = []

    raw = dynamodb_records_path.read_text(encoding="utf-8").strip()
    if not raw:
        return {"unique_records": 0, "duplicates": 0, "e2e_median_ms": None, "e2e_p95_ms": None}

    records: list[dict[str, Any]]
    if raw.startswith("["):
        records = json.loads(raw)
    elif raw.startswith("{"):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict) and isinstance(parsed.get("Items"), list):
                records = parsed["Items"]
            elif isinstance(parsed, dict):
                records = [parsed]
            else:
                records = []
        except json.JSONDecodeError:
            records = [json.loads(line) for line in raw.splitlines() if line.strip()]
    else:
        records = [json.loads(line) for line in raw.splitlines() if line.strip()]

    for raw_rec in records:
        rec = _normalize_dynamodb_record(raw_rec)
        dev_id = str(rec["device_id"])
        seq = int(rec["sequence_number"])
        key = (dev_id, seq)
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        if rec.get("sent_at_utc") and rec.get("stored_at_utc"):
            sent_dt = parse_iso_utc(str(rec["sent_at_utc"]))
            stored_dt = parse_iso_utc(str(rec["stored_at_utc"]))
            latencies_ms.append((stored_dt - sent_dt).total_seconds() * 1000.0)
        elif rec.get("end_to_end_latency_ms") is not None:
            latencies_ms.append(float(rec["end_to_end_latency_ms"]))

    return {
        "unique_records": len(seen),
        "duplicates": duplicates,
        "e2e_median_ms": percentile(latencies_ms, 50),
        "e2e_p95_ms": percentile(latencies_ms, 95),
    }


def load_run_summaries(input_dir: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for summary_file in sorted(input_dir.glob("*_summary.json")):
        data = json.loads(summary_file.read_text(encoding="utf-8"))
        conn = data.get("connections", {})
        counts = data.get("counts", {})
        rtt = data.get("publish_rtt_ms", {})

        devices = conn.get("target_devices", 1)
        connected = conn.get("connected", 1 if data.get("mode") != "dry-run" else 0)
        sent_ok = counts.get("sent_ok", 0)
        dry_run = counts.get("dry_run", 0)
        expected = counts.get("expected", 0)
        errors = counts.get("error", 0)

        row = {
            "run_id": data.get("run_id", summary_file.stem),
            "aws_account_id": data.get("aws_account_id", "7701-5311-7227"),
            "mode": data.get("mode"),
            "devices": devices,
            "connected": connected,
            "expected": expected,
            "sent_ok": sent_ok,
            "dry_run": dry_run,
            "errors": errors,
            "elapsed_sec": data.get("send_phase_elapsed_sec", data.get("elapsed_sec")),
            "send_throughput_msg_s": data.get("send_throughput_msg_per_sec"),
            "pub_rtt_median_ms": rtt.get("median"),
            "pub_rtt_p95_ms": rtt.get("p95"),
            "stop_reason": data.get("stop_reason"),
            "git_commit": data.get("git_commit"),
        }
        rows.append(row)

    rows.sort(key=lambda r: (r["devices"], r["run_id"]))
    return rows


def write_outputs(rows: list[dict[str, Any]], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "summary_table.csv"
    md_path = out_dir / "summary_table.md"

    fieldnames = [
        "run_id",
        "aws_account_id",
        "mode",
        "devices",
        "connected",
        "expected",
        "sent_ok",
        "dry_run",
        "errors",
        "elapsed_sec",
        "send_throughput_msg_s",
        "pub_rtt_median_ms",
        "pub_rtt_p95_ms",
        "stop_reason",
        "git_commit",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    md_lines = [
        "# Bảng tổng hợp kết quả thử tải",
        "",
        "| run_id | account_id | mode | devices | connected | expected | sent_ok | errors | throughput (msg/s) | RTT median (ms) | RTT p95 (ms) | stop_reason |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for r in rows:
        md_lines.append(
            f"| {r['run_id']} | {r['aws_account_id']} | {r['mode']} | {r['devices']} | {r['connected']} | "
            f"{r['expected']} | {r['sent_ok']} | {r['errors']} | "
            f"{r['send_throughput_msg_s']} | {r['pub_rtt_median_ms']} | "
            f"{r['pub_rtt_p95_ms']} | {r['stop_reason']} |"
        )
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print(f"[SAVED] {csv_path}")
    print(f"[SAVED] {md_path}")

    # Optional chart if matplotlib is installed
    try:
        import matplotlib.pyplot as plt

        devices_x = [r["devices"] for r in rows]
        tp_y = [r["send_throughput_msg_s"] or 0.0 for r in rows]
        p95_y = [r["pub_rtt_p95_ms"] or 0.0 for r in rows]

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4))
        ax1.plot(devices_x, tp_y, marker="o")
        ax1.set_title("Send Throughput vs Devices")
        ax1.set_xlabel("Simulated Devices")
        ax1.set_ylabel("Messages / sec")
        ax1.grid(True, linestyle="--", alpha=0.5)

        ax2.plot(devices_x, p95_y, marker="s", color="tab:orange")
        ax2.set_title("Publish RTT p95 vs Devices")
        ax2.set_xlabel("Simulated Devices")
        ax2.set_ylabel("Latency (ms)")
        ax2.grid(True, linestyle="--", alpha=0.5)

        fig.tight_layout()
        chart_path = out_dir / "throughput_and_latency.png"
        fig.savefig(chart_path, dpi=150)
        plt.close(fig)
        print(f"[SAVED] {chart_path}")
    except ImportError:
        print("[INFO] matplotlib chua duoc cai dat; bo qua ve bieu do PNG.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tong hop ket qua thu tai tuan 3.")
    parser.add_argument("--input-dir", required=True, help="Thu muc chua cac file *_summary.json.")
    parser.add_argument("--out-dir", required=True, help="Thu muc xuat CSV, Markdown va bieu do.")
    parser.add_argument(
        "--dynamodb-export",
        default=None,
        help="File JSON/JSONL xuat tu DynamoDB de tinh do tre dau cuoi (tuy chon).",
    )
    args = parser.parse_args(argv)

    rows = load_run_summaries(Path(args.input_dir))
    if not rows:
        print("[WARN] Khong tim thay file *_summary.json nao.")
        return 1

    write_outputs(rows, Path(args.out_dir))

    if args.dynamodb_export:
        e2e = compute_end_to_end_latency(Path(args.dynamodb_export))
        print(f"[DYNAMODB_E2E] {json.dumps(e2e, ensure_ascii=False)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
