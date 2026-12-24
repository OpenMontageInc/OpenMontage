# Kế hoạch triển khai chế độ GPU cho Montage

## Trạng thái tiếp tục — 28/10/2026

- Dedicated worker image được build qua GitHub Actions, không thay tag Studio. Các commit đã push trên `codex/montage-gpu-smoke-image-20261027`: `4085ac4` (image/worker bootstrap), `c23de5d` (dọn dung lượng runner) và `0599e0f` (tương thích gói ALSA Debian mới).
- Workflow trước đó `40547286007` đã qua bước lấy base image nhưng lỗi vì `libasound2` không còn package candidate. Dockerfile đã đổi sang `libasound2t64`.
- Workflow build/push mới `40548565569` đang chạy tại thời điểm cập nhật; chưa có xác nhận image/tag được publish. Không cập nhật RunPod template hoặc tạo Pod trước khi build thành công và preflight chi phí/credential.
- Đối chiếu OpenAPI REST RunPod hiện hành: `POST /v1/pods` nhận `templateId`, `gpuTypeIds`, `containerDiskInGb`, `volumeInGb` và `networkVolumeId`. Request pilot phải ghim `gpuTypeIds: ["NVIDIA RTX A5000"]`, `containerDiskInGb: 200`, `volumeInGb: 0`, và tuyệt đối không gửi `networkVolumeId`; chỉ dùng template ID đã kiểm tra đúng image/ports/entrypoint. Đây là cấu hình lưu tạm, không có dữ liệu tồn tại qua Pod restart.
- Vẫn chỉ có endpoint Remotion composition, chưa có manifest stage runner, GPU session/Pod lifecycle/ledger, lưu MP4 bền vững vào Montage, hay video E2E. GPU UI/API tiếp tục fail-closed.

## Cập nhật mục tiêu và phạm vi chạy hiện tại — 27/10/2026

**Điều chỉnh mới nhất:** user không muốn dùng Global Volume nữa. Bản pilot dùng template Docker worker riêng, GPU NVIDIA A5000 và container disk tạm 200 GB, không gắn Global/Network Volume. Các mô tả Global Volume/A40 dưới các mục “tiến độ cũ”, “kiến trúc dài hạn” và ma trận lịch sử chỉ là ghi chép lịch sử, không phải yêu cầu chạy hiện tại.

Chỉ dẫn mới nhất thay thế cấu hình pilot Global Volume/A40 ghi ở các ghi chú lịch sử phía dưới:

- Dùng **template Docker worker Montage riêng**, kế thừa image Studio nhưng có tag riêng; không sửa/ghi đè template hoặc tag Studio.
- Thuê **NVIDIA A5000**, cấu hình **200 GB container disk tạm**, **không gắn Global Volume hay Network Volume**.
- Luồng kiểm chứng là: build/publish image worker → cập nhật template riêng → preflight giá và A5000 → tạo Pod trong hạn mức tổng đã duyệt **$3** → chạy pipeline Montage từ manifest (không tính smoke encode hay gọi Wan2GP trực tiếp) → lưu MP4 vào project Montage bền vững → xác minh phát được trong Montage/OpenChatCut → dừng Pod.
- Pod disk chỉ là scratch. Worker phải tải các model/runtime cần thiết vào disk tạm, không giả định cache còn lại sau khi Pod bị xóa; MP4/artifact phải được chuyển ra ngoài trước khi dừng.
- Nếu A5000 không khả dụng hoặc không thể bảo đảm trần $3, không tự chọn GPU khác và không thuê máy; tiếp tục hoàn thiện phần build/integration không tính phí.
- Các ghi chú phía dưới có thể nhắc Global Volume/A40 vì lịch sử trước đó. Chúng không còn là tiêu chí triển khai cho pilot này.

**Trạng thái tại thời điểm cập nhật:** repo đang ở nhánh `codex/montage-gpu-smoke-image-20261027`; worker có endpoint Remotion cho composition đã đăng ký, nhưng chưa chạy manifest pipeline stage-by-stage. Chưa cấu hình template 200 GB mới, chưa chạy Pod theo cấu hình này và chưa có MP4 được tạo qua pipeline Montage. Vì RunPod credential cũ bị lộ trong scratch script, không dùng lại credential đó để gọi API.

**Tiến độ tiếp tục sau khi đổi mục tiêu không-volume:** readiness và test đã chuyển sang image riêng `montage-gpu-pipeline`, container disk tạm 200 GB, không volume; helper `video_compose` đã được kiểm tra để stream bundle HTTPS và MP4, đồng thời từ chối URL không an toàn, output type sai, symlink và bundle vượt giới hạn. Worker hiện có API render composition Remotion, chưa phải stage runner của pipeline. Cập nhật UI/API đã loại thông báo A40 cũ và nêu đúng mục tiêu A5000/200 GB cùng các phần chưa hoạt động. Kiểm thử được chạy lại cho readiness/profile/Backlot: 25 test qua; các lượt trước remote render transport 7 test và worker API 8 test qua. Docker Desktop Linux daemon trên laptop hiện không chạy nên chưa build image local; GitHub Actions gần nhất tìm thấy là run cũ trên `master`, không chứng minh image ở branch hiện tại đã build. Chưa có RunPod key mới được xác minh, template A5000 chưa được kiểm tra, Backlot chưa cấp Pod/ghi output bền vững và chưa có video E2E. GPU vẫn fail-closed.

## Mục tiêu

Thêm **một luồng GPU tương tác ngay trong tab Montage hiện có** trên `ai.baobaooo.com`. Khách bắt đầu phiên GPU trước, tiếp tục chuẩn bị video ngay trong lúc máy khởi tạo, rồi bấm Render để backend chạy **pipeline Montage mà khách đã chọn** theo đúng thứ tự và các chốt duyệt. Kết quả cuối được lưu vào project Montage và mở lại được trong OpenChatCut.

Luồng chính không tạo một pipeline GPU mới và không đưa khách sang giao diện RunPod/Wan2GP. Nó dùng các pipeline hiện có (Animation, Animated Explainer, Avatar Spokesperson, Character Animation, Cinematic, Clip Factory, Documentary Montage, Hybrid, Localization & Dub, Podcast Repurpose, Screen Demo, Talking Head, Topic B-roll Explainer); mỗi pipeline giữ form, stage, mẫu nhập liệu và quy tắc duyệt riêng. GPU chỉ là nơi chạy các stage media tương thích.

Render trực tiếp một lần và hàng đợi GPU tự quản là các hướng mở rộng riêng về sau; không thay thế luồng bắt đầu phiên GPU tương tác ở dưới.

Quy ước về an toàn, cô lập tenant, kiểm tra trước khi chạy, tính phí và khôi phục được mô tả trong [GPU_JOB_CONTRACT.md](GPU_JOB_CONTRACT.md). Chế độ GPU phải tiếp tục bị tắt cho đến khi các cấu hình máy chủ bắt buộc và bước kiểm tra sẵn sàng trực tiếp đều đạt.

## Luồng sản phẩm GPU đã chốt

Đây là luồng khách hàng mong muốn trên **cùng tab Montage của `ai.baobaooo.com`**. Đây là yêu cầu sản phẩm để triển khai, **chưa phải mô tả tính năng hiện đang hoạt động**.

1. **Chọn GPU và bắt đầu phiên:** trong tab Montage, khách chọn thẻ `GPU cloud` rồi bấm **Bắt đầu GPU**. Trước khi bắt đầu, hiển thị loại GPU, đơn giá, thời điểm bắt đầu tính tiền, phí lưu trữ/khởi tạo nếu có, giới hạn chi phí và nút dừng. Chỉ sau khi khách xác nhận, backend mới thuê/khởi động Pod RunPod bằng template Docker worker riêng. Cấu hình thử nghiệm đã chốt: **A5000, 200 GB container disk tạm thời, không gắn Global Volume**. Không mở RunPod/Wan2GP cho khách thao tác.
2. **Hiện giao diện Montage ngay, chuẩn bị máy song song:** ngay sau khi bắt đầu, giữ khách trong cùng tab Montage và hiện form tạo video cùng timeline/workspace OpenChatCut; không bắt khách chờ Pod rồi mới thấy form. Trong lúc khách làm việc, backend khởi động image/runtime và tải/cache các thành phần cần thiết vào disk tạm của Pod. UI báo trạng thái máy, model/cache và phần nào chưa sẵn sàng. Chỉ các model cần cho pipeline đã chọn mới được chuẩn bị; không nạp tất cả model vào RAM/VRAM cùng lúc. Vì không gắn volume, model/cache có thể phải tải lại ở phiên sau; output phải được chuyển ra project Montage trước khi Pod dừng.
3. **Chọn pipeline và chuẩn bị từng bước:** dropdown dùng đúng danh sách pipeline Montage hiện có. Mỗi pipeline hiển thị các bước, mẫu/gợi ý nhập liệu và chốt duyệt riêng. Ở từng bước khách chọn tự điền hoặc yêu cầu AI soạn nội dung theo mẫu, sửa/duyệt rồi mới chuyển bước theo cấu hình pipeline. Tệp tải lên, brief, storyboard, quyết định duyệt và timeline được gắn vào project/job của khách; OpenChatCut dùng để xem/chỉnh timeline trong chính luồng này.
4. **Bấm Render để chạy đúng pipeline:** backend tạo job ràng buộc với owner, project, pipeline ID/phiên bản, dữ liệu đã duyệt, profile GPU và giới hạn chi phí. Scheduler đọc manifest pipeline và chạy tuần tự từng stage theo đúng thứ tự; model/tool tương ứng chỉ được nối vào GPU ở stage cần dùng. AI/tự điền quyết định cách chuẩn bị nội dung, không bỏ qua stage hoặc checkpoint duyệt. Chỉ gọi Wan2GP ở stage tạo media phù hợp sau khi đầu vào đã được duyệt. Không gửi lệnh shell tự do từ UI.
5. **Theo dõi, chỉnh sửa và trả video:** Montage hiển thị stage hiện tại, tiến độ, lỗi và thao tác dừng/hủy job. Các stage dựng/chỉnh timeline dùng OpenChatCut và tool trong profile đã duyệt (ví dụ FFmpeg/Remotion/HyperFrames). Backend lưu artifact vào project của khách, chạy QA, rồi trả MP4 cuối vào project/library Montage để xem/tải xuống, mở lại bằng OpenChatCut hoặc đi tiếp sang Publish.
6. **Tính tiền và dừng phiên:** đồng hồ phiên bắt đầu theo thời điểm RunPod thực sự bắt đầu tính lease, không đợi tới lúc Render. Montage hiển thị thời gian và ước tính chi phí tăng dần cùng nút **Dừng GPU**. Khi dừng, backend phải xác nhận artifact/output đã được chuyển vào project Montage bền vững rồi mới chấm dứt Pod và đối soát chi phí. Disk 200 GB là tạm thời; không hứa giữ cache/model sau khi xóa Pod.

