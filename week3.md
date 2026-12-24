# BÁO CÁO TIẾN ĐỘ TUẦN 3

- **Môn học:** Điện toán đám mây (`CLCO332779`) — HK1, Đợt 2, năm học 2026 – 2027
- **GVHD:** TS. Huỳnh Xuân Phụng
- **Đề tài:** IoT Core Load Testing with 1,000 Simulated Devices (Group: Integration & IoT)
- **Sinh viên thực hiện:**
  - Phạm Như Quốc — MSSV: `24139041`
  - Nguyễn Hoài Sang — MSSV: `24139043`
- **Khung thời gian tuần 3:** `19/12/2026 – 25/12/2026` (ngày lập báo cáo: `25/12/2026`)
- **Kho mã nguồn:** https://github.com/PNQ-IOT/cloud_computing_topic
- **Tài khoản AWS thống nhất:** AWS Academy Learner Lab — Account ID `7701-5311-7227` (`us-east-1`)

---

## 1. Mục tiêu tuần 3 và mức độ hoàn thành

1. Gộp toàn bộ hạ tầng về **một tài khoản AWS thống nhất (`7701-5311-7227`)** và hoàn thiện luồng đầu cuối: **`Simulator MQTT (mTLS) → AWS IoT Core → IoT Rule → SQS → Lambda → DynamoDB`** kèm **CloudWatch**.
2. Kiểm chứng **1 tin đi hết luồng end-to-end** và **chống ghi đè tin trùng** trước khi tăng tải.
3. Chạy ma trận đo tải tăng dần **`10 → 100 → 250 → 500 → 1.000` thiết bị** (`1 tin/10s`, `2 phút/lượt`), lưu dữ liệu gốc, biểu đồ và nhận định sơ bộ về nút thắt.

**Kết quả đạt được đến ngày 25/12/2026:**
- Đã hoàn thiện luồng end-to-end trên tài khoản `7701-5311-7227`, xác nhận thành công cả **1 tin chuẩn** và **bỏ qua tin trùng (`duplicate_skipped`)**.
- Đã chạy đủ cả **5 mức tải (`10 → 100 → 250 → 500 → 1.000` thiết bị thật, kết nối mTLS 1:1)**: gửi **`22.320 / 22.320` PUBACK** và đối chiếu khớp **`22.320 / 22.320` bản ghi duy nhất** trong DynamoDB (cộng 2 tin kiểm chứng đầu = **`22.322` bản ghi**, tỷ lệ đến đích **100%**, `0` lỗi, `0` throttles).

---

## 2. Công việc từng thành viên đã thực hiện

### 2.1. Phạm Như Quốc (`24139041`) — Hạ tầng AWS thống nhất, Lambda + DynamoDB, kiểm chứng E2E & CloudWatch

- **Gộp hạ tầng về tài khoản `7701-5311-7227` (`us-east-1`, `Used $0 of $50` trước phiên đo):** duy trì endpoint `a3vylpa3e0mwpe-ats.iot.us-east-1.amazonaws.com`, topic `iot/loadtest/telemetry`, IoT Rule `iot_loadtest_rule` (Active), SQS Standard `iot-loadtest-queue` (`0` tin ban đầu), Thing `device-0001` và Policy `iot-loadtest-device-policy` (`client/device-*`).
- **Triển khai tầng xử lý & lưu trữ:**
  - Tạo bảng DynamoDB `iot-loadtest-telemetry` (`device_id (S)`, `sequence_number (N)`, chế độ **On-demand**).
  - Viết và triển khai `lambda/sqs_to_dynamodb.py` lên `iot-loadtest-sqs-to-dynamodb` (`Python 3.12`, `LabRole`, `256 MB`, `15s`, `Batch size = 10`, `Batch window = 0s`, bật `Report batch item failures`, ghi idempotent chống trùng lặp); bổ sung `tests/test_lambda.py`.
- **Kiểm chứng E2E & thu thập CloudWatch:**
  - Test 1 tin chuẩn (`device-0001`, `seq=1`, `end_to_end_latency_ms = 4308.72 ms` gồm cold start `3238.49 ms`) và test gửi lại `seq=1` (Lambda ghi `duplicate_skipped`, warm start `159.47 ms`, không ghi đè DynamoDB).
  - Giám sát và lưu 17 ảnh CloudWatch/SQS/DynamoDB tại `evidence/week-3/Quoc-24139041/`, cập nhật `docs/architecture/week-3.md` và xuất `ddb_export.json` (`22.322` bản ghi).

