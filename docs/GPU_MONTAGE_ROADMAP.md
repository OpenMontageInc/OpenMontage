# Lộ trình đưa Wan2GP GPU vào pipeline Montage

Ngày lập: 26/10/2026  
Trạng thái: kế hoạch triển khai; GPU mode dành cho khách vẫn tắt. Tài liệu này chia việc còn lại thành các chặng có tiêu chí nghiệm thu, không khẳng định tính năng đã được triển khai.

## Mục tiêu sản phẩm

Khách làm việc trong **tab Montage hiện có** và chọn một pipeline Montage hiện có. Khách chọn `GPU cloud`, bấm **Bắt đầu GPU** và xác nhận đơn giá/trần chi; backend bắt đầu thuê Pod. Ngay lúc đó, giao diện pipeline và OpenChatCut hiện để khách chọn pipeline, nhập/tải dữ liệu, tự điền hoặc nhờ AI chuẩn bị từng bước trong khi backend khởi tạo runtime và kiểm tra/tải cache model song song. Khi khách bấm Render, Montage gửi các stage đã duyệt theo đúng thứ tự pipeline tới GPU/Wan2GP và tool dựng tương ứng. Kết quả cuối đi vào chính project/thư viện Montage để xem, chỉnh sửa trong OpenChatCut, tải xuống hoặc tiếp tục hậu kỳ. RunPod API chỉ quản lý lease, Pod và volume; khách không cần mở RunPod/Wan2GP.

Khách có thể dùng giao diện pipeline theo bước hoặc nhập yêu cầu sửa như OpenChatCut. Lệnh chat phải được biến thành thay đổi timeline/artifact để xem trước; không được tự áp dụng thay đổi làm mất dữ liệu trước khi khách duyệt.

### Phiên thuê GPU tương tác (luồng sản phẩm mục tiêu)

GPU cloud trong Montage là **phiên làm việc thuê theo thời gian**. Khách nhấn **Bắt đầu GPU** sau khi xem đơn giá, cách tính thời gian, mức chi tối đa và xác nhận; hành động đó yêu cầu cấp một Pod riêng cho phiên. Montage lập tức hiện form pipeline hiện có và OpenChatCut, đồng thời UI hiện `Đang cấp máy` và backend khởi tạo runtime/cache. Đồng hồ **thời gian GPU được tính phí** bắt đầu đúng theo mốc lease mà RunPod báo đã bắt đầu tính phí. Không cộng thời gian chờ cấp máy vào thời gian GPU nếu nhà cung cấp chưa tính phí; nếu RunPod tính từ thời điểm khác, phải công khai mốc đó trước khi khách xác nhận. Luôn hiện thời gian đã tính, ước tính chi phí, trần chi và nút **Dừng GPU**; dừng/đối soát lease khi khách kết thúc, chạm trần hoặc hết thời hạn.

Khách vẫn ở tab **Montage** từ lúc bắt đầu phiên: chọn bất kỳ pipeline đang có, nhập/tải dữ liệu và xem vùng biên tập **OpenChatCut** tích hợp. Trong từng bước, khách tự điền hoặc yêu cầu AI chuẩn bị nội dung theo mẫu, rồi sửa/duyệt tại checkpoint trước khi sang bước kế tiếp. Khi worker sẵn sàng, OpenChatCut hỗ trợ preview/timeline, lệnh sửa ngôn ngữ tự nhiên, patch/diff, undo/redo và duyệt trước khi áp dụng. Qwen chỉ làm **trợ lý điều khiển/chỉnh sửa** nếu profile đã được ghim và kiểm chứng: hiểu lệnh, đề xuất thao tác có cấu trúc trên timeline và gọi tool được cho phép; không nhận shell tùy ý, không tự bỏ checkpoint duyệt. Backend Montage vẫn là nguồn chuẩn về quyền, trạng thái, lưu file và chi phí. Model tạo ảnh/video/âm thanh là các model media riêng theo pipeline profile; không nhầm Qwen LLM với Qwen Image.

