#!/usr/bin/env python3
"""Multi-device MQTT telemetry simulator for AWS IoT Core (Week 3).

Designed to match docs/test-plan.md and Issue #3:
- Simulates N logical devices (device-0001 .. device-NNNN)
- Distinguishes target logical devices from actual concurrent MQTT connections
  (--connections defaults to --devices, or can be set smaller for connection pooling)
- Supports safety caps (--max-messages, --max-duration), ramp-up (--ramp-up),
  and local --dry-run mode (exit 0) for offline verification
- Logs structured JSONL events and a labeled JSON summary including run_id,
  UTC timestamps, git commit, device/connection counts, throughput, and RTT stats
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import threading
import time
from typing import Any

# Ensure sibling import works whether executed directly or imported in tests
SIMULATOR_DIR = Path(__file__).resolve().parent
if str(SIMULATOR_DIR) not in sys.path:
    sys.path.insert(0, str(SIMULATOR_DIR))

import device_simulator as base  # noqa: E402


DEFAULT_WEEK3_TOPIC = "iot/loadtest/telemetry"
DEFAULT_AWS_ACCOUNT_ID = "7701-5311-7227"


@dataclass(frozen=True)
class MultiDeviceConfig:
    devices: int
    connections: int
    device_prefix: str
    topic: str
    endpoint: str
    aws_account_id: str
    region: str
    auth_mode: str  # "mtls" or "ws-sigv4"
    port: int
    qos: int
    messages_per_device: int
    start_seq: int
    interval_sec: float
    ramp_up_sec: float
    max_messages: int | None
    max_duration_sec: float | None
    temperature_c: float
    vary_temp: bool
    ca_cert: str | None
    cert_file: str | None
    key_file: str | None
    connect_timeout_sec: float
    publish_timeout_sec: float
    connect_workers: int
    log_dir: Path
    run_id: str
    dry_run: bool


def detect_git_commit() -> str | None:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(SIMULATOR_DIR.parent),
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3,
        )
        return out.strip() or None
    except Exception:
        return None


def make_multi_run_id(devices: int, auth_mode: str, dry_run: bool) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    suffix = "dryrun" if dry_run else auth_mode.replace("-", "")
    return f"{ts}_{devices}dev_{suffix}"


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


def validate_multi_config(config: MultiDeviceConfig) -> list[str]:
    errors: list[str] = []
    if config.devices < 1:
        errors.append("--devices phai >= 1.")
    if config.connections < 1:
        errors.append("--connections phai >= 1.")
    if config.connections > config.devices:
        errors.append("--connections khong duoc lon hon --devices.")
    if not config.device_prefix.strip():
        errors.append("--device-prefix khong duoc de trong.")
    if not config.topic.strip():
        errors.append("--topic khong duoc de trong.")
    if config.qos not in (0, 1):
        errors.append("AWS IoT Core chi ho tro MQTT QoS 0 hoac 1.")
    if config.messages_per_device < 1:
        errors.append("--messages-per-device phai >= 1.")
    if config.start_seq < 1:
        errors.append("--start-seq phai >= 1.")
    if config.interval_sec < 0:
        errors.append("--interval phai >= 0.")
    if config.ramp_up_sec < 0:
        errors.append("--ramp-up phai >= 0.")
    if config.max_messages is not None and config.max_messages < 1:
        errors.append("--max-messages phai >= 1.")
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


def _build_ssl_context(config: MultiDeviceConfig) -> ssl.SSLContext:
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


def _connect_single_client(
    client_id: str,
    config: MultiDeviceConfig,
) -> Any:
    try:
        import paho.mqtt.client as mqtt
    except ImportError as exc:
        raise RuntimeError(
            "Chua cai dat paho-mqtt. Hay chay: pip install -r simulator/requirements.txt"
        ) from exc

    transport = "websockets" if config.auth_mode == "ws-sigv4" else "tcp"
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id,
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
        signed_path = base.build_sigv4_ws_path(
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
        raise TimeoutError(f"Timeout ket noi MQTT client_id={client_id} sau {config.connect_timeout_sec}s.")

    rc = connect_result["rc"]
    if rc is None or rc.is_failure:
        client.loop_stop()
        client.disconnect()
        raise ConnectionError(f"Ket noi MQTT bi tu choi cho client_id={client_id} (rc={rc}).")

    return client


def _build_device_ids(prefix: str, count: int) -> list[str]:
    width = max(4, len(str(count)))
    return [f"{prefix}-{i:0{width}d}" for i in range(1, count + 1)]


def run_multi_simulation(config: MultiDeviceConfig) -> int:
    """Run a multi-device simulation with safety caps and structured logging."""
    config.log_dir.mkdir(parents=True, exist_ok=True)
    events_path = config.log_dir / f"{config.run_id}_events.jsonl"
    summary_path = config.log_dir / f"{config.run_id}_summary.json"

    started_at_utc = base.utc_now_iso()
    start_mono = time.monotonic()
    device_ids = _build_device_ids(config.device_prefix, config.devices)
    client_ids = _build_device_ids(config.device_prefix, config.connections)

    planned_total = config.devices * config.messages_per_device
    if config.max_messages is not None:
        planned_total = min(planned_total, config.max_messages)

    counts = {
        "expected": planned_total,
        "attempted": 0,
        "sent_ok": 0,
        "error": 0,
        "dry_run": 0,
    }
    conn_stats = {
        "target_devices": config.devices,
        "target_connections": config.connections,
        "connected": 0,
        "connect_errors": 0,
    }

    rtts_ms: list[float] = []
    payload_bytes_sample: int | None = None
    stop_reason = "completed"
    stop_event = threading.Event()
    state_lock = threading.Lock()
    log_lock = threading.Lock()
    clients: dict[int, Any] = {}

    print(
        f"[START] run_id={config.run_id} account={config.aws_account_id} "
        f"mode={'dry-run' if config.dry_run else config.auth_mode} "
        f"devices={config.devices} connections={config.connections} topic={config.topic} "
        f"msgs_per_dev={config.messages_per_device} planned_total={planned_total} "
        f"interval={config.interval_sec}s qos={config.qos}"
    )

    def log_event(fh: Any, event: dict[str, Any]) -> None:
        with log_lock:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")

    with events_path.open("w", encoding="utf-8") as log_file:
        # Phase 1: Establish MQTT connections (skipped in dry-run)
        if not config.dry_run:
            max_workers = max(1, min(config.connect_workers, config.connections))
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                future_map = {
                    pool.submit(_connect_single_client, cid, config): idx
                    for idx, cid in enumerate(client_ids)
                }
                for fut in as_completed(future_map):
                    idx = future_map[fut]
                    cid = client_ids[idx]
                    try:
                        clients[idx] = fut.result()
                        conn_stats["connected"] += 1
                    except Exception as exc:
                        conn_stats["connect_errors"] += 1
                        err_text = f"{type(exc).__name__}: {exc}"
                        log_event(
                            log_file,
                            {
                                "event_type": "connect",
                                "run_id": config.run_id,
                                "client_id": cid,
                                "topic": config.topic,
                                "timestamp_utc": base.utc_now_iso(),
                                "status": "error",
                                "error": err_text,
                            },
                        )
                        print(f"[CONNECT_ERROR] client_id={cid} {err_text}", file=sys.stderr)

            print(
                f"[CONNECTIONS] connected={conn_stats['connected']}/{config.connections} "
                f"errors={conn_stats['connect_errors']}"
            )
            if conn_stats["connected"] == 0:
                stop_reason = "all_connections_failed"
                stop_event.set()

        # Phase 2: Publish telemetry messages across devices
        send_phase_start = time.monotonic()

        def device_worker(dev_index: int, device_id: str) -> None:
            nonlocal payload_bytes_sample, stop_reason
            if config.ramp_up_sec > 0 and config.devices > 1:
                stagger = (dev_index / (config.devices - 1)) * config.ramp_up_sec
                if stop_event.wait(timeout=stagger):
                    return

            conn_idx = dev_index % config.connections
            client = None if config.dry_run else clients.get(conn_idx)
            if not config.dry_run and client is None:
                # Try any healthy connection only when pooling; for 1:1 mark skipped
                if config.connections < config.devices and clients:
                    healthy_keys = list(clients.keys())
                    client = clients[healthy_keys[dev_index % len(healthy_keys)]]
                else:
                    return

            dev_start = time.monotonic()
            for msg_idx in range(config.messages_per_device):
                if stop_event.is_set():
                    return

                if msg_idx > 0 and config.interval_sec > 0:
                    target = dev_start + msg_idx * config.interval_sec
                    sleep_for = target - time.monotonic()
                    if sleep_for > 0 and stop_event.wait(timeout=sleep_for):
                        return

                if config.max_duration_sec is not None:
                    if (time.monotonic() - send_phase_start) > config.max_duration_sec:
                        with state_lock:
                            if stop_reason == "completed":
                                stop_reason = "max_duration_reached"
                        stop_event.set()
                        return

                with state_lock:
                    if config.max_messages is not None and counts["attempted"] >= config.max_messages:
                        if stop_reason == "completed":
                            stop_reason = "max_messages_reached"
                        stop_event.set()
                        return
                    counts["attempted"] += 1

                seq = config.start_seq + msg_idx
                message = base.build_message(
                    device_id=device_id,
                    sequence_number=seq,
                    temperature_c=config.temperature_c,
                    vary_temp=config.vary_temp,
                )
                payload_json = json.dumps(message, separators=(",", ":"), ensure_ascii=False)
                payload_bytes = len(payload_json.encode("utf-8"))
                with state_lock:
                    if payload_bytes_sample is None:
                        payload_bytes_sample = payload_bytes

                if config.dry_run:
                    with state_lock:
                        counts["dry_run"] += 1
                    log_event(
                        log_file,
                        {
                            "event_type": "publish",
                            "run_id": config.run_id,
                            "device_id": device_id,
                            "client_id": client_ids[conn_idx],
                            "sequence_number": seq,
                            "sent_at_utc": message["sent_at_utc"],
                            "ack_at_utc": None,
                            "publish_rtt_ms": 0.0,
                            "topic": config.topic,
                            "qos": config.qos,
                            "payload_bytes": payload_bytes,
                            "status": "dry_run",
                            "error": None,
                        },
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
                        raise RuntimeError(f"publish() rc={msg_info.rc}")
                    msg_info.wait_for_publish(timeout=config.publish_timeout_sec)
                    if not msg_info.is_published():
                        raise TimeoutError(f"PUBACK timeout sau {config.publish_timeout_sec}s")
                    ack_at_utc = base.utc_now_iso()
                    rtt_ms = round((time.monotonic() - pub_start) * 1000.0, 2)
                    with state_lock:
                        counts["sent_ok"] += 1
                        rtts_ms.append(rtt_ms)
                except Exception as exc:
                    status = "error"
                    error_msg = f"{type(exc).__name__}: {exc}"
                    with state_lock:
                        counts["error"] += 1

                log_event(
                    log_file,
                    {
                        "event_type": "publish",
                        "run_id": config.run_id,
                        "device_id": device_id,
                        "client_id": client_ids[conn_idx],
                        "sequence_number": seq,
                        "sent_at_utc": message["sent_at_utc"],
                        "ack_at_utc": ack_at_utc,
                        "publish_rtt_ms": rtt_ms,
                        "topic": config.topic,
                        "qos": config.qos,
                        "payload_bytes": payload_bytes,
                        "status": status,
                        "error": error_msg,
                    },
                )

        if not stop_event.is_set():
            worker_threads = max(1, min(config.devices, 1000))
            try:
                with ThreadPoolExecutor(max_workers=worker_threads) as pool:
                    futures = [
                        pool.submit(device_worker, idx, dev_id)
                        for idx, dev_id in enumerate(device_ids)
                    ]
                    for fut in as_completed(futures):
                        fut.result()
            except KeyboardInterrupt:
                stop_reason = "interrupted_by_user"
                stop_event.set()
                print("\n[STOP] Da dung theo yeu cau nguoi dung (Ctrl+C).")

        send_elapsed_sec = round(time.monotonic() - send_phase_start, 3)

        # Phase 3: Clean disconnect (in parallel so large runs tear down quickly)
        def _close_client(c: Any) -> None:
            try:
                c.loop_stop()
                c.disconnect()
            except Exception:
                pass

        if clients:
            with ThreadPoolExecutor(max_workers=min(50, len(clients))) as close_pool:
                list(close_pool.map(_close_client, clients.values()))

    finished_at_utc = base.utc_now_iso()
    elapsed_sec = round(time.monotonic() - start_mono, 3)
    completed_msgs = counts["dry_run"] if config.dry_run else counts["sent_ok"]
    send_throughput = round(completed_msgs / send_elapsed_sec, 2) if send_elapsed_sec > 0 else 0.0

    summary = {
        "run_id": config.run_id,
        "git_commit": detect_git_commit(),
        "aws_account_id": config.aws_account_id,
        "started_at_utc": started_at_utc,
        "finished_at_utc": finished_at_utc,
        "elapsed_sec": elapsed_sec,
        "send_phase_elapsed_sec": send_elapsed_sec,
        "mode": "dry-run" if config.dry_run else config.auth_mode,
        "endpoint": None if config.dry_run else config.endpoint,
        "region": config.region,
        "port": None if config.dry_run else config.port,
        "topic": config.topic,
        "qos": config.qos,
        "messages_per_device": config.messages_per_device,
        "interval_sec": config.interval_sec,
        "ramp_up_sec": config.ramp_up_sec,
        "max_messages": config.max_messages,
        "max_duration_sec": config.max_duration_sec,
        "payload_bytes": payload_bytes_sample,
        "connections": conn_stats,
        "counts": counts,
        "send_throughput_msg_per_sec": send_throughput,
        "publish_rtt_ms": {
            "median": percentile(rtts_ms, 50),
            "p95": percentile(rtts_ms, 95),
            "max": round(max(rtts_ms), 2) if rtts_ms else None,
        },
        "stop_reason": stop_reason,
        "events_log": str(events_path),
    }
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(
        f"[DONE] stop_reason={stop_reason} devices={config.devices} "
        f"connected={conn_stats['connected']}/{config.connections} "
        f"attempted={counts['attempted']} sent_ok={counts['sent_ok']} "
        f"error={counts['error']} dry_run={counts['dry_run']} "
        f"throughput={send_throughput} msg/s elapsed={elapsed_sec}s"
    )
    print(f"[LOGS] events={events_path}")
    print(f"[LOGS] summary={summary_path}")

    if stop_reason == "all_connections_failed" or counts["error"] > 0:
        return 1
    return 0


def parse_args(argv: list[str] | None = None) -> MultiDeviceConfig:
    pre_parser = argparse.ArgumentParser(add_help=False)
    pre_parser.add_argument(
        "--env-file",
        default=str(SIMULATOR_DIR / ".env"),
        help="Duong dan file .env tuy chon (mac dinh: simulator/.env neu ton tai).",
    )
    pre_args, _ = pre_parser.parse_known_args(argv)
    if pre_args.env_file:
        base.load_env_file(Path(pre_args.env_file))

    parser = argparse.ArgumentParser(
        description="Bo mo phong da thiet bi IoT gui tin MQTT toi AWS IoT Core (Tuan 3).",
        parents=[pre_parser],
    )
    parser.add_argument("--devices", type=int, default=10, help="So dinh danh thiet bi mo phong (mac dinh: 10).")
    parser.add_argument(
        "--connections",
        type=int,
        default=None,
        help="So ket noi MQTT dong thoi thuc te (mac dinh bang --devices).",
    )
    parser.add_argument("--device-prefix", default="device", help="Tien to ma thiet bi (mac dinh: device).")
    parser.add_argument(
        "--topic",
        default=os.getenv("MQTT_TOPIC", DEFAULT_WEEK3_TOPIC),
        help=f"Topic MQTT dich (mac dinh: {DEFAULT_WEEK3_TOPIC}).",
    )
    parser.add_argument(
        "--endpoint",
        default=os.getenv("IOT_ENDPOINT", ""),
        help="AWS IoT Core data endpoint.",
    )
    parser.add_argument(
        "--account-id",
        default=os.getenv("AWS_ACCOUNT_ID", DEFAULT_AWS_ACCOUNT_ID),
        help=f"AWS Account ID thong nhat cua nhom (mac dinh: {DEFAULT_AWS_ACCOUNT_ID}).",
    )
    parser.add_argument("--region", default=os.getenv("AWS_REGION", "us-east-1"), help="AWS Region.")
    parser.add_argument(
        "--auth",
        choices=("mtls", "ws-sigv4"),
        default=os.getenv("AUTH_MODE", "mtls"),
        help="Phuong thuc xac thuc: mtls hoac ws-sigv4.",
    )
    parser.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT") or "0"), help="Cong ket noi.")
    parser.add_argument("--qos", type=int, choices=(0, 1), default=int(os.getenv("MQTT_QOS") or "1"), help="MQTT QoS.")
    parser.add_argument(
        "--messages-per-device",
        type=int,
        default=12,
        help="So tin moi thiet bi gui (mac dinh: 12 = 1 tin/10s trong 2 phut).",
    )
    parser.add_argument("--start-seq", type=int, default=1, help="sequence_number bat dau (mac dinh: 1).")
    parser.add_argument("--interval", type=float, default=10.0, help="Khoang nghi giua 2 tin cua moi thiet bi (giay).")
    parser.add_argument("--ramp-up", type=float, default=2.0, help="Thoi gian dan trai khoi dong thiet bi (giay).")
    parser.add_argument("--max-messages", type=int, default=None, help="Tran tong so tin an toan.")
    parser.add_argument("--max-duration", type=float, default=None, help="Tran thoi luong phat tin (giay).")
    parser.add_argument("--temperature", type=float, default=25.0, help="Nhiet do co ban.")
    parser.add_argument("--vary-temp", action="store_true", help="Bien thien nhe nhiet do theo sequence_number.")
    parser.add_argument("--ca-cert", default=os.getenv("IOT_CA_CERT"), help="File Root CA.")
    parser.add_argument("--cert", default=os.getenv("IOT_CERT_FILE"), help="File chung chi X.509.")
    parser.add_argument("--key", default=os.getenv("IOT_KEY_FILE"), help="File private key.")
    parser.add_argument("--connect-timeout", type=float, default=15.0, help="Timeout ket noi (giay).")
    parser.add_argument("--publish-timeout", type=float, default=10.0, help="Timeout PUBACK (giay).")
    parser.add_argument("--connect-workers", type=int, default=50, help="So luong ket noi dong thoi khi khoi tao.")
    parser.add_argument("--log-dir", default=str(SIMULATOR_DIR / "logs"), help="Thu muc luu log.")
    parser.add_argument("--run-id", default=None, help="Ma luot chay tuy chinh.")
    parser.add_argument("--dry-run", action="store_true", help="Chay thu cuc bo khong ket noi AWS.")

    args = parser.parse_args(argv)
    connections = args.connections if args.connections is not None else args.devices
    port = args.port if args.port > 0 else (443 if args.auth == "ws-sigv4" else 8883)
    run_id = args.run_id or make_multi_run_id(args.devices, args.auth, args.dry_run)

    return MultiDeviceConfig(
        devices=args.devices,
        connections=connections,
        device_prefix=args.device_prefix,
        topic=args.topic,
        endpoint=args.endpoint,
        aws_account_id=args.account_id,
        region=args.region,
        auth_mode=args.auth,
        port=port,
        qos=args.qos,
        messages_per_device=args.messages_per_device,
        start_seq=args.start_seq,
        interval_sec=args.interval,
        ramp_up_sec=args.ramp_up,
        max_messages=args.max_messages,
        max_duration_sec=args.max_duration,
        temperature_c=args.temperature,
        vary_temp=args.vary_temp,
        ca_cert=args.ca_cert,
        cert_file=args.cert,
        key_file=args.key,
        connect_timeout_sec=args.connect_timeout,
        publish_timeout_sec=args.publish_timeout,
        connect_workers=args.connect_workers,
        log_dir=Path(args.log_dir),
        run_id=run_id,
        dry_run=args.dry_run,
    )


def main(argv: list[str] | None = None) -> int:
    config = parse_args(argv)
    errors = validate_multi_config(config)
    if errors:
        print("[CONFIG_ERROR] Cau hinh chua hop le:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 2
    return run_multi_simulation(config)


if __name__ == "__main__":
    raise SystemExit(main())
