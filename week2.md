# BÁO CÁO TIẾN ĐỘ TUẦN 2

- **Môn học:** Điện toán đám mây (`CLCO332779`) — HK1, Đợt 2, năm học 2026 – 2027
- **GVHD:** TS. Huỳnh Xuân Phụng
- **Đề tài:** IoT Core Load Testing with 1,000 Simulated Devices (Group: Integration & IoT)
- **Sinh viên thực hiện:**
  - Phạm Như Quốc — MSSV: `24139041`
  - Nguyễn Hoài Sang — MSSV: `24139043`
- **Khung thời gian tuần 2:** `12/12/2026 – 18/12/2026` (ngày lập báo cáo: `16/12/2026`)
- **Kho mã nguồn:** https://github.com/PNQ-IOT/cloud_computing_topic
- **Issue điều phối tuần 2:** https://github.com/PNQ-IOT/cloud_computing_topic/issues/1

---

## 1. Mục tiêu tuần 2 và mức độ hoàn thành

Bám sát nhận xét duyệt báo cáo tuần 1 của GVHD và kế hoạch tuần 2, mục tiêu của tuần này là:
1. Kiểm tra quyền và hạn mức thực tế trên AWS Academy Learner Lab (`us-east-1`).
2. Triển khai hạ tầng phần đầu luồng: **MQTT Topic → AWS IoT Core → IoT Rule → Amazon SQS**.
3. Xây dựng **thiết bị mô phỏng đầu tiên (MQTT Simulator)** gửi được 1 tin thử có đủ `device_id`, `sequence_number`, `sent_at_utc`, `payload`, đối chiếu khớp giữa đầu gửi và đích nhận SQS, sau đó mở rộng chế độ gửi nhiều tin tốc độ thấp (chưa chạy thử tải 1.000 thiết bị trong tuần này).
4. Lưu đầy đủ ảnh chụp, log chạy thực tế và commit của cả hai thành viên đúng ngày thực hiện.

**Kết quả đạt được đến ngày 16/12/2026:**
- Đã kiểm chứng thành công luồng **`Simulator MQTT (X.509 mTLS) → AWS IoT Core → IoT Rule (iot_loadtest_rule) → SQS Standard (iot-loadtest-queue)`** với cả chế độ **1 tin thử** (`1/1` OK) và **5 tin tốc độ thấp** (`5/5` OK, tổng `6/6` tin đối chiếu khớp trên SQS).
- Cả hai thành viên đều có commit, mã nguồn/tài liệu và thư mục ảnh/log minh chứng thực hiện trong ngày `16/12/2026`.

---

## 2. Công việc từng thành viên đã thực hiện

### 2.1. Phạm Như Quốc (`24139041`) — Hạ tầng AWS IoT Core, Rule Engine, SQS và kiểm tra Learner Lab

- **Kiểm tra quyền và hạn mức Learner Lab** (Account ID `7701-5311-7227`, vùng `us-east-1`, ngân sách ban đầu hiển thị `Used $0 of $50`):
  - Kiểm tra `LabRole`: xác nhận Trust relationship hỗ trợ `iot.amazonaws.com`, `sqs`, `lambda`, `ec2`, `ecs`, `ecs-tasks`; ghi nhận lỗi `iam:GetPolicy` bị explicit deny bởi chính sách `Pvoclabs1`.
  - Khảo sát Service Quotas của AWS IoT Core: Connect requests `3,000/s`, Inbound publish `20,000/s`, Maximum concurrent client connections mặc định `500,000` (giá trị applied không hiển thị trên trang).
- **Triển khai cấu hình hạ tầng chuẩn tuần 2:**
  - Chốt MQTT topic: `iot/loadtest/telemetry` và IoT endpoint `a3vylpa3e0mwpe-ats.iot.us-east-1.amazonaws.com`.
  - Tạo hàng đợi SQS Standard `iot-loadtest-queue` (mã hóa SSE-SQS).
  - Tạo IoT Rule `iot_loadtest_rule` trạng thái **Active** (SQL version `2016-03-23`, câu lệnh `SELECT * FROM 'iot/loadtest/telemetry'`, action gửi tới SQS, tắt Base64, dùng `LabRole`).