**Thứ tự ưu tiên sản phẩm:** triển khai luồng phiên GPU tương tác ngay trong tab Montage như trên. Không tự thuê GPU ngầm khi khách bấm Render và không chuyển khách sang hàng đợi. Các kiểu render trực tiếp một lần/hàng đợi chỉ xem xét sau, như lựa chọn tách biệt.

## Các bước mình sẽ làm theo để hoàn thành

Đây là thứ tự triển khai thực tế từ trạng thái hiện tại đến lúc có thể tạo và nhận video qua pipeline Montage. **Hiện mới hoàn thành phần khảo sát, thiết kế, tài liệu hóa, smoke test Wan2GP trực tiếp và chuẩn bị thử nghiệm RunPod; các bước tích hợp bên dưới vẫn còn phải làm.** Mỗi chặng phải đạt tiêu chí của nó trước khi bật chặng kế tiếp.

1. **Chốt nguồn mã và bảo toàn thay đổi hiện có.** Đọc hướng dẫn workspace/deploy, so sánh laptop với VPS/GitHub, xác định chính xác các sửa đổi GPU cần giữ và các sửa đổi khác không liên quan. Không reset, dọn workspace, ghi đè dữ liệu runtime hoặc stage toàn bộ. *Hoàn tất khi có danh sách file/phần cần đưa vào bản triển khai và working tree không bị mất thay đổi.*
2. **Chốt profile chạy cho các pipeline Montage hiện có.** Dùng ma trận pipeline/model/tool/skill đã lập; với từng pipeline, ghi rõ stage, đầu vào/đầu ra, AI hay tự điền, model/tool/skill, GPU hay CPU, thứ tự nạp/giải phóng model và giới hạn A5000. Đối chiếu ID/schema model Wan2GP thật; đánh dấu rõ lựa chọn chưa benchmark là chưa khả dụng, không tự fallback. *Hoàn tất khi manifest/profile có phiên bản và preflight đọc được.*
3. **Làm API phiên GPU và kiểm tra sẵn sàng.** Server kiểm tra RunPod API, template Docker worker riêng, A5000 hiện có/giá, ổ tạm 200 GB, cổng worker, hạn mức tổng $3 và các model/tool cần cho pipeline. Không yêu cầu Global/Network Volume và không gọi endpoint tạo Pod trước khi preflight đạt. Tạo API bắt đầu phiên, trạng thái/heartbeat, estimate, dừng phiên và xác nhận lease thực; không trả secret RunPod xuống browser. *Hoàn tất khi cấu hình thiếu, GPU không khả dụng, giá vượt trần hoặc template không tương thích đều bị chặn trước khi phát sinh lease.*
4. **Làm bootstrap Pod tạm, không gắn volume.** Dùng template Docker worker Montage riêng đã xác minh; cấu hình NVIDIA A5000, container disk tạm 200 GB, không mount Global/Network Volume. Khởi tạo runtime và health check; chỉ tải model/runtime cần cho pipeline được chọn vào disk tạm trong lúc UI cho khách chuẩn bị nội dung, kiểm tra dung lượng/checksum/phiên bản và dọn cache an toàn khi hết phiên. Chuyển output về project Montage bền vững trước khi thu hồi Pod; chấp nhận model/cache phải tải lại ở phiên sau. *Hoàn tất khi Pod mới chạy đúng cấu hình, worker sẵn sàng không cần volume, và output vẫn tồn tại sau khi Pod dừng.*
5. **Làm worker chạy stage của pipeline.** Worker nhận manifest/job có owner, xác thực đầu vào và duyệt, chạy tuần tự stage đã chọn; gọi Wan2GP API ở stage tạo media, dùng công cụ dựng/âm thanh phù hợp cho stage còn lại, quản lý VRAM bằng cách nạp và giải phóng model theo lượt. Lưu checkpoint, log đã che secret, trạng thái, artifact và chi phí bền vững. *Hoàn tất khi một stage có thể chạy/lỗi/hủy/tiếp tục mà không tạo job trả phí trùng hoặc mất output đã lưu.*
6. **Nối giao diện GPU ngay trong tab Montage.** Nút `Bắt đầu GPU` hiển thị giá, điểm bắt đầu tính tiền, trần chi và xác nhận; sau khi bắt đầu thì hiện ngay form của pipeline Montage đang có cùng OpenChatCut trong khi backend cấp máy/cache. Cho chọn pipeline, tự điền hoặc nhờ AI chuẩn bị từng bước theo mẫu/checkpoint, xem và duyệt. *Hoàn tất khi khách không cần rời Montage hoặc mở RunPod/Wan2GP.*
7. **Nối Render, tiến độ, dừng và trả kết quả.** Nút Render gửi đúng pipeline/profile và dữ liệu đã duyệt; UI theo dõi stage, thời gian/chi phí, lỗi và hủy job. Sau QA, MP4 được lưu vào đúng project/library Montage, mở lại trong OpenChatCut, tải xuống và đi tiếp Publish. Nút `Dừng GPU` dừng lease, đối soát tiền và giữ project/cache theo chính sách. *Hoàn tất khi mọi trạng thái và kết quả hiển thị nhất quán sau khi tải lại trang hoặc restart worker.*
8. **Kiểm thử staging từ đầu đến cuối trên một pipeline thật.** Dùng giới hạn chi phí được xác nhận; kiểm tra start → chuẩn bị song song → điền/duyệt pipeline → Render → từng stage → QA → MP4 xuất hiện trong Montage/OpenChatCut → dừng Pod. Kiểm tra thêm lỗi thiếu model, timeout, hủy, restart, phân quyền tenant, không lộ secret và tổng chi phí. *Chỉ đạt khi có video phát được được tạo qua pipeline Montage (không tính smoke test gọi Wan2GP trực tiếp).* 
9. **Triển khai production có kiểm soát và xác minh live.** Chỉ chuyển đúng các file đã rà soát, giữ nguyên runtime/dữ liệu VPS, triển khai theo hướng dẫn dự án, theo dõi dịch vụ/health/log và chạy một job production giới hạn trước khi mở tính năng. Giữ GPU sau feature flag cho tới khi tiêu chí staging đạt; nếu deploy hoặc kiểm tra lỗi thì tắt flag/khôi phục bản ứng dụng an toàn mà không xóa volume hay project. *Hoàn tất khi giao diện live tạo video qua pipeline và video xuất hiện trong project Montage.*

**Trạng thái triển khai (ghi nhận trước đây; xem mục cập nhật mới nhất bên dưới để biết trạng thái hiện hành):** laptop và VPS đều có nhiều thay đổi dở dang; không được giả định checkout VPS sạch hoặc được phép deploy. File `.env.production` ở local là dữ liệu bí mật, tuyệt đối không đưa vào commit/deploy.

