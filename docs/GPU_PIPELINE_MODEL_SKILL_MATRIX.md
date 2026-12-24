# Ma trận pipeline × stage × model/tool × skill × compute

Ngày lập: 26/10/2026  
Trạng thái: **đã chọn cấu hình mặc định dựa trên các model nhìn thấy trong tab Batch ngày 26/10/2026; chưa là cấu hình production và chưa thuê máy để benchmark**. Mục đích là giữ nguyên các pipeline Montage đang có và ánh xạ tài nguyên theo stage, không tạo một pipeline nội dung tên “GPU”.

## Mặc định đã chọn từ tab Batch

Danh sách và nhãn dưới đây đã được đọc trực tiếp trên tab Batch đã đăng nhập. Đây là model Batch cụ thể, không phải LTX‑2.5, và chưa được cài hoặc benchmark cho worker Montage.

| Công việc | Mặc định được chọn trong Batch | Dùng cho | Điều kiện trước khi mở cho khách |
|---|---|---|---|
| Video và âm thanh cảnh | **LTX‑2 → 2.0 19B → Dev** | Tạo cảnh T2V/I2V/tiếp cảnh khi stage `assets` thật sự cần cảnh AI. Ưu tiên xuất cảnh im lặng nếu voice/music sẽ làm riêng; audio đồng bộ chỉ bật theo yêu cầu brief. | Cài/đóng gói đúng Wan2GP runtime và weights; xác minh model ID/schema bằng catalog; benchmark GPU, RAM, tốc độ, chất lượng, audio và phí. Đây là **LTX‑2.0**, không phải 2.5. Rà license LTX-2 và các hạn chế, gồm ngưỡng doanh thu và điều khoản sản phẩm cạnh tranh, trước khi dùng thương mại. |
| Ảnh tĩnh | **Z‑Image → Base 6B** | Ảnh minh họa, key art, thumbnail hoặc ảnh tham chiếu mới; không dùng thay footage thật khi pipeline yêu cầu tư liệu xác thực. | Model upstream Z‑Image dùng Apache‑2.0; vẫn phải xác minh checkpoint thực tế mà Wan2GP tải đúng là Base và đi kèm license/NOTICE tương ứng. Benchmark độ phân giải, RAM/VRAM, tốc độ và chất lượng. |
| Nhạc nền | **Music → ACE‑Step v1.0 3.5B** | Soundtrack độc lập, chỉ khi brief yêu cầu nhạc sinh mới. | Xác minh weight/checkpoint cụ thể, license, thời lượng/schema, VRAM và mix/QA trong Wan2GP. Không xem giá Batch là giá thuê GPU Montage. |
| Lời đọc tiếng Việt | **VieNeu-TTS v3 Turbo** (mặc định dự kiến cho pipeline GPU); giữ Piper làm lựa chọn CPU riêng | Voiceover tiếng Việt bằng preset voice. | Đã thêm adapter OpenAI-compatible API và skill; chưa có VieNeu server, chưa cài/kiểm tra model hoặc benchmark. v3 Turbo upstream là Apache-2.0; không nhầm v4 proprietary/API với weights self-host. Cần triển khai server, ghim revision/voice và benchmark Pod (VRAM, tốc độ, chất lượng, audio QA) trước production. Không tự fallback âm thầm sang Piper. |
| Lời đọc ngôn ngữ Chatterbox hỗ trợ | **TTS → Chatterbox Multilingual** (dự phòng, chưa mặc định) | Có thể thử cho ngôn ngữ được model hỗ trợ sau khi xác nhận voice, phát âm và quyền dùng mẫu giọng. | Batch chỉ hiển thị nhãn Chatterbox Multilingual; phiên bản, danh sách ngôn ngữ và license của weights phải khớp với model card thực tế. Không suy diễn rằng model hỗ trợ mọi ngôn ngữ. |
| Điều khiển nội dung / agent | **Giữ AI agent Montage đang chọn (Codex trên VPS)** | Research, proposal, script, kế hoạch cảnh, duyệt và gọi tool theo skill. | Các model media trong tab Batch không phải LLM controller. Backend Montage vẫn quyết định job state, quyền, checkpoint, cost cap và Pod lifecycle. |
| Edit / compose / export | **OpenChatCut + FFmpeg/Remotion hiện có** | Chỉnh timeline, ghép, phụ đề, encode, QA và xuất bản. | Model sinh media không thay thế editor hoặc composer. CPU mặc định; chỉ dùng GPU encode sau health check và benchmark riêng. |

