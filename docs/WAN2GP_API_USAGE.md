# Gửi lệnh render tới Wan2GP qua API

REST `/wangp-api/v1` là adapter được xác thực cho Backlot. Bên trong Pod,
adapter gọi MCP v2.1 chính thức của WanGP gắn với WebUI bằng `--mcp-webui`;
catalog model, schema, kiểm tra cấu hình, tải model, hàng đợi, tiến độ, hủy job
và Gallery đều dùng chung phiên WanGP đang chạy. Adapter không gọi
`shared.api.init()` và không mở một phiên WanGP headless thứ hai. MCP chỉ nghe
trên loopback cổng 8000; Nginx không đưa cổng này ra Internet. Giữ nguyên các
REST endpoint và `WANGP_API_TOKEN` cho Backlot/khách hàng.

Trạng thái: hướng dẫn vận hành cho bridge Wan2GP trên RunPod. Đã kiểm chứng bằng một job tạo video trực tiếp qua API trên Pod A40 ngày 26/10/2026. Backlot tích hợp renderer theo GPU lease đang được quản lý; cần Pod đang chạy để kiểm tra model/API trực tiếp.

## Phạm vi model

- Lấy danh mục từ selector Wan2GP đang chạy trên chính Pod; không duy trì danh sách model ID riêng trong giao diện Montage.
- Lấy schema theo `model_type` trước khi dựng form/payload. Mỗi model có thể có tham số, điều khiển, media input và mặc định khác nhau.
- Chỉ chọn model mà bản Wan2GP trên Pod trả về và chấp nhận. “Tất cả model” nghĩa là model được đăng ký/hỗ trợ trong phiên bản Wan2GP và template đang chạy, không bao gồm mọi model trên Internet hay checkpoint chưa cài/tải được.
- API bridge có endpoint selector chung; `/v1/health` báo số model video. Với các luồng chính thức của Montage, lọc danh mục theo loại đầu ra/capability và chỉ hiện loại mà UI/job contract hỗ trợ. Không đoán model ID.

## Endpoint và xác thực

Gọi API qua cổng Nginx của Pod:

```text
https://<POD_ID>-7862.proxy.runpod.net/wangp-api/v1
```

In Backlot production, do not save this per-Pod address as a permanent
`WANGP_API_BASE_URL`: the Pod is ephemeral. The runtime derives the URL from
the currently managed GPU lease and exposes `wan2gp_api_video` to the pipeline
selector only while that lease is running and the API health check passes.
Keep `WANGP_API_TOKEN` server-side and set
`MONTAGE_WANGP_DIRECT_RENDER_ENABLED=1` only when direct Wan2GP rendering is
intended to be available.

Mọi endpoint yêu cầu header `X-Wangp-Token`. Token phải được cấp từ secret store phía server; không đặt trong mã frontend, URL, log, Git, prompt hay chat. RunPod API quản lý vòng đời Pod; các lệnh model/job bên dưới đi thẳng tới Wan2GP API bridge trên Pod.

Ví dụ cho shell đã được cấp biến môi trường bí mật `WANGP_API_TOKEN`:

```bash
export WANGP_BASE='https://<POD_ID>-7862.proxy.runpod.net/wangp-api/v1'
curl -fsS -H "X-Wangp-Token: $WANGP_API_TOKEN" "$WANGP_BASE/health"
```

## Khám phá model và schema

1. Kiểm tra Pod/API sẵn sàng:

   ```bash
   curl -fsS -H "X-Wangp-Token: $WANGP_API_TOKEN" "$WANGP_BASE/health"
   ```

2. Lấy lựa chọn model theo family hoặc base type (hai tham số đều tùy chọn):

   ```bash
   curl -fsS -G -H "X-Wangp-Token: $WANGP_API_TOKEN" \
     --data-urlencode 'family=<family-id>' \
     --data-urlencode 'base_type=<base-type-id>' \
     "$WANGP_BASE/model-choices"
   ```

   Phản hồi chứa `families`, `base_types`, `models`, cùng các giá trị mặc định. Lấy `value` của model làm `model_type`; label chỉ để hiển thị.

3. Lấy schema và defaults cho đúng model trước khi gửi job:

   ```bash
   curl -fsS -H "X-Wangp-Token: $WANGP_API_TOKEN" \
     "$WANGP_BASE/model-schema/<model_type>"
   ```

   Dùng schema trả về (metadata, capabilities, input media, `defaults`, `setting_values`, frame limits, control/audio/mask/reference choices) để kiểm tra và dựng form. Không gửi tham số lạ: bridge xác thực các setting theo catalog của Wan2GP và trả lỗi 400 nếu không được model chấp nhận.

## Tạo, theo dõi, hủy và tải output

Gửi prompt cùng ID model và các tham số đã lấy/kiểm tra từ schema:

```bash
curl -fsS -X POST "$WANGP_BASE/generate" \
  -H "X-Wangp-Token: $WANGP_API_TOKEN" \
  -H 'Content-Type: application/json' \
  --data '{
    "model_type": "<model-id-from-model-choices>",
    "prompt": "<approved prompt>",
    "width": 832,
    "height": 480,
    "num_frames": 33,
    "num_inference_steps": 4,
    "seed": -1
  }'
```