**Cập nhật tiếp tục ngày 27/10/2026:** đã thêm `backlot/gpu_profiles.py` làm profile manifest-driven có phiên bản `montage-gpu-profile-v1` cho 13 pipeline khách hàng; profile giữ nguyên thứ tự stage, skill, artifact, tool và cổng duyệt từ YAML, loại `framework-smoke`. Tài nguyên GPU chỉ được gợi ý ở stage có tool tạo media phù hợp; các tool khác tiếp tục CPU. Đã gắn ứng viên modality rõ ràng từ ma trận: video LTX‑2.0 Dev, ảnh Z‑Image Base 6B, tiếng Việt VieNeu‑TTS v3 Turbo, nhạc ACE‑Step 3.5B; tất cả đánh dấu `verified=false`, chưa cho phép chạy trước khi có model ID/schema trực tiếp, giấy phép và benchmark. Đã thêm API đọc-only `/api/gpu/profiles` và `/api/gpu/profiles/{pipeline}`; cần đăng nhập, không tạo Pod, không nhận/trả RunPod secret. Tiếp đó thêm `backlot/runpod_readiness.py` và admin-only `/api/gpu/readiness`: kiểm tra chỉ đọc template riêng/A5000/200 GB disk, xác nhận không có volume mount, che ID/secret khỏi phản hồi và luôn giữ provisioning tắt cho tới khi worker được xác minh. API RunPod của tài khoản hiện trả về Global Volume `formal_aqua_egret` (`cmvnhdywd000007jz9moggfsa`), template `Baobaooo Studio GHCR` (`8w8b6yxll1`) dùng đúng image, mount `/workspace`, cổng Wan2GP `7862/http`; Pod thử nghiệm `ndybpk2ia88gg8` đang `EXITED`, không thấy gắn volume. Đây chỉ là kiểm kê provider, chưa xác minh nội dung/cache volume hoặc khởi động worker. Đã thêm test cho profile, auth, quyền admin, template/volume match/mismatch, lỗi API và đảm bảo estimate/create vẫn chặn GPU. **73 test liên quan đã qua**. Toàn bộ `tests/backlot/test_server.py` chưa được xác nhận trên Windows: suite hiện có bài test cũ yêu cầu Linux `/usr/bin/getent` và auth fixture VPS, nên các lỗi môi trường đó không được tính là regression của phần mới.

**Tiến độ tại thời điểm ghi chú cũ:** bước 1 hoàn tất; bước 2 và 3 một phần; bước 4–9 chưa hoàn tất. Xem cập nhật mới nhất bên dưới vì thông tin commit/checkout trong các ghi chú lịch sử có thể đã thay đổi.

**Việc kế tiếp:** nối preflight vào cấu hình server-only và kiểm tra template/A5000/disk tạm qua endpoint admin; sau đó thiết kế ledger/hạn mức và lifecycle API idempotent, nhưng chưa gọi thao tác tạo Pod nếu chưa có xác nhận ngân sách hiện hành. Song song xác minh catalog/schema Wan2GP trực tiếp và license/model theo từng modality. Không mở `/api/create` GPU hoặc bật UI chỉ dựa trên profile tĩnh.

**Ghi chú lịch sử ngày 27/10/2026 — kiểm tra đường gắn Global Volume qua API:** ở thời điểm đó, OpenAPI RunPod được đối chiếu và chưa cho thấy trường gắn Global Volume qua REST, nên luồng cũ đã chặn tạo Pod phụ thuộc volume. Đây không còn là ràng buộc của pilot hiện tại: người dùng đã chọn không dùng Global Volume. Không truyền bất kỳ volume ID nào; dùng 200 GB container disk tạm và tải lại cache khi cần.

**Vì sao chưa bật GPU:** Pod chỉ là máy thuê tính theo giờ, không tự biến thành pipeline Montage. Các route GPU vẫn phải được nối tới worker chạy manifest/stage, trả MP4 bền vững và kiểm soát trần $3. Pilot hiện không phụ thuộc Global Volume: blocker còn lại là hoàn thiện tích hợp worker/lifecycle, xác minh template riêng với A5000 + disk tạm 200 GB, chuyển artifact ra ngoài Pod, UI và kiểm thử.

## Trạng thái đã xác minh

### Tiến độ đối chiếu ngày 27/10/2026 — bản ghi lịch sử trước khi chuyển sang không-volume

| Hạng mục | Đã làm được | Còn thiếu để coi là hoàn tất |
|---|---|---|
| Luồng giao diện mong muốn | Đã ghi rõ flow: Bắt đầu GPU → khởi tạo/cache song song → hiện pipeline Montage + OpenChatCut → Render theo manifest → QA và đưa MP4 vào board → Dừng GPU/đối soát. | Đây hiện là đặc tả trong plan; UI/session, API và backend chưa được triển khai. |
| Giữ pipeline Montage | Đã xác định rõ GPU là chế độ thực thi cho pipeline đang chọn; không thay các stage hay tạo pipeline nội dung “GPU”. Ma trận model/skill cho các pipeline hiện có đã được soạn. | Chưa có execution profile được code đọc và áp dụng khi chạy job; chưa có bộ kiểm tra preflight theo từng stage/profile. |
| RunPod và Wan2GP | RunPod API đã được dùng để tạo Pod A40 thử nghiệm; bridge Wan2GP đã có lần gọi tạo video trực tiếp được ghi trong `WAN2GP_API_USAGE.md`. Pod thử nghiệm hiện đã dừng để không tiếp tục tính giờ. | Lần render trực tiếp không đi qua pipeline Montage. Chưa xác minh lại volume/model trên Pod hiện tại, chưa có lifecycle cấp/dừng Pod gắn với job và chưa có hạch toán chi phí Montage. |
| Global/Network Volume | Không dùng trong pilot hiện tại theo chỉ đạo mới nhất. | Không cần mount hoặc kiểm tra volume; model/cache tải vào container disk tạm 200 GB và có thể tải lại phiên sau. |
| Wan2GP tool | Adapter `wan2gp_api_video` và skill `wan2gp-api` đã có trong checkout laptop; adapter giới hạn output vào project Montage. | Chưa được đưa lên VPS/production, chưa được nối vào tool allowlist của stage `assets`, và VPS chưa có cấu hình RunPod/Wan2GP cần thiết. |
| Giao diện và API Montage | UI hiện có lựa chọn GPU nhưng đang disabled; `/api/estimate` và `/api/create` trả 503 cho GPU để tránh nhận job không chạy được. | Chưa có API preflight/estimate, xác nhận chi phí, tạo job GPU, hủy job, trạng thái/tiến độ và trả artifact cuối vào project board. |
| Pipeline đang chờ duyệt | Project `10-khoanh-khac-rung-dong` đã có research hoàn tất và proposal được lưu ở trạng thái `awaiting_human`. | Chưa thể chạy stage sau trong project đó trước khi người dùng duyệt proposal; không được vượt chốt duyệt để tạo media tốn phí. |
| Production VPS | `openmontage-backlot.service` đang active; VPS checkout `master` sạch tại `78e0ea9`. | Chưa có thay đổi GPU nào được deploy. Checkout laptop có 38 mục sửa/thêm chưa commit; phải giữ nguyên và chỉ triển khai các file GPU được chọn sau khi tích hợp, preflight và rà soát xong. |

**Kết luận hiện tại:** đã có lựa chọn thiết kế, ma trận pipeline/model/skill, Pod/volume thử nghiệm và một adapter Wan2GP; chưa có GPU pipeline hoạt động trên web và chưa có video được sinh qua pipeline Montage rồi trả vào board. Các hạng mục dưới đây vẫn là việc cần triển khai, không được hiểu là tính năng đã live.

- Chế độ GPU của Montage đang tắt trong `backlot/ui/index.html`.
- `/api/estimate` và `/api/create` trong `backlot/server.py` trả HTTP 503 khi `processing_mode=gpu`.
- Studio đã có các endpoint Worker có xác thực để đọc lựa chọn model Wan2GP, gửi yêu cầu tạo và theo dõi/hủy job.
- Các endpoint Studio đó phân giải phiên thuê hiện đang sẵn sàng của người dùng. Chúng chưa có hàng đợi Montage chuyên dụng, vòng đời tự co giãn GPU hoặc pipeline worker.
- Pilot hiện tại tạo Pod từ template Montage worker riêng, chọn A5000, disk tạm 200 GB và không truyền volume ID. Output phải được tải về project Montage bền vững trước khi Pod dừng.
- Template pod GPU dự kiến là `ghcr.io/trangiabao-vip/ai-video-engine:baobaooo-studio`. Cần kiểm tra image này và cách khởi động trước khi xem nó là image worker đã sẵn sàng.
- Ảnh người dùng cung cấp cho thấy RunPod đã có Global Volume `formal_aqua_egret`, loại Global, vị trí Any; màn hình hiển thị 0B stored và 483 objects. Chưa xác minh nội dung, khả năng gắn vào template/pod Montage hoặc các model/runtime đã sẵn sàng, vì vậy không kết luận volume trống hay sẵn sàng production chỉ từ ảnh.
- Global Volume có thể tồn tại trong tài khoản nhưng không thuộc cấu hình pilot này.
- GPU mục tiêu hiện tại là NVIDIA A5000; phải kiểm tra availability/giá trực tiếp, driver/CUDA và mức chiếm VRAM của model trên Pod trước khi chạy. Không tự đổi sang GPU khác.
- Dịch vụ Backlot production đang chạy trên VPS. Đối chiếu ngày 27/10/2026: checkout VPS sạch trên `master` tại `78e0ea9`; checkout laptop có nhiều sửa đổi/thêm mới chưa commit, nên chỉ được stage/chuyển đúng các file GPU sau khi tích hợp và rà soát, không triển khai đè hàng loạt.
- Checkout dự án cục bộ cũng có các file sửa đổi/chưa được Git theo dõi không liên quan. Hãy giữ nguyên; không stage hàng loạt hoặc dọn dẹp diện rộng.

## Kiến trúc mở rộng sau khi luồng phiên tương tác hoạt động

Nội dung bên dưới mô tả các hướng direct-render/managed-queue và yêu cầu kiến trúc dài hạn. **Không làm các chế độ đó trước luồng phiên GPU tương tác đã chốt ở trên**; chúng không phải điều kiện để hoàn thành bản đầu tiên trả video qua pipeline Montage.