Phiên tương tác cho phép GPU giữ nóng giữa các thao tác khách đang biên tập, nên **thời gian rảnh trong phiên cũng có thể bị tính phí** nếu Pod còn được thuê. Trước nút bắt đầu phải nói rõ điều này và cách dừng. Sau khi dừng, phiên GPU kết thúc; project, timeline, input và output đã lưu bền vẫn mở được trong Montage, nhưng thao tác cần Qwen/GPU phải bắt đầu một phiên mới. RunPod/Wan2GP UI không hiện cho khách.

## Đã chứng minh

- Đã tạo một Pod A40 từ bản sao template Wan2GP, gắn Global Volume vào đường dẫn cache/checkpoint.
- Đã gọi trực tiếp Wan2GP API để lấy model catalog/schema, gửi generation job, đọc trạng thái và lấy file output.
- Một job `t2v_sf` (Wan2.1 Text2Video Lightning 14B), 832×480, 33 frame, 4 bước đã hoàn tất; MP4 smoke test đã tải về laptop.
- Cách gọi endpoint, xác thực, theo dõi/hủy job, tải output và giới hạn lưu trữ được ghi trong [`WAN2GP_API_USAGE.md`](WAN2GP_API_USAGE.md).

Đây chỉ chứng minh đường kết nối Wan2GP trên Pod hoạt động. Nó chưa chứng minh pipeline Montage dùng GPU, chưa benchmark chất lượng/chi phí cho khách và chưa chứng minh job/log/output được khôi phục sau khi Pod restart.

## Các chặng triển khai

### 1. Chốt hợp đồng giữa Montage và Wan2GP

- Đọc model choices và schema trực tiếp từ Pod; ánh xạ model/capability vào các bước pipeline, không hardcode một model thử nghiệm làm mặc định.
- Chốt schema request theo phiên bản: `pipeline_id`, stage, model/profile, prompt đã duyệt, media artifact keys, output settings, owner, idempotency key, cost cap và trace ID.
- Chốt bảng ánh xạ dữ liệu Montage sang Wan2GP, gồm khác biệt setting theo từng model, media input, lỗi validation, tình trạng model chưa sẵn sàng và các HTTP error.
- Giữ các lệnh UI/chat bên ngoài GPU ở dạng đề xuất có cấu trúc; chỉ dispatch generation sau checkpoint/consent tương ứng.

**Nghiệm thu:** contract có schema/version và ví dụ kiểm tra được; một model không hỗ trợ tham số sẽ bị từ chối có giải thích trước khi thuê GPU.

### 2. Xây adapter Wan2GP phía server

- Tạo adapter trong backend Montage để gọi `/health`, `/model-choices`, `/model-schema/{model_type}`, `/generate`, `/jobs/{job_id}`, `/jobs/{job_id}/cancel` và `/jobs/{job_id}/output/{index}`.
- Chỉ server giữ `WANGP_API_TOKEN`; frontend không nhận token, RunPod API key hay URL/ID hạ tầng.
- Chuẩn hóa timeout, response, lỗi xác thực/sẵn sàng/đang bận, retry an toàn và tải file streaming.
- Hỗ trợ các model được catalog trả về mà pipeline hỗ trợ; phân biệt model video, image, audio và capability chuyên biệt. Không tuyên bố model bên ngoài cài đặt Wan2GP hiện tại là khả dụng.

**Nghiệm thu:** adapter gọi được tất cả endpoint dùng trong flow; kiểm tra header/token không xuất hiện ở browser bundle, log hay response khách hàng; generation không bị gửi lặp khi retry request.

### 3. Lưu bền vững job, checkpoint và artifact

- Lưu state machine job/attempt, stage hiện hành, duyệt, heartbeat, tiến độ, lỗi, model/profile/template revision và ledger chi phí vào kho bền vững của Montage.
- Không lấy in-memory registry của bridge Wan2GP làm nguồn dữ liệu chuẩn: registry hiện mất khi restart Pod.
- Lưu input/output bằng storage key thuộc owner/job; dùng Global Volume chỉ cho model/checkpoint/runtime cache đã xác minh.
- Gửi log event có trace ID nhưng che token và dữ liệu nhạy cảm; định nghĩa thời hạn giữ/xóa input, output, intermediate và log.
- Khi worker hoặc Pod mất, khôi phục từ checkpoint/artifact đã xác minh; không tự render lại job trả phí nếu chưa biết attempt trước có hoàn tất hay chưa.

