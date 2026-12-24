from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "simulator"))
sys.path.insert(0, str(REPO_ROOT / "analysis"))

import multi_device_simulator as msim  # noqa: E402
import analyze_results as analyzer  # noqa: E402


class MultiDeviceSimulatorTests(unittest.TestCase):
    def test_dry_run_multi_device_and_connections_distinction(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            log_dir = Path(tmpdir)
            rc = msim.main(
                [
                    "--dry-run",
                    "--devices",
                    "10",
                    "--connections",
                    "4",
                    "--messages-per-device",
                    "2",
                    "--interval",
                    "0",
                    "--ramp-up",
                    "0",
                    "--topic",
                    "iot/loadtest/telemetry",
                    "--log-dir",
                    str(log_dir),
                    "--run-id",
                    "test_10dev",
                ]
            )
            self.assertEqual(rc, 0)

            events_file = log_dir / "test_10dev_events.jsonl"
            summary_file = log_dir / "test_10dev_summary.json"
            self.assertTrue(events_file.is_file())
            self.assertTrue(summary_file.is_file())

            events = [json.loads(line) for line in events_file.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(events), 20)
            unique_devices = {e["device_id"] for e in events}
            unique_clients = {e["client_id"] for e in events}
            self.assertEqual(len(unique_devices), 10)
            self.assertEqual(len(unique_clients), 4)
            self.assertTrue(all(e["status"] == "dry_run" for e in events))

            summary = json.loads(summary_file.read_text(encoding="utf-8"))
            self.assertEqual(summary["aws_account_id"], "7701-5311-7227")
            self.assertEqual(summary["connections"]["target_devices"], 10)
            self.assertEqual(summary["connections"]["target_connections"], 4)
            self.assertEqual(summary["counts"]["expected"], 20)
            self.assertEqual(summary["counts"]["dry_run"], 20)
            self.assertEqual(summary["counts"]["error"], 0)
            self.assertEqual(summary["stop_reason"], "completed")

    def test_max_messages_safety_cap_stops_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            log_dir = Path(tmpdir)
            rc = msim.main(
                [
                    "--dry-run",
                    "--devices",
                    "5",
                    "--messages-per-device",
                    "10",
                    "--max-messages",
                    "7",
                    "--interval",
                    "0",
                    "--ramp-up",
                    "0",
                    "--log-dir",
                    str(log_dir),
                    "--run-id",
                    "test_cap",
                ]
            )
            self.assertEqual(rc, 0)
            summary = json.loads((log_dir / "test_cap_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["counts"]["expected"], 7)
            self.assertEqual(summary["counts"]["dry_run"], 7)

    def test_validate_rejects_connections_gt_devices(self) -> None:
        cfg = msim.parse_args(
            [
                "--env-file",
                "nonexistent.env",
                "--dry-run",
                "--devices",
                "5",
                "--connections",
                "10",
            ]
        )
        errors = msim.validate_multi_config(cfg)
        self.assertTrue(any("--connections" in e for e in errors))

    def test_analyzer_aggregates_summaries_and_e2e_latency(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            log_dir = tmp / "logs"
            out_dir = tmp / "out"
            msim.main(
                [
                    "--dry-run",
                    "--devices",
                    "10",
                    "--messages-per-device",
                    "1",
                    "--interval",
                    "0",
                    "--ramp-up",
                    "0",
                    "--log-dir",
                    str(log_dir),
                    "--run-id",
                    "run_10",
                ]
            )
            rc = analyzer.main(["--input-dir", str(log_dir), "--out-dir", str(out_dir)])
            self.assertEqual(rc, 0)
            self.assertTrue((out_dir / "summary_table.csv").is_file())
            self.assertTrue((out_dir / "summary_table.md").is_file())

            ddb_export = tmp / "ddb.jsonl"
            ddb_export.write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "device_id": "device-0001",
                                "sequence_number": 1,
                                "sent_at_utc": "2026-12-21T10:00:00.000Z",
                                "stored_at_utc": "2026-12-21T10:00:00.250Z",
                            }
                        ),
                        json.dumps(
                            {
                                "device_id": "device-0001",
                                "sequence_number": 1,
                                "sent_at_utc": "2026-12-21T10:00:00.000Z",
                                "stored_at_utc": "2026-12-21T10:00:00.300Z",
                            }
                        ),
                        json.dumps(
                            {
                                "device_id": "device-0002",
                                "sequence_number": 1,
                                "sent_at_utc": "2026-12-21T10:00:00.000Z",
                                "stored_at_utc": "2026-12-21T10:00:00.500Z",
                            }
                        ),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            e2e = analyzer.compute_end_to_end_latency(ddb_export)
            self.assertEqual(e2e["unique_records"], 2)
            self.assertEqual(e2e["duplicates"], 1)
            self.assertEqual(e2e["e2e_median_ms"], 375.0)
            self.assertEqual(e2e["e2e_p95_ms"], 487.5)

            # Verify raw `aws dynamodb scan` format matching Quoc's iot-loadtest-telemetry table
            ddb_scan = tmp / "ddb_scan.json"
            ddb_scan.write_text(
                json.dumps(
                    {
                        "Items": [
                            {
                                "device_id": {"S": "device-0001"},
                                "sequence_number": {"N": "1"},
                                "sent_at_utc": {"S": "2026-12-24T14:53:49.467Z"},
                                "stored_at_utc": {"S": "2026-12-24T14:53:53.775Z"},
                                "end_to_end_latency_ms": {"N": "4308.72"},
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            e2e_scan = analyzer.compute_end_to_end_latency(ddb_scan)
            self.assertEqual(e2e_scan["unique_records"], 1)
            self.assertEqual(e2e_scan["duplicates"], 0)
            self.assertEqual(e2e_scan["e2e_median_ms"], 4308.0)


if __name__ == "__main__":
    unittest.main()