Qwen Image 2.1 cũng hiện trong Batch (`TextImage2Image 7B / Default`) nhưng **không chọn làm default thương mại**: license chính thức của Qwen-Image-2.1 chỉ cho mục đích phi thương mại/nghiên cứu/đánh giá; thương mại cần giấy phép riêng. Vì vậy dùng Z‑Image Base 6B làm default ảnh cho đến khi có license thương mại hoặc chọn model khác đã qua kiểm tra.

Chatterbox Multilingual được giữ là phương án dự phòng cho ngôn ngữ nó hỗ trợ; danh sách chính thức hiện gồm 23 ngôn ngữ nhưng không có tiếng Việt. Với GPU profile, VieNeu-TTS v3 Turbo là lựa chọn voice tiếng Việt dự kiến; adapter API và skill đã có trong mã nguồn nhưng chưa có server/model để gọi và chưa được benchmark. Piper vẫn là lựa chọn CPU riêng; không tự fallback âm thầm. VieNeu v4 không phải mã nguồn mở theo repo nên không xem là model tự host. ACE-Step là model nhạc, không phải TTS; Z‑Image là model ảnh; LTX‑2 là model video/âm thanh. Không dùng chéo modality.

## Các pipeline trong repo

`skill` dưới đây là stage director cụ thể của pipeline. Tên file đầy đủ nằm trong `openmontage/skills/`; stage director quyết định cách tạo/duyệt artifact. Ma trận model/tool dùng chung ở phần sau nối stage đó với phương tiện thực thi.

| Pipeline trong `pipeline_defs/` | Các stage theo manifest | Skill stage director |
|---|---|---|
| `animation` | research → proposal → script → scene_plan → assets → edit → compose → publish | `pipelines/animation/{research,proposal,script,scene,asset,edit,compose,publish}-director.md` |
| `animated-explainer` | research → proposal → script → scene_plan → assets → edit → compose → publish | `pipelines/explainer/{research,proposal,script,scene,asset,edit,compose,publish}-director.md` |
| `avatar-spokesperson` | idea → script → scene_plan → assets → edit → compose → publish | `pipelines/avatar-spokesperson/{idea,script,scene,asset,edit,compose,publish}-director.md` |
| `character-animation` | research → proposal → script → character_design → rig_plan → scene_plan → assets → edit → compose → publish | `pipelines/character-animation/{research,proposal,script,character-design,rig-plan,scene,asset,edit,compose,publish}-director.md` |
| `cinematic` | research → proposal → script → scene_plan → assets → edit → compose → publish | `pipelines/cinematic/{research,proposal,script,scene,asset,edit,compose,publish}-director.md` |
| `clip-factory` | idea → script → scene_plan → assets → edit → compose → publish | `pipelines/clip-factory/{idea,script,scene,asset,edit,compose,publish}-director.md` |
| `documentary-montage` | idea → scene_plan → assets → edit → compose | `pipelines/documentary-montage/{idea,scene,asset,edit,compose}-director.md` |
| `hybrid` | idea → script → scene_plan → assets → edit → compose → publish | `pipelines/hybrid/{idea,script,scene,asset,edit,compose,publish}-director.md` |
| `localization-dub` | idea → script → scene_plan → assets → edit → compose → publish | `pipelines/localization-dub/{idea,script,scene,asset,edit,compose,publish}-director.md` |
| `podcast-repurpose` | idea → script → scene_plan → assets → edit → compose → publish | `pipelines/podcast-repurpose/{idea,script,scene,asset,edit,compose,publish}-director.md` |
| `screen-demo` | idea → script → scene_plan → assets → edit → compose → publish | `pipelines/screen-demo/{idea,script,scene,asset,edit,compose,publish}-director.md` |
| `talking-head` | idea → script → scene_plan → assets → edit → compose → publish | `pipelines/talking-head/{idea,script,scene,asset,edit,compose,publish}-director.md` |
| `topic-broll` | research → proposal → script → scene_plan → assets → edit → compose → publish | research/proposal dùng `pipelines/explainer/*-director.md`; stage còn lại dùng `pipelines/topic-broll/*-director.md` |
| `framework-smoke` | research → script | Pipeline kiểm tra framework; chưa có stage director riêng và không phải lựa chọn khách hàng |

### Ánh xạ mặc định theo từng pipeline

