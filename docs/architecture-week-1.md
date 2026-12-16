# Kiến trúc dự kiến — tuần 1

> Trạng thái: bản thiết kế, chưa phải sơ đồ tài nguyên đã triển khai trên AWS.

```mermaid
flowchart LR
    A[Simulator trên EC2 hoặc ECS] -->|MQTT messages| B[AWS IoT Core]
    B --> C[IoT Rule]
    C --> D[Amazon SQS]
    D --> E[AWS Lambda]
    E --> F[Amazon DynamoDB]
    B -. metrics/logs .-> G[CloudWatch]
    D -. metrics .-> G
    E -. logs/metrics .-> G
    F -. metrics .-> G
```

## Vai trò các thành phần

- **Simulator:** tạo thiết bị ảo và gửi thông điệp theo tần suất được giới hạn.
- **IoT Core:** tiếp nhận kết nối và thông điệp MQTT.
- **IoT Rule:** chọn thông điệp theo topic và chuyển tới hàng đợi.
- **SQS:** giữ thông điệp để tầng xử lý tiêu thụ theo nhịp riêng; backlog giúp nhận diện khi tầng sau chậm.
- **Lambda:** đọc các lô thông điệp và ghi kết quả xử lý.
- **DynamoDB:** lưu thông điệp hoặc bản ghi xử lý để đối chiếu số lượng và độ trễ.
- **CloudWatch:** quan sát số lượng tin, backlog, lỗi, throttling, thời lượng xử lý và log.

## Thông điệp dự kiến

```json
{
  "device_id": "device-0001",
  "sequence_number": 1,
  "sent_at_utc": "2026-12-11T00:00:00Z",
  "payload": { "temperature_c": 25.0 }
}
```

`device_id` và `sequence_number` dùng để đối chiếu tin gửi với bản ghi đích. `sent_at_utc` phục vụ tính độ trễ đầu cuối; khi triển khai cần kiểm tra đồng bộ đồng hồ và cách xử lý tin trùng.

## Điều chưa chốt

Phương án EC2 hay ECS, tên topic, cấu trúc khóa DynamoDB, batch size, concurrency và chế độ capacity chỉ được chốt sau khi kiểm tra quyền Learner Lab và chạy thử một tin nhắn. Sơ đồ này sẽ được cập nhật khi có tài nguyên thực tế.

## Giải thích ngắn của nhóm 

Nhóm dự kiến dùng chương trình mô phỏng để tạo dữ liệu từ nhiều thiết bị ảo. Mỗi thiết bị gửi thông điệp lên AWS IoT Core, sau đó IoT Rule chuyển thông điệp vào hàng đợi SQS. Lambda lấy thông điệp từ hàng đợi và ghi kết quả vào DynamoDB. CloudWatch giúp nhóm theo dõi số thông điệp, lỗi và thời gian xử lý khi tăng số thiết bị. Đây mới là phương án thiết kế; nhóm sẽ kiểm tra khả năng triển khai trên AWS Learner Lab trước khi chạy thử nghiệm.
