# Kế hoạch thử tải IoT Core với tối đa 1.000 thiết bị mô phỏng

**Nhóm:** Integration & IoT — Phạm Như Quốc (24139041), Nguyễn Hoài Sang (24139043)  
**Trạng thái:** Kế hoạch lập ngày 11/12/2026. Nhóm chưa triển khai hệ thống và chưa chạy thử tải. Các mức tải dưới đây là đề xuất, cần đối chiếu quyền, hạn mức và ngân sách AWS Academy Learner Lab trước khi thực hiện.

## 1. Mục tiêu

Đánh giá luồng dự kiến `Simulator (EC2 hoặc ECS) → AWS IoT Core → IoT Rule → SQS → Lambda → DynamoDB`, quan sát bằng CloudWatch. Câu hỏi: khi tăng số thiết bị, bao nhiêu tin được gửi và ghi nhận; thông lượng, độ trễ, lỗi và backlog thay đổi thế nào; tầng nào có dấu hiệu nghẽn đầu tiên. Mốc 1.000 thiết bị là mục tiêu thử nghiệm, chưa phải kết quả đạt được.

Một thiết bị mô phỏng là một `device_id` với phiên gửi MQTT riêng nếu lab cho phép. Khi báo cáo phải phân biệt **số định danh thiết bị** và **số kết nối MQTT đồng thời thực tế**.

## 2. Điều kiện trước khi thử tải

1. Kiểm tra quyền dùng IoT Core, IoT Rule, SQS, Lambda, DynamoDB, CloudWatch và EC2/ECS ở `us-east-1`; kiểm tra hạn mức kết nối/publish/tài nguyên và ngân sách lab. Việc mở được giao diện dịch vụ chưa chứng minh quyền tạo tài nguyên.
2. Chọn EC2 hoặc ECS theo quyền thực tế. Ghi loại máy/tài nguyên, phiên bản mã, topic, cấu hình Rule, SQS, Lambda và DynamoDB.
3. Gửi **một tin** qua toàn bộ luồng; đối chiếu cùng `device_id` và `sequence_number` ở log gửi, Lambda và DynamoDB. Chỉ tăng tải sau khi bước này thành công.
4. Bật log/metric cần dùng, đồng bộ đồng hồ máy phát và Lambda, xác nhận khả năng trích xuất số liệu.

Nếu điều kiện không đạt, ghi nguyên nhân và mức kiểm tra đã hoàn thành; không ghi là đã thử 1.000 thiết bị.

## 3. Thông điệp và đối chiếu

Theo `docs/architecture.md`, mỗi tin có `device_id`, `sequence_number`, `sent_at_utc` và `payload`. Cặp `device_id + sequence_number` xác định một tin duy nhất. Simulator ghi thời điểm, kết quả publish và lỗi. Lambda ghi hoặc log thời điểm nhận, thời điểm lưu cùng cặp khóa trên. Khi triển khai, thiết kế cách phát hiện tin trùng do giao nhận lại; phân biệt số lần xử lý và số bản ghi duy nhất. Không đưa khóa, chứng chỉ, token hay mật khẩu vào repo.

## 4. Ma trận thử nghiệm dự kiến

Thử nhỏ với 1–10 thiết bị, sau đó tăng **100 → 250 → 500 → 1.000**. Cấu hình ban đầu đề xuất: mỗi thiết bị **1 tin/10 giây trong 2 phút**. Số tin dự kiến tương ứng khoảng **1.200, 3.000, 6.000, 12.000**, tổng khoảng **22.200** tin, chưa tính lượt nhỏ và chạy lại. Số thực tế phụ thuộc thời điểm bắt đầu/kết thúc của từng thiết bị.

Trước mỗi mức, tính tốc độ publish dự kiến bằng `số thiết bị / 10` tin/giây và kiểm tra kết nối, hạn mức, ngân sách. Nếu không phù hợp, giảm tần suất/thời lượng hoặc dừng ở mức thấp hơn, ghi rõ lý do. Giữ nguyên tần suất, thời lượng, kích thước tin và cấu hình dịch vụ giữa các mức; chỉ tăng số thiết bị. Mọi thay đổi cấu hình khắc phục nghẽn phải ghi thành lượt thử mới.

## 5. Chỉ số và cách tính