**Nghiệm thu:** restart Backlot/worker không làm mất job state; chủ khác không thể đọc output; xóa job không đụng tới model cache dùng chung.

### 4. Tạo worker và điều khiển RunPod an toàn

- Worker nhận job đã được cấp quyền từ queue; dùng RunPod API để tạo Pod từ template đã ghim, gắn Global Volume, mở đúng port, đợi health/model readiness, thực thi rồi tải artifact ra storage bền vững.
- Một Pod chỉ nhận một generation nặng tại một thời điểm cho đến khi có scheduler/benchmark chứng minh chạy song song an toàn.
- Gắn lease/heartbeat và cleanup ở mọi kết quả: thành công, lỗi, hủy, timeout, mất kết nối. Không terminate Pod trước khi output được xác nhận đã lưu bền.
- Tách cấu hình template Montage khỏi template Studio thuê thủ công; không để thay đổi worker tự sửa hành vi Studio.

**Nghiệm thu:** job thử nghiệm tạo Pod, xác thực API, nhận trạng thái, tải và xác minh output, sau đó dừng Pod; mọi nhánh lỗi/hủy đều giải phóng worker và không xóa volume.

### 5. Nối vào giao diện tab Montage và OpenChatCut

- Ở màn hình tạo pipeline, cho phép khách chọn: AI hỗ trợ từng bước, tự điền từng bước, hoặc AI chuẩn bị toàn bộ nội dung rồi dừng ở checkpoint duyệt.
- Mỗi bước có mẫu trường và tùy chọn **Tự điền / AI chuẩn bị**, cùng xem trước, sửa, duyệt; chỉ đi tiếp sau quyết định cần thiết của khách.
- Thẻ `GPU cloud` có nút **Bắt đầu GPU** và bước xác nhận giá/trần chi trước khi tạo lease. Không đợi khách bấm Render mới âm thầm thuê máy.
- Sau khi bắt đầu lease, hiện form pipeline và OpenChatCut ngay trong cùng tab, song song trạng thái cấp máy/model cache; cho khách chuẩn bị nội dung trong lúc khởi tạo.
- Trước Render, cho xem model/profile phù hợp, độ phân giải/thời lượng ước tính, tình trạng model/cold start và chi phí tối đa của job; chỉ gửi generation khi các đầu vào/checkpoint bắt buộc đã được duyệt.
- Tab Montage hiển thị trạng thái cấp máy, tải model, từng stage generation, hậu kỳ, QA và lưu file; có hủy job/dừng phiên, tiếp tục, thử lại có giới hạn và mở/tải kết quả.
- Khung lệnh kiểu OpenChatCut nhận yêu cầu tự nhiên, tạo patch timeline có preview/diff, cho undo/redo và bắt buộc duyệt trước thao tác áp dụng/render.
- Luồng phiên tương tác nói trên là UX GPU chính. Đây không phải hàng đợi `managed_queue`; không được âm thầm tự kết thúc hoặc tiếp tục tính phí sau khi dừng.
- Qwen controller phải là model ngôn ngữ Qwen đã chốt model ID/revision/license/runtime và benchmark. Không dùng `Qwen Image 2.1` làm trợ lý chat; đó là model ảnh, không phải LLM controller.

**Nghiệm thu:** toàn bộ flow bắt đầu/kết thúc trong tab Montage; job và file xuất hiện trong thư viện Montage/OpenChatCut; không cần khách mở RunPod/Wan2GP UI.

### 6. Phí, hạn mức và bảo vệ dữ liệu

- Đọc giá thuê và phí storage từ cấu hình quản trị viên phía server; hiển thị riêng phí Pod, Global Volume, storage artifact và API ngoài (nếu có).
- Thực thi trần chi phí, giới hạn thời lượng/độ phân giải/frame/số lần thử lại, quota theo owner và chính sách thu hồi Pod ở backend; không tin con số do browser gửi.
- Hiển thị chi phí ước tính và khách xác nhận trước khi tạo lease/job trả phí; đối soát chi phí thực sau khi dừng Pod.
- Cô lập file job theo owner; kiểm tra kích thước/định dạng media, quyền truy cập, chống đường dẫn traversal và xóa theo chính sách.

