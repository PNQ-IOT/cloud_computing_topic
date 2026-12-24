# Minh chứng tuần 3 — Phạm Như Quốc (24139041)

**Tài khoản AWS thống nhất:** AWS Academy Learner Lab — Account ID `7701-5311-7227`, vùng `us-east-1`  
**Cập nhật đợt 1:** `24/12/2026` *(hoàn thành gộp tài khoản, triển khai DynamoDB + Lambda + SQS Trigger và kiểm chứng 1 tin end-to-end + xử lý tin trùng; sẽ cập nhật tiếp phần đo tải đa thiết bị và tổng giờ worklog sau phiên chạy chung với Sang).*

## 1. Kết quả kiểm chứng End-to-End & xử lý trùng lặp (24/12/2026)

| Hạng mục | Kết quả thực tế |
| --- | --- |
| **Gộp tài khoản & đầu luồng** | Tài khoản `7701-5311-7227` (`us-east-1`), `Used $0 of $50` trước chạy; `iot-loadtest-queue` sạch (`0` tin), `iot_loadtest_rule` Active, Thing `device-0001` + Policy `iot-loadtest-device-policy` (mTLS). |
| **DynamoDB & Lambda** | Bảng `iot-loadtest-telemetry` (`device_id (S)`, `sequence_number (N)`, `On-demand`); Lambda `iot-loadtest-sqs-to-dynamodb` (`Python 3.12`, `LabRole`, `256 MB`, `15s`, `Batch size = 10`, `Report batch item failures = Yes`). |
| **Kiểm chứng 1 tin End-to-End** | `device_id=device-0001`, `sequence_number=1`, `sent_at_utc=2026-12-24T14:53:49.467Z` (`rtt_ms=263.27 ms`) → DynamoDB lưu `stored_at_utc=2026-12-24T14:53:53.775Z`, `end_to_end_latency_ms=4308.72 ms` (gồm cold start `3238.49 ms`), `sqs_message_id=d092da1b-9939-4cd5-bb9a-be8d228d61ee`. |
| **Kiểm chứng chống ghi đè tin trùng** | Gửi lại `device-0001 / seq=1` → CloudWatch Logs Lambda ghi nhận `duplicate_skipped` (`duplicates: 1`, warm start `159.47 ms`), giữ nguyên bản ghi gốc trong DynamoDB. |

## 2. Danh mục ảnh minh chứng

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

## 3. Giới hạn hiện tại (Đợt 1)

- Chưa chạy ma trận đo tải đa thiết bị (`10 → 100 → 250 → 500 → 1.000`) và chưa thu thập biểu đồ CloudWatch theo từng mức tải do đang chờ phối hợp phiên chạy chung với Sang.
- Toàn bộ chứng chỉ và khóa bí mật thiết bị nằm trong `certs/` (được `.gitignore` chặn tuyệt đối, không đưa lên kho mã nguồn).
