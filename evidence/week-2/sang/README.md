# Minh chứng tuần 2 — Nguyễn Hoài Sang (24139043)

**Ngày thực hiện:** 16/12/2026  
**Thời gian làm việc do Sang ghi nhận:** 9 giờ  
**Môi trường:** AWS Academy Learner Lab (Account ID `8265-9759-8803`), vùng `us-east-1`  
**Runtime & thư viện:** Python `3.12.3`, `paho-mqtt 2.2.0`

## 1. Cấu hình chạy thực tế

- **Mã nguồn:** [`simulator/device_simulator.py`](../../../simulator/device_simulator.py)
- **Xác thực:** X.509 mTLS (cổng `8883`), Thing `device-0001`, Policy `iot-loadtest-device-policy` (chứng chỉ và khóa bí mật đặt trong `certs/`, đã được `.gitignore` chặn)
- **IoT Endpoint:** `a3src5ty17hk0y-ats.iot.us-east-1.amazonaws.com`
- **Topic MQTT:** `iot/loadtest/telemetry`
- **IoT Rule & Đích nhận:** `iot_loadtest_rule` (`SELECT * FROM 'iot/loadtest/telemetry'`) → SQS Standard `iot-loadtest-queue` (dùng `LabRole`)

## 2. Kết quả đối chiếu đầu gửi – đích nhận

| Lượt chạy | `run_id` | `device_id` | `sequence_number` | Đầu gửi (PUBACK) | Đích nhận (SQS) |
| --- | --- | --- | --- | --- | --- |
| 1 tin thử | `20261216T150843Z_device-0001_mtls` | `device-0001` | `1` (`sent_at_utc`: `2026-12-16T15:08:45.083Z`) | `1/1` OK, `0` lỗi | Khớp message `d779efc3-e03f-4b44-91e2-7b3addb20af9` (121 bytes, `2026-12-16T22:08+07:00`) |
| 5 tin tốc độ thấp (2s/tin) | `20261216T151645Z_device-0001_mtls` | `device-0001` | `2..6` | `5/5` OK, `0` lỗi | Nhận đủ 5 tin mới lúc `2026-12-16T22:16+07:00` (tổng `6/6` tin trên queue, 121 bytes/tin) |

## 3. Danh mục ảnh và log minh chứng

| Tệp | Nội dung minh chứng |
| --- | --- |
| [01-learner-lab-status.png](01-learner-lab-status.png) | Trạng thái AWS Academy Learner Lab và mức ngân sách ban đầu. |
| [02-iot-thing-and-policy.png](02-iot-thing-and-policy.png) | Thing `device-0001` và IoT Policy `iot-loadtest-device-policy` (không chứa private key). |
| [03-sqs-and-rule-ready.png](03-sqs-and-rule-ready.png) | IoT Rule `iot_loadtest_rule` ở trạng thái Active cùng cảnh báo quyền `iam:AttachRolePolicy` trên `LabRole`. |
| [04-simulator-single-send.png](04-simulator-single-send.png) | Terminal chạy chế độ 1 tin (`seq=1`) kết nối mTLS và nhận PUBACK thành công. |
| [05-sqs-single-message-matched.png](05-sqs-single-message-matched.png) | SQS nhận đúng JSON Body khớp `device_id=device-0001`, `sequence_number=1`, `sent_at_utc`. |
| [06-simulator-multi-send.png](06-simulator-multi-send.png) | Terminal chạy chế độ nhiều tin tốc độ thấp (5 tin, `seq=2..6`, interval 2s). |
| [07-sqs-multi-messages-matched.png](07-sqs-multi-messages-matched.png) | SQS hiển thị đủ 6/6 tin (`1` tin lượt đầu + `5` tin lượt sau). |
| [08-sqs-multi-sample-body.png](08-sqs-multi-sample-body.png) | Nội dung Body mẫu của tin trong lượt gửi nhiều tin. |
| [20261216T150843Z_device-0001_mtls_events.jsonl](20261216T150843Z_device-0001_mtls_events.jsonl) | Log sự kiện chi tiết lượt gửi 1 tin. |
| [20261216T150843Z_device-0001_mtls_summary.json](20261216T150843Z_device-0001_mtls_summary.json) | Tóm tắt cấu hình và thống kê lượt gửi 1 tin. |
| [20261216T151645Z_device-0001_mtls_events.jsonl](20261216T151645Z_device-0001_mtls_events.jsonl) | Log sự kiện chi tiết lượt gửi 5 tin. |
| [20261216T151645Z_device-0001_mtls_summary.json](20261216T151645Z_device-0001_mtls_summary.json) | Tóm tắt cấu hình và thống kê lượt gửi 5 tin. |

## 4. Giới hạn của minh chứng

- Các lượt chạy được kiểm chứng trên tài khoản AWS Academy Learner Lab của Sang (`8265-9759-8803`) với cùng cấu hình topic, IoT Rule và SQS như Quốc đã chốt; có thể chạy lại trên tài khoản của Quốc bằng cách thay `--endpoint` và bộ chứng chỉ X.509 tương ứng theo [`simulator/README.md`](../../../simulator/README.md).
- Khi tạo IoT Rule trên Learner Lab xuất hiện cảnh báo thiếu quyền `iam:AttachRolePolicy` trên `LabRole`, nhưng tin vẫn đi qua Rule tới SQS thành công.
- Mới kiểm chứng 1 thiết bị (tổng 6 tin), chưa chạy thử tải 1.000 thiết bị và chưa triển khai tầng `SQS → Lambda → DynamoDB`.