Các model dưới đây chỉ được gọi ở stage `assets` khi loại tư liệu đó cần thiết. Không tự thêm bước tạo ảnh/video/nhạc vào pipeline nếu manifest hoặc brief không yêu cầu.

| Pipeline | Mặc định media cụ thể và ngoại lệ |
|---|---|
| `animation` | Cảnh AI: LTX‑2 Dev; ảnh tĩnh/key art: Z‑Image Base; voice tiếng Việt: VieNeu-TTS v3 Turbo trên GPU; Piper chỉ là lựa chọn CPU; nhạc tùy chọn: ACE‑Step. |
| `animated-explainer` | Đồ họa giải thích ưu tiên Remotion/SVG; cần cảnh AI mới dùng LTX‑2 Dev; ảnh minh họa: Z‑Image Base; VieNeu GPU/Piper CPU cho voice tùy chọn; ACE‑Step cho nhạc. |
| `avatar-spokesperson` | Không dùng model mặc định để giả lập người dẫn hoặc đảm bảo đồng nhất danh tính/lip-sync. Dùng avatar/footage do khách cung cấp hoặc nguồn đã được duyệt; B-roll tùy chọn dùng LTX‑2 Dev; VieNeu GPU/Piper CPU cho voice tiếng Việt. |
| `character-animation` | Concept/reference tĩnh: Z‑Image Base; cảnh video AI phụ trợ: LTX‑2 Dev. Hai model không đảm bảo rig, giữ nhân vật nhất quán xuyên cảnh hay thay thế công đoạn character design/rig plan. |
| `cinematic` | Cảnh AI: LTX‑2 Dev; ảnh key art/reference: Z‑Image Base; VieNeu v3 Turbo cho voice tiếng Việt trên GPU (Piper là lựa chọn CPU); nhạc sinh mới: ACE‑Step khi được yêu cầu. |
| `clip-factory` | B-roll/clips AI: LTX‑2 Dev; cover/still: Z‑Image Base; VieNeu GPU/Piper CPU và ACE‑Step chỉ khi clip cần voice/music mới. |
| `documentary-montage` | Footage/tư liệu thật là chính; ảnh minh họa mới: Z‑Image Base; B-roll AI bổ sung: LTX‑2 Dev và phải ghi rõ là hình AI; VieNeu GPU/Piper CPU cho voice tiếng Việt; nhạc ACE‑Step tùy brief. |
| `hybrid` | Cảnh AI: LTX‑2 Dev; ảnh minh họa: Z‑Image Base; VieNeu GPU/Piper CPU cho voice tiếng Việt; ACE‑Step cho nhạc tùy chọn; footage khách tải lên giữ nguyên làm nguồn ưu tiên nếu brief yêu cầu. |
| `localization-dub` | Không tạo lại video mặc định. Giữ tool dub hiện tại; VieNeu v3 Turbo cho đích tiếng Việt trên GPU (Piper là lựa chọn CPU). Chatterbox chỉ được thử nếu ngôn ngữ đích có trong model card và pass QA; không chọn nó cho tiếng Việt. |
| `podcast-repurpose` | Audio gốc/transcript là nguồn chính; không chạy TTS mặc định. LTX‑2 Dev cho B-roll tùy chọn, Z‑Image Base cho cover; ACE‑Step chỉ tạo nhạc khi khách yêu cầu. |
| `screen-demo` | Capture thật và synthetic terminal theo manifest là nguồn chính; không dùng LTX để bịa thao tác/giao diện sản phẩm. Z‑Image chỉ cho ảnh minh họa/title card; VieNeu GPU/Piper CPU cho voice tiếng Việt tùy chọn. |
| `talking-head` | Footage người thật/được phép cung cấp là chính; không để LTX tạo người dẫn hoặc nhận dạng giống người khi chưa có consent và đánh giá riêng. B-roll tùy chọn dùng LTX‑2 Dev; VieNeu GPU/Piper CPU cho voice tiếng Việt. |
| `topic-broll` | B-roll AI: LTX‑2 Dev; ảnh tĩnh minh họa: Z‑Image Base; VieNeu GPU/Piper CPU cho voice tiếng Việt; ACE‑Step chỉ cho nhạc yêu cầu riêng. |
| `framework-smoke` | Không gọi model media/GPU; giữ kiểm tra framework nhẹ và tái lập được. |

## Ma trận thực thi dùng chung cho các pipeline

Các dòng ở bảng pipeline phía trên nhận cấu hình stage từ bảng này. Những stage không có trong manifest pipeline thì bỏ qua; không chèn thêm stage chỉ vì khách chọn GPU.

