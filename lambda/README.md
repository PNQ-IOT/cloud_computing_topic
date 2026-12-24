# AWS Lambda: SQS → DynamoDB (`sqs_to_dynamodb.py`)

Phụ trách: **Phạm Như Quốc (`24139041`)**  
Vai trò trong kiến trúc Tuần 3: đọc theo lô thông điệp từ hàng đợi SQS `iot-loadtest-queue`, gắn dấu thời gian lưu trữ `stored_at_utc` (UTC), tính `end_to_end_latency_ms` (khi có `sent_at_utc`), và ghi bản ghi vào bảng DynamoDB `iot-loadtest-telemetry`.

## 1. Thông số triển khai chuẩn (Tuần 3)

- **Function name:** `iot-loadtest-sqs-to-dynamodb`
- **Runtime:** `Python 3.12` (`x86_64`)
- **Execution role:** `LabRole` (AWS Academy Learner Lab)
- **Memory:** `256 MB`
- **Timeout:** `15 seconds` *(nhỏ hơn SQS default Visibility Timeout `30s` để tránh xử lý chồng lặp khi retry)*
- **Environment variable:** `DYNAMODB_TABLE=iot-loadtest-telemetry`
- **Handler:**
  - Nếu dán mã `lambda/sqs_to_dynamodb.py` vào file mặc định `lambda_function.py` trên AWS Console: giữ nguyên **`lambda_function.lambda_handler`**.
  - Nếu upload file tên `sqs_to_dynamodb.py`: đặt Handler là **`sqs_to_dynamodb.lambda_handler`**.

## 2. Cấu hình Event Source Mapping (`SQS → Lambda`)

- **Trigger:** Amazon SQS — `iot-loadtest-queue`
- **Batch size:** `10`
- **Batch window:** `0` seconds
- **Report batch item failures:** **Enabled** *(trả về `{"batchItemFailures": [...]}` để chỉ retry các tin lỗi tạm thời, không chạy lại cả lô)*

## 3. Xử lý tin trùng lặp & lỗi

- **Chống ghi đè tin trùng (Idempotent Write):** `put_item` dùng `ConditionExpression="attribute_not_exists(device_id) AND attribute_not_exists(sequence_number)"`. Nếu gặp `ConditionalCheckFailedException`, Lambda log sự kiện `duplicate_skipped` (giữ nguyên `stored_at_utc` gốc) và không trả về trong `batchItemFailures` để SQS xóa bản sao.
- **Tin sai định dạng:** JSON hỏng hoặc thiếu `device_id`/`sequence_number` được log `invalid_message` kèm `sqs_message_id` và bỏ qua (không retry vô hạn).
- **Lỗi ghi DynamoDB tạm thời (như throttling):** Log `write_error` kèm `device_id`, `sequence_number`, `error_code`, và đưa `messageId` vào `batchItemFailures` để SQS thử lại.

## 4. Chạy kiểm thử đơn vị (Unit Tests)

Từ thư mục gốc repo:

```powershell
python -m unittest discover -s tests -v
```