1. Người dùng chọn pipeline, chế độ **Thuê GPU render trực tiếp** hoặc **Đưa vào hàng đợi**, cùng các tùy chọn sáng tạo.
2. Bước kiểm tra trước khi chạy xác minh tính tương thích của pipeline, template, công cụ, danh mục/schema model, hạn mức lưu trữ và chi phí GPU ước tính. Thiếu yêu cầu bắt buộc thì dừng trước khi tạo job/thuê GPU.
3. API tạo GPU job bền vững thuộc chủ sở hữu và ghi rõ chế độ chạy. Chế độ trực tiếp không vào hàng đợi GPU của Montage; chế độ được quản lý trả vị trí/trạng thái hàng đợi.
4. Với chế độ trực tiếp, cấp phát worker cho job và gửi job khi worker/model sẵn sàng. Với chế độ hàng đợi, scheduler nhận job theo thứ tự, cấp phát worker chuyên dụng với container disk tạm 200 GB, không mount volume, rồi chờ health/model sẵn sàng.
5. Dịch vụ `gpu-pipeline-worker` chuyên dụng (tiến trình điều khiển Python/Node trong container GPU) nhận job và thực thi state machine một cách xác định. Dịch vụ đọc manifest pipeline, profile thực thi GPU và skill; đây là bộ điều phối agent/công cụ lúc chạy, không phải Codex CLI hay một phiên chat Hermes.
6. **Qwen trong phiên tương tác:** mặc định sản phẩm dự kiến là `Qwen/Qwen3.5-9B` chạy cục bộ qua vLLM + lớp tool-calling có giới hạn; `Qwen/Qwen3.5-4B` là profile nhanh/nhẹ nếu benchmark đạt chất lượng chấp nhận được. Đây là lựa chọn khởi điểm cần kiểm chứng trong container/GPU mục tiêu, chưa phải khả năng đang live. Qwen diễn giải lệnh biên tập thành patch timeline có schema và tool allowlist; backend xác định vẫn giữ quyền điều khiển trạng thái, budget, lease và approval. Không nhầm Qwen Image với LLM. Trong phiên tương tác Qwen có thể ở trên GPU đồng thời với editor; model khuếch tán media nặng chỉ được nạp theo lịch VRAM, có thể phải giải phóng/reload Qwen khi render.
7. Worker công bố danh mục model trực tiếp, tường minh theo tác vụ: model điều khiển/văn bản cục bộ, tạo ảnh, tạo video, giọng nói/TTS, phiên âm/hiểu âm thanh và tạo nhạc/âm thanh. Mỗi mục có model ID/phiên bản nội bộ, đầu vào/đầu ra hỗ trợ, nhu cầu VRAM, trạng thái sẵn sàng và nơi thực thi (cục bộ/API).
8. Mỗi pipeline GPU có một execution profile được lưu trong mã nguồn và quản lý phiên bản, ghim công cụ cùng model ID cụ thể cho từng công đoạn AI (ví dụ `assets.video.model_id`, `assets.image.model_id`, `voice.tts.model_id`, `audio.transcription.model_id` và `agent.model_id`). Không đoán model lúc chạy. Profile có thể cung cấp model thay thế được khách hàng chấp thuận, nhưng phải nêu rõ mặc định và yêu cầu tương thích.
9. Bước kiểm tra trước khi chạy xác minh từng model đã ghim được cài đặt, sẵn sàng, tương thích với đầu vào/schema công đoạn và GPU đã chọn; đồng thời skill/hướng dẫn công cụ của tác vụ phải tồn tại. Nếu thiếu model bắt buộc hoặc model không đủ khả năng, chặn trước khi xếp hàng và nêu chính xác yêu cầu còn thiếu. Không âm thầm đổi model hoặc gọi API tính phí.
10. Worker thực thi kế hoạch công đoạn của pipeline đã chọn bằng profile đã phân giải. Gọi Wan2GP qua API được hỗ trợ để tạo cảnh. Công đoạn khác chỉ dùng công cụ được khai báo trong GPU profile; trạng thái phải phân biệt trung thực việc chạy bằng CPU hay GPU.
11. Trước bước tạo nội dung tốn kém hoặc kéo dài, tạo một mẫu chất lượng có giới hạn bằng profile đã ghim và chạy kiểm tra hình/âm thanh. Nếu lỗi, chỉ thử lại cảnh/công đoạn bị ảnh hưởng trong giới hạn số lần đã khai báo; mặc định không dựng lại toàn dự án.
12. Đầu ra từng công đoạn và video cuối được lưu trong vùng lưu trữ của khách hàng có kiểm soát hạn mức. Job ghi lại tiến độ công đoạn, phiên bản model/công cụ/profile chính xác, kết quả kiểm tra chất lượng, thời gian GPU và mọi lần dùng API bên ngoài.
13. Khi hoàn thành/thất bại/bị hủy, giải phóng khóa GPU job. Với thuê trực tiếp, dừng worker theo vòng đời thuê đã hiển thị cho khách; với hàng đợi được quản lý, dừng worker sau thời gian chờ khi không hoạt động và không còn GPU job đang chạy. Cache model/runtime trong disk tạm; tải lại ở phiên mới nếu Pod trước đã bị thu hồi.
14. Ghi thời gian cho thời gian chờ hàng đợi, khởi động worker, nạp model, từng công đoạn xử lý, chờ duyệt, QA và giao kết quả. Dùng các job thành công, đạt chất lượng để cải thiện ước tính và tối ưu công đoạn chậm nhất; không quảng cáo thời gian hoàn thành cố định khi chưa đo.

### Ba lựa chọn GPU trong giao diện Montage

- **Bắt đầu phiên GPU tương tác:** cấp Pod cho workspace biên tập Montage/OpenChatCut, chạy Qwen LLM trên GPU và hiện đồng hồ/phí thực theo provider lease. Luôn có `Dừng phiên`; dừng phải terminate Pod an toàn, đối soát phí và giữ dữ liệu đã sync.
- **Thuê GPU render trực tiếp:** hiển thị đơn giá và cách tính thời gian GPU/volume trước khi khách xác nhận. Khi pod sẵn sàng, gửi job thẳng đến pod đó, không chờ hàng đợi ứng dụng Montage. Tách thời gian cấp máy khỏi thời gian render; nếu nhà cung cấp chưa có GPU thì báo rõ. Chỉ chuyển sang hàng đợi khi khách chủ động chọn.
- **Đưa vào hàng đợi:** khách gửi job vào hàng đợi bền vững của Montage; backend xử lý theo thứ tự, khởi động worker khi cần và thu phí theo chính sách đã hiển thị.
- Hai loại render tạo job record theo chủ sở hữu; phiên tương tác có session record riêng. Dùng chung profile model; không dùng volume chung. Dữ liệu vào/ra lưu riêng theo khách/job.
- “Render trực tiếp” nghĩa là không chờ hàng đợi của ứng dụng Montage; vẫn có thể cần chờ nhà cung cấp cấp GPU. Nếu chưa cấp được máy, báo rõ và không hiển thị như thể render đã bắt đầu.

## Pipeline mới: chuyển thể từ video tham khảo

Thêm pipeline riêng (ID đang dùng: `reference-video-adaptation`) để khách hàng tải clip tham khảo lên hoặc cung cấp URL công khai được hỗ trợ và có quyền sử dụng. Pipeline trích xuất **công thức phong cách/cấu trúc** có thể tái sử dụng rồi tạo video mới từ chủ đề/kịch bản/tư liệu của khách hàng; đây không phải pipeline sao chép nguyên bản hay tải video tùy tiện.

### Đầu vào và lựa chọn của khách hàng

- Bắt buộc: một file video tham khảo hoặc một URL công khai được hỗ trợ, cùng chủ đề hoặc kịch bản mới. Tùy chọn: cảnh quay, ảnh, logo, bản chép lời hoặc âm thanh của chính khách hàng.
- Khi nhận đầu vào, yêu cầu khách hàng xác nhận họ sở hữu video tham khảo hoặc có quyền phân tích/sử dụng video đó. Hệ thống không được vượt qua đăng nhập, paywall, DRM, biện pháp chống bot hoặc giới hạn tải xuống của nền tảng. Nếu không thể lấy video qua phương thức được phép, hướng dẫn rõ cách tải file lên.
- Cho khách hàng chọn đặc điểm muốn chuyển thể: nhịp độ/nhịp cắt, bố cục cảnh, màu/bảng màu, vị trí/kiểu chữ phụ đề, chuyển cảnh, đồ họa chuyển động, sắc thái nhạc, nhịp đọc lời dẫn hoặc tất cả đặc điểm phong cách được phép.
- Cho khách hàng chọn kịch bản của họ hoặc kịch bản gốc do AI chuyển thể; ngôn ngữ, thời lượng/tỷ lệ khung hình, giọng/phong cách đọc và dùng cảnh quay nguồn của họ hay tư liệu do AI tạo.
- Hiển thị nhắc nhở về quyền đối với cảnh quay, nhạc, giọng nói, logo và người có thể nhận dạng được đưa vào. Media tải lên và liên kết cung cấp phải nằm trong phạm vi chủ sở hữu/job gửi lên.

### Công đoạn và điểm duyệt

