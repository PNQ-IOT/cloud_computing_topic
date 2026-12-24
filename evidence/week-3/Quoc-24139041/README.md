# Minh chứng tuần 3 — Phạm Như Quốc (24139041)

**Tài khoản AWS thống nhất:** AWS Academy Learner Lab — Account ID `7701-5311-7227`, vùng `us-east-1`  
**Ngày thực hiện:** `24–25/12/2026`  
**Thời gian làm việc do Quốc ghi nhận:** `9 giờ`

## 1. Kết quả kiểm chứng End-to-End & xử lý trùng lặp (24/12/2026)

| Hạng mục | Kết quả thực tế |
| --- | --- |
| **Gộp tài khoản & đầu luồng** | Tài khoản `7701-5311-7227` (`us-east-1`), `Used $0 of $50` trước chạy; `iot-loadtest-queue` sạch (`0` tin), `iot_loadtest_rule` Active, Thing `device-0001` + Policy `iot-loadtest-device-policy` (mTLS). |
| **DynamoDB & Lambda** | Bảng `iot-loadtest-telemetry` (`device_id (S)`, `sequence_number (N)`, `On-demand`); Lambda `iot-loadtest-sqs-to-dynamodb` (`Python 3.12`, `LabRole`, `256 MB`, `15s`, `Batch size = 10`, `Report batch item failures = Yes`). |
| **Kiểm chứng 1 tin End-to-End** | `device_id=device-0001`, `sequence_number=1`, `sent_at_utc=2026-12-24T14:53:49.467Z` (`rtt_ms=263.27 ms`) → DynamoDB lưu `stored_at_utc=2026-12-24T14:53:53.775Z`, `end_to_end_latency_ms=4308.72 ms` (gồm cold start `3238.49 ms`), `sqs_message_id=d092da1b-9939-4cd5-bb9a-be8d228d61ee`. |
| **Kiểm chứng chống ghi đè tin trùng** | Gửi lại `device_id=device-0001 / seq=1` → CloudWatch Logs Lambda ghi nhận `duplicate_skipped` (`duplicates: 1`, warm start `159.47 ms`), giữ nguyên bản ghi gốc trong DynamoDB. |

## 2. Kết quả đo tải tăng dần (`10 → 100 → 250 → 500 → 1.000` thiết bị, 24–25/12/2026)

Phối hợp cùng Sang bắn tải từ simulator đa thiết bị vào tài khoản thống nhất `7701-5311-7227` (sau 1 tin kiểm chứng nền từ máy Sang `seq=2`, tổng nền ban đầu là `2` bản ghi):

| Lượt | Số thiết bị | `--start-seq` | DynamoDB `Count` | Tăng thêm | Lambda Invocations | Errors / Throttles | Max Concurrency | Avg Duration |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 (Smoke) | `10` | `101` | `122` | `+120` (100%) | `122` | `0 / 0` | `6` | `1,244 ms` |
| 2 | `100` | `201` | `1.322` | `+1.200` (100%) | `1,213` | `0 / 0` | `7` | `1,219 ms` |
| 3 | `250` | `301` | `4.322` | `+3.000` (100%) | `3,620` | `0 / 0` | `8` | `1,026 ms` |
| 4 | `500` | `401` | `10.322` | `+6.000` (100%) | `9,713` | `0 / 0` | `25` | `796 ms` |
| 5 | `1.000` | `501` | `22.322` | `+12.000` (100%) | `19,598` | `0 / 0` | `34` | `690 ms` |

- **SQS Monitoring (`iot-loadtest-queue`):** `NumberOfMessagesSent/Received/Deleted` đạt đỉnh ~`6K`/phút; `ApproximateNumberOfMessagesVisible` cao nhất `8` tin và xả sạch về `0`; `ApproximateNumberOfMessagesNotVisible` cao nhất `20`; `SentMessageSize` `121–123` bytes.
- **Bàn giao dữ liệu:** Đã xuất toàn bộ `22.322` bản ghi từ DynamoDB bằng CloudShell (`ddb_export.json`) gửi Sang để chạy script phân tích độ trễ `median / p95` và vẽ biểu đồ tổng hợp.

## 3. Danh mục ảnh minh chứng

