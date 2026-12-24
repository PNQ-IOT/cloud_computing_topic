# Kiến trúc hệ thống IoT — trạng thái tuần 3

Tài liệu này cập nhật kiến trúc thực tế từ [tuần 2](week-2.md) sau khi nhóm **gộp toàn bộ hạ tầng về một tài khoản AWS Academy Learner Lab duy nhất (`7701-5311-7227`)** và hoàn thiện tích hợp tầng **`SQS → Lambda → DynamoDB`** kèm kiểm chứng **1 tin đi hết luồng end-to-end** ngày `24/12/2026`.

```mermaid
flowchart LR
    A["Simulator MQTT (X.509 mTLS)"] -->|iot/loadtest/telemetry| B["AWS IoT Core"]
    B --> C["IoT Rule<br/>iot_loadtest_rule"]
    C --> D["SQS Standard<br/>iot-loadtest-queue"]
    D -->|"Batch size: 10"| E["AWS Lambda<br/>iot-loadtest-sqs-to-dynamodb"]
    E -->|"Idempotent PutItem"| F["Amazon DynamoDB<br/>iot-loadtest-telemetry"]
    E --> G["CloudWatch Logs"]
    D -. "Metrics khi đo tải (10..1000)" .-> H["CloudWatch Dashboard"]
    E -. "Metrics khi đo tải" .-> H
    F -. "Metrics khi đo tải" .-> H
```

Mũi tên nét liền thể hiện luồng **đã triển khai và kiểm chứng thực tế end-to-end bằng 1 tin + test trùng lặp** (`24/12/2026`). Các mũi tên nét đứt là phần thu thập metric cho **ma trận đo tải đa thiết bị (`10 → 100 → 250 → 500 → 1.000`)** đang phối hợp với Sang thực hiện tiếp.

## 1. Tài khoản thống nhất & mô hình bảo mật

- **Tài khoản AWS chung:** AWS Academy Learner Lab — Account ID **`7701-5311-7227`**, vùng **`us-east-1`**, mức ngân sách ban đầu ngày `24/12/2026`: **`Used $0 of $50`**.
- **Nguyên tắc không chia sẻ credentials:** Chỉ dùng 1 tài khoản để đặt toàn bộ hạ tầng AWS; không chia sẻ mật khẩu đăng nhập hay IAM credentials. Thiết bị mô phỏng xác thực qua **X.509 mTLS (cổng `8883`)** với IoT Policy `iot-loadtest-device-policy` giới hạn chặt quyền `iot:Connect` (`client/device-*`) và `iot:Publish` (`topic/iot/loadtest/telemetry`).

## 2. Cấu hình hạ tầng đã triển khai (24/12/2026)

| Thành phần | Tên tài nguyên / Cấu hình | Ghi chú kỹ thuật |
| --- | --- | --- |
| **IoT Endpoint** | `a3vylpa3e0mwpe-ats.iot.us-east-1.amazonaws.com` | ATS endpoint tài khoản `7701-5311-7227`, vùng `us-east-1` |
| **MQTT Topic** | `iot/loadtest/telemetry` | Thống nhất từ tuần 2 |
| **IoT Thing & Policy** | Thing `device-0001`, Policy `iot-loadtest-device-policy` | X.509 mTLS; hỗ trợ `client/device-*` cho mở rộng đa thiết bị |
| **IoT Rule** | `iot_loadtest_rule` (Active, SQL `2016-03-23`) | `SELECT * FROM 'iot/loadtest/telemetry'`, action SQS, tắt Base64, dùng `LabRole` |
| **Amazon SQS** | `iot-loadtest-queue` (Standard, SSE-SQS) | Visibility Timeout mặc định `30s` |
| **Amazon DynamoDB** | `iot-loadtest-telemetry` | Partition Key: `device_id` (`String`), Sort Key: `sequence_number` (`Number`), Capacity mode: **On-demand** |
| **AWS Lambda** | `iot-loadtest-sqs-to-dynamodb` (`Python 3.12`, `x86_64`) | Role `LabRole`, Memory `256 MB`, Timeout `15s`, env `DYNAMODB_TABLE=iot-loadtest-telemetry` |
| **Event Source Mapping** | `SQS (iot-loadtest-queue) → Lambda` | `Batch size: 10`, `Batch window: 0`, `Report batch item failures: Enabled`, `Activate trigger: Yes` |

- **Lý do chọn DynamoDB `On-demand`:** Tải thử nghiệm tăng theo bậc thang (`10 → 100 → 250 → 500 → 1.000` thiết bị), chế độ `On-demand` tự co giãn theo lưu lượng mà không bị throttle sớm bởi giới hạn WCU cố định; với quy mô dự kiến ~22.200 tin thử tải, chi phí ghi vẫn ở mức vài cent trong ngân sách `$50` của Learner Lab.
- **Xử lý trùng lặp & lỗi một phần trên Lambda ([`lambda/sqs_to_dynamodb.py`](../../lambda/sqs_to_dynamodb.py)):** Dùng `ConditionExpression="attribute_not_exists(device_id) AND attribute_not_exists(sequence_number)"` để chống ghi đè tin trùng (log `duplicate_skipped` và giữ nguyên `stored_at_utc` gốc); bật `batchItemFailures` để chỉ retry các bản ghi lỗi AWS tạm thời.

## 3. Kết quả kiểm chứng 1 tin End-to-End & xử lý trùng lặp (24/12/2026)

1. **Lượt gửi 1 tin chuẩn** (`run_id`: `20261224T145348Z_device-0001_mtls`):
   - **Đầu gửi (Simulator mTLS):** `device_id=device-0001`, `sequence_number=1`, `sent_at_utc=2026-12-24T14:53:49.467Z`, MQTT PUBACK `1/1`, `rtt_ms=263.27 ms`.
   - **Đích nhận (DynamoDB `iot-loadtest-telemetry`):** Khớp chính xác `device_id=device-0001`, `sequence_number=1`, `sent_at_utc=2026-12-24T14:53:49.467Z`, `stored_at_utc=2026-12-24T14:53:53.775Z`, `end_to_end_latency_ms=4308.72 ms` *(bao gồm cold start Lambda `Duration: 3238.49 ms`)*, `sqs_message_id=d092da1b-9939-4cd5-bb9a-be8d228d61ee`.
2. **Lượt kiểm chứng tin trùng lặp** (gửi lại `device_id=device-0001`, `sequence_number=1` lúc `14:58 UTC`):
   - **CloudWatch Logs Lambda:** Warm start (`Duration: 159.47 ms`), ghi nhận `{"event": "duplicate_skipped", "device_id": "device-0001", "sequence_number": 1}` và `"duplicates": 1`.
   - **DynamoDB:** Không ghi đè, giữ nguyên `stored_at_utc` gốc.

## 4. Phần chưa thực hiện tính đến 24/12/2026

- Chưa chạy **ma trận đo tải đa thiết bị (`10 → 100 → 250 → 500 → 1.000`)** do đang chờ ghép simulator đa thiết bị của Sang vào tài khoản thống nhất `7701-5311-7227`.
- Chưa thu thập số liệu CloudWatch theo các mức tải và chưa có kết luận về tầng nghẽn đầu tiên. Các mục này sẽ được cập nhật ngay sau phiên chạy chung với Sang.