| Stage / công việc | Default model/tool | Skill cần dùng | Compute | Chi phí và giới hạn |
|---|---|---|---|---|
| research, idea, proposal, script, scene_plan, character_design, rig_plan; OpenChatCut command edits | Trong phiên GPU: dùng **Deepy local Qwen do Wan2GP quản lý** (không gọi Qwen inference API bên ngoài, không cần API key). Wan2GP có HTTP API nội bộ cho web chat; cầu nối đó chưa được kiểm tra/tích hợp. Giữ model/quantization theo cấu hình Wan2GP đã chọn; chưa xác nhận model đang tải trong ảnh. | Stage director của pipeline; `meta/reviewer`, `meta/checkpoint-protocol`; tool skill theo `agent_skills`; Deepy chỉ trả nội dung/patch có schema và tool allowlist; backend giữ quyền với job/state/approval/cost | Model được tải/cache vào container disk qua Wan2GP và chỉ nạp vào VRAM lúc stage cần. Scheduler tuần tự hóa Qwen với model media nặng; dùng chính sách Deepy nhường VRAM trước generation. | GPU lease tính cả thời gian tải/idle. OOM trong ảnh là VRAM pressure: WanGP báo GPU 23.55 GiB, còn 1.19 GiB và không cấp được thêm 2.37 GiB. Cần giảm model/quantization/context hoặc unload model đang chiếm GPU. Worker hiện chưa tích hợp Deepy; chưa live. |
| assets — ảnh tĩnh do AI tạo | **Wan2GP `Z-Image` → `Base 6B`**; resolve schema/model ID động qua catalog trước khi gửi | Stage asset director; thêm skill riêng `wangp-z-image-generation` theo model card/schema; QA style, nội dung và quyền ảnh | GPU RunPod qua Wan2GP API | Apache‑2.0 upstream; xác nhận đúng checkpoint/NOTICE. GPU/runtime chưa benchmark. Giới hạn server-side số ảnh, kích thước, bytes, attempts và quota. Không dùng Qwen Image 2.1 cho commercial mặc định nếu chưa có license riêng. |
| assets — video T2V/I2V/tiếp cảnh | **Wan2GP `LTX-2` → `2.0 19B` → `Dev`**, đúng lựa chọn hiện thấy trong tab Batch; không ghi thành LTX‑2.5 | Stage asset director; cập nhật `ltx2` skill thành profile Wan2GP LTX‑2.0 Dev riêng, chỉ khai báo tham số catalog/schema thật | GPU RunPod gọi Wan2GP API | Chưa đo thời gian, peak VRAM/RAM, chất lượng hay phí. Xác minh license/version; LTX‑2.x Community License có điều khoản đặc biệt, gồm ngưỡng doanh thu $10M, hạn chế về dịch vụ cạnh tranh và các use restriction. Không dùng production trước review license/schema và benchmark. |
| assets — âm thanh sinh đồng bộ trong clip | Audio mode native của **LTX‑2 Dev** chỉ khi khách chọn âm thanh cảnh sinh đồng bộ; mặc định clip im lặng nếu voiceover/music làm riêng | Profile `ltx2-wangp-dev`; stage asset director; checklist consent/voice/music | Cùng GPU inference LTX, không đồng nạp model nặng khác nếu chưa benchmark | Thời gian/VRAM/cost gộp trong lease. Không thay Piper voiceover chính xác hoặc ACE soundtrack. Kiểm tra audio track/sync trong QA. |
| assets — TTS/voiceover/dub | **VieNeu-TTS v3 Turbo qua API server riêng** cho tiếng Việt GPU; Piper là lựa chọn CPU riêng | `vieneu-tts` + stage asset director; chọn rõ tool theo voice đã duyệt | VieNeu server dùng GPU worker/volume cache riêng; Montage chỉ gửi văn bản qua API. Đây không phải model Wan2GP và chưa nối vào Wan2GP API | Chưa có server/model benchmarked. Chặn preflight khi API health không lên; không âm thầm đổi provider. Cap duration, retries, sample consent và lease budget. |
| assets — nhạc độc lập | **Wan2GP `Music` → `ACE-Step v1.0 3.5B`** | `music` + stage asset director; skill riêng cho ACE-Step với prompt/schema thực | GPU RunPod qua Wan2GP API | ACE-Step project Apache‑2.0; kiểm tra license model weights cụ thể trong template, quyền dataset/output policy, thời lượng, VRAM và mix trước khi mở. Chỉ sinh khi brief yêu cầu. |
| edit / lệnh chat kiểu OpenChatCut | OpenChatCut tạo timeline patch/diff, FFmpeg cho trim/concat/audio/subtitles; trong phiên GPU, dùng Deepy local Qwen qua tích hợp Wan2GP nội bộ (không API Qwen). | Stage edit director; `video-edit`, `video-toolkit`, `ffmpeg`; command-edit skill cần gắn với OpenChatCut; Deepy chỉ đề xuất patch bằng tool allowlist | CPU mặc định ngoài phiên; Deepy/Qwen chỉ dùng GPU Pod đã thuê. Model media nặng và Deepy phải được tuần tự hóa hoặc Deepy phải nhường VRAM trước generation. | Idle GPU vẫn tính phí khi lease còn chạy; hiển thị đồng hồ/chi phí và `Dừng phiên`. Patch phải preview/undo và được khách duyệt trước khi áp dụng/render. Cầu nối in-process, tool-call, cấu hình model/quantization và VRAM chưa được benchmark; chưa mở khách. |
| compose / render timeline | Remotion hoặc HyperFrames theo lựa chọn đã duyệt trong pipeline; FFmpeg để encode/mux | Stage compose director; `remotion`, `remotion-best-practices`, `ffmpeg`, `video-toolkit` | CPU mặc định; NVENC/GPU encode là tối ưu tùy chọn sau health check | GPU lease chỉ tính khi thực sự giữ Pod cho compose. Báo riêng encode vs AI generation. Ràng buộc duration, resolution, fps, bitrate, disk space. |
| QA / kiểm tra file cuối | FFprobe/FFmpeg kiểm tra codec, duration, resolution, fps, audio stream; playback/QA profile bổ sung | Stage compose/publish director; `ffmpeg`, `video-toolkit`, `meta/reviewer` | CPU | Không cần inference GPU cho kiểm tra kỹ thuật cơ bản. Không đánh dấu hoàn tất trước khi file phát được và lưu bền. |
| publish/export | Export bundle và thư viện Montage/Publish hiện có | Stage publish director; `export_bundle` tool skill theo registry | CPU/storage | Không thuê GPU riêng. Áp quota lưu trữ, retention và xóa theo owner. |