- **Kiểm chứng hạ tầng bằng 1 tin thử:**
  - Publish bằng AWS CLI trên CloudShell payload `{"device_id":"console-test-001","sequence_number":2}` (exit code `0`).
  - Poll trên SQS `iot-loadtest-queue` nhận đúng Message body khớp `device_id` và `sequence_number` (`c6d47771-d038-40f5-a332-c0fa01b7a154`, 52 bytes, lúc `2026-12-16T11:08+07:00`).
- **Tài liệu hóa và điều phối:**
  - Cập nhật kiến trúc thực tế tuần 2 tại `docs/architecture/week-2.md`, chuẩn hóa `docs/architecture/week-1.md`.
  - Mở [Issue #1](https://github.com/PNQ-IOT/cloud_computing_topic/issues/1) chốt thông số kỹ thuật và tiêu chí nghiệm thu cho Sang.
  - Lưu 14 ảnh chụp minh chứng và tài liệu mô tả tại `evidence/week-2/Quoc-24139041/`.

### 2.2. Nguyễn Hoài Sang (`24139043`) — Simulator MQTT, chạy kiểm chứng 1 tin & nhiều tin, đối chiếu SQS

- **Xây dựng bộ mô phỏng thiết bị MQTT:**
  - Viết mã nguồn `simulator/device_simulator.py` (Python `3.12.3`, `paho-mqtt 2.2.0`), hỗ trợ xác thực X.509 mTLS (cổng `8883`) và dự phòng WebSocket SigV4, chế độ `--dry-run`, chế độ gửi 1 tin và nhiều tin tốc độ thấp có giới hạn số lượng/thời gian, ghi log chi tiết từng tin (`.jsonl`) và tổng hợp lượt chạy (`.json`).
  - Bổ sung `simulator/requirements.txt`, `simulator/.env.example`, hướng dẫn cài đặt & chạy chi tiết `simulator/README.md`, bộ kiểm thử đơn vị `tests/test_simulator.py`, và `.gitignore` chặn tuyệt đối chứng chỉ/khóa bí mật (`certs/`, `*.pem`, `*.key`, `*.crt`, `.env`).
- **Triển khai xác thực thiết bị & kiểm chứng thực tế trên AWS Learner Lab** (Account ID `8265-9759-8803`, vùng `us-east-1`, endpoint `a3src5ty17hk0y-ats.iot.us-east-1.amazonaws.com`):
  - Tạo Thing `device-0001`, chứng chỉ X.509 và IoT Policy `iot-loadtest-device-policy` (giới hạn quyền `iot:Connect` và `iot:Publish` đúng topic `iot/loadtest/telemetry`), kết nối với `iot_loadtest_rule` và SQS Standard `iot-loadtest-queue` theo đúng cấu hình Quốc đã chốt.
- **Kết quả chạy và đối chiếu đầu gửi – đích nhận:**

| Lượt chạy | `run_id` | `device_id` | `sequence_number` | Kết quả đầu gửi (MQTT QoS 1 PUBACK) | Đối chiếu đích nhận (SQS `iot-loadtest-queue`) |
| --- | --- | --- | --- | --- | --- |
| 1 tin thử | `20261216T150843Z_device-0001_mtls` | `device-0001` | `1` (`sent_at_utc`: `2026-12-16T15:08:45.083Z`) | `1/1` OK, `0` lỗi (`publish_rtt_ms`: `1016.0 ms`, 121 bytes) | Khớp hoàn toàn message `d779efc3-e03f-4b44-91e2-7b3addb20af9` (121 bytes, `2026-12-16T22:08+07:00`) |
| 5 tin tốc độ thấp (`2s/tin`) | `20261216T151645Z_device-0001_mtls` | `device-0001` | `2..6` | `5/5` OK, `0` lỗi (`publish_rtt_ms`: `250.0–297.0 ms`, 121 bytes/tin) | Nhận đủ 5 tin mới lúc `2026-12-16T22:16+07:00`, tổng `6/6` tin trên queue khớp định danh |

- **Lưu trữ minh chứng:** Lưu 8 ảnh chụp Console/Terminal, 4 file log chạy thật (`.jsonl`, `.json`) và `README.md` tại `evidence/week-2/sang/`.

---

## 3. Thời gian hoàn thành của các thành viên (Worklog tuần 2)

| Thành viên | MSSV | Ngày thực hiện | Số giờ thực tế | Hạng mục chính | Thư mục minh chứng |
| --- | --- | --- | :---: | --- | --- |
| Phạm Như Quốc | `24139041` | 16/12/2026 | **9 giờ** | Kiểm tra quyền/quota Learner Lab, tạo SQS & IoT Rule, test CloudShell, cập nhật kiến trúc tuần 2, tạo Issue #1 | `evidence/week-2/Quoc-24139041/` |
| Nguyễn Hoài Sang | `24139043` | 16/12/2026 | **9 giờ** | Viết simulator MQTT + unit tests + README, cấu hình Thing/X.509 mTLS, chạy test 1 tin & 5 tin, đối chiếu SQS | `evidence/week-2/sang/` |
| **Tổng cộng** | | | **18 giờ** | Đạt yêu cầu tối thiểu 8 giờ/thành viên/tuần | |

---

## 4. Danh sách và liên kết các Commit tuần 2

Tất cả commit dưới đây được đẩy lên nhánh `main` của kho `PNQ-IOT/cloud_computing_topic` trong ngày **16/12/2026**:

### Commit của Nguyễn Hoài Sang (`24139043`)
- [`67c8d57`](https://github.com/PNQ-IOT/cloud_computing_topic/commit/67c8d578518abf2cb550de29e99697c18d3ed2d8) — `Add MQTT simulator and week 2 evidence with SQS verification (Sang)` *(19 files: `.gitignore`, `simulator/device_simulator.py`, `simulator/README.md`, `simulator/.env.example`, `simulator/requirements.txt`, `tests/test_simulator.py`, 8 ảnh + 4 file log + `README.md` trong `evidence/week-2/sang/`)*.

### Các Commit chính của Phạm Như Quốc (`24139041`)
- [`de7b570`](https://github.com/PNQ-IOT/cloud_computing_topic/commit/de7b570f1b14e91b2fd02027681a4de4e8d013ee) — `Add files via upload` *(tải lên 14 ảnh minh chứng kiểm tra Lab, Rule và SQS)*.
- [`5b06d84`](https://github.com/PNQ-IOT/cloud_computing_topic/commit/5b06d84a3df8cb46eae7d5ad76feaf763d0c47a9) … [`988ea26`](https://github.com/PNQ-IOT/cloud_computing_topic/commit/988ea2678324ddde1d5add71c9d9f0ce03a9f470) — Tổ chức lại 14 ảnh minh chứng (`01` đến `14`) vào `evidence/week-2/Quoc-24139041/`.
- [`e182ad5`](https://github.com/PNQ-IOT/cloud_computing_topic/commit/e182ad565e9dde47746ee97ef24ed603af5e15f5) — `Add week 2 architecture documentation for IoT system`.
- [`bf875d0`](https://github.com/PNQ-IOT/cloud_computing_topic/commit/bf875d031c21277064ca60f0edaec0aaae33256b) & [`9f2ce79`](https://github.com/PNQ-IOT/cloud_computing_topic/commit/9f2ce7960f8e67ae78669bf334396163ea3b7528) — Chuẩn hóa đường dẫn `docs/architecture/week-1.md` và `docs/architecture/week-2.md`.
- [`c17783d`](https://github.com/PNQ-IOT/cloud_computing_topic/commit/c17783da8a7c2b0b8eff5d0a329b391fb564c823) & [`53054c3`](https://github.com/PNQ-IOT/cloud_computing_topic/commit/53054c30ca2b0d747011c41ec5439277abc37895) — Tạo và cập nhật `evidence/week-2/Quoc-24139041/README.md`.
- [`c05005b`](https://github.com/PNQ-IOT/cloud_computing_topic/commit/c05005b6b4fb659f763705b79da096f8de4df55f) — `Update week-2.md` *(cập nhật hoàn chỉnh sơ đồ và cấu hình tuần 2)*.

> Xem toàn bộ lịch sử commit tại: https://github.com/PNQ-IOT/cloud_computing_topic/commits/main

---

## 5. Bằng chứng, giới hạn và ghi nhận lỗi kỹ thuật

Để giữ đúng nguyên tắc trung thực đã thống nhất từ tuần 1, nhóm ghi rõ các giới hạn hiện tại của kết quả tuần 2:

1. **Các hạn chế/lỗi gặp trên AWS Academy Learner Lab:**
   - Thao tác `iam:GetPolicy` bị từ chối rõ ràng (`AccessDenied`) bởi chính sách `Pvoclabs1`.
   - Khi tạo IoT Rule, AWS Console báo cảnh báo thiếu quyền `iam:AttachRolePolicy` trên `LabRole`; tuy nhiên Rule vẫn tạo ở trạng thái **Active** và chuyển tin tới SQS thành công nhờ quyền sẵn có của `LabRole`.
   - MQTT test client trên trình duyệt gặp lỗi kết nối WebSocket (`08-mqtt-websocket-error.png`); simulator của Sang đã giải quyết bằng kết nối **MQTT over TLS (X.509 mTLS, cổng `8883`)** hoạt động ổn định.
2. **Phạm vi kiểm chứng môi trường:**
   - Hai thành viên thực hiện kiểm chứng trên hai tài khoản AWS Academy Learner Lab độc lập (`7701-5311-7227` của Quốc và `8265-9759-8803` của Sang) với cùng cấu hình topic, SQL Rule và SQS để không chia sẻ thông tin đăng nhập. Mã nguồn simulator đọc endpoint và chứng chỉ từ tham số/biến môi trường nên có thể chạy trực tiếp trên tài khoản của Quốc khi tích hợp toàn luồng.
3. **Các hạng mục chưa thực hiện trong tuần 2 (không gán kết quả tương lai):**
   - Chưa triển khai tầng sau **`SQS → Lambda → DynamoDB`** và chưa thiết lập dashboard **CloudWatch**.
   - Chưa chốt phương án chạy simulator đa thiết bị trên **EC2** hay **ECS**, cấu hình bảng DynamoDB và batch size/concurrency của Lambda.
   - Chưa chạy thử tải **1.000 thiết bị** (tuần 2 mới kiểm chứng 1 thiết bị với tổng 6 tin) nên chưa có kết luận hiệu năng hay nút thắt.
4. **Khai báo sử dụng công cụ hỗ trợ:**
   - Nhóm sử dụng trợ lý AI hỗ trợ rà soát cấu trúc mã nguồn simulator, hướng dẫn thao tác và biên tập tài liệu báo cáo; hai thành viên trực tiếp thao tác trên AWS Academy Learner Lab, cấu hình tài nguyên, chạy thực nghiệm, chụp minh chứng, kiểm tra kết quả đối chiếu và chịu trách nhiệm giải thích toàn bộ mã nguồn/cấu hình.

---

## 6. Kế hoạch chuyển tiếp sang Tuần 3 (`19/12 – 25/12/2026`)

1. **Hoàn thiện luồng end-to-end trên một tài khoản AWS thống nhất:** Tạo bảng DynamoDB, hàm Lambda đọc từ `iot-loadtest-queue` và ghi bản ghi có `device_id`, `sequence_number`, `sent_at_utc`, `stored_at_utc`; xác nhận ít nhất 1 tin đi trọn vẹn từ simulator đến DynamoDB trước khi đo tải.
2. **Chốt môi trường phát tải và cấu hình dịch vụ:** Xác nhận EC2/ECS trong giới hạn Learner Lab, chốt cấu hình DynamoDB, batch size/concurrency của Lambda và bật thu thập CloudWatch metrics.
3. **Thực hiện đo tải tăng dần có kiểm soát:** Chạy theo ma trận `docs/test-plan.md` (`100 → 250 → 500 → 1.000` thiết bị hoặc mức tối đa lab cho phép), lưu dữ liệu gốc, biểu đồ và nhận định sơ bộ về nút thắt cho báo cáo tuần 3.
