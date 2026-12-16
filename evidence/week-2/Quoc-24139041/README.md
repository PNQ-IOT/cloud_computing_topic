# Minh chứng tuần 2 — Phạm Như Quốc (24139041)

**Ngày thực hiện:** 16/12/2026  
**Thời gian làm việc do Quốc ghi nhận:** 9 giờ  
**Môi trường:** AWS Academy Learner Lab, vùng `us-east-1`

## Mục tiêu và kết quả

Quốc kiểm tra quyền và hạn mức của Learner Lab, chọn topic `iot/loadtest/telemetry`, tạo IoT Rule `iot_loadtest_rule` và hàng đợi SQS Standard `iot-loadtest-queue`. Một tin được publish bằng AWS CLI trong CloudShell tới topic và nhận lại trong SQS với cùng `device_id=console-test-001`, `sequence_number=2`. Kết quả này xác nhận luồng **IoT Core → IoT Rule → SQS trong một lần thử**.

## Danh mục ảnh

| Tệp | Nội dung minh chứng |
| --- | --- |
| [01-learner-lab-status.png](01-learner-lab-status.png) | Learner Lab đang hoạt động và mức ngân sách hiển thị ban đầu. |
| [02-iam-labrole-trust.png](02-iam-labrole-trust.png) | Trust relationship của `LabRole` có dịch vụ IoT. |
| [03-iam-labrole-permissions.png](03-iam-labrole-permissions.png) | Trang quyền của `LabRole`; không tự suy ra toàn bộ quyền hiệu lực từ ảnh này. |
| [04-iam-getpolicy-access-denied.png](04-iam-getpolicy-access-denied.png) | Lab từ chối thao tác `iam:GetPolicy`. |
| [05-iot-service-quotas.png](05-iot-service-quotas.png) | Trang Service Quotas của AWS IoT Core. |
| [06-iot-concurrent-connections.png](06-iot-concurrent-connections.png) | Hạn mức kết nối hiển thị; giá trị áp dụng cho tài khoản không có sẵn trên trang. |
| [07-iot-inbound-publish-quota.png](07-iot-inbound-publish-quota.png) | Hạn mức inbound publish hiển thị cho tài khoản. |
| [08-mqtt-websocket-error.png](08-mqtt-websocket-error.png) | MQTT test client trong trình duyệt gặp lỗi kết nối WebSocket. |
| [09-sqs-queue-created.png](09-sqs-queue-created.png) | Hàng đợi `iot-loadtest-queue` đã được tạo. |
| [10-iot-rule-action-config.png](10-iot-rule-action-config.png) | Action của IoT Rule hướng tới SQS, Base64 tắt và dùng `LabRole`. |
| [11-iot-rule-iam-attach-denied.png](11-iot-rule-iam-attach-denied.png) | Console báo thiếu quyền `iam:AttachRolePolicy` khi gắn policy cho `LabRole`. |
| [12-iot-publish-after-rule.png](12-iot-publish-after-rule.png) | CloudShell publish tin thử tới `iot/loadtest/telemetry` sau khi tạo Rule. |
| [13-sqs-rule-message-received.png](13-sqs-rule-message-received.png) | SQS nhận Message body có cùng `device_id` và `sequence_number` với tin đã publish. |
| [14-iot-rule-active.png](14-iot-rule-active.png) | Rule `iot_loadtest_rule` ở trạng thái Active, dùng SQL `SELECT * FROM 'iot/loadtest/telemetry'`. |

## Giới hạn của minh chứng

- Tin đã đối chiếu được gửi bằng **CloudShell AWS CLI**, chưa phải chương trình mô phỏng MQTT của Sang.
- Lỗi `iam:AttachRolePolicy` xuất hiện khi tạo Rule, dù phép thử một tin sau đó đã đến SQS. Không suy ra mọi tin về sau đều thành công.
- Chưa xác nhận tầng SQS → Lambda → DynamoDB, chưa thử tải 1.000 thiết bị và chưa có số liệu hiệu năng.
- Sang cần lưu mã, log gửi MQTT và ảnh đối chiếu tin của simulator riêng theo [issue tuần 2](https://github.com/PNQ-IOT/cloud_computing_topic/issues/1).

Xem thêm [báo cáo phần Quốc](../../../reports/week-2-quoc.md) và [kiến trúc hệ thống](../../../docs/architecture.md).
