# Single-Device MQTT Simulator (Tuần 2)

Phụ trách: **Nguyễn Hoài Sang (24139043)**  
Mục tiêu tuần 2: mô phỏng **1 thiết bị** tạo thông điệp có `device_id`, `sequence_number`, `sent_at_utc` và gửi lên **AWS IoT Core** qua MQTT; sau khi gửi thành công 1 tin thử, chạy chế độ gửi nhiều tin ở tốc độ thấp và lưu log gửi/lỗi để đối chiếu với đích nhận.

## 1. Cấu trúc thông điệp và topic đề xuất

Thông điệp JSON tuân theo [docs/architecture.md](../docs/architecture.md):

```json
{
  "device_id": "device-0001",
  "sequence_number": 1,
  "sent_at_utc": "2026-12-14T02:15:00.123Z",
  "payload": {
    "temperature_c": 25.0
  }
}
```

- **Topic đề xuất:** `iot/telemetry/<device_id>` (với 1 thiết bị thử: `iot/telemetry/device-0001`).
- **SQL IoT Rule tương ứng (tham khảo để thống nhất với Quốc):** `SELECT * FROM 'iot/telemetry/+'`.
- Có thể đổi topic bất cứ lúc nào bằng tham số `--topic` hoặc biến `MQTT_TOPIC` trong `simulator/.env` mà không cần sửa mã nguồn.

## 2. Cài đặt môi trường

Yêu cầu Python 3.9+.

```powershell
# Từ thư mục gốc repo
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r simulator/requirements.txt
```

Trên Linux / EC2:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r simulator/requirements.txt
```

## 3. Chạy kiểm tra cục bộ (`--dry-run`)

Chế độ này không kết nối AWS, dùng để kiểm tra định dạng bản tin, đánh số `sequence_number`, nhịp gửi và định dạng log trước khi nhận thông tin AWS IoT Core:

```powershell
# Kiểm tra gửi 1 tin mẫu
python simulator/device_simulator.py --dry-run --device-id device-0001 --count 1

# Kiểm tra chế độ nhiều tin tốc độ thấp (5 tin, cách nhau 1 giây)
python simulator/device_simulator.py --dry-run --device-id device-0001 --count 5 --interval 1 --vary-temp
```

## 4. Cấu hình kết nối AWS IoT Core

Sao chép file mẫu cấu hình:

```powershell
Copy-Item simulator/.env.example simulator/.env
```

> **Lưu ý bảo mật:** `.gitignore` đã chặn `.env`, `certs/`, `*.pem`, `*.crt`, `*.key`. Tuyệt đối không đưa chứng chỉ, private key hay AWS credentials vào Git.

Simulator hỗ trợ 2 phương thức xác thực tùy theo quyền thực tế của AWS Academy Learner Lab:

### Phương án A (Ưu tiên): X.509 mTLS (cổng 8883)

Phù hợp nhất cho AWS IoT Core và chuẩn bị mở rộng tuần 3. Đặt các file chứng chỉ vào thư mục `certs/` (không commit):
- `certs/AmazonRootCA1.pem`
- `certs/device-0001.cert.pem`
- `certs/device-0001.private.key`

Điền `IOT_ENDPOINT`, `MQTT_TOPIC`, `AUTH_MODE=mtls` và đường dẫn 3 file trên vào `simulator/.env`. Nếu mạng trường/Wi-Fi chặn cổng `8883`, có thể đổi `--port 443` (simulator tự bật ALPN `x-amzn-mqtt-ca`).

### Phương án B (Dự phòng Learner Lab): MQTT over WebSocket + SigV4 (cổng 443)

Dùng khi AWS Academy Learner Lab hạn chế quyền tạo IoT Thing/Certificate/Policy nhưng vẫn cho publish bằng credentials của phiên lab. Lấy `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN` từ mục **AWS Details** trong Learner Lab, đặt `AUTH_MODE=ws-sigv4` trong `simulator/.env` (hoặc export ra biến môi trường shell).

## 5. Chạy gửi tin thật lên AWS IoT Core

### Bước 1 — Gửi 1 tin thử để đối chiếu với Quốc

```powershell
python simulator/device_simulator.py `
  --device-id device-0001 `
  --count 1 `
  --start-seq 1 `
  --log-dir evidence/week-2/logs
```

Ghi lại `device_id`, `sequence_number`, `sent_at_utc` in trên màn hình và gửi cho Quốc đối chiếu ở IoT Core MQTT Test Client / đích của IoT Rule.

### Bước 2 — Gửi nhiều tin ở tốc độ thấp (sau khi bước 1 thành công)

Ví dụ gửi 10 tin, mỗi 5 giây 1 tin (bắt đầu từ `sequence_number = 2` để không trùng tin thử đầu tiên), có giới hạn an toàn `--max-duration 120`:

```powershell
python simulator/device_simulator.py `
  --device-id device-0001 `
  --count 10 `
  --start-seq 2 `
  --interval 5 `
  --max-duration 120 `
  --log-dir evidence/week-2/logs
```

Hoặc gửi đúng nhịp kế hoạch tuần 1 (1 tin / 10 giây, 12 tin trong 2 phút):

```powershell
python simulator/device_simulator.py `
  --device-id device-0001 `
  --count 12 `
  --start-seq 101 `
  --interval 10 `
  --max-duration 150 `
  --log-dir evidence/week-2/logs
```

## 6. Định dạng file log

Mỗi lượt chạy sinh ra 2 file trong `--log-dir` (mặc định `simulator/logs/`, đã được `.gitignore` chặn; khi chạy thật để làm bằng chứng thì trỏ `--log-dir evidence/week-2/logs` hoặc copy file log thật sang đó):

1. `<run_id>_events.jsonl`: mỗi dòng là một JSON ghi kết quả gửi của từng bản tin (`device_id`, `sequence_number`, `sent_at_utc`, `ack_at_utc`, `publish_rtt_ms`, `topic`, `qos`, `payload_bytes`, `status`, `error`).
2. `<run_id>_summary.json`: tổng hợp cấu hình lượt chạy (không chứa khóa bí mật/token), số tin dự kiến (`expected`), đã thử (`attempted`), gửi có PUBACK (`sent_ok`), lỗi (`error`), dải `sequence_number` và `stop_reason`.

> **Lưu ý từ `docs/test-plan.md`:** `status="ok"` (MQTT QoS 1 PUBACK) chỉ xác nhận broker AWS IoT Core đã nhận ở đầu gửi, **chưa** tự chứng minh tin đã qua IoT Rule và tới đích nhận. Cần đối chiếu cặp `device_id + sequence_number` giữa log này và log/ảnh phía đích của Quốc.

## 7. Chạy kiểm thử đơn vị (Unit Tests)

```powershell
python -m unittest discover -s tests -v
```