Phản hồi nhận job có `job_id`, `status`, `model_type`. Giữ job ID ở Backlot/job store. Poll trạng thái:

```bash
curl -fsS -H "X-Wangp-Token: $WANGP_API_TOKEN" \
  "$WANGP_BASE/jobs/<job_id>"
```

Các trạng thái thường gặp: `processing`, `completed`, `error`, `cancelled`. Phản hồi có `progress`, `message`; khi hoàn tất có `output_count`. Một Pod chỉ nhận một generation tại một thời điểm; job tiếp theo khi đang bận nhận HTTP 409. Không tự retry mù với job tạo sinh.

Hủy job đang chạy:

```bash
curl -fsS -X POST -H "X-Wangp-Token: $WANGP_API_TOKEN" \
  "$WANGP_BASE/jobs/<job_id>/cancel"
```

Tải file output theo chỉ số từ `0` đến `output_count - 1` trước khi Pod bị dừng/xóa:

```bash
curl -fSL -H "X-Wangp-Token: $WANGP_API_TOKEN" \
  "$WANGP_BASE/jobs/<job_id>/output/0" -o output.mp4
```

Bridge hỗ trợ gửi media input dạng Base64 (có thể dùng data URL); giới hạn mặc định mỗi media là 64 MiB. Giao diện/backend nên tải media lên an toàn và tuân theo schema/capability của model, không nhét file lớn tùy ý vào JSON.

## Hàng đợi production và vòng đời Pod

- GPU job được Backlot giữ ở hàng đợi bền vững. Chính sách hiện tại mở Pod khi
  đủ 20 job, đến hạn chờ 24 giờ, hoặc admin bấm mở ngay; admin cũng có thể hoãn
  mốc tự mở thêm 24 giờ.
- Backlot tạo Pod từ template đã kiểm tra bằng RunPod REST v2, ghi lại đơn giá
  `cost` do RunPod trả, rồi chỉ dispatch job sau khi worker, GPU, cổng API,
  catalog model Wan2GP và trang Studio có xác thực đều qua health check.
- Health check xác nhận API/catalog dùng được, không khẳng định trọng số model
  đã nằm trong VRAM. Khi công cụ gửi lệnh `/generate`, Wan2GP tự tải/nạp model
  được chọn nếu cần rồi chạy job. Backlot chỉ gửi lệnh một lần, poll job đó,
  tải MP4 về project và kiểm tra chữ ký MP4 trước khi báo thành công.
- Log riêng từng job ghi các lần gọi Wan2GP, model, kích thước/thời lượng clip,
  trạng thái/job ID, thời gian, lỗi và ước tính phần GPU theo thời gian gọi.
  Giá API bán cho khách là giá của Bao Studio, phải lấy từ ledger/billing API
  hiện có; không được nhầm nó với giá API đầu vào của bridge Wan2GP hay tiền GPU.
  Các lượt gọi OpenRouter được ghi token và `usage.cost` riêng, không cộng vào
  phí GPU. Prompt khách và thông tin xác thực không được ghi vào audit line.
  Tab Media Generator tính giá bán theo API/media-generation billing của Bao
  Studio; GPU lease là giá vốn hạ tầng riêng. Tab Wan2GP Studio tính theo giờ
  thuê. Backlot hiện chưa liên kết giá bán/ledger của Bao Studio vào log job;
  không được trình bày ước tính GPU cục bộ như giá API bán.

## Giữ job, log và file qua vòng đời Pod

- Bản bridge hiện giữ registry/trạng thái job và result trong RAM của process. Restart hoặc xóa Pod làm mất trạng thái tra cứu và có thể mất output còn nằm trên disk tạm.
- Output hiện nằm mặc định trong `/workspace/wan2gp-api-outputs`; input tạm ở `/workspace/wan2gp-api-inputs`. Tải output về kho artifact thuộc job trước khi thu hồi Pod.
- Template GPU production hiện không gắn persistent/network volume. Vì vậy
  model có thể phải tải lại sau khi mở Pod mới; không được giả định checkpoint
  được giữ giữa các Pod.
- Bridge chỉ đẩy event log bền vững nếu được cấu hình `WANGP_LOG_INGEST_URL` cùng token và `trace_id`/`pod_id` trong `_log_context`. Nếu chưa cấu hình ingest, đừng coi log trong RAM/Pod là audit log bền vững.
- Trạng thái hàng đợi và lease được lưu bên ngoài Pod; artifact được tải về
  project trước khi dừng Pod. Phần GPU trong log theo từng lần gọi chỉ là ước
  tính và không thay thế ledger/RunPod billing. Muốn ghi giá bán API của Bao
  Studio vào job Montage cần nối billing ledger phía Worker; Studio rental và
  Media Generator dùng hai cơ sở tính phí khác nhau.

## Ví dụ đã chạy