1. **Nhận và xác thực:** kiểm tra loại file/thời lượng/kích thước; với URL, áp dụng danh sách host cho phép, kiểm tra khả năng truy cập công khai, redirect/DNS/IP để chống SSRF, giới hạn byte/thời gian, không dùng cookie/thông tin đăng nhập và chỉ lấy dữ liệu bằng phương thức được phép. Ghi lại nguồn và xác nhận quyền sử dụng.
2. **Phân tích:** phát hiện cảnh/điểm cắt và lấy mẫu khung hình đại diện; phiên âm lời nói, phát hiện nhạc/khoảng lặng; kiểm tra bố cục, cỡ cảnh, màu sắc, lớp phủ và chủ thể/hành động trong các khung đã lấy mẫu. Cung cấp phân tích Chuẩn (Qwen3-VL 8B) và phân tích Sâu (32B lượng tử hóa, chỉ sau benchmark A40). Mặc định không gửi mọi khung hình vào VLM; lấy mẫu thích ứng quanh điểm cắt/chuyển động và cho phép lấy mẫu dày như một lựa chọn phân tích sâu, chậm hơn có nêu rõ.
3. **Lập công thức tham khảo:** tạo beat sheet theo mốc thời gian, gồm thời lượng mỗi nhịp, tần suất cắt, mô tả cảnh/hình ảnh, cách xử lý chữ, gợi ý chuyển cảnh/chuyển động, tín hiệu âm thanh và độ tin cậy/bằng chứng nguồn. Không coi OCR/bản phiên âm chưa chắc chắn là sự thật tuyệt đối.
4. **Chuyển thể kịch bản và storyboard:** tạo kịch bản mới cùng kế hoạch cảnh phù hợp đặc điểm đã chọn nhưng thay đổi câu chữ, sự kiện, ví dụ, hình ảnh và tư liệu. Hiển thị song song nội dung được chuyển thể và nội dung được chủ ý thay thế.
5. **Khách hàng duyệt:** khách hàng có thể duyệt hoặc sửa công thức, kịch bản và storyboard. Không bắt đầu tạo nội dung tốn kém trước khi các cổng duyệt bắt buộc được duyệt; chỉ cho phép “bỏ qua duyệt” khi khách hàng chủ động chọn.
6. **Tạo và dựng:** ghim chính xác model/công cụ trong GPU profile cho phân tích tham khảo, ASR tùy chọn, tạo ảnh/video, TTS tiếng Việt, phụ đề, đồ họa chuyển động và mã hóa. Chỉ dùng tư liệu nguồn do khách hàng cung cấp hoặc được cấp phép hợp lệ; nếu không thì tạo hình ảnh mới hoặc dùng nguồn đã được chấp thuận.
7. **Kiểm tra chất lượng:** so sánh đầu ra với công thức đã duyệt theo nhịp độ/bố cục/phong cách, sau đó kiểm tra phát lại, thời lượng, tỷ lệ khung hình, đồng bộ âm thanh/phụ đề, cảnh thiếu/đen/đứng hình và manifest quyền/tư liệu. Mức độ tương đồng là bám phong cách/cấu trúc, không sao chép pixel, nhạc nền, giọng nói hay kịch bản gốc.

### Yêu cầu về profile model/công cụ

- **Hiểu video:** dùng `Qwen/Qwen3-VL-32B-Instruct` trong profile phân tích sâu lượng tử hóa đã benchmark để đạt mức suy luận hình ảnh tốt nhất A40 hỗ trợ; giữ `Qwen/Qwen3-VL-8B-Instruct` làm profile thường dùng và chỉ cung cấp 4B như lựa chọn tốc độ được khách hàng chủ động chọn. Qwen3-VL nhận video và hỗ trợ lấy mẫu khung hình theo mốc thời gian, nhưng đây là luồng thị giác; không được mặc định rằng model hiểu âm thanh video hoặc xử lý liên tục mọi khung hình đã giải mã. Ghim chính xác mức lượng tử hóa/bản checkpoint, bộ giải mã, chính sách lấy mẫu, ngân sách pixel ảnh và timestamp; benchmark độ chính xác, thời gian phân tích và VRAM đỉnh trên GPU mục tiêu trước khi mở profile 32B.
- **Hiểu âm thanh:** chạy `vinai/PhoWhisper-large` để phiên âm tiếng Việt khi có lời nói; so sánh `vinai/PhoWhisper-medium` nếu đánh đổi tốc độ/chất lượng tốt hơn trên tập tham chiếu. PhoWhisper là ASR, không phải model hiểu âm thanh toàn diện; chỉ bổ sung model phân loại sự kiện âm thanh/nhạc riêng đã ghim nếu pipeline cần nhận diện âm thanh phi ngôn ngữ hoặc đặc điểm nhạc chi tiết. Không gửi âm thanh cho Qwen3-VL rồi kỳ vọng model nghe được.
- **Trích xuất timeline:** trước tiên dùng metadata FFmpeg và phát hiện điểm cắt cảnh, sau đó lấy một khung đại diện mỗi cảnh cùng các khung bổ sung khi chuyển động/bố cục thay đổi. Lưu timestamp của từng khung được lấy mẫu và từng đoạn transcript để beat sheet có thể trỏ lại bằng chứng. Cho phép lấy mẫu dày như lựa chọn phân tích sâu, chậm hơn có nêu rõ; mặc định không kiểm tra mọi khung hình.
- **Tổng hợp bằng agent:** kết hợp mô tả hình ảnh, vùng chữ OCR, bản phiên âm ASR, nhãn sự kiện âm thanh và timestamp điểm cắt thành công thức tham khảo theo mốc thời gian. Giữ bằng chứng và độ tin cậy của từng quan sát để khách hàng sửa lời nói/OCR chưa chắc chắn trước khi tạo kịch bản/storyboard.
- **Công cụ phân tích video:** phát hiện điểm cắt/metadata bằng FFmpeg cùng model thị giác đã ghim; dùng manifest khung hình/timestamp xác định để có thể tái lập.
- **Tạo video:** dùng profile pipeline đã chọn để tạo video/ảnh/âm thanh gốc. Không đưa video tham khảo vào công đoạn tạo nội dung như nguồn ảnh/video, trừ khi khách hàng xác nhận rõ quyền sử dụng và công cụ hỗ trợ thao tác đó.
- Chỉ lưu công thức đã suy ra và tư liệu được phép trong vùng dữ liệu thuộc chủ job; áp dụng chính sách lưu giữ/xóa trong hợp đồng cho video tham khảo tải lên.

### Tiêu chí nghiệm thu

- Video tải lên ngắn và URL trực tiếp được hỗ trợ đều tạo ra công thức theo mốc thời gian có timestamp nguồn; URL không hỗ trợ bị từ chối trước khi cấp GPU và nêu phương án tải file lên.
- Các trường hợp SSRF/địa chỉ riêng tư/thủ thuật redirect, đầu vào quá lớn/quá dài và thiếu xác nhận quyền đều bị từ chối trước khi xếp hàng.
- Khách hàng có thể sửa/duyệt công thức và storyboard trước khi render; kết quả tạo ra là bố cục mới dùng đầu vào đã được chấp thuận.
- Model/công cụ ID, timestamp khung đã lấy mẫu, kết quả ASR, sự kiện duyệt và kiểm tra QA được ghi lại để có thể tái lập.
- Video chuyển thể ngắn hoàn chỉnh vượt qua kiểm tra phát lại và QA, xuất hiện trong thư viện Montage và bộ chọn Publish, đồng thời có thể xóa cùng tư liệu nguồn/trung gian.

## Profile thực thi A40 lịch sử (không phải mục tiêu pilot hiện tại)

Ghi chú profile lịch sử từng hướng tới A40 và Global Volume. Pilot hiện tại dùng A5000, disk tạm 200 GB và không gắn volume; tất cả model phải được tải/kiểm chứng trong container disk.

