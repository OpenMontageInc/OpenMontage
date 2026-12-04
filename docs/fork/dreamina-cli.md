# Dreamina CLI quốc tế: khảo sát giao diện thực tế

Nguồn cài đặt chính thức: https://dreamina.capcut.com/ai-tool/install

Đã cài bản Windows `dreamina-canvas` 1.5.2 (public, global; build 2026-12-03).
CLI này khác giao diện `dreamina` ghi trong `CODEX_ROADMAP.md`. Các lệnh
`dreamina text2video`, `image2video`, `query_result`, `list_task`,
`user_credit` không có trong `dreamina-canvas --help`.

## Lệnh đã xác nhận bằng `--help`

- Phiên bản: `dreamina-canvas --format json version`
- Trạng thái đăng nhập: `dreamina-canvas auth status --format json`
- Tạo video: `dreamina-canvas node create video`
  - `--project-id`, `--mode t2v|first_last_frame|m2v`, `--model`, `--prompt`,
    `--ratio`, `--resolution`, `--duration`, `--count`, `--ref`, `--run`,
    `--submit-id`, `--credit-ceiling`, `--credit-token`, `--wait`,
    `--timeout`, `--interval`, `--dry-run`, `--format`.
- Báo giá và xác nhận: `dreamina-canvas node quote --node-id <id>`, sau đó
  `dreamina-canvas node confirm --node-id <id> --credit-ceiling <credits>`.
- Gửi node đã lưu: `dreamina-canvas node run --node-id <id> --submit-id <uuid>`.
- Tiếp tục theo dõi: `dreamina-canvas operation status <submit-id>` hoặc
  `operation wait <submit-id> --timeout <duration>`.
- Ảnh đầu vào địa phương: `dreamina-canvas resource upload --file <path>
  --project-id <id>`; lệnh này hỗ trợ `--resource-id` làm khóa tiếp tục.
- Tải video: `dreamina-canvas resource download <resource-id> --output <path>`.

`node create video --dry-run` chỉ kiểm tra cục bộ, không báo giá. `node quote`
báo giá cho node đã lưu. Theo hợp đồng của CLI, chạy `node confirm` chỉ sau
khi người dùng duyệt hạn mức credit. `submit-id` phải được giữ để hỏi lại
tác vụ cũ; timeout không cho phép gửi tác vụ mới.

## Mẫu output đã quan sát

`version --format json` trả về `schemaVersion`, `ok`, và `data` gồm
`version`, `commit`, `buildTime`, `edition`, `distribution`.

`auth status --format json` trả về `data.loggedIn`. Tại thời điểm khảo sát:
`false`. Chưa quan sát output của các lệnh cần đăng nhập; không suy đoán
schema của kết quả tạo video, báo giá hay tải tài nguyên.

## Việc còn chờ

Hoàn tất đăng nhập Dreamina, sau đó lấy output đã khử thông tin tài khoản
cho `node quote`, `node run`, `operation status/wait`, và `resource download`
trước khi viết adapter. Không chạy lệnh tạo tốn credit khi chưa được duyệt.