## Skill map theo lớp

1. **Pipeline stage directors:** lấy từ manifest từng pipeline như bảng trên. Chúng giữ logic nội dung, review và checkpoint; không thay bằng skill GPU mới.
2. **Model/tool skills:** tạo/cập nhật `ltx2` profile đúng Wan2GP LTX‑2.0 Dev; tạo `wangp-z-image-generation`, `wangp-ace-step-music`, và Chatterbox chỉ cho locale hỗ trợ; tiếp tục dùng `text-to-speech`/Piper cho tiếng Việt, `music`, `ffmpeg`, `video-edit`, `video-toolkit`, `remotion` cho tool tương ứng.
3. **Điều phối:** skill/agent đưa ra nội dung và đề xuất tool. Backend GPU worker chịu trách nhiệm logic xác định về job state, chi phí, lease, retries, storage isolation và stop Pod. Đây không phải một LLM khác tự do quyết định các thao tác billing.

Không dùng skill LTX‑2.5 cho LTX‑2.0 Dev nếu chưa đối chiếu; không áp skill FLUX sang Z‑Image. Mỗi model được bật phải khai báo Wan2GP `model_type`, schema/version, checkpoint/license và profile đã benchmark.

## Giá và giới hạn chi phí

- Chỉ số thực tế của lần smoke test: A40 được RunPod báo **$0.59/giờ** tại thời điểm chạy; đây là số quan sát của Pod đó, không phải báo giá cố định cho lần thuê sau.
- RunPod worker phải đọc giá/runtime thực tế lúc estimate/provision. Tổng chi phí dự tính tối đa = thời gian lease (gồm boot/load/idle cho tới stop) × đơn giá GPU + volume/model storage + artifact storage + API ngoài nếu có.
- Lần thử cá nhân có cap $3 đã được người dùng duyệt trong ngữ cảnh smoke test; **không áp dụng cap đó làm hạn mức cho khách hoặc job sau**. Mức cap production/job, quota/owner và chi phí storage còn phải cấu hình từ policy server-side.
- LTX‑2.0 Dev chạy self-hosted không tính token fee của hosted LTX API, nhưng vẫn tính GPU lease, dung lượng volume/cache và artifact storage; rà đúng license/checkpoint trước khi dùng thương mại. Không dùng giá API hosted để ước lượng worker self-hosted.
- Không enqueue, thuê Pod hoặc tải thêm model chỉ vì dòng này ghi “default thử nghiệm”; phải có cost estimate, limit và xác nhận phù hợp cho khoản chi mới.