| Tác vụ pipeline | Lựa chọn khởi điểm | Cách dùng và giới hạn |
| --- | --- | --- |
| Điều phối pipeline | State machine `gpu-pipeline-worker` tùy chỉnh | Đây là mã ứng dụng thông thường, không phải LLM. Nó quản lý hàng đợi, các chuyển trạng thái được phép, giới hạn chi phí, model ID, thử lại và vòng đời pod. |
| Brief/kịch bản/gọi công cụ có cấu trúc | AI agent Montage hiện đang chọn (Codex trên VPS); backend worker điều khiển state machine bằng logic xác định | Các model media trong tab Batch không phải LLM điều khiển pipeline. Chưa chọn Qwen local/GPU làm controller mặc định. Không giữ GPU thuê để đợi người duyệt. |
| Phân tích hình ảnh video tham khảo | `Qwen/Qwen3-VL-32B-Instruct` trong profile sâu lượng tử hóa đã thử trên GPU mục tiêu; profile thường dùng 8B | Qwen3-VL có khả năng lấy mẫu video/khung hình theo timestamp. Profile sâu chỉ bật theo lựa chọn hoặc cho job giá trị cao vì tốn thêm thời gian GPU. Giữ ASR ở luồng âm thanh riêng. |
| Video tham khảo có hướng dẫn + âm thanh gốc | WanGP `MiniMax H3 Ref2VA Pruned` | Ứng viên tính năng mạnh cho tham chiếu ảnh/video/âm thanh, hướng dẫn chủ thể/cảnh/chuyển động/giọng nói và âm thanh stereo tạo ra. Xác minh mức lượng tử hóa A40, thời lượng/cửa sổ, chất lượng đầu ra và giấy phép cụ thể trước khi bật; không cam kết giữ nguyên danh tính hay sao chép từng khung hình. |
| Chuyển văn bản/ảnh thành video và âm thanh cảnh | **WanGP `LTX-2` → `2.0 19B` → `Dev`** (nhãn đang thấy trong tab Batch) | Mặc định thiết kế cho cảnh AI trong pipeline. Đây là LTX‑2.0, không phải LTX‑2.5. Xác minh Wan2GP model ID/schema, đúng checkpoint và license; benchmark VRAM/RAM, chất lượng, thời gian, audio và chi phí trên worker thật. |
| Luồng điều khiển/chuyển động | WanGP H3 ControlNet-Union hoặc Wan2.2 Animate 2, tùy pipeline | Chỉ cung cấp khi job cần điều khiển pose/depth/edge hoặc chuyển động nhân vật; đây là luồng chuyên biệt, không phải bước mặc định cho mọi video. Xác nhận model có sẵn, quyền/đồng thuận và bộ nhớ A40. |
| Tạo ảnh tĩnh | **WanGP `Z-Image` → `Base 6B`** (nhãn đang thấy trong tab Batch) | Mặc định ảnh/key art. Xác minh chính xác checkpoint, license/NOTICE và schema từ catalog; benchmark VRAM, độ phân giải, tốc độ và chất lượng. Qwen Image 2.1 có trong Batch nhưng không là default thương mại vì research license yêu cầu license riêng cho mục đích thương mại. |
| Lời dẫn tiếng Việt | **VieNeu-TTS v3 Turbo** là lựa chọn dự kiến cho GPU profile; Piper vẫn là lựa chọn CPU | Đã thêm adapter gọi OpenAI-compatible API, preflight, UI option và skill. VieNeu là server riêng, chưa phải model Wan2GP; chưa triển khai/configure server, model weights hoặc benchmark. Dùng upstream v3 Turbo (Apache-2.0), không nhầm v4 proprietary/API là self-host. Tiếp theo: triển khai server trên worker, ghim revision/voice và benchmark trên GPU trước khi mở khách. Chatterbox không được chọn cho tiếng Việt. |
| Nhận dạng lời nói | PhoWhisper chỉ khi đầu vào có âm thanh nguồn cần phiên âm | Không cần khi kịch bản đã được cung cấp dưới dạng văn bản. Ghim checkpoint tiếng Việt chính xác sau khi xác minh độ chính xác và thông lượng; không chạy ASR cho mọi job nếu không cần. |
| Nhạc | **WanGP `Music` → `ACE-Step v1.0 3.5B`** (nhãn đang thấy trong tab Batch) | Nhạc độc lập, chỉ khi brief yêu cầu. Xác minh license của weights cụ thể, schema, thời lượng, VRAM, mix và cost. Nếu LTX đã sinh audio cảnh thì không tự thêm soundtrack trùng lặp. |
| Phụ đề, chữ chuyển động, bố cục, mã hóa | Remotion/FFmpeg; chỉ dùng CUDA/NVENC khi image cung cấp và vượt qua kiểm tra encoder | Giữ bố cục/thời gian xác định. Chế độ GPU nghĩa là AI và mã hóa được hỗ trợ có tăng tốc GPU; điều khiển job, lưu trữ, truyền mạng và một phần dựng vẫn chạy trên CPU. |

### Quy tắc xếp lịch model A40

- Một pod A40 chỉ chạy một công đoạn tạo sinh nặng GPU tại một thời điểm. Thứ tự mặc định: agent lập kế hoạch → giải phóng agent → tạo ảnh nếu được yêu cầu → giải phóng model ảnh → tạo cảnh video → giải phóng model video → VieNeu-TTS/ASR/nhạc theo yêu cầu → ghép/mã hóa → QA. Trong phiên tương tác cần Qwen cho OpenChatCut, phải unload/reload hoặc đo chứng minh đủ VRAM trước khi chạy VieNeu/model media; không giả định tất cả model cùng thường trú VRAM.
- Trước khi tạo video đầy đủ, render một cảnh đại diện theo tỷ lệ khung hình và thiết lập được yêu cầu. Ghi VRAM đỉnh, thời gian thực, đồng bộ âm thanh/video và kết quả QA; chỉ tiếp tục khi vừa với dung lượng có chừa biên an toàn rõ ràng.
- Benchmark trước các lựa chọn mặc định từ tab Batch: LTX‑2.0 Dev cho cảnh video, Z‑Image Base cho ảnh, ACE‑Step v1.0 cho nhạc. Chỉ benchmark Chatterbox theo locale đã xác minh; không dùng cho tiếng Việt. H3, Wan2.2 và các profile khác là phương án chưa chọn, không được đưa vào tự động fallback. Nếu profile mặc định không đạt ngưỡng VRAM/thời gian/chất lượng, giữ trạng thái không khả dụng và báo rõ, tuyệt đối không âm thầm thay model.
- Chỉ đưa lựa chọn tốc độ/chất lượng ra giao diện khách hàng khi cả hai phương án đều vượt cùng benchmark QA. Hiển thị chênh lệch thời gian/chi phí dự kiến; chất lượng cao hơn có thể mất nhiều thời gian hơn. Chỉ dùng phân tích video sâu và model điều khiển chuyên biệt khi pipeline cần tính năng đó, không tự động áp dụng mọi job.
- Đo dung lượng checkpoint và dependency thực tế của các model được chọn (LTX‑2.0 Dev, Z‑Image Base, ACE‑Step 1.0, và TTS nếu bật) rồi cộng cache, phiên bản và file tải tạm trước khi nạp Global Volume. Không áp con số dung lượng LTX‑2.5 cho profile LTX‑2.0 hoặc giả định volume hiện tại đủ chứa cả thư viện.
- Khởi tạo trọng số/cache vào container disk tạm theo phiên và khóa theo model/phiên bản; xác minh khi worker khởi động. Có thể tải lại ở phiên sau; không lưu đầu ra khách hàng trong cache model.

## Các giai đoạn bàn giao

### Giai đoạn 1 — Hợp đồng và kiểm tra sẵn sàng trước khi chạy

- Định nghĩa payload GPU job, trạng thái công đoạn, trạng thái hàng đợi, idempotency key, quyền sở hữu và mã lỗi.
- Định nghĩa hợp đồng danh mục model GPU trực tiếp, chia theo tác vụ (agent, ảnh, video, giọng nói, phiên âm/âm thanh, nhạc), gồm model ID/schema, khả năng, mức sẵn sàng, VRAM và nơi thực thi.
- Định nghĩa một GPU execution profile có phiên bản cho mỗi pipeline được hỗ trợ. Ghim chính xác model/công cụ theo từng công đoạn AI; thêm mục skill Layer 3/công cụ tương ứng cho mỗi họ model/nhà cung cấp được chọn.
- Thêm `reference-video-adaptation` thành manifest pipeline riêng có phiên bản, schema đầu vào file tải lên/URL được phép, xác nhận quyền, chiều phong cách, chính sách lấy mẫu và các cổng duyệt.
- Định nghĩa riêng hợp đồng `gpu-pipeline-worker`, tách khỏi model ngôn ngữ dùng để suy luận nội dung; hành vi hàng đợi/điều khiển/điều phối/thử lại phải là mã ứng dụng xác định.
- Tạo nguyên mẫu agent bằng Qwen-Agent + `Qwen/Qwen3.5-9B` + vLLM qua giao diện công cụ cho phép; so sánh với `Qwen/Qwen3.5-4B` về thời gian khởi động, độ tin cậy JSON/tool-call, chất lượng lập kế hoạch và tranh chấp VRAM trước khi ghim profile agent production.
- Thêm phản hồi capability/preflight phải từ chối khi thiếu GPU worker, volume, model tác vụ bắt buộc hoặc công cụ pipeline.
- Không cho phép chọn GPU trên giao diện khách hàng cho tới khi các route preflight và gửi job hoạt động.
- Nghiệm thu: yêu cầu không hợp lệ/không hỗ trợ bị từ chối trước khi xếp hàng; payload job bền vững không chứa API key hay secret.
- Trạng thái: đã ghi lại kiến trúc và kiểm kê local/VPS; phần triển khai API còn chờ GPU worker template, Network Volume và giao diện readiness phía worker.

### Giai đoạn 2 — Hai chế độ chạy: thuê trực tiếp và hàng đợi GPU