| Tệp | Nội dung minh chứng |
| --- | --- |
| [01-learner-lab-status-before.png](01-learner-lab-status-before.png) | Trạng thái Learner Lab đèn xanh và mức `Used $0 of $50` trước khi triển khai tuần 3 (`24/12/2026`). |
| [02a-sqs-queue-clean.png](02a-sqs-queue-clean.png) | Hàng đợi SQS Standard `iot-loadtest-queue` sạch (`0` messages) trên Account `7701-5311-7227`. |
| [02b-iot-rule-active.png](02b-iot-rule-active.png) | IoT Rule `iot_loadtest_rule` trạng thái Active (`SELECT * FROM 'iot/loadtest/telemetry'`). |
| [03a-iot-policy-created.png](03a-iot-policy-created.png) | IoT Policy `iot-loadtest-device-policy` giới hạn `iot:Connect` (`client/device-*`) và `iot:Publish`. |
| [03b-iot-thing-created.png](03b-iot-thing-created.png) | Thing `device-0001` đã gắn certificate X.509 mTLS (không chứa private key). |
| [04-dynamodb-table-created.png](04-dynamodb-table-created.png) | Bảng DynamoDB `iot-loadtest-telemetry` (`Active`, `device_id (S)`, `sequence_number (N)`, `On-demand`). |
| [05-lambda-function-config.png](05-lambda-function-config.png) | Cấu hình Lambda `iot-loadtest-sqs-to-dynamodb` (`Python 3.12`, `LabRole`, `256 MB`, `15s`, `DYNAMODB_TABLE`). |
| [06-lambda-sqs-trigger.png](06-lambda-sqs-trigger.png) | Event Source Mapping `SQS: iot-loadtest-queue` (`Enabled`, `Batch size: 10`, `Report batch item failures: Yes`). |
| [07-e2e-simulator-send.png](07-e2e-simulator-send.png) | Terminal chạy simulator mTLS gửi 1 tin thử (`device-0001`, `seq=1`, `OK 1/1`). |
| [08-e2e-dynamodb-item.png](08-e2e-dynamodb-item.png) | Bản ghi đối chiếu trong DynamoDB khớp `device_id`, `sequence_number`, `sent_at_utc`, `stored_at_utc`, `end_to_end_latency_ms`. |
| [09-e2e-lambda-cloudwatch-log.png](09-e2e-lambda-cloudwatch-log.png) | CloudWatch Logs Lambda thể hiện lần ghi đầu (`batch_summary`) và lần gửi trùng (`duplicate_skipped`). |
| [10a-run1-10dev-lambda-and-ddb.jpg](10a-run1-10dev-lambda-and-ddb.jpg) | Lượt 1 (`10` thiết bị): Lambda Monitor (`122` invocations, `0` lỗi, `max concurrency 6`) và DynamoDB `Count = 122`. |
| [10b-run2-100dev-lambda-and-ddb.jpg](10b-run2-100dev-lambda-and-ddb.jpg) | Lượt 2 (`100` thiết bị): Lambda Monitor (`1,213` invocations, `0` lỗi, `max concurrency 7`) và DynamoDB `Count = 1,322`. |
| [10c-run3-250dev-lambda-and-ddb.jpg](10c-run3-250dev-lambda-and-ddb.jpg) | Lượt 3 (`250` thiết bị): Lambda Monitor (`3,620` invocations, `0` lỗi, `max concurrency 8`) và DynamoDB `Count = 4,322`. |
| [10d-run4-500dev-lambda-and-ddb.jpg](10d-run4-500dev-lambda-and-ddb.jpg) | Lượt 4 (`500` thiết bị): Lambda Monitor (`9,713` invocations, `0` lỗi, `max concurrency 25`) và DynamoDB `Count = 10,322`. |
| [10e-run5-1000dev-lambda-and-ddb.jpg](10e-run5-1000dev-lambda-and-ddb.jpg) | Lượt 5 (`1.000` thiết bị): Lambda Monitor (`19,598` invocations, `0` lỗi, `max concurrency 34`) và DynamoDB `Count = 22,322`. |
| [11-sqs-monitoring-and-ddb-export.jpg](11-sqs-monitoring-and-ddb-export.jpg) | SQS Monitoring (`iot-loadtest-queue`) qua cả 5 lượt và lệnh CloudShell xuất `ddb_export.json` (`Count: 22,322`). |

## 4. Ghi chú & bảo mật

- Toàn bộ chứng chỉ và khóa bí mật thiết bị nằm trong `certs/` (được `.gitignore` chặn tuyệt đối, không đưa lên kho mã nguồn).
- Chi tiết tính toán độ trễ đầu cuối (`median`, `p95`), thông lượng từng lượt và biểu đồ tổng hợp được Sang xử lý từ `ddb_export.json` kết hợp log đầu gửi của simulator.