Smoke render trực tiếp đã dùng `t2v_sf` (Wan2.1 Text2Video Lightning 14B) trên A40, 832×480, 33 frames, 4 steps. Job hoàn tất và MP4 đã được tải về laptop. Model ID này chỉ là lựa chọn của lần smoke test, không phải default cho mọi brief hay bảo đảm có trên template khác.

## Backlot queue API và schema GHCR

Ứng dụng gọi API Backlot, không gọi API bridge trên địa chỉ Pod tạm thời. Catalog/schema được đóng gói trong `public/data/wangp-static-catalog.json`, trích theo commit WanGP của tác giả và image GHCR/digest ghi ngay trong file. Đây là dữ liệu nguồn phiên bản hóa, không cần Pod hoạt động để khách xem/chọn model hoặc gửi job vào hàng đợi. Pod chỉ được quản lý bởi bộ xử lý hàng đợi khi job cần render. Tất cả route dưới đây yêu cầu Bearer token Bao Studio đã xác thực và hiện giới hạn admin:

- `GET /api/wan2gp/models`: lấy danh sách model, loại đầu vào/đầu ra, họ model và model nền từ dữ liệu WanGP đã đóng gói; có thể lọc bằng `family` và `base_type`. Phản hồi kèm commit tác giả, image GHCR và digest nguồn.
- `GET /api/wan2gp/models/{model_type}/schema`: trả toàn bộ bản ghi schema của đúng model, gồm `defaults`, `definition`, `setting_values`, `resolution_choices`, capabilities và media inputs, cùng thông tin commit/image nguồn. Không cần Pod để đọc schema.
- `POST /api/wan2gp/jobs`: xác thực model/prompt/settings, rồi lưu vào cùng hàng đợi GPU bền vững của Backlot. Gửi `confirm_queue:true` vì job có thể tự chạy và bắt đầu tính phí GPU theo chính sách đã chọn. Thêm `dispatch_now:true` nếu muốn chính request này yêu cầu mở Pod A5000 ngay, không chờ đủ 20 job/24 giờ. Dùng `client_request_id` để retry HTTP idempotent.
- `GET /api/wan2gp/jobs/{job_id}`: xem trạng thái và thông tin job thuộc tài khoản.
- `GET /api/wan2gp/jobs/{job_id}/log`: log riêng của job.
- `GET /api/wan2gp/jobs/{job_id}/output`: tải MP4 sau khi hoàn tất.

Ví dụ gửi job:

```json
{
  "client_request_id": "editor-request-0001",
  "confirm_queue": true,
  "dispatch_now": true,
  "model_type": "ltx2_25_22B_distilled",
  "prompt": "Mô tả cảnh cần tạo",
  "max_wait_seconds": 1800,
  "settings": {}
}
```

Không có `dispatch_now` thì scheduler mở Pod khi đủ 20 job GPU, có job chờ đủ 24 giờ, hoặc admin bấm chạy sớm. Có `dispatch_now:true` thì cùng request lưu job và yêu cầu scheduler mở Pod ngay. RunPod báo giá thật sau khi tạo Pod; Backlot ghi mức đó vào lease và từng job. Sau khi worker khỏe, Backlot hỏi schema/model, gửi đúng một lệnh tới `/v1/generate`, theo job Wan2GP, tải MP4 về kho Backlot rồi trả kết quả. Gọi lại cùng `client_request_id` và cùng nội dung trả lại job cũ; dùng ID đó với nội dung khác nhận HTTP 409.

Kho job/log/output ở Backlot tồn tại độc lập với Pod. Log riêng của mỗi job ghi mốc nhận yêu cầu, fingerprint prompt (không ghi nội dung prompt vào log), model, tham số, yêu cầu/mở Pod, đơn giá GPU, worker health, lần gửi lệnh, ID job Wan2GP, trạng thái/tiến độ theo mốc 10%, tải output, dung lượng, thời lượng và lỗi. Khi admin tắt Pod, log ghi yêu cầu dừng và xác nhận RunPod đã dừng cùng chi phí GPU cuối đã chốt. API không cung cấp tiến độ tải checkpoint/model riêng, nên log đánh dấu giai đoạn Wan2GP xử lý có thể gồm tải/nạp model thay vì bịa tiến độ. Snapshot catalog/schema có thể cũ; model ID và settings cuối cùng vẫn được Wan2GP kiểm tra lúc chạy, do đó lỗi model/schema sẽ chuyển job sang `failed` và có log riêng. Giá GPU phát sinh từ khi Pod được mở, theo lease RunPod; đây là giá vốn GPU, không phải giá API bán của Bao Studio.

## Quan hệ với Montage

Backlot queue API là giao diện ổn định cho ứng dụng. RunPod API chỉ quản lý vòng đời Pod; lệnh media đi từ Backlot tới API bridge Wan2GP trên Pod sau readiness. Backlot lưu trạng thái, log và MP4 bên ngoài Pod. Một lượt render production qua toàn bộ hàng đợi vẫn cần xác minh bằng job thực tế; build/test phần mềm hoặc health check không thay thế bước nghiệm thu MP4 cuối.
