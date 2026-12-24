# Minh chứng tuần 3 — Nguyễn Hoài Sang (24139043)

**Tài khoản AWS thống nhất của cả nhóm:** AWS Academy Learner Lab — Account ID **`7701-5311-7227`** (của Phạm Như Quốc), vùng **`us-east-1`**  
**Endpoint IoT Core:** `a3vylpa3e0mwpe-ats.iot.us-east-1.amazonaws.com` (cổng `8883`, X.509 mTLS)  
**MQTT Topic:** `iot/loadtest/telemetry` | **QoS:** `1` | **Payload:** `123 bytes/tin`  
**Ngày thực hiện:** `24–25/12/2026` (`16:21Z – 17:00Z` UTC, tức `23:21 – 00:00` GMT+7)  
**Thời gian làm việc do Sang ghi nhận:** `9 giờ`

## 1. Kết quả đối chiếu End-to-End cho 5 mức đo tải (`10 → 100 → 250 → 500 → 1.000` thiết bị)

Toàn bộ 5 lượt chạy dùng cùng tần suất (`1 tin / 10 giây`, `12 tin/thiết bị` trong `~2 phút`), mỗi thiết bị một định danh riêng (`device-0001 .. device-NNNN`) và **tỷ lệ kết nối mTLS thực tế 1:1** (`--connections == --devices`), dùng dải `--start-seq` tách biệt (`101`, `201`, `301`, `401`, `501`) để không trùng khóa chính `(device_id, sequence_number)` trong DynamoDB. Số liệu đích nhận được tính trực tiếp từ toàn bộ `22.322` bản ghi trong `ddb_export.json` do Quốc xuất từ bảng `iot-loadtest-telemetry`.

| Lượt (`run_id`) | Khung giờ UTC (`24/12/2026`) | Thiết bị / Kết nối thật | Gửi OK (PUBACK) | DynamoDB duy nhất | Tỷ lệ đến đích | Thông lượng gửi / ghi (`msg/s`) | Publish RTT p95 (`ms`) | E2E median / p95 / max (`ms`) | Lambda Max Conc / Avg Dur |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `week3_run1_10dev` | `16:21:08Z – 16:23:05Z` | `10 / 10` | `120 / 120` | `120` *(tổng `122`)* | **100,00%** | `1.03 / 1.11` | `297.0` | `384.5 / 3,656.7 / 5,957.0` | `6` / `1,244 ms` |
| `week3_run2_100dev` | `16:34:53Z – 16:37:46Z` | `100 / 100` | `1.200 / 1.200` | `1.200` *(tổng `1.322`)* | **100,00%** | `7.14* / 10.74` | `281.0` | `356.0 / 2,410.7 / 6,564.0` | `7` / `1,219 ms` |
| `week3_run3_250dev` | `16:44:08Z – 16:46:21Z` | `250 / 250` | `3.000 / 3.000` | `3.000` *(tổng `4.322`)* | **100,00%** | `24.93 / 24.99` | `296.0` | `343.0 / 485.0 / 4,304.0` | `8` / `1,026 ms` |
| `week3_run4_500dev` | `16:49:56Z – 16:52:22Z` | `500 / 500` | `6.000 / 6.000` | `6.000` *(tổng `10.322`)* | **100,00%** | `49.77 / 49.95` | `297.0` | `342.0 / 472.05 / 3,699.0` | `25` / `796 ms` |
| `week3_run5_1000dev` | `16:57:27Z – 17:00:16Z` | `1.000 / 1.000` | `12.000 / 12.000` | `12.000` *(tổng `22.322`)* | **100,00%** | `99.19 / 99.39` | `297.0` | `345.0 / 531.0 / 3,796.0` | `34` / `690 ms` |

- **Tổng hợp 5 lượt đo tải:** **`22.320 / 22.320` bản ghi duy nhất** vào DynamoDB (**100,00%**), `0` tin mất, `0` tin trùng trong bảng, `0` giá trị độ trễ âm, `0` lỗi ở Simulator / Lambda / DynamoDB.
- *Ghi chú kỹ thuật minh bạch:* Ở `week3_run2_100dev`, `send_phase_elapsed_sec` (`168.02s`) bao gồm cả thời gian ngắt tuần tự 100 kết nối TLS nên thông lượng phía gửi tính ra `7.14 msg/s` (trong khi thông lượng ghi thực tế tại DynamoDB đạt `10.74 msg/s`). Trước `week3_run3_250dev`, simulator đã được cập nhật chốt mốc thời gian pha gửi trước khi ngắt kết nối song song và nâng giới hạn worker thread lên `1.000`, giúp 3 mức `250 / 500 / 1.000` đạt sát thông lượng lý thuyết (`24.93 / 49.77 / 99.19 msg/s`).

## 2. Dữ liệu gốc & sản phẩm phân tích

- **Log gốc từng lượt chạy:** Thư mục [`logs/`](logs/) chứa đầy đủ `*_summary.json` và `*_events.jsonl` cho cả 5 lượt (`week3_run1_10dev` đến `week3_run5_1000dev`).
- **Bảng tổng hợp & biểu đồ:**
  - [`analysis/week-3-output/e2e_summary_table.csv`](../../../analysis/week-3-output/e2e_summary_table.csv) & [`e2e_summary_table.md`](../../../analysis/week-3-output/e2e_summary_table.md) *(ghép đầu gửi Simulator + DynamoDB `ddb_export.json` + CloudWatch Lambda)*
  - [`analysis/week-3-output/e2e_performance_charts.png`](../../../analysis/week-3-output/e2e_performance_charts.png) *(biểu đồ 3 khung: Thông lượng gửi vs ghi, Độ trễ E2E median/p95 & Publish RTT p95, Lambda Max Concurrency & Avg Duration)*
  - [`analysis/week-3-output/summary_table.csv`](../../../analysis/week-3-output/summary_table.csv), [`summary_table.md`](../../../analysis/week-3-output/summary_table.md), [`throughput_and_latency.png`](../../../analysis/week-3-output/throughput_and_latency.png)
- **Kiểm thử đơn vị:** `tests/test_multi_device_simulator.py`, `tests/test_simulator.py`, `tests/test_lambda.py` — **13/13 PASS**.

## 3. Lưu ý phương pháp đo & bảo mật

- Độ trễ đầu cuối tính bằng `stored_at_utc - sent_at_utc` giữa đồng hồ máy chạy simulator (Windows đồng bộ thời gian hệ thống) và đồng hồ UTC của AWS Lambda; tuy không có giá trị âm (`min = 292 ms`), báo cáo tuần 4 sẽ đối chiếu thêm sai số đồng hồ nếu chạy lại từ EC2 trong cùng vùng `us-east-1`.
- Toàn bộ chứng chỉ X.509 mTLS và `.env` lưu cục bộ trong `certs/` và `simulator/.env` (được `.gitignore` chặn tuyệt đối, không đẩy lên kho Git).