**Nghiệm thu:** preflight từ chối request vượt hạn mức trước khi thuê máy; cancel không để chạy thêm stage; chi phí thực và ước tính truy vấn được theo job.

### 7. Kiểm thử staging, benchmark rồi mới mở production

- Kiểm tra contract/schema, quyền owner, idempotency, queue, restart recovery, hủy, tải file lớn, storage ACL, secret redaction và cleanup.
- Benchmark ít nhất một profile nhanh và một profile chất lượng trên các brief đại diện; ghi thời gian cold start, tải model, GPU hoạt động, VRAM, generation, hậu kỳ, QA và chi phí.
- Đánh giá video bằng phát lại và QA: codec/container, độ phân giải/fps/thời lượng, khung đen/đứng hình, audio/subtitle sync, prompt adherence.
- Bật thử bằng feature flag cho tài khoản nội bộ; theo dõi lỗi/chi phí; chỉ mở khách hàng khi mọi cổng readiness và rollback đã qua.
- Deploy Firebase Hosting và Backlot là hai đích riêng. Trước bất kỳ deploy nào phải xử lý trạng thái Git đang có nhiều thay đổi ngoài phạm vi, tuân theo runbook, triển khai staging/production được chỉ định và xác minh đúng revision/service sau deploy. Không coi push là bằng chứng đã live.

**Nghiệm thu production:** khách hoàn tất pipeline Montage dùng GPU từ brief tới video nằm trong thư viện, duyệt được từng bước theo lựa chọn, thấy tiến độ/chi phí, hủy được job, không lộ secret/dữ liệu chéo owner và có thể khôi phục sau restart.

## Thứ tự ưu tiên thực hiện

Thứ tự công việc chi tiết và tiêu chí hoàn tất nằm trong mục **“Các bước mình sẽ làm theo để hoàn thành”** của `GPU_MODE_IMPLEMENTATION_PLAN.md`. Roadmap này là tài liệu kỹ thuật bổ trợ. Bản đầu tiên chỉ làm **phiên GPU tương tác trong Montage**; direct-render và managed queue để sau.

Tóm tắt thứ tự: (1) bảo toàn/đối chiếu mã nguồn, (2) chốt profile pipeline/model/tool/skill, (3) API phiên và preflight, (4) bootstrap Pod + Global Volume, (5) worker chạy pipeline và Wan2GP, (6) UI Montage/OpenChatCut, (7) Render + theo dõi/dừng/trả MP4, (8) test staging end-to-end, (9) deploy có kiểm soát và xác minh live.

Không bắt đầu bằng cách tải toàn bộ thư viện model: trước hết lấy catalog thật, chọn profile cần cho pipeline, ước lượng dung lượng/phí lưu và chỉ bootstrap model đã duyệt. Không khởi chạy Pod có tính phí cho benchmark tiếp theo nếu chưa có trần chi phí cụ thể được người dùng xác nhận.

## Tệp liên quan

- Ma trận pipeline/model/tool/skill/compute và mặc định thử nghiệm: [`GPU_PIPELINE_MODEL_SKILL_MATRIX.md`](GPU_PIPELINE_MODEL_SKILL_MATRIX.md)
- API Wan2GP và cách gọi: [`WAN2GP_API_USAGE.md`](WAN2GP_API_USAGE.md)
- Hợp đồng dữ liệu/quyền/lưu trữ GPU: [`GPU_JOB_CONTRACT.md`](GPU_JOB_CONTRACT.md)
- Kiến trúc và các cổng readiness: [`GPU_MODE_IMPLEMENTATION_PLAN.md`](GPU_MODE_IMPLEMENTATION_PLAN.md)
- Hướng dẫn volume/runtime: [`GPU_ARCHITECTURE_AND_STORAGE_GUIDE.md`](GPU_ARCHITECTURE_AND_STORAGE_GUIDE.md)