### 2.2. Nguyễn Hoài Sang (`24139043`) — Simulator đa thiết bị, chạy đo tải `10 → 1.000`, phân tích E2E & vẽ biểu đồ

- **Phát triển mã nguồn & kiểm thử:** viết `simulator/multi_device_simulator.py` (hỗ trợ tới `1.000` kết nối mTLS đồng thời, giới hạn an toàn `--max-messages`/`--max-duration`, ghi nhãn `aws_account_id=7701-5311-7227`), `analysis/analyze_results.py` và `tests/test_multi_device_simulator.py` (toàn bộ **13/13 unit tests PASS**); cập nhật `simulator/.env.example` và `simulator/README.md`.
- **Chạy thực nghiệm 5 mức tải (`24–25/12/2026`):** sau khi xác nhận 1 tin thử từ máy phát tải (`device-0001`, `seq=2`, `PUBACK 266 ms`), chạy lần lượt 5 mức với `--start-seq` tách biệt (`101, 201, 301, 401, 501`), lưu 10 file log gốc tại `evidence/week-3/sang/logs/`.
- **Tổng hợp kết quả E2E (ghép log gửi + `ddb_export.json` + CloudWatch):**

| Lượt (`run_id`) | Thiết bị / Kết nối | Gửi OK | DynamoDB duy nhất | Tỷ lệ | Thông lượng gửi / ghi (`msg/s`) | Publish RTT p95 (`ms`) | E2E median / p95 (`ms`) | Lambda Max Conc / Avg Dur | Lỗi / Throttles |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `week3_run1_10dev` | `10 / 10` | `120` | `120` *(tổng `122`)* | **100%** | `1.03 / 1.11` | `297.0` | `384.5 / 3,656.7` | `6` / `1,244 ms` | `0 / 0` |
| `week3_run2_100dev` | `100 / 100` | `1.200` | `1.200` *(tổng `1.322`)* | **100%** | `7.14* / 10.74` | `281.0` | `356.0 / 2,410.7` | `7` / `1,219 ms` | `0 / 0` |
| `week3_run3_250dev` | `250 / 250` | `3.000` | `3.000` *(tổng `4.322`)* | **100%** | `24.93 / 24.99` | `296.0` | `343.0 / 485.0` | `8` / `1,026 ms` | `0 / 0` |
| `week3_run4_500dev` | `500 / 500` | `6.000` | `6.000` *(tổng `10.322`)* | **100%** | `49.77 / 49.95` | `297.0` | `342.0 / 472.05` | `25` / `796 ms` | `0 / 0` |
| `week3_run5_1000dev` | `1.000 / 1.000` | `12.000` | `12.000` *(tổng `22.322`)* | **100%** | `99.19 / 99.39` | `297.0` | `345.0 / 531.0` | `34` / `690 ms` | `0 / 0` |

*\*Lượt `100` thiết bị tính thông lượng gửi `7.14 msg/s` do bao gồm thời gian ngắt tuần tự 100 socket TLS (ghi thực tế DynamoDB đạt `10.74 msg/s`). Trước lượt `250`, simulator đã tách bước ngắt kết nối song song và nâng worker thread lên `1.000`. Chi tiết bảng CSV/MD và biểu đồ lưu tại `analysis/week-3-output/`.*

![Biểu đồ hiệu năng tuần 3](analysis/week-3-output/e2e_performance_charts.png)

---

## 3. Nhận định sơ bộ về nút thắt & Worklog tuần 3

- **Hiệu năng & nút thắt:** Đến mốc `1.000` thiết bị (~`100 msg/s`, payload `123 bytes`), hệ thống **chưa xuất hiện nghẽn hay lỗi**: `0` lỗi, `0` throttles, `Publish RTT p95` ổn định `281–297 ms`, tồn đọng SQS tối đa chỉ `8` tin và xả sạch về `0`.
- **Hai điểm đáng lưu ý:**
  1. **Lambda Cold Start:** làm `E2E p95` ở tải thấp (`10`, `100` thiết bị) lên `3.656,7 ms` và `2.410,7 ms` (Max Duration `3.482 ms`); khi container ấm ở mức `250–1.000` thiết bị, `E2E median` ổn định `342–345 ms` và `E2E p95` giảm còn `472–531 ms`.
  2. **Hiệu quả gom lô (`Batch window = 0s`):** `22.322` tin tạo `19.598` lượt gọi Lambda (~`1,14 tin/lần gọi`) — là ứng viên tối ưu để thử tăng `Batch window` (`1–2s`) ở tuần 4.