## Cổng trước khi chốt production defaults

| Candidate | Hiện tại | Cổng cần qua |
|---|---|---|
| Wan2GP LTX‑2 → 2.0 19B → Dev | Default video được chọn từ Batch; chưa benchmark Montage; không phải LTX‑2.5 | Xác minh schema/weights và license LTX‑2 Community; benchmark đúng GPU/profile, thời gian, VRAM/RAM, audio, chất lượng, output/QA và cost. |
| Wan2GP Z‑Image → Base 6B | Default ảnh tĩnh được chọn từ Batch; upstream Apache‑2.0 | Xác minh chính xác checkpoint/NOTICE và schema; benchmark VRAM, độ phân giải, chất lượng và cost. |
| Wan2GP ACE-Step v1.0 3.5B | Default nhạc được chọn từ Batch | Xác minh license weights thực tế/schema; benchmark VRAM, duration, thời gian, mix và cost. |
| Wan2GP Chatterbox Multilingual | Có trong Batch, chưa chọn làm tiếng Việt default | Đối chiếu model card/locale trong template; chỉ bật locale hỗ trợ sau QA, rights/consent và benchmark. |
| VieNeu-TTS v3 Turbo | Đã có tool adapter `vieneu_tts`, skill `vieneu-tts`, tuỳ chọn giao diện và preflight server-side; chưa có server/model được cấu hình hoặc benchmark. Tách biệt với Wan2GP API. | Triển khai VieNeu API server, ghim v3 Turbo revision, xác minh voice/license và benchmark batch/streaming, VRAM, latency, phát âm, sync, QA. Có thể đặt model/cache trên Global Volume sau khi xác minh cách server đọc cache. Không lấy VieNeu v4 proprietary làm self-host default. |
| Piper TTS | Lựa chọn CPU hiện có; không còn bị gọi khi người dùng chọn VieNeu | Giữ tương thích luồng local; chỉ gỡ nếu có thay đổi riêng sau khi VieNeu qua QA end-to-end. |
| Wan2GP Qwen Image 2.1 | Có trong Batch nhưng không phải commercial default | Chỉ xem xét sau khi có commercial license riêng; official research license không cho thương mại theo mặc định. |
| Codex / Qwen controller | Codex trên VPS hiện được UI chọn; Qwen 9B/4B chưa chọn | Đo thời gian/chất lượng/cost và khả năng structured output; giữ backend deterministic làm authority dù chọn model nào. |

Các lựa chọn này là **mặc định thiết kế để triển khai sau**, không có nghĩa là UI/worker production đã đổi model. Cho đến khi các cổng tương ứng qua, UI phải giữ GPU disabled hoặc gắn trạng thái thử nghiệm/chưa sẵn sàng. Nếu model mặc định không khả dụng thì báo lỗi, không âm thầm đổi model.

## Tài liệu liên quan

- [Lộ trình triển khai GPU Montage](GPU_MONTAGE_ROADMAP.md)
- [Cách gọi Wan2GP API](WAN2GP_API_USAGE.md)
- [Hợp đồng GPU job](GPU_JOB_CONTRACT.md)
- [GPU mode implementation plan](GPU_MODE_IMPLEMENTATION_PLAN.md)
- [LTX‑2.0 model card / checkpoint names](https://huggingface.co/Lightricks/LTX-2/blob/main/README.md)
- [LTX‑2 Community License](https://github.com/Lightricks/LTX-2/blob/main/LICENSE-2)
- [Z‑Image upstream Apache‑2.0 license](https://github.com/Tongyi-MAI/Z-Image/blob/main/LICENSE)
- [Qwen‑Image‑2.1 official research license](https://github.com/QwenLM/Qwen-Image-2.1/blob/main/LICENSE)
- [ACE‑Step official repository](https://github.com/ace-step/ACE-Step)
- [VieNeu-TTS upstream repository and Apache-2.0 license](https://github.com/pnnbao97/VieNeu-TTS)
- [Chatterbox multilingual supported languages](https://github.com/resemble-ai/chatterbox)
