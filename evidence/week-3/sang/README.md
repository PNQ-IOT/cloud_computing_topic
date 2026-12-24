# Minh chứng tuần 3 — Nguyễn Hoài Sang (24139043)

**Tài khoản AWS thống nhất của cả nhóm:** AWS Academy Learner Lab — Account ID **`7701-5311-7227`** (của Phạm Như Quốc), vùng **`us-east-1`**  
**Endpoint IoT Core:** `a3vylpa3e0mwpe-ats.iot.us-east-1.amazonaws.com` (cổng `8883`, X.509 mTLS)  
**MQTT Topic:** `iot/loadtest/telemetry` | **QoS:** `1` | **Payload:** `123 bytes/tin`  
**Ngày thực hiện đo tải chung với Quốc:** `24/12/2026` (`16:21Z – 17:00Z` UTC, tức `23:21 – 00:00` GMT+7)

## 1. Kết quả 5 mức đo tải thực tế (`10 → 100 → 250 → 500 → 1.000` thiết bị)

Toàn bộ 5 lượt chạy sử dụng cùng tần suất (`1 tin / 10 giây`, `12 tin/thiết bị` trong `~2 phút`), mỗi thiết bị một định danh riêng (`device-0001 .. device-NNNN`) và **tỷ lệ kết nối mTLS thực tế 1:1** (`--connections == --devices`), dùng dải `--start-seq` tách biệt (`101`, `201`, `301`, `401`, `501`) để tránh trùng khóa chính `(device_id, sequence_number)` trong DynamoDB.

| Lượt (`run_id`) | Khung giờ UTC (`24/12/2026`) | Thiết bị / Kết nối thật | `start-seq` | Tin gửi thành công (PUBACK) | Lỗi gửi | Thông lượng gửi (`msg/s`) | Publish RTT median / p95 / max (`ms`) | Xác nhận phía đích (Quốc) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `week3_run1_10dev` | `16:21:08Z – 16:23:05Z` | `10 / 10` | `101` | `120 / 120` | `0` | `1.03` | `266.0 / 297.0 / 438.0` | SQS `0`, DynamoDB `+120` (tổng `122`), `0` lỗi, `Used $0` |
| `week3_run2_100dev` | `16:34:53Z – 16:37:46Z` | `100 / 100` | `201` | `1.200 / 1.200` | `0` | `7.14`* | `265.0 / 281.0 / 797.0` | SQS `0`, DynamoDB `+1.200` (tổng `1.322`), Lambda max conc `7`, `0` lỗi, `Used $0` |
| `week3_run3_250dev` | `16:44:08Z – 16:46:21Z` | `250 / 250` | `301` | `3.000 / 3.000` | `0` | `24.93` | `265.0 / 296.0 / 828.0` | Đã xác nhận OK trước khi lên mức `500` |
| `week3_run4_500dev` | `16:49:56Z – 16:52:22Z` | `500 / 500` | `401` | `6.000 / 6.000` | `0` | `49.77` | `266.0 / 297.0 / 937.0` | Đã xác nhận OK trước khi lên mức `1.000` |
| `week3_run5_1000dev` | `16:57:27Z – 17:00:16Z` | `1.000 / 1.000` | `501` | `12.000 / 12.000` | `0` | `99.19` | `266.0 / 297.0 / 1015.0` | Chờ đối chiếu tổng cuối (`22.322` bản ghi) & xuất DynamoDB |

- **Tổng tin đã gửi thành công (5 mức):** **`22.320 / 22.320` tin (100% PUBACK, `0` lỗi kết nối, `0` lỗi publish)**.
- *Ghi chú kỹ thuật minh bạch:* Ở `week3_run2_100dev`, `send_phase_elapsed_sec` (`168.02s`) bao gồm cả thời gian ngắt tuần tự 100 kết nối TLS nên thông lượng tính ra `7.14 msg/s`. Trước `week3_run3_250dev`, simulator được cập nhật chốt thời gian pha gửi trước khi ngắt kết nối song song và nâng giới hạn worker thread lên `1.000`, giúp các mức `250 / 500 / 1.000` đạt đúng thông lượng mục tiêu (`24.93 / 49.77 / 99.19 msg/s`).

## 2. Dữ liệu gốc & sản phẩm phân tích

- **Log gốc từng lượt chạy:** Thư mục [`logs/`](logs/) chứa đầy đủ `*_summary.json` và `*_events.jsonl` cho cả 5 lượt (`week3_run1_10dev` đến `week3_run5_1000dev`).
- **Bảng tổng hợp & biểu đồ:**
  - [`analysis/week-3-output/summary_table.csv`](../../../analysis/week-3-output/summary_table.csv)
  - [`analysis/week-3-output/summary_table.md`](../../../analysis/week-3-output/summary_table.md)
  - [`analysis/week-3-output/throughput_and_latency.png`](../../../analysis/week-3-output/throughput_and_latency.png)

## 3. Hạng mục đối chiếu cuối với Quốc

- [x] Hoàn thành toàn bộ 5 mức tải `10 → 100 → 250 → 500 → 1.000` thiết bị thật trên tài khoản thống nhất `7701-5311-7227`.
- [ ] Nhận kết quả đối chiếu cuối mức `1.000` thiết bị từ Quốc (SQS về `0`, tổng bản ghi DynamoDB `iot-loadtest-telemetry`, ảnh CloudWatch SQS/Lambda/DynamoDB và mức `Used` sau phiên).
- [ ] Nếu Quốc xuất file `ddb_export.json` (`aws dynamodb scan --table-name iot-loadtest-telemetry`), chạy bổ sung `analysis/analyze_results.py --dynamodb-export ddb_export.json` để ghi nhận độ trễ đầu cuối (`median / p95`) và tỷ lệ bản ghi duy nhất vào báo cáo tuần 3.
