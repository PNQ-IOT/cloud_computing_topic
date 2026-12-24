# Kiến trúc hệ thống IoT — trạng thái tuần 3

Tài liệu này cập nhật kiến trúc thực tế từ [tuần 2](week-2.md) sau khi nhóm **gộp toàn bộ hạ tầng về một tài khoản AWS Academy Learner Lab duy nhất (`7701-5311-7227`)**, hoàn thiện tích hợp **`SQS → Lambda → DynamoDB`**, kiểm chứng **1 tin đi hết luồng end-to-end**, và thực hiện **đo tải tăng dần đến `1.000` thiết bị** trong ngày `24–25/12/2026`.

```mermaid
flowchart LR
    A["Simulator MQTT (X.509 mTLS<br/>10..1.000 thiết bị)"] -->|iot/loadtest/telemetry| B["AWS IoT Core"]
    B --> C["IoT Rule<br/>iot_loadtest_rule"]
    C --> D["SQS Standard<br/>iot-loadtest-queue"]
    D -->|"Batch size: 10"| E["AWS Lambda<br/>iot-loadtest-sqs-to-dynamodb"]
    E -->|"Idempotent PutItem"| F["Amazon DynamoDB<br/>iot-loadtest-telemetry"]
    D --> G["CloudWatch Metrics & Logs"]
    E --> G
    F --> G
```

Toàn bộ luồng từ Simulator đa thiết bị qua IoT Core → Rule → SQS → Lambda → DynamoDB và thu thập CloudWatch đã được kiểm chứng thực tế qua đủ 5 mức tải (`10 → 100 → 250 → 500 → 1.000` thiết bị).

## 1. Tài khoản thống nhất & mô hình bảo mật

- **Tài khoản AWS chung:** AWS Academy Learner Lab — Account ID **`7701-5311-7227`**, vùng **`us-east-1`**, mức ngân sách ban đầu ngày `24/12/2026`: **`Used $0 of $50`**.
- **Nguyên tắc không chia sẻ credentials:** Chỉ dùng 1 tài khoản để đặt toàn bộ hạ tầng AWS; không chia sẻ mật khẩu đăng nhập hay IAM credentials. Thiết bị mô phỏng xác thực qua **X.509 mTLS (cổng `8883`)** với IoT Policy `iot-loadtest-device-policy` giới hạn chặt quyền `iot:Connect` (`client/device-*`) và `iot:Publish` (`topic/iot/loadtest/telemetry`).

## 2. Cấu hình hạ tầng đã triển khai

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

- **Lý do chọn DynamoDB `On-demand`:** Tải thử nghiệm tăng theo bậc thang (`10 → 100 → 250 → 500 → 1.000` thiết bị), chế độ `On-demand` tự co giãn theo lưu lượng mà không bị throttle sớm bởi giới hạn WCU cố định; với quy mô ~22.322 bản ghi thử tải, chi phí ghi vẫn ở mức rất thấp trong ngân sách `$50` của Learner Lab.
- **Xử lý trùng lặp & lỗi một phần trên Lambda ([`lambda/sqs_to_dynamodb.py`](../../lambda/sqs_to_dynamodb.py)):** Dùng `ConditionExpression="attribute_not_exists(device_id) AND attribute_not_exists(sequence_number)"` để chống ghi đè tin trùng (log `duplicate_skipped` và giữ nguyên `stored_at_utc` gốc); bật `batchItemFailures` để chỉ retry các bản ghi lỗi AWS tạm thời.

## 3. Kết quả kiểm chứng 1 tin End-to-End & xử lý trùng lặp (24/12/2026)

1. **Lượt gửi 1 tin chuẩn** (`run_id`: `20261224T145348Z_device-0001_mtls`):
   - **Đầu gửi (Simulator mTLS):** `device_id=device-0001`, `sequence_number=1`, `sent_at_utc=2026-12-24T14:53:49.467Z`, MQTT PUBACK `1/1`, `rtt_ms=263.27 ms`.
   - **Đích nhận (DynamoDB `iot-loadtest-telemetry`):** Khớp chính xác `device_id=device-0001`, `sequence_number=1`, `sent_at_utc=2026-12-24T14:53:49.467Z`, `stored_at_utc=2026-12-24T14:53:53.775Z`, `end_to_end_latency_ms=4308.72 ms` *(bao gồm cold start Lambda `Duration: 3238.49 ms`)*, `sqs_message_id=d092da1b-9939-4cd5-bb9a-be8d228d61ee`.
