"""AWS Lambda handler consuming IoT telemetry from SQS and writing to DynamoDB."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import json
import logging
import os
from typing import Any


DEFAULT_TABLE_NAME = "iot-loadtest-telemetry"

logger = logging.getLogger(__name__)
if not logger.handlers:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
logger.setLevel(logging.INFO)


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format with millisecond precision."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_iso_utc(value: str) -> datetime | None:
    """Parse an ISO-8601 UTC timestamp string into a timezone-aware datetime."""
    if not isinstance(value, str) or not value.strip():
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_telemetry_record(body: str) -> dict[str, Any]:
    """Parse and validate an SQS message body as a telemetry payload."""
    try:
        data = json.loads(body, parse_float=Decimal)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid JSON body: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("Message body must be a JSON object.")

    device_id = data.get("device_id")
    if not isinstance(device_id, str) or not device_id.strip():
        raise ValueError("Missing or invalid 'device_id' (non-empty string required).")

    seq = data.get("sequence_number")
    if isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
        raise ValueError("Missing or invalid 'sequence_number' (non-negative integer required).")

    return data


def is_conditional_check_failed(exc: Exception) -> bool:
    """Return True when a DynamoDB exception is a ConditionalCheckFailedException."""
    response = getattr(exc, "response", None)
    if not isinstance(response, dict):
        return False
    error = response.get("Error")
    if not isinstance(error, dict):
        return False
    return error.get("Code") == "ConditionalCheckFailedException"


def _get_dynamodb_table(table_name: str) -> Any:
    import boto3

    dynamodb = boto3.resource("dynamodb")
    return dynamodb.Table(table_name)


def process_records(records: list[dict[str, Any]], table: Any, table_name: str) -> dict[str, Any]:
    """Process a batch of SQS records and return partial batch failure identifiers."""
    batch_item_failures: list[dict[str, str]] = []
    counts = {"total": len(records), "inserted": 0, "duplicates": 0, "invalid": 0, "failed": 0}

    for record in records:
        msg_id = str(record.get("messageId") or "")
        body = record.get("body")

        try:
            data = parse_telemetry_record(body)
        except ValueError as exc:
            counts["invalid"] += 1
            logger.warning(
                json.dumps(
                    {
                        "event": "invalid_message",
                        "sqs_message_id": msg_id,
                        "error": str(exc),
                    },
                    ensure_ascii=False,
                )
            )
            continue

        device_id = data["device_id"].strip()
        sequence_number = data["sequence_number"]
        stored_at_dt = datetime.now(timezone.utc)
        stored_at_utc = stored_at_dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")

        item: dict[str, Any] = {
            "device_id": device_id,
            "sequence_number": sequence_number,
            "stored_at_utc": stored_at_utc,
            "sqs_message_id": msg_id,
        }

        sent_at_utc = data.get("sent_at_utc")
        if isinstance(sent_at_utc, str) and sent_at_utc.strip():
            item["sent_at_utc"] = sent_at_utc.strip()
            sent_dt = parse_iso_utc(sent_at_utc)
            if sent_dt is not None:
                latency_ms = round((stored_at_dt - sent_dt).total_seconds() * 1000.0, 2)
                item["end_to_end_latency_ms"] = Decimal(str(latency_ms))

        if "payload" in data:
            item["payload"] = data["payload"]

        try:
            table.put_item(
                Item=item,
                ConditionExpression="attribute_not_exists(device_id) AND attribute_not_exists(sequence_number)",
            )
            counts["inserted"] += 1
        except Exception as exc:
            if is_conditional_check_failed(exc):
                counts["duplicates"] += 1
                logger.info(
                    json.dumps(
                        {
                            "event": "duplicate_skipped",
                            "device_id": device_id,
                            "sequence_number": sequence_number,
                            "sqs_message_id": msg_id,
                        },
                        ensure_ascii=False,
                    )
                )
                continue

            counts["failed"] += 1
            error_code = getattr(exc, "response", {}).get("Error", {}).get("Code")
            logger.error(
                json.dumps(
                    {
                        "event": "write_error",
                        "device_id": device_id,
                        "sequence_number": sequence_number,
                        "sqs_message_id": msg_id,
                        "error_code": error_code,
                        "error": str(exc),
                    },
                    ensure_ascii=False,
                )
            )
            if msg_id:
                batch_item_failures.append({"itemIdentifier": msg_id})

    logger.info(
        json.dumps(
            {
                "event": "batch_summary",
                "table": table_name,
                **counts,
            },
            ensure_ascii=False,
        )
    )
    return {"batchItemFailures": batch_item_failures}


def lambda_handler(event: dict[str, Any], context: Any, table: Any = None) -> dict[str, Any]:
    """AWS Lambda entry point for SQS Event Source Mapping."""
    table_name = os.getenv("DYNAMODB_TABLE", DEFAULT_TABLE_NAME).strip() or DEFAULT_TABLE_NAME
    records = event.get("Records") or []
    target_table = table if table is not None else _get_dynamodb_table(table_name)
    return process_records(records, target_table, table_name)
