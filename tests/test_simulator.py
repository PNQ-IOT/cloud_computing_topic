from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlparse


REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "simulator"))

import device_simulator as sim  # noqa: E402


class SimulatorUnitTests(unittest.TestCase):
    def test_build_message_matches_architecture_schema(self) -> None:
        msg = sim.build_message(
            device_id="device-0001",
            sequence_number=1,
            temperature_c=25.0,
            vary_temp=False,
            sent_at_utc="2026-12-14T02:00:00.000Z",
        )
        self.assertEqual(
            msg,
            {
                "device_id": "device-0001",
                "sequence_number": 1,
                "sent_at_utc": "2026-12-14T02:00:00.000Z",
                "payload": {"temperature_c": 25.0},
            },
        )

    def test_build_message_vary_temp_changes_reading(self) -> None:
        m1 = sim.build_message("device-0001", 1, temperature_c=25.0, vary_temp=True)
        m2 = sim.build_message("device-0001", 2, temperature_c=25.0, vary_temp=True)
        self.assertNotEqual(m1["payload"]["temperature_c"], m2["payload"]["temperature_c"])
        self.assertTrue(m1["sent_at_utc"].endswith("Z"))

    def test_sigv4_ws_path_appends_security_token_after_signature(self) -> None:
        fixed_now = datetime(2026, 12, 14, 2, 15, 0, tzinfo=timezone.utc)
        path = sim.build_sigv4_ws_path(
            endpoint="example-ats.iot.us-east-1.amazonaws.com",
            region="us-east-1",
            access_key="ASIAEXAMPLEKEY",
            secret_key="super-secret-value",
            session_token="token/with+special=chars",
            now=fixed_now,
        )
        self.assertTrue(path.startswith("/mqtt?"))
        self.assertIn("iotdevicegateway", path)
        sig_pos = path.index("X-Amz-Signature=")
        tok_pos = path.index("X-Amz-Security-Token=")
        self.assertLess(sig_pos, tok_pos)
        self.assertNotIn("super-secret-value", path)

        parsed = urlparse(path)
        query = parse_qs(parsed.query)
        self.assertEqual(query["X-Amz-Algorithm"], ["AWS4-HMAC-SHA256"])
        self.assertEqual(query["X-Amz-Date"], ["20261214T021500Z"])
        self.assertEqual(query["X-Amz-SignedHeaders"], ["host"])
        self.assertEqual(query["X-Amz-Security-Token"], ["token/with+special=chars"])

    def test_dry_run_single_and_multi_writes_jsonl_and_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            log_dir = Path(tmpdir)
            exit_code = sim.main(
                [
                    "--dry-run",
                    "--device-id",
                    "device-0001",
                    "--topic",
                    "iot/telemetry/device-0001",
                    "--count",
                    "3",
                    "--start-seq",
                    "10",
                    "--interval",
                    "0",
                    "--log-dir",
                    str(log_dir),
                    "--run-id",
                    "test_run_01",
                ]
            )
            self.assertEqual(exit_code, 0)

            events_file = log_dir / "test_run_01_events.jsonl"
            summary_file = log_dir / "test_run_01_summary.json"
            self.assertTrue(events_file.is_file())
            self.assertTrue(summary_file.is_file())

            events = [json.loads(line) for line in events_file.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(events), 3)
            self.assertEqual([e["sequence_number"] for e in events], [10, 11, 12])
            self.assertTrue(all(e["device_id"] == "device-0001" for e in events))
            self.assertTrue(all(e["status"] == "dry_run" for e in events))

            summary = json.loads(summary_file.read_text(encoding="utf-8"))
            self.assertEqual(summary["counts"]["expected"], 3)
            self.assertEqual(summary["counts"]["dry_run"], 3)
            self.assertEqual(summary["counts"]["error"], 0)
            self.assertEqual(summary["sequence_range"], [10, 12])

    def test_validate_config_rejects_missing_mtls_credentials(self) -> None:
        clean_env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("IOT_CA_CERT", "IOT_CERT_FILE", "IOT_KEY_FILE")
        }
        with mock.patch.dict(os.environ, clean_env, clear=True):
            cfg = sim.parse_args(
                [
                    "--env-file",
                    "nonexistent.env",
                    "--auth",
                    "mtls",
                    "--endpoint",
                    "example-ats.iot.us-east-1.amazonaws.com",
                ]
            )
            errors = sim.validate_config(cfg)
            self.assertTrue(any("mtls" in err for err in errors))


if __name__ == "__main__":
    unittest.main()
