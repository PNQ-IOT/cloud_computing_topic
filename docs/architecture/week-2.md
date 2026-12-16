# Kiến trúc hệ thống IoT — trạng thái tuần 2

Tài liệu này chi tiết hóa mục tiêu trong [README](../README.md): kiểm tra luồng `Simulator → AWS IoT Core → IoT Rule → SQS → Lambda → DynamoDB` và quan sát bằng CloudWatch, hướng tới thử tải tối đa 1.000 thiết bị. Tính đến ngày 16/12/2026, nhóm mới xác nhận một tin thử đi từ IoT Core qua Rule tới SQS. Các tầng sau và thử tải vẫn là kế hoạch.

```mermaid
flowchart LR
    A[Simulator của Sang<br/>đang thực hiện] -. MQTT .-> B[AWS IoT Core]
    T[CloudShell AWS CLI<br/>đã gửi tin thử] --> B
    B --> C[IoT Rule<br/>iot_loadtest_rule]
    C --> D[SQS Standard<br/>iot-loadtest-queue]
    D -. dự kiến .-> E[AWS Lambda]
    E -. dự kiến .-> F[Amazon DynamoDB]
    B -. metrics/logs dự kiến .-> G[CloudWatch]
    D -. metrics dự kiến .-> G
    E -. logs/metrics dự kiến .-> G
    F -. metrics dự kiến .-> G
```

Mũi tên liền từ CloudShell đến SQS là luồng **đã được kiểm chứng bằng một tin**. Các mũi tên nét đứt là phần chưa được xác nhận. Simulator sẽ thay CloudShell làm nguồn tin khi Sang hoàn thành chương trình.

## Cấu hình đã xác nhận

| Thành phần | Cấu hình hoặc kết quả |
| --- | --- |
| Vùng AWS | `us-east-1` trong AWS Academy Learner Lab |
| IoT endpoint | `a3vylpa3e0mwpe-ats.iot.us-east-1.amazonaws.com` |
| MQTT topic | `iot/loadtest/telemetry` |
| IoT Rule | `iot_loadtest_rule`, Active; SQL version `2016-03-23`; `SELECT * FROM 'iot/loadtest/telemetry'` |
| Rule action | Gửi tới SQS, Base64 tắt, dùng `LabRole` |
| Hàng đợi | SQS Standard `iot-loadtest-queue`, mã hóa SSE-SQS |
| Lần kiểm chứng | CloudShell publish `{"device_id":"console-test-001","sequence_number":2}`; SQS nhận đúng Message body này |

Khi tạo Rule, Console báo thiếu quyền `iam:AttachRolePolicy` đối với `LabRole`. MQTT test client trên trình duyệt cũng gặp lỗi WebSocket. Hai lỗi này cần được ghi nhận; chúng không phủ nhận kết quả của lần publish bằng CloudShell, nhưng cũng chưa chứng minh simulator kết nối MQTT thành công.

## Cấu trúc tin cho simulator

```json
{
  "device_id": "device-0001",
  "sequence_number": 1,
  "sent_at_utc": "2026-12-16T04:00:00Z",
  "payload": { "temperature_c": 25.0 }
}
```

Sang sẽ gửi cấu trúc này bằng MQTT tới topic trên. `device_id` và `sequence_number` phải khớp giữa log gửi và Message body trong SQS. `sent_at_utc` được ghi theo UTC để phục vụ đối chiếu về sau. Tin CloudShell hiện có chỉ chứa hai trường đầu và là phép thử hạ tầng, không phải kết quả của simulator.

## Phần tiếp theo

1. Sang viết và chạy simulator một thiết bị, gửi một tin rồi đối chiếu tại SQS; sau đó thử vài tin ở tốc độ thấp. Xem [issue tuần 2](https://github.com/PNQ-IOT/cloud_computing_topic/issues/1).
2. Khi quyền và thời gian cho phép, nhóm mới triển khai Lambda đọc SQS, DynamoDB lưu kết quả và CloudWatch quan sát. Phương án chạy simulator trên EC2 hay ECS, khóa DynamoDB và cấu hình Lambda chưa được chốt.
3. Chỉ tăng tải theo [kế hoạch thử nghiệm](test-plan.md) sau khi kiểm chứng luồng phù hợp. Chưa chạy 1.000 thiết bị và chưa có số liệu hiệu năng.

Chi tiết công việc và ảnh minh chứng của Quốc nằm trong [báo cáo tuần 2](../reports/week-2-quoc.md).
