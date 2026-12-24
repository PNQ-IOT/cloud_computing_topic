from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest


REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "lambda"))

import sqs_to_dynamodb as fn  # noqa: E402


class MockClientError(Exception):
    def __init__(self, code: str, message: str = "mock error") -> None:
        super().__init__(message)
        self.response = {"Error": {"Code": code, "Message": message}}


class FakeDynamoTable:
    def __init__(self, fail_codes: dict[tuple[str, int], str] | None = None) -> None:
        self.items: dict[tuple[str, int], dict] = {}
        self.fail_codes = fail_codes or {}

    def put_item(self, Item: dict, ConditionExpression: str) -> None:  # noqa: N803
        key = (Item["device_id"], Item["sequence_number"])
        if key in self.fail_codes:
            raise MockClientError(self.fail_codes[key], f"Forced {self.fail_codes[key]}")
        if "attribute_not_exists" in ConditionExpression and key in self.items:
            raise MockClientError("ConditionalCheckFailedException", "Duplicate item")
        self.items[key] = Item


class LambdaUnitTests(unittest.TestCase):
    def test_valid_batch_inserts_items_and_computes_latency(self) -> None:
        table = FakeDynamoTable()
        event = {
            "Records": [
                {
                    "messageId": "msg-1",
                    "body": json.dumps(
                        {
                            "device_id": "device-0001",
                            "sequence_number": 1,
                            "sent_at_utc": "2026-12-24T14:00:00.000Z",
                            "payload": {"temperature_c": 25.5},
                        }
                    ),
                }
            ]
        }

        result = fn.lambda_handler(event, None, table=table)
        self.assertEqual(result, {"batchItemFailures": []})
        self.assertIn(("device-0001", 1), table.items)

        stored = table.items[("device-0001", 1)]
        self.assertTrue(stored["stored_at_utc"].endswith("Z"))
        self.assertEqual(stored["sqs_message_id"], "msg-1")
        self.assertEqual(stored["payload"]["temperature_c"], Decimal("25.5"))
        self.assertIsInstance(stored["end_to_end_latency_ms"], Decimal)

    def test_duplicate_message_is_skipped_without_failing_batch(self) -> None:
        table = FakeDynamoTable()
        table.items[("device-0001", 1)] = {
            "device_id": "device-0001",
            "sequence_number": 1,
            "stored_at_utc": "2026-12-24T14:00:01.000Z",
        }
        event = {
            "Records": [
                {
                    "messageId": "msg-dup",
                    "body": json.dumps({"device_id": "device-0001", "sequence_number": 1}),
                }
            ]
        }

        result = fn.lambda_handler(event, None, table=table)
        self.assertEqual(result, {"batchItemFailures": []})
        self.assertEqual(
            table.items[("device-0001", 1)]["stored_at_utc"],
            "2026-12-24T14:00:01.000Z",
        )

    def test_invalid_messages_are_logged_and_not_retried(self) -> None:
        table = FakeDynamoTable()
        event = {
            "Records": [
                {"messageId": "msg-bad-json", "body": "{not-json"},
                {"messageId": "msg-no-seq", "body": json.dumps({"device_id": "device-0001"})},
            ]
        }

        result = fn.lambda_handler(event, None, table=table)
        self.assertEqual(result, {"batchItemFailures": []})
        self.assertEqual(len(table.items), 0)

    def test_transient_error_returns_only_failed_message_id(self) -> None:
        table = FakeDynamoTable(fail_codes={("device-0002", 2): "ThrottlingException"})
        event = {
            "Records": [
                {
                    "messageId": "msg-ok",
                    "body": json.dumps({"device_id": "device-0001", "sequence_number": 1}),
                },
                {
                    "messageId": "msg-fail",
                    "body": json.dumps({"device_id": "device-0002", "sequence_number": 2}),
                },
            ]
        }

        result = fn.lambda_handler(event, None, table=table)
        self.assertEqual(result, {"batchItemFailures": [{"itemIdentifier": "msg-fail"}]})
        self.assertIn(("device-0001", 1), table.items)
        self.assertNotIn(("device-0002", 2), table.items)


if __name__ == "__main__":
    unittest.main()