- Thêm lựa chọn riêng trong Montage: **Thuê GPU render trực tiếp** hoặc **Đưa vào hàng đợi**. Không đổi trang thuê thủ công hiện có của Studio.
- Chế độ trực tiếp cấp worker cho job khách đã xác nhận, bỏ qua hàng đợi GPU Montage và gửi job khi worker sẵn sàng; hiển thị tình trạng cấp máy, đơn giá và thời gian thuê. Nếu chưa có GPU, báo trước và để khách quyết định chờ cấp máy hay chủ động chuyển sang hàng đợi.
- Chế độ hàng đợi dùng hàng đợi GPU cô lập và lease/lock cho một worker; không dùng runner SQLite cục bộ của Backlot để lập lịch cả cụm.
- Hai chế độ dùng chung adapter pipeline/profile và container disk tạm cho model/runtime; không lưu dữ liệu khách hàng trên volume dùng chung.
- Ghi trạng thái queued/running/waiting-for-worker/completed/failed/cancelled, tiến độ/sự kiện, retry an toàn và API theo người dùng; phân biệt thời gian chờ nhà cung cấp, chờ hàng đợi ứng dụng và GPU đang render.
- Chỉ dùng lại nhà cung cấp thuê/cấp phát và template Studio Wan2GP sau khi xác nhận template gắn được Global Volume và an toàn cho quyền sở hữu/tính phí job tự động.
- Giữ `MONTAGE_GPU_TEMPLATE_ID` riêng với cấu hình template Studio thuê thủ công, kể cả khi ban đầu cùng trỏ một template Wan2GP. Không để tính năng mới làm đổi hành vi trang thuê Studio.
- Nghiệm thu: chế độ trực tiếp không vào hàng đợi Montage và bắt đầu gửi job khi worker sẵn sàng; chế độ hàng đợi xử lý tuần tự; retry không tạo trùng lượt generation tính phí; worker dừng theo chính sách của chế độ đang dùng.

### Giai đoạn 3 — GPU pipeline worker

- Kiểm tra entrypoint của `ghcr.io/trangiabao-vip/ai-video-engine:baobaooo-studio`, khả năng CUDA/FFmpeg, runtime Python/Node, cầu nối Wan2GP và package đã cài; không mặc định image có sẵn Montage worker.
- Kiểm tra và bootstrap Global Volume hiện có với các thư mục có phiên bản dành cho trọng số model, runtime, cache và tài sản worker. Thiết lập phải chạy lặp an toàn; xác minh nội dung, quyền, checksum/phiên bản và health endpoint; không lưu đầu ra khách hàng trong thư mục model dùng chung.
- Thêm dịch vụ điều khiển `gpu-pipeline-worker` và runtime/bootstrap riêng cho GPU gồm Wan2GP, Qwen-Agent, model/runtime suy luận cục bộ đã chọn (ứng viên A40 Qwen3.5-9B hoặc 4B chạy qua vLLM), công cụ giọng nói/media và FFmpeg/NVENC nếu tương thích. Cho phép đổi lựa chọn model ngôn ngữ độc lập với worker xác định.
- Xây danh mục model trực tiếp từ API lựa chọn/schema model Wan2GP được hỗ trợ, cộng với inventory tường minh cho công cụ ảnh/âm thanh/agent ngoài Wan2GP. Không mặc định mọi model đã cài đều xuất hiện trong danh mục Wan2GP.
- Ghim chính xác model/công cụ theo từng công đoạn AI trong GPU execution profile của pipeline được hỗ trợ. Gắn từng công đoạn với công cụ theo model và skill Layer 3 tương ứng; không để agent tổng quát tự chọn model khác lúc chạy.
- Xây adapter công đoạn được chọn theo manifest pipeline và GPU profile; xác thực ID/schema đã ghim với danh mục trực tiếp ở phía máy chủ. Hiển thị tên model cụ thể trong kế hoạch tạo và lịch sử job.
- Thêm báo cáo capability GPU/CPU ở cấp công đoạn cùng scheduler tài nguyên tường minh để model agent không tranh VRAM với Wan2GP.
- Thêm cổng chất lượng cho khung/clip mẫu, độ rõ của lời dẫn, đồng bộ phụ đề/âm thanh, khung đen/đứng hình, thiếu tư liệu, thời lượng/tỷ lệ video và phát lại cuối. Chỉ thử lại cảnh/công đoạn lỗi trong ngân sách giới hạn.
- Nghiệm thu: cả smoke production một cảnh và video ngắn hoàn chỉnh đều tạo ra đầu ra đã lưu, phát được; pipeline/model không hỗ trợ bị preflight từ chối; model ID cố ý sai bị từ chối trước khi xếp hàng; QA cảnh lỗi không buộc phải dựng lại toàn bộ.

### Giai đoạn 4 — Lưu trữ, tính phí, vòng đời và giao diện khách hàng

- Dùng Container disk tạm 200 GB làm cache model/runtime theo phiên; không có volume dùng chung. Tách cache khỏi đầu ra khách hàng. Áp dụng hạn mức/thời gian lưu đầu ra và tính cả GPU, volume cùng mọi chi phí API ngoài.
- Hiển thị chế độ chạy (thuê trực tiếp/hàng đợi), trạng thái cấp GPU, vị trí hàng đợi nếu có, khởi động worker, công đoạn đang chạy, tiến độ, lỗi, đầu ra và chi phí trong Montage.
- Giữ nguyên giao diện thuê thủ công hiện tại của Studio và cách giao diện hoạt động.
- Nghiệm thu: khách hàng có thể gửi, theo dõi, hủy, tải xuống và thử lại GPU job mà không lộ chi tiết nhà cung cấp/phần cứng ngoài nhãn sản phẩm đã chọn.

### Giai đoạn 5 — Phát hành theo từng bước

- Chạy kiểm tra local, triển khai lên đường dẫn thử nghiệm không dành cho khách, xác minh một Wan2GP job thực tế cùng đầu ra cuối rồi bật giao diện sau feature flag cho tài khoản chủ sở hữu.
- Chỉ mở rộng quyền truy cập sau khi xác minh tính phí runtime, tự dừng khi rảnh, lưu bền vững volume và khôi phục khi lỗi.
- Chỉ triển khai production khi checkout VPS sạch/fast-forward và health check dịch vụ thành công; trạng thái bẩn hiện tại trên VPS đang chặn bước này.

## Danh sách bắt buộc trước khi phát hành cho khách hàng

- **Giới hạn sản phẩm:** cấu hình giới hạn cứng phía máy chủ cho kích thước prompt/đầu vào, độ dài media, số cảnh, thời lượng/độ phân giải đầu ra, số job đang chạy/xếp hàng theo chủ sở hữu và byte tải lên. Thiếu giá trị bắt buộc thì từ chối.
- **GPU profile:** benchmark chính xác phiên bản/thiết lập model A40 và công bố tổ hợp được hỗ trợ; ghim LTX-2.5 Fast và Wan2.2 thành profile riêng ở nơi tương thích. Không âm thầm chuyển model hoặc sang CPU.
- **Bảo mật tenant/dữ liệu:** cô lập từng job và chủ sở hữu; không để dữ liệu khách hàng trong volume model dùng chung; tiếp nhận URL an toàn, xác thực path, lưu giữ/xóa đúng hạn, che secret khỏi log và không đọc chéo tenant.
- **Tính phí:** cấu hình giá/mức tính tối thiểu của GPU và volume, hạn mức/giá lưu đầu ra, chi phí API tùy chọn, giữ trước mức chi tối đa một cách nguyên tử, đối soát chi phí thực, hủy và hoàn tiền.
- **Độ tin cậy:** triển khai idempotency, lease/heartbeat worker, checkpoint công đoạn bền vững, đối soát thao tác chưa rõ kết quả, thử lại công đoạn có giới hạn, hủy và khôi phục khi pod mất.
- **Chất lượng:** duy trì clip benchmark cùng QA tự động cho phát lại/hình ảnh/âm thanh/phụ đề cuối; theo dõi tỷ lệ thành công, độ trễ, VRAM đỉnh, số lần thử lại và chi phí mỗi video hoàn chỉnh.
- **Tối ưu thời gian:** đo riêng thời gian chờ hàng đợi/khởi động lạnh/nạp model/suy luận/dựng/QA/truyền tải/duyệt; chỉ báo p50/p95 với đầu ra tương đương và ghép thời gian với QA, số lần sửa, thử lại và chi phí. Đặt khoảng thời gian khách hàng nhìn thấy dựa trên job thành công đã đo; không âm thầm giảm chất lượng để làm job nhanh hơn.
- **Giấy phép/quyền:** rà soát giấy phép model/công cụ, tải xuống bị giới hạn, quyền video tham khảo, quyền B-roll/nhạc/giọng nói và quy tắc nội dung người dùng. Yêu cầu xác nhận quyền với media tham khảo.
- **Vận hành:** dashboard quản trị hàng đợi/worker/volume/lượt dùng, lỗi có thể xử lý, cảnh báo, công tắc khẩn cấp, feature flag, phát hành theo bước và phương án rollback.
- **Trải nghiệm khách hàng:** hiển thị pipeline/profile, trạng thái hàng đợi/khởi động, chi phí tối đa ước tính, thời hạn lưu, trạng thái công đoạn có hướng dẫn xử lý, đầu ra phát được, nút tải/xóa/thử lại; giữ riêng hostname nhà cung cấp/ID phần cứng/volume.
- **Tài liệu cũ:** đối chiếu các ước tính/cam kết trong `GPU_ARCHITECTURE_AND_STORAGE_GUIDE.md` với kết quả đo thực tế trên GPU mục tiêu/template trước khi dùng để định giá hoặc hứa với khách hàng.

## Ràng buộc thiết kế

