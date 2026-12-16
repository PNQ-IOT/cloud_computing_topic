#!/usr/bin/env python3
"""Single-device MQTT simulator for AWS IoT Core (Week 2).

Supports:
- Single test message (--count 1) and low-rate multi-message mode (--count N --interval S)
- Local dry-run mode (--dry-run) for verifying message schema and logging without AWS
- Authentication via X.509 mTLS (port 8883 or 443 ALPN) or MQTT over WebSocket SigV4 (port 443)
- Structured JSONL event logging and JSON run summary for tracing device_id + sequence_number
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import ssl
import sys
import threading
import time
from typing import Any
from urllib.parse import quote


EMPTY_PAYLOAD_SHA256 = hashlib.sha256(b"").hexdigest()
DEFAULT_TOPIC_TEMPLATE = "iot/telemetry/{device_id}"


@dataclass(frozen=True)
class SimulatorConfig:
    device_id: str
    client_id: str
    topic: str
    endpoint: str
    region: str
    auth_mode: str  # "mtls" or "ws-sigv4"
    port: int
    qos: int
    count: int
    start_seq: int
    interval_sec: float
    max_duration_sec: float | None
    temperature_c: float
    vary_temp: bool
    ca_cert: str | None
    cert_file: str | None
    key_file: str | None
    connect_timeout_sec: float
    publish_timeout_sec: float
    log_dir: Path
    run_id: str
    dry_run: bool


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format with millisecond precision."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def make_run_id(device_id: str, auth_mode: str, dry_run: bool) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    suffix = "dryrun" if dry_run else auth_mode.replace("-", "")
    safe_device = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in device_id)
    return f"{ts}_{safe_device}_{suffix}"


def load_env_file(env_path: Path) -> dict[str, str]:
    """Load KEY=VALUE pairs from a .env file without overriding existing OS env vars."""
    loaded: dict[str, str] = {}
    if not env_path.is_file():
        return loaded

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            loaded[key] = value
            os.environ.setdefault(key, value)
    return loaded


def build_message(
    device_id: str,
    sequence_number: int,
    temperature_c: float = 25.0,
    vary_temp: bool = False,
    sent_at_utc: str | None = None,
) -> dict[str, Any]:
    """Build a telemetry message conforming to docs/architecture.md."""
    temp = temperature_c
    if vary_temp:
        temp = round(temperature_c + math.sin(sequence_number * 0.5) * 1.5, 2)
    else:
        temp = round(temperature_c, 2)

    return {
        "device_id": device_id,
        "sequence_number": sequence_number,
        "sent_at_utc": sent_at_utc or utc_now_iso(),
        "payload": {
            "temperature_c": temp,
        },
    }


def _sign_hmac(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _get_signature_key(secret_key: str, date_stamp: str, region: str, service: str) -> bytes:
    k_date = _sign_hmac(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    k_region = _sign_hmac(k_date, region)
    k_service = _sign_hmac(k_region, service)
    return _sign_hmac(k_service, "aws4_request")


def build_sigv4_ws_path(
    endpoint: str,
    region: str,
    access_key: str,
    secret_key: str,
    session_token: str | None = None,
    now: datetime | None = None,
) -> str:
    """Create an AWS IoT Core SigV4 presigned WebSocket path (/mqtt?...).

    Per AWS IoT Core specification, X-Amz-Security-Token must be appended AFTER
    calculating the signature, not included in the canonical query string.
    """
    current_utc = now or datetime.now(timezone.utc)
    if current_utc.tzinfo is None:
        current_utc = current_utc.replace(tzinfo=timezone.utc)
    else:
        current_utc = current_utc.astimezone(timezone.utc)

    amz_date = current_utc.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = current_utc.strftime("%Y%m%d")
    service = "iotdevicegateway"
    host = endpoint.strip().lower()
    canonical_uri = "/mqtt"
    algorithm = "AWS4-HMAC-SHA256"
    credential_scope = f"{date_stamp}/{region}/{service}/aws4_request"

    canonical_querystring = "&".join(
        [
            f"X-Amz-Algorithm={algorithm}",
            f"X-Amz-Credential={quote(f'{access_key}/{credential_scope}', safe='')}",
            f"X-Amz-Date={amz_date}",
            "X-Amz-SignedHeaders=host",
        ]
    )
    canonical_headers = f"host:{host}\n"
    canonical_request = "\n".join(
        [
            "GET",
            canonical_uri,
            canonical_querystring,
            canonical_headers,
            "host",
            EMPTY_PAYLOAD_SHA256,
        ]
    )

    string_to_sign = "\n".join(
        [
            algorithm,
            amz_date,
            credential_scope,
            hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
        ]
    )

    signing_key = _get_signature_key(secret_key, date_stamp, region, service)
    signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    signed_query = f"{canonical_querystring}&X-Amz-Signature={signature}"
    if session_token:
        signed_query += f"&X-Amz-Security-Token={quote(session_token, safe='')}"
    return f"{canonical_uri}?{signed_query}"


def validate_config(config: SimulatorConfig) -> list[str]:
    """Validate configuration before attempting to run."""
    errors: list[str] = []
    if not config.device_id.strip():
        errors.append("device_id khong duoc de trong.")
    if not config.topic.strip():
        errors.append("topic khong duoc de trong.")
    if config.qos not in (0, 1):
        errors.append("AWS IoT Core chi ho tro MQTT QoS 0 hoac 1.")
    if config.count < 1:
        errors.append("--count phai >= 1.")
    if config.start_seq < 1:
        errors.append("--start-seq phai >= 1.")
    if config.interval_sec < 0:
        errors.append("--interval phai >= 0.")
    if config.max_duration_sec is not None and config.max_duration_sec <= 0:
        errors.append("--max-duration phai > 0.")

    if config.dry_run:
        return errors

    if not config.endpoint.strip() or "your-ats-endpoint" in config.endpoint:
        errors.append("Thieu --endpoint (hoac IOT_ENDPOINT) hop le cua AWS IoT Core.")

    if config.auth_mode == "mtls":
        for label, file_path in (
            ("--ca-cert / IOT_CA_CERT", config.ca_cert),
            ("--cert / IOT_CERT_FILE", config.cert_file),
            ("--key / IOT_KEY_FILE", config.key_file),
        ):
            if not file_path:
                errors.append(f"Che do mtls can tham so {label}.")
            elif not Path(file_path).is_file():
                errors.append(f"Khong tim thay file {label}: {file_path}")
    elif config.auth_mode == "ws-sigv4":
        if not os.getenv("AWS_ACCESS_KEY_ID"):
            errors.append("Che do ws-sigv4 can bien moi truong AWS_ACCESS_KEY_ID.")
        if not os.getenv("AWS_SECRET_ACCESS_KEY"):
            errors.append("Che do ws-sigv4 can bien moi truong AWS_SECRET_ACCESS_KEY.")
        if not config.region.strip():
            errors.append("Che do ws-sigv4 can --region (vi du: us-east-1).")
    else:
        errors.append(f"auth_mode khong hop le: {config.auth_mode}")

    return errors


def _build_ssl_context(config: SimulatorConfig) -> ssl.SSLContext:
    if config.auth_mode == "mtls":
        ctx = ssl.create_default_context(cafile=config.ca_cert)
        ctx.load_cert_chain(certfile=config.cert_file, keyfile=config.key_file)
        if config.port == 443:
            ctx.set_alpn_protocols(["x-amzn-mqtt-ca"])
        return ctx

    cafile = config.ca_cert
    if not cafile:
        try:
            import certifi

            cafile = certifi.where()
        except ImportError:
            cafile = None
    return ssl.create_default_context(cafile=cafile)


def connect_mqtt_client(config: SimulatorConfig) -> Any:
    """Create and connect a paho-mqtt v2 client to AWS IoT Core."""
    try:
        import paho.mqtt.client as mqtt
    except ImportError as exc:
        raise RuntimeError(
            "Chua cai dat paho-mqtt. Hay chay: pip install -r simulator/requirements.txt"
        ) from exc

    transport = "websockets" if config.auth_mode == "ws-sigv4" else "tcp"
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=config.client_id,
        protocol=mqtt.MQTTv311,
        transport=transport,
    )

    connect_event = threading.Event()
    connect_result: dict[str, Any] = {"rc": None}

    def on_connect(_client: Any, _userdata: Any, _flags: Any, reason_code: Any, _properties: Any) -> None:
        connect_result["rc"] = reason_code
        connect_event.set()

    client.on_connect = on_connect
    client.tls_set_context(_build_ssl_context(config))

    if config.auth_mode == "ws-sigv4":
        signed_path = build_sigv4_ws_path(
            endpoint=config.endpoint,
            region=config.region,
            access_key=os.environ["AWS_ACCESS_KEY_ID"],
            secret_key=os.environ["AWS_SECRET_ACCESS_KEY"],
            session_token=os.getenv("AWS_SESSION_TOKEN"),
        )
        client.ws_set_options(path=signed_path, headers={"Host": config.endpoint.strip().lower()})

    client.connect(config.endpoint.strip(), port=config.port, keepalive=60)
    client.loop_start()

    if not connect_event.wait(timeout=config.connect_timeout_sec):
        client.loop_stop()
        client.disconnect()
        raise TimeoutError(
            f"Het thoi gian cho ket noi MQTT toi {config.endpoint}:{config.port} "
            f"sau {config.connect_timeout_sec}s."
        )

    rc = connect_result["rc"]
    if rc is None or rc.is_failure:
        client.loop_stop()
        client.disconnect()
        raise ConnectionError(f"Ket noi MQTT bi tu choi (reason_code={rc}).")

    return client


def write_jsonl_event(log_file: Any, event: dict[str, Any]) -> None:
    log_file.write(json.dumps(event, ensure_ascii=False) + "\n")
    log_file.flush()


def run_simulation(config: SimulatorConfig) -> int:
    """Execute one simulator run and persist event + summary logs."""
    config.log_dir.mkdir(parents=True, exist_ok=True)
    events_path = config.log_dir / f"{config.run_id}_events.jsonl"
    summary_path = config.log_dir / f"{config.run_id}_summary.json"

    started_at_utc = utc_now_iso()
    start_mono = time.monotonic()

    counts = {
        "expected": config.count,
        "attempted": 0,
        "sent_ok": 0,
        "error": 0,
        "dry_run": 0,
    }
    first_seq: int | None = None
    last_seq: int | None = None
    stop_reason = "completed"
    connection_error: str | None = None
    payload_bytes_sample: int | None = None
    client: Any = None

    print(
        f"[START] run_id={config.run_id} mode={'dry-run' if config.dry_run else config.auth_mode} "
        f"device_id={config.device_id} topic={config.topic} count={config.count} "
        f"interval={config.interval_sec}s qos={config.qos}"
    )

    with events_path.open("w", encoding="utf-8") as log_file:
        try:
            if not config.dry_run:
                client = connect_mqtt_client(config)
                print(
                    f"[CONNECTED] endpoint={config.endpoint} port={config.port} "
                    f"client_id={config.client_id} auth={config.auth_mode}"
                )
        except Exception as exc:
            connection_error = f"{type(exc).__name__}: {exc}"
            stop_reason = "connection_failed"
            event = {
                "event_type": "connect",
                "run_id": config.run_id,
                "device_id": config.device_id,
                "topic": config.topic,
                "timestamp_utc": utc_now_iso(),
                "status": "error",
                "error": connection_error,
            }
            write_jsonl_event(log_file, event)
            print(f"[CONNECT_ERROR] {connection_error}", file=sys.stderr)

        if connection_error is None:
            send_loop_start = time.monotonic()
            try:
                for idx in range(config.count):
                    if idx > 0 and config.interval_sec > 0:
                        target_time = send_loop_start + idx * config.interval_sec
                        sleep_for = target_time - time.monotonic()
                        if sleep_for > 0:
                            time.sleep(sleep_for)

                    elapsed_loop = time.monotonic() - send_loop_start
                    if config.max_duration_sec is not None and elapsed_loop > config.max_duration_sec:
                        stop_reason = "max_duration_reached"
                        print(f"[STOP] Dat gioi han thoi luong {config.max_duration_sec}s.")
                        break

                    seq = config.start_seq + idx
                    message = build_message(
                        device_id=config.device_id,
                        sequence_number=seq,
                        temperature_c=config.temperature_c,
                        vary_temp=config.vary_temp,
                    )
                    payload_json = json.dumps(message, separators=(",", ":"), ensure_ascii=False)
                    payload_bytes = len(payload_json.encode("utf-8"))
                    if payload_bytes_sample is None:
                        payload_bytes_sample = payload_bytes

                    counts["attempted"] += 1
                    if first_seq is None:
                        first_seq = seq
                    last_seq = seq

                    if config.dry_run:
                        counts["dry_run"] += 1
                        event = {
                            "event_type": "publish",
                            "run_id": config.run_id,
                            "device_id": config.device_id,
                            "sequence_number": seq,
                            "sent_at_utc": message["sent_at_utc"],
                            "ack_at_utc": None,
                            "publish_rtt_ms": 0.0,
                            "topic": config.topic,
                            "qos": config.qos,
                            "payload_bytes": payload_bytes,
                            "status": "dry_run",
                            "error": None,
                            "message": message,
                        }
                        write_jsonl_event(log_file, event)
                        print(
                            f"[DRY-RUN {idx + 1}/{config.count}] device_id={config.device_id} "
                            f"seq={seq} sent_at_utc={message['sent_at_utc']} "
                            f"topic={config.topic} bytes={payload_bytes}"
                        )
                        continue

                    pub_start = time.monotonic()
                    status = "ok"
                    error_msg: str | None = None
                    ack_at_utc: str | None = None
                    rtt_ms: float | None = None

                    try:
                        import paho.mqtt.client as mqtt

                        msg_info = client.publish(config.topic, payload=payload_json, qos=config.qos)
                        if msg_info.rc != mqtt.MQTT_ERR_SUCCESS:
                            raise RuntimeError(f"publish() tra ve ma loi rc={msg_info.rc}")
                        msg_info.wait_for_publish(timeout=config.publish_timeout_sec)
                        if not msg_info.is_published():
                            raise TimeoutError(
                                f"Khong nhan duoc PUBACK sau {config.publish_timeout_sec}s."
                            )
                        ack_at_utc = utc_now_iso()
                        rtt_ms = round((time.monotonic() - pub_start) * 1000.0, 2)
                        counts["sent_ok"] += 1
                    except Exception as exc:
                        status = "error"
                        error_msg = f"{type(exc).__name__}: {exc}"
                        counts["error"] += 1

                    event = {
                        "event_type": "publish",
                        "run_id": config.run_id,
                        "device_id": config.device_id,
                        "sequence_number": seq,
                        "sent_at_utc": message["sent_at_utc"],
                        "ack_at_utc": ack_at_utc,
                        "publish_rtt_ms": rtt_ms,
                        "topic": config.topic,
                        "qos": config.qos,
                        "payload_bytes": payload_bytes,
                        "status": status,
                        "error": error_msg,
                    }
                    write_jsonl_event(log_file, event)
                    if status == "ok":
                        print(
                            f"[OK {idx + 1}/{config.count}] device_id={config.device_id} "
                            f"seq={seq} sent_at_utc={message['sent_at_utc']} "
                            f"topic={config.topic} rtt_ms={rtt_ms}"
                        )
                    else:
                        print(
                            f"[ERR {idx + 1}/{config.count}] device_id={config.device_id} "
                            f"seq={seq} sent_at_utc={message['sent_at_utc']} error={error_msg}",
                            file=sys.stderr,
                        )
            except KeyboardInterrupt:
                stop_reason = "interrupted_by_user"
                print("\n[STOP] Da dung theo yeu cau nguoi dung (Ctrl+C).")
            finally:
                if client is not None:
                    try:
                        client.loop_stop()
                        client.disconnect()
                    except Exception:
                        pass

    finished_at_utc = utc_now_iso()
    elapsed_sec = round(time.monotonic() - start_mono, 3)

    summary = {
        "run_id": config.run_id,
        "started_at_utc": started_at_utc,
        "finished_at_utc": finished_at_utc,
        "elapsed_sec": elapsed_sec,
        "mode": "dry-run" if config.dry_run else config.auth_mode,
        "endpoint": None if config.dry_run else config.endpoint,
        "region": config.region,
        "port": None if config.dry_run else config.port,
        "device_id": config.device_id,
        "client_id": config.client_id,
        "topic": config.topic,
        "qos": config.qos,
        "interval_sec": config.interval_sec,
        "max_duration_sec": config.max_duration_sec,
        "payload_bytes": payload_bytes_sample,
        "sequence_range": [first_seq, last_seq] if first_seq is not None else None,
        "counts": counts,
        "stop_reason": stop_reason,
        "connection_error": connection_error,
        "events_log": str(events_path),
    }
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(
        f"[DONE] stop_reason={stop_reason} attempted={counts['attempted']} "
        f"sent_ok={counts['sent_ok']} error={counts['error']} dry_run={counts['dry_run']} "
        f"elapsed={elapsed_sec}s"
    )
    print(f"[LOGS] events={events_path}")
    print(f"[LOGS] summary={summary_path}")

    if connection_error is not None or counts["error"] > 0:
        return 1
    return 0


def parse_args(argv: list[str] | None = None) -> SimulatorConfig:
    pre_parser = argparse.ArgumentParser(add_help=False)
    pre_parser.add_argument(
        "--env-file",
        default=str(Path(__file__).resolve().parent / ".env"),
        help="Duong dan file .env tuy chon (mac dinh: simulator/.env neu ton tai).",
    )
    pre_args, _ = pre_parser.parse_known_args(argv)
    if pre_args.env_file:
        load_env_file(Path(pre_args.env_file))

    parser = argparse.ArgumentParser(
        description="Bo mo phong 1 thiet bi IoT gui tin MQTT toi AWS IoT Core (Tuan 2).",
        parents=[pre_parser],
    )
    parser.add_argument(
        "--device-id",
        default=os.getenv("DEVICE_ID", "device-0001"),
        help="Ma thiet bi (mac dinh: device-0001).",
    )
    parser.add_argument(
        "--client-id",
        default=os.getenv("MQTT_CLIENT_ID"),
        help="MQTT client_id (mac dinh trung voi --device-id).",
    )
    parser.add_argument(
        "--topic",
        default=os.getenv("MQTT_TOPIC"),
        help="Topic MQTT dich (mac dinh: iot/telemetry/<device_id>).",
    )
    parser.add_argument(
        "--endpoint",
        default=os.getenv("IOT_ENDPOINT", ""),
        help="AWS IoT Core data endpoint (vi du: xxxx-ats.iot.us-east-1.amazonaws.com).",
    )
    parser.add_argument(
        "--region",
        default=os.getenv("AWS_REGION", "us-east-1"),
        help="AWS Region (mac dinh: us-east-1).",
    )
    parser.add_argument(
        "--auth",
        choices=("mtls", "ws-sigv4"),
        default=os.getenv("AUTH_MODE", "mtls"),
        help="Phuong thuc xac thuc: mtls (X.509) hoac ws-sigv4 (WebSocket + AWS credentials).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("MQTT_PORT") or "0"),
        help="Cong ket noi (mac dinh: 8883 cho mtls, 443 cho ws-sigv4).",
    )
    parser.add_argument(
        "--qos",
        type=int,
        choices=(0, 1),
        default=int(os.getenv("MQTT_QOS") or "1"),
        help="Muc MQTT QoS: 0 hoac 1 (mac dinh: 1).",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=1,
        help="So tin can gui: 1 cho che do gui mot tin thu, >1 cho che do gui nhieu tin (mac dinh: 1).",
    )
    parser.add_argument(
        "--start-seq",
        type=int,
        default=1,
        help="Gia tri sequence_number bat dau (mac dinh: 1).",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=5.0,
        help="Khoang nghi giua hai tin tinh bang giay khi --count > 1 (mac dinh: 5.0).",
    )
    parser.add_argument(
        "--max-duration",
        type=float,
        default=None,
        help="Gioi han thoi luong toi da (giay) de tranh gui vuot muc du kien.",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=25.0,
        help="Gia tri temperature_c co ban trong payload (mac dinh: 25.0).",
    )
    parser.add_argument(
        "--vary-temp",
        action="store_true",
        help="Bien thien nhe temperature_c theo sequence_number thay vi co dinh.",
    )
    parser.add_argument(
        "--ca-cert",
        default=os.getenv("IOT_CA_CERT"),
        help="Duong dan file Root CA (vi du: certs/AmazonRootCA1.pem).",
    )
    parser.add_argument(
        "--cert",
        default=os.getenv("IOT_CERT_FILE"),
        help="Duong dan file chung chi thiet bi (chi dung cho --auth mtls).",
    )
    parser.add_argument(
        "--key",
        default=os.getenv("IOT_KEY_FILE"),
        help="Duong dan file private key thiet bi (chi dung cho --auth mtls).",
    )
    parser.add_argument(
        "--connect-timeout",
        type=float,
        default=15.0,
        help="Thoi gian cho ket noi toi da tinh bang giay (mac dinh: 15).",
    )
    parser.add_argument(
        "--publish-timeout",
        type=float,
        default=10.0,
        help="Thoi gian cho PUBACK toi da cho moi tin tinh bang giay (mac dinh: 10).",
    )
    parser.add_argument(
        "--log-dir",
        default=str(Path(__file__).resolve().parent / "logs"),
        help="Thu muc luu file log JSONL va summary JSON (mac dinh: simulator/logs).",
    )
    parser.add_argument(
        "--run-id",
        default=None,
        help="Ma luot chay tuy chinh (mac dinh tu sinh theo thoi gian UTC).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Chay thu cuc bo khong ket noi AWS de kiem tra payload va log.",
    )

    args = parser.parse_args(argv)
    topic = args.topic or DEFAULT_TOPIC_TEMPLATE.format(device_id=args.device_id)
    client_id = args.client_id or args.device_id
    port = args.port if args.port > 0 else (443 if args.auth == "ws-sigv4" else 8883)
    run_id = args.run_id or make_run_id(args.device_id, args.auth, args.dry_run)

    return SimulatorConfig(
        device_id=args.device_id,
        client_id=client_id,
        topic=topic,
        endpoint=args.endpoint,
        region=args.region,
        auth_mode=args.auth,
        port=port,
        qos=args.qos,
        count=args.count,
        start_seq=args.start_seq,
        interval_sec=args.interval,
        max_duration_sec=args.max_duration,
        temperature_c=args.temperature,
        vary_temp=args.vary_temp,
        ca_cert=args.ca_cert,
        cert_file=args.cert,
        key_file=args.key,
        connect_timeout_sec=args.connect_timeout,
        publish_timeout_sec=args.publish_timeout,
        log_dir=Path(args.log_dir),
        run_id=run_id,
        dry_run=args.dry_run,
    )


def main(argv: list[str] | None = None) -> int:
    config = parse_args(argv)
    errors = validate_config(config)
    if errors:
        print("[CONFIG_ERROR] Cau hinh chua hop le:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 2
    return run_simulation(config)


if __name__ == "__main__":
    raise SystemExit(main())