| Chỉ số | Cách đo |
| --- | --- |
| Tin dự kiến, gửi thành công, gửi lỗi | Đếm từ log simulator. MQTT publish acknowledgment chỉ xác nhận phía gửi, chưa chứng minh tin đã lưu vào DynamoDB. |
| Tin đến đích | Đếm cặp `device_id + sequence_number` duy nhất trong DynamoDB sau khi chờ hàng đợi xử lý đến thời hạn đã ghi trước. Ghi riêng tin trùng và tin còn chờ. |
| Tỷ lệ đến đích | `tin đến đích duy nhất / tin gửi thành công × 100%`. Không coi tin đang chờ là mất ngay. |
| Thông lượng | Tin gửi thành công hoặc tin đến đích chia cho thời lượng đo tương ứng, đơn vị tin/giây; ghi rõ cửa sổ thời gian. |
| Độ trễ đầu cuối | `stored_at_utc - sent_at_utc` cho từng tin đối chiếu được; báo cáo median và p95 chỉ khi đồng hồ được đồng bộ và ghi độ lệch ước tính. Nếu không, không kết luận độ trễ đầu cuối. |
| Nghẽn/lỗi | CloudWatch: SQS `ApproximateNumberOfMessagesVisible`, `ApproximateAgeOfOldestMessage`; Lambda invocations, errors, throttles, duration; DynamoDB lỗi/throttling ghi nếu có. Metric SQS là số gần đúng. |
| Chi phí | Ghi mức `Used` của lab trước/sau cùng thời điểm đọc và tài nguyên đã dùng. Số liệu có thể cập nhật trễ; `$0` tức thời không chứng minh miễn phí. |

## 6. Quy trình mỗi lượt

1. Ghi mã lượt, ngày giờ, vùng, commit mã, số thiết bị mục tiêu, tần suất, thời lượng, số tin dự kiến, kích thước tin và cấu hình các dịch vụ.
2. Ghi trạng thái ngân sách, metric và backlog ban đầu.
3. Khởi chạy simulator với giới hạn tổng tin/thời gian; ghi số kết nối thực tế và log publish.
4. Dừng phát tin, chờ SQS/Lambda xử lý; ghi thời gian chờ tối đa đã chọn, backlog cuối và tin còn chờ.
5. Đối chiếu bản ghi DynamoDB duy nhất, log lỗi và metric trong cùng khung thời gian; tính các chỉ số ở mục 5.
6. Dừng simulator và dọn tài nguyên không cần thiết sau khi lưu bằng chứng; ghi mức sử dụng/chi phí và sự cố.

**Điều kiện dừng:** ngân sách lab gần cạn, lỗi hoặc throttling kéo dài, backlog tăng liên tục không thoát, hoặc quyền/hạn mức không đáp ứng. Ghi mức tải cuối cùng hoàn thành và nguyên nhân dừng.

## 7. Mẫu ghi kết quả cho một lượt

```text
Mã lượt, ngày giờ, vùng, commit mã: [...]
Thiết bị mục tiêu / kết nối thực tế: [...] / [...]
Tần suất, thời lượng, kích thước tin: [...] / [...] / [...]
Tin dự kiến / gửi thành công / gửi lỗi: [...] / [...] / [...]
Tin đến đích duy nhất / trùng / còn chờ: [...] / [...] / [...]
Thông lượng gửi / ghi: [...] / [...] tin/giây
Độ trễ median / p95 (nếu đồng bộ đồng hồ): [...] / [...] ms
SQS backlog và tuổi tin; Lambda lỗi/throttles; DynamoDB lỗi/throttles: [...]
Mức Used trước / sau và thời điểm đọc: [...] / [...]
Nhận xét, nguyên nhân dừng, link log/ảnh/metric: [...]
```

Lưu cấu hình, log nguồn, ảnh metric và bảng kết quả theo từng lượt trong `evidence/` khi thực sự thử nghiệm. Ảnh giao diện tuần 1 chỉ chứng minh đã khảo sát dịch vụ, không phải bằng chứng thử tải.

## 8. Giới hạn và cập nhật

Chưa xác nhận quyền tạo tài nguyên, hạn mức lab, kiểu máy simulator, topic, khóa bảng DynamoDB, batch size, concurrency và capacity mode. Các mục này sẽ được chốt sau thử nghiệm một tin. Chưa có dữ liệu để kết luận hiệu năng, chi phí thực tế hoặc điểm nghẽn.