- “Tất cả chạy GPU” nghĩa là suy luận AI, tạo nội dung và mã hóa được tăng tốc GPU khi phần mềm đã cài hỗ trợ. Xếp hàng, điều phối, truyền mạng, lưu trữ và một số tác vụ ghép vẫn chạy ở CPU/control plane.
- Lựa chọn pipeline của khách hàng vẫn quyết định quy trình sáng tạo. Chế độ GPU chọn công cụ/runtime thực thi, không thay bằng một pipeline cố định khác.
- Mỗi công đoạn AI có model/công cụ cụ thể được ghim trong GPU profile đã chọn và skill hướng dẫn tương ứng. Không được dùng cơ chế Auto tổng quát để thay model đã ghim.
- Mỗi tác vụ tạo nội dung ghi lại model ID, phiên bản, phiên bản profile, phiên bản skill/công cụ chính xác và kết quả QA. Đổi model phải có revision profile rõ ràng; không đoán model hay thay thế ẩn.
- Tối ưu để đầu ra đạt yêu cầu ngay lần đầu: kiểm tra điều kiện trước, chạy mẫu có giới hạn, xác thực đầu ra trước khi ghép đầy đủ và chỉ thử lại công đoạn lỗi trong ngân sách số lần/chi phí quy định.
- Chế độ GPU không được âm thầm chuyển sang API ngoài tính phí hoặc họ model khác. Mọi luồng API ngoài phải được thông báo và tính phí riêng.
- Một pod chạy Wan2GP chỉ nhận một generation tại một thời điểm; scheduler chuyên dụng phải tuần tự hóa các bước dùng GPU và điều phối bộ nhớ.
- Container image là môi trường phần mềm có thể khởi động; Global Volume là nơi lưu trữ bền vững dùng chung, nhưng nội dung hiện chưa được xác minh. Phải kiểm tra/chuẩn bị nội dung volume trước khi xem pool đã sẵn sàng. Các job sau không được cài lại model lớn mỗi lần khởi động.
- Chi phí GPU và Network Volume là độc lập; không được gọi render là “chỉ tốn GPU” nếu còn tính phí lưu trữ hoặc API.

## Bước triển khai tiếp theo

Không bật GPU khách hàng hoặc deploy production khi chưa giải quyết các blocker trong mục trạng thái mới nhất: worker chưa chạy stage; route tạo job GPU vẫn fail-closed; và cả local lẫn VPS đều có thay đổi dở dang cần bảo toàn. Tiếp tục bằng cách hoàn thiện provisioning A5000/disk 200 GB theo template mới, sau đó mới nối worker và UI.

### Cập nhật trạng thái hiện hành — 27/10/2026

- Local `ai-video-engine-backup` đang ở `master`, HEAD `0b24b32535ec1d666dbeb7b9b591141964db949c`, khớp `origin/master`, nhưng working tree có nhiều thay đổi staged/unstaged và file mới chưa commit. Có `.env.production` cùng dữ liệu cục bộ; không stage toàn bộ, không dọn/reset và chưa xác định được commit triển khai an toàn.
- VPS checkout `/root/workspace/ai-video-engine-backup` đang ở `master`, HEAD khớp `origin/master` tại `722f27e728b42ebe4906032f65ce41a3a6917ac6`, nhưng working tree cũng có nhiều thay đổi chưa commit. `openmontage-backlot.service` đang `active`. Vì checkout bẩn, runbook cấm pull/deploy/restart; không thay đổi remote.
- Đã chạy `openmontage/.venv/Scripts/pytest.exe openmontage/tests/contracts/test_gpu_profiles.py openmontage/tests/contracts/test_runpod_readiness.py -q`: **9 passed**. Đây chỉ là test profile/readiness, không phải end-to-end GPU render.
- RunPod REST inventory trước đó xác nhận có Global Volume `formal_aqua_egret`, template Wan2GP/Studio và template smoke encode; các Pod probe đã được dừng/xóa để không tiếp tục tính phí. Các probe HTTP trả 404/không phản hồi nên **không xác minh được mount**. Không tạo thêm Pod chỉ để lặp probe.
- RunPod REST `PodCreateInput` hiện không công bố trường gắn Global Volume; `networkVolumeId` là regional Network Volume, không thể dùng Global Volume ID thay thế. UI template editor từng cho chọn volume, nhưng chưa có bằng chứng cấu hình đó được áp dụng cho Pod API do Montage khởi tạo.
- Không có bằng chứng video nào được tạo qua pipeline Montage trong lượt này. Smoke encode worker và lần gọi Wan2GP trực tiếp không được tính là pipeline hoàn chỉnh.

**Còn phải làm trước khi có video Montage GPU:** (1) xác minh provisioning template riêng với A5000 + 200 GB container disk và không volume; (2) đồng bộ RunPod/Wan2GP credential vào môi trường server an toàn và xác minh worker health; (3) triển khai lifecycle Pod, giới hạn/ledger chi phí và dừng tự động; (4) worker thực thi manifest stage-by-stage với approvals, Wan2GP, dựng/QA và lưu MP4 vào project; (5) UI phiên GPU/OpenChatCut theo dõi, hủy/dừng và hiển thị video; (6) staging E2E có video thật; (7) tách đúng thay đổi cần thiết khỏi cả hai working tree bẩn, deploy theo runbook và xác minh production. Vì các bước phụ thuộc nhau và trạng thái Git remote bẩn, hiện **chưa thể hoàn tất hoặc tuyên bố live an toàn**.

**Cập nhật 27/10/2026 — đóng gói worker vào image riêng:** đã chuyển `montage-gpu-worker/Dockerfile` sang kế thừa image Studio hiện có, cài Node 20/Remotion/Chrome và khởi chạy song song Studio cùng API smoke worker ở cổng 7863; cổng Studio 7862 được giữ nguyên. Worker dùng token của template, không có token mặc định yếu. Image có tag riêng `montage-gpu-smoke`, không ghi đè `baobaooo-studio`. Đây vẫn chỉ là image kiểm tra encode CPU/GPU, **không phải worker thực thi stage Montage**; chưa được build/push, chưa đổi RunPod template, chưa chạy Pod. Kết quả template API đọc-only trước đó cho thấy cả hai template có cùng image và command override riêng; để dùng image smoke cần cập nhật template OpenMontage bỏ command override cũ và thêm cổng 7863. Không gắn Global Volume hay bật luồng pipeline cho tới khi worker stage/lifecycle/storage hoàn tất.

### Cập nhật mục tiêu hiện hành — pilot A5000 không gắn volume (28/10/2026)

Đây là thay đổi có hiệu lực, thay thế các đoạn kế hoạch cũ yêu cầu Global/Network Volume cho pilot đầu tiên:

- **Mục tiêu pilot:** tạo video thật qua một pipeline Montage đã chọn, đưa MP4 về project trên web và xác minh phát/tải được.
- **Pod:** thuê NVIDIA RTX A5000 bằng template riêng của Montage; container disk tạm 200 GB; `volumeInGb: 0`; không gửi `networkVolumeId`, không gắn Global Volume. Chỉ dùng RunPod API sau khi API key hợp lệ/đã xoay và template/image đã được xác minh.
- **Dữ liệu:** model, runtime, cache, input và output trong pilot nằm trên container disk; tải lại khi Pod mới được tạo. Không giả định dữ liệu còn sau khi Pod bị xóa. Không lưu dữ liệu khách lâu dài chỉ trên Pod; MP4 cuối phải được tải về Backlot/project trước khi dừng Pod.
- **Luồng mong muốn:** khách bấm GPU/Start → máy chủ xác nhận hạn mức và tạo Pod → worker báo healthy/model readiness → giao diện Montage + OpenChatCut mở với pipeline manifest đã chọn → khách/AI chuẩn bị từng stage theo mẫu và checkpoint duyệt → Render gửi các stage tới worker/GPU theo đúng thứ tự manifest → QA → lưu MP4 vào project → hiển thị video trong Montage/OpenChatCut → dừng Pod và đối soát chi phí.
- **Giới hạn tiền:** tổng trần pilot đã được người dùng duyệt là **$3**. Trước khi tạo Pod phải tính cả GPU theo thời gian, phí disk/provider và mọi API ngoài; phải có watchdog dừng Pod ở trần hoặc timeout. Nếu không thể bảo đảm cap ở phía server/provider thì không bật provisioning.
- **Build hiện tại:** GitHub Actions run `40548565569` (`https://github.com/trangiabao-vip/1trusd/actions/runs/40548565569`) vẫn đang ở bước Docker build/push tại lần kiểm tra gần nhất; chưa coi image đã publish. Đợi kết quả chính thức rồi mới cập nhật template.
- **Các blocker chưa giải quyết:** image hiện chỉ có endpoint render Remotion composition, chưa phải manifest stage runner; GPU estimate/create vẫn fail-closed; chưa có lease/billing ledger/auto-stop; chưa xác minh template A5000 với image riêng/port/token; RunPod credential hiện có chưa được chứng minh là credential mới hợp lệ; chưa có MP4 E2E qua pipeline Montage.
- **Thứ tự tiếp tục:** (1) kết thúc/điều tra đúng build run, publish image immutable; (2) hoàn thiện worker stage-by-stage theo manifest + skills/checkpoints, Wan2GP/model adapters và lưu MP4; (3) triển khai lifecycle, cap/ledger/watchdog và API/UI GPU + OpenChatCut; (4) xác minh credential/template/readiness; (5) chỉ sau đó mới thuê A5000 theo trần $3, chạy pipeline thật, lưu video; (6) deploy production theo runbook và xác minh live. Bất kỳ bước nào không an toàn hoặc chưa được xác minh phải giữ fail-closed.