2. **Lượt kiểm chứng tin trùng lặp** (gửi lại `device_id=device-0001`, `sequence_number=1` lúc `14:58 UTC`):
   - **CloudWatch Logs Lambda:** Warm start (`Duration: 159.47 ms`), ghi nhận `{"event": "duplicate_skipped", "device_id": "device-0001", "sequence_number": 1}` và `"duplicates": 1`.
   - **DynamoDB:** Không ghi đè, giữ nguyên `stored_at_utc` gốc.

## 4. Kết quả đo tải tăng dần (`10 → 100 → 250 → 500 → 1.000` thiết bị, `24–25/12/2026`)

Trước khi chạy ma trận tải, Sang gửi thêm 1 tin kiểm chứng từ máy phát tải (`device-0001`, `seq=2`), nâng tổng số bản ghi nền lên `2`. Sau đó hai thành viên chạy lần lượt 5 mức tải với tần suất `1 tin/10s` trong `2 phút` (mỗi lượt dùng `--start-seq` tách biệt `101, 201, 301, 401, 501`):

| Lượt | Số thiết bị | `--start-seq` | Tin mới kỳ vọng | DynamoDB `Count` (tăng thêm) | Lambda Invocations (tích lũy) | Lambda Errors / Throttles | Max Concurrency | Avg Duration |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1 (Smoke)** | `10` | `101` | `+120` | **`122`** (`+120`, 100%) | `122` | `0 / 0` | `6` | `1,244 ms` |
| **2** | `100` | `201` | `+1.200` | **`1.322`** (`+1.200`, 100%) | `1,213` | `0 / 0` | `7` | `1,219 ms` |
| **3** | `250` | `301` | `+3.000` | **`4.322`** (`+3.000`, 100%) | `3,620` | `0 / 0` | `8` | `1,026 ms` |
| **4** | `500` | `401` | `+6.000` | **`10.322`** (`+6.000`, 100%) | `9,713` | `0 / 0` | `25` | `796 ms` |
| **5** | `1.000` | `501` | `+12.000` | **`22.322`** (`+12.000`, 100%) | `19,598` *(peak `5.44K`/phút)* | `0 / 0` | `34` | `690 ms` *(Min `116`, Max `3,482`)* |

- **SQS Monitoring (`iot-loadtest-queue`):** `NumberOfMessagesSent / Received / Deleted` đạt đỉnh ~`6K`/phút ở lượt `1.000` thiết bị; `ApproximateNumberOfMessagesVisible` cao nhất chỉ `8` tin và xả sạch về `0`; `ApproximateNumberOfMessagesNotVisible` cao nhất `20`; kích thước tin `121–123` bytes.
- **Xuất dữ liệu đối chiếu:** Toàn bộ `22.322` bản ghi trong DynamoDB đã được xuất qua CloudShell (`ddb_export.json`) bàn giao cho Sang chạy script tính độ trễ `median / p95` và vẽ biểu đồ chi tiết.

## 5. Nhận định sơ bộ về nút thắt (Bottleneck Analysis)

- Đến mốc mục tiêu **`1.000` thiết bị** (~`100 msg/s` ở tần suất `1 tin/10s`), kiến trúc serverless **`IoT Core → SQS → Lambda → DynamoDB (On-demand)`** **chưa xuất hiện điểm nghẽn hay lỗi**: `0` lỗi Lambda, `0` throttles, tỷ lệ bản ghi đến DynamoDB đạt `100%` (`22.322/22.322`), tồn đọng SQS tối đa chỉ `8` tin.
- Hai điểm kỹ thuật cần lưu ý khi mở rộng tải cao hơn ở tuần sau:
  1. **Lambda Cold Start:** Khi concurrency mở rộng (`6 → 7 → 8 → 25 → 34`), thời gian thực thi tối đa (`Max Duration`) đạt `3,482 ms` ở các lần khởi tạo container mới (trong khi `Min Duration` chỉ `116 ms`).
  2. **Hiệu quả gom lô (`Batch window = 0s`):** Với `Batch size = 10` và `Batch window = 0s`, Lambda xử lý `22.322` tin qua `19.598` lần gọi (trung bình ~`1,14` tin/lần gọi) do poller lấy tin gần như tức thì. Nếu muốn giảm số lần gọi Lambda và tối ưu chi phí ở tải lớn hơn, có thể thử nghiệm tăng `Batch window` (ví dụ `1–2s`) ở các lượt test riêng.
