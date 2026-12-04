# Dreamina CLI quốc tế: khảo sát giao diện thực tế

Nguồn cài đặt chính thức: https://dreamina.capcut.com/ai-tool/install

Đã cài bản Windows `dreamina-canvas` 1.5.2 (public, global; build 2026-12-03).
CLI này khác giao diện `dreamina` ghi trong `CODEX_ROADMAP.md`. Các lệnh
`dreamina text2video`, `image2video`, `query_result`, `list_task`,
`user_credit` không có trong `dreamina-canvas --help`.

## Lệnh đã xác nhận bằng `--help` và `schema`

- Phiên bản: `dreamina-canvas --format json version`
- Trạng thái đăng nhập: `dreamina-canvas auth status --format json`
- Tạo video: `dreamina-canvas node create video`
  - `--project-id`, `--node-id`, `--update-id`, `--mode t2v|first_last_frame|m2v`, `--model`, `--prompt`,
    `--ratio`, `--resolution`, `--duration`, `--count`, `--ref`, `--run`,
    `--submit-id`, `--credit-ceiling`, `--credit-token`, `--wait`,
    `--timeout`, `--interval`, `--dry-run`, `--format`.
- Báo giá và xác nhận: `dreamina-canvas node quote --node-id <id>`, sau đó
  `dreamina-canvas node confirm --node-id <id> --credit-ceiling <credits>`.
- Gửi node đã lưu: `dreamina-canvas node run --project-id <uuid> --node-id <id>
  --submit-id <uuid> --credit-token <token>`.
- Tiếp tục theo dõi: `dreamina-canvas operation status <submit-id>` hoặc
  `operation wait <submit-id> --timeout <duration>`.
- Ảnh đầu vào địa phương: `dreamina-canvas resource upload --file <path>
  --project-id <id>`; lệnh này hỗ trợ `--resource-id` làm khóa tiếp tục.
- Tải video: `dreamina-canvas resource download <resource-id> --project-id <uuid>
  --output <path>`.

`node create video --dry-run` chỉ kiểm tra cục bộ, không báo giá. `node quote`
báo giá cho node đã lưu. Theo hợp đồng của CLI, chạy `node confirm` chỉ sau
khi người dùng duyệt hạn mức credit. `submit-id` phải được giữ để hỏi lại
tác vụ cũ; timeout không cho phép gửi tác vụ mới.

## Mẫu output đã quan sát

`version --format json` trả về `schemaVersion`, `ok`, và `data` gồm
`version`, `commit`, `buildTime`, `edition`, `distribution`.

`auth status --format json` trả về `data.loggedIn`. Sau khi người dùng hoàn
tất đăng nhập, giá trị đã kiểm tra là `true`; không cần đăng xuất hay đăng nhập
lại. `auth account` trả về `data.availableCredits` dưới dạng **chuỗi chữ số**
trên tài khoản này. Không ghi số dư hoặc thông tin tài khoản vào tài liệu.

`schema` của CLI 1.5.2 mô tả các trường output sau; đây là hợp đồng của CLI,
**chưa phải output quan sát từ một lần tạo video thật**:

| Lệnh | `data` quan trọng |
| --- | --- |
| `node create video` (lưu bản nháp, không `--run`) | `node.nodeId`, `mutation`, `quote` |
| `node quote` | `totalMaxCredits`, `confirmable`, `confirmationRequired`, `items` |
| `node confirm` | `creditConfirmationToken`, `creditCeiling` |
| `node run` | `items[].nodeId`, `items[].submitId`, `items[].state` |
| `operation status/wait` | `state`, `resources[].resourceId`, `resources[].state`, `submissionOutcome` |
| `resource upload` | `resourceId`, `mediaType` |
| `resource get` | `resourceId`, `status` |
| `resource download` | `resourceId`, `path`, `size`, `sha256` |

`model ls --type video` đã xác nhận các ID `seedance_2.0`,
`seedance_2.0_fast`, `seedance_2.0_mini`, `seedance_2.5`,
`seedance_2.5_draft`, `seedance_2.5_flash`. Chế độ t2v là `t2v`;
video từ một ảnh dùng `first_last_frame` với `--ref res:<resourceId>`.
`node create video --dry-run` đã xác nhận cú pháp của cả hai chế độ mà không
gửi tác vụ hay tiêu credits. Model và tham số cụ thể vẫn phải qua kiểm tra
`--dry-run` và báo giá của tài khoản trước khi gửi thật.

## Nghiệm thu thật (04/12/2026)

Sau khi người dùng duyệt hạn mức 90 credits, adapter đã tạo một clip thử
`seedance_2.0_fast`, `t2v`, 5 giây, 720p, 16:9. `node quote` trả 90 credits;
`node run` trả đúng `submitId` đã lưu; `operation status` chuyển từ `running`
sang `succeeded`; `resource download` tạo MP4. `ffprobe` xác nhận H.264
1280×720, AAC, thời lượng 5,088 giây; FFmpeg giải mã toàn bộ không lỗi.
Số dư trước và sau lần thử giảm đúng 90 credits. Đây là kết quả của một lần
nghiệm thu, không phải bảng giá cố định. Không ghi thông tin tài khoản,
credit token hay ID tác vụ vào tài liệu.
