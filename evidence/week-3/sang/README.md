# Minh chứng tuần 3 — Nguyễn Hoài Sang (24139043)

**Tài khoản AWS thống nhất của cả nhóm:** AWS Academy Learner Lab — Account ID **`7701-5311-7227`** (của Phạm Như Quốc), vùng **`us-east-1`**  
**Endpoint IoT Core:** `a3vylpa3e0mwpe-ats.iot.us-east-1.amazonaws.com`  
**MQTT Topic:** `iot/loadtest/telemetry`  
**Trạng thái (`24/12/2026`):** Đã đồng bộ mã nguồn simulator đa thiết bị và script tổng hợp dữ liệu theo đúng hạ tầng tài khoản `7701-5311-7227` (xem [docs/architecture/week-3.md](../../../docs/architecture/week-3.md)); đã kiểm thử cục bộ (`unittest` + `--dry-run`). **Chưa** chạy ma trận thử tải thật `10 → 100 → 250 → 500 → 1.000` thiết bị — đang chờ nhận chứng chỉ X.509 mTLS (qua kênh riêng, lưu trong `certs/` không đẩy lên Git) để chạy phiên đo tải chung với Quốc.

## 1. Hạng mục đã hoàn thành phía Sang

- [x] Mở rộng bộ mô phỏng đa thiết bị ([`simulator/multi_device_simulator.py`](../../../simulator/multi_device_simulator.py)) hỗ trợ `device-0001 .. device-NNNN`, phân biệt `--devices` và `--connections`, giới hạn an toàn `--max-messages`/`--max-duration`, ghi nhãn `aws_account_id=7701-5311-7227`, `git_commit`, thông lượng và RTT median/p95.
- [x] Viết công cụ tổng hợp dữ liệu & vẽ biểu đồ ([`analysis/analyze_results.py`](../../../analysis/analyze_results.py)) hỗ trợ đọc trực tiếp cả JSON phẳng lẫn output gốc của `aws dynamodb scan --table-name iot-loadtest-telemetry`.
- [x] Cập nhật cấu hình mẫu [`simulator/.env.example`](../../../simulator/.env.example) và hướng dẫn [`simulator/README.md`](../../../simulator/README.md) theo đúng tài khoản thống nhất `7701-5311-7227`.
- [x] Kiểm thử đơn vị (`tests/test_multi_device_simulator.py`, `tests/test_simulator.py`, `tests/test_lambda.py`) đạt 100%.

## 2. Hạng mục chạy chung với Quốc (sẽ cập nhật kèm log/ảnh thật)

- [ ] Chạy mức smoke (`10` thiết bị) trên tài khoản `7701-5311-7227`, đối chiếu số bản ghi duy nhất trong bảng DynamoDB `iot-loadtest-telemetry`.
- [ ] Chạy ma trận tăng tải `100 → 250 → 500 → 1.000` thiết bị (dừng sớm nếu chạm giới hạn Learner Lab và ghi rõ nguyên nhân dừng).
- [ ] Lưu log thật (`*_events.jsonl`, `*_summary.json`) trong `evidence/week-3/sang/logs/`, xuất bảng CSV/Markdown + biểu đồ vào `analysis/week-3-output/` và đối chiếu CloudWatch cùng Quốc.