| Thành viên | MSSV | Ngày thực hiện | Số giờ thực tế | Hạng mục chính | Thư mục minh chứng |
| --- | --- | --- | :---: | --- | --- |
| Phạm Như Quốc | `24139041` | 24–25/12/2026 | **9 giờ** | Gộp tài khoản `7701-5311-7227`, tạo DynamoDB & Lambda, test E2E/trùng lặp, chụp CloudWatch 5 mức, xuất `ddb_export.json` | `evidence/week-3/Quoc-24139041/` |
| Nguyễn Hoài Sang | `24139043` | 24–25/12/2026 | **9 giờ** | Viết simulator đa thiết bị & analyzer, chạy 5 mức tải `10 → 1.000`, phân tích `ddb_export.json`, vẽ biểu đồ, viết `week3.md` | `evidence/week-3/sang/`, `analysis/week-3-output/` |
| **Tổng cộng** | | | **18 giờ** | Đạt yêu cầu tối thiểu 8 giờ/thành viên/tuần | |

---

## 4. Danh sách Commit tuần 3 (`24–25/12/2026`)

- **Phạm Như Quốc (`24139041`):**
  - [`8dcfd15`](https://github.com/PNQ-IOT/cloud_computing_topic/commit/8dcfd15e7328bf9efb5247604d795d5ca358dd85) — `Add Week 3 Lambda, DynamoDB architecture and E2E evidence (Quoc)`
  - [`73e5f90`](https://github.com/PNQ-IOT/cloud_computing_topic/commit/73e5f9064620ee0089988edf6fb825c67f7b4f1c) — `Update Week 3 load-test CloudWatch and DynamoDB evidence (Quoc)`
- **Nguyễn Hoài Sang (`24139043`):**
  - [`1a1eb0b`](https://github.com/PNQ-IOT/cloud_computing_topic/commit/1a1eb0bd5982df615ef4650887bed9e1628c8f4c) — `Add Week 3 multi-device simulator, analyzer, and align to unified account 7701-5311-7227 (Sang)`
  - [`45a3bcc`](https://github.com/PNQ-IOT/cloud_computing_topic/commit/45a3bccf9baee6c16f54246127198bf5156313bd) — `Add Week 3 real load test logs (10 to 1000 devices), summary table, and chart (Sang)`
  - [`e6efe29`](https://github.com/PNQ-IOT/cloud_computing_topic/commit/e6efe29576936cc341054c29c9a6f7cc4fe846fc) — `Add Week 3 final report, E2E analysis outputs, and fix test isolation (Sang)`

> Toàn bộ lịch sử commit: https://github.com/PNQ-IOT/cloud_computing_topic/commits/main

---

## 5. Giới hạn kỹ thuật & kế hoạch Tuần 4 (`26/12/2026 – 01/01/2027`)

- **Giới hạn ghi nhận minh bạch:**
  1. Simulator chạy từ máy Windows cục bộ tới `us-east-1` nên độ trễ có bao gồm RTT internet (~`266 ms`); không có độ trễ âm (`min = 292 ms`) nhưng chưa đo riêng sai số đồng hồ NTP giữa máy phát và Lambda.
  2. Learner Lab hiển thị `Used $0 of $50` trong lúc chạy có thể cập nhật trễ; chưa chạy thử vượt `100 msg/s` hay thử nghiệm đối chứng thay đổi `Batch window` nên chưa kết luận tầng nghẽn tới hạn.
  3. **Khai báo công cụ hỗ trợ:** Nhóm dùng trợ lý AI hỗ trợ rà soát mã nguồn/phân tích và biên tập tài liệu; hai thành viên trực tiếp cấu hình AWS, chạy đo tải, đối chiếu dữ liệu gốc và chịu trách nhiệm giải thích toàn bộ hệ thống khi vấn đáp.
- **Kế hoạch Tuần 4:** Chạy lặp lại xác nhận tính ổn định và thử đối chứng `Batch window = 1–2s`; cập nhật chi phí thực tế/ước tính và dọn tài nguyên; hoàn thiện báo cáo cuối kỳ + video demo tối đa 10 phút (hạn `01/01/2027`, phản biện `04/01/2027`, hội đồng `12/01/2027`).
