# BÁO CÁO TOÀN DIỆN: KIẾN TRÚC GPU, STORAGE & TÍCH HỢP TỰ ĐỘNG HÓA VIDEO AI
> **Hệ thống:** Bao Studio (Studio · Batch Render · Montage · Cloud GPU)  
> **Mục tiêu:** Tự động hóa 100% quy trình sản xuất video AI trên 1 GPU thuê duy nhất — Tối ưu chi phí 0đ API ngoài, tốc độ siêu tốc.

---

## 1. Bản chất của Montage & Các vai trò cốt lõi

### 1.1. AI Agent (Codex / OpenAI / Qwen) làm gì?
Montage được thiết kế theo kiến trúc **Agent-First (Instruction-Driven)**: Không dùng code cứng để điều khiển mà để AI Agent làm **Đạo diễn & Điều phối viên**:
1. **Lập kế hoạch & Nghiên cứu:** Đọc yêu cầu từ người dùng, đọc tệp quy chuẩn pipeline (`documentary-montage`, `animation`, `topic-broll`...).
2. **Sáng tạo kịch bản (Script & Storyboard):** Viết lời thoại, chia nhỏ video thành từng scene, đặt thời lượng, chỉ định phong cách mỹ thuật và nhịp điệu.
3. **Gọi công cụ trên VPS/GPU (Tool Calling/MCP):** Tự động gọi các công cụ sinh media (ảnh, video, giọng đọc) và hậu kỳ.
4. **Kiểm duyệt Checkpoint:** Dừng lại ở các cổng phê duyệt (*Human Approval Gates*) để người dùng bấm duyệt trước khi sang bước tốn tài nguyên tiếp theo.

### 1.2. Tại sao Qwen Local trên CPU lại chạy lâu và đứng ở 5%?
* **Thực tế kiểm tra trên VPS (`baobao-vps`):**
  * Server dùng 4 vCPU AMD EPYC (2.0 GHz), không có card đồ họa GPU.
  * Tốc độ sinh chữ của Qwen 4.2B trên CPU chỉ đạt **~0.92 token / giây** (hơn 1 giây mới ra 1 từ).
  * Context của pipeline `animation` rất lớn (**~7.553 tokens**), mỗi lượt suy luận (turn) ngốn **5 đến 8 phút**.
* **Lý do thanh tiến độ đứng ở 5%:**
  * Montage chỉ cập nhật giao diện khi Agent ghi xong file **Checkpoint** ra đĩa.
  * Trong suốt 15-20 phút đầu, Agent vẫn đang ở giữa chừng của **Bước 1 (Ý tưởng - Research)**, chưa xuất ra checkpoint nên giao diện giữ nguyên trạng thái "Chờ".

---

## 2. So sánh 3 chế độ xử lý Media trong Montage

| Tiêu chí | Chế độ VPS (Mặc định) | Chế độ API Media | Chế độ GPU (Nâng cao) |
| :--- | :--- | :--- | :--- |
| **Bản chất** | Tận dụng CPU VPS giá rẻ | Thuê siêu máy tính ngoài qua API | Thuê máy chủ có card đồ họa riêng |
| **Footage / Cảnh quay** | Tự upload từ máy tính hoặc đồ họa vector | AI đám mây tạo (Fal.ai, Kling, Sora...) | Tự sinh bằng model cục bộ (Wan2GP, LTX2) |
| **Giọng đọc (Voice)** | Piper TTS offline tiếng Việt | ElevenLabs / OpenAI Voice | Piper GPU / CosyVoice tăng tốc |
| **Nơi Render MP4** | 100% trên CPU VPS | 100% trên CPU VPS | **100% trên card GPU (NVENC siêu tốc)** |
| **Chi phí phát sinh** | **0 VNĐ** | Tính tiền theo lượt gọi API (khá đắt) | **Chỉ tốn tiền thuê GPU theo giờ** |

> [!NOTE]  
> Trong mọi trường hợp, **Máy tính của người dùng (trình duyệt) KHÔNG BAO GIỜ phải render**. Trình duyệt chỉ gửi lệnh và nhận video hoàn chỉnh về. Bạn có thể tắt máy đi ngủ trong lúc render.

---

## 3. Wan2GP (Tab Studio & Batch) vs Montage: Sức mạnh cộng hưởng

### 3.1. So sánh hai hệ thống
* **Wan2GP (ở Tab Studio & Batch):**
  * **Vai trò:** Là *"Thợ quay phim siêu đẳng"*.
  * **Điểm mạnh:** Kho model cực kỳ đồ sộ (Wan 2.1, Wan 2.2, LTX2, Flux, Hunyuan...). Hỗ trợ ControlNet đỉnh cao: truyền cử động người thật (`PVG`), khớp dáng (`OVG`), bản đồ độ sâu (`DVG`), nét vẽ (`EVG`), inpaint mask (`MVG`). Tối ưu VRAM xuất sắc.
  * **Điểm yếu:** Chỉ sinh ra từng clip lẻ loi (3s – 10s). Không biết tự nghĩ kịch bản, không biết ghép nhạc, không biết làm chữ chuyển động.
* **Montage:**
  * **Vai trò:** Là *"Đạo diễn kiêm Nhà dựng phim hậu kỳ"*.
  * **Điểm mạnh:** Tự động hóa từ ý tưởng đến video hoàn chỉnh: viết kịch bản 10 cảnh, lồng tiếng, chạy chữ Remotion, ghép MP4.
  * **Điểm yếu:** Thiếu cỗ máy sinh cảnh quay cục bộ nếu không có GPU.

### 3.2. Mô hình kết hợp All-in-One trên 1 GPU thuê
Đưa **AI Agent** và **Wan2GP** lên chạy chung trên cùng một máy GPU Pod thuê:
1. **Agent kịch bản trên GPU:** Tốc độ tăng từ 0.9 từ/s lên **60 – 100 từ/s** → Viết kịch bản 10 cảnh chỉ mất **3 đến 5 giây** (thay vì 15 phút trên CPU).
2. **Quản lý VRAM tuần tự (Zero-OOM):**
   * *Giai đoạn 1:* Agent chạy (ngốn 4GB - 5GB VRAM) → Viết kịch bản xong → Nhả VRAM.
   * *Giai đoạn 2:* Wan2GP chiếm 16GB - 18GB VRAM → Render 10 cảnh quay siêu nét.
   * *Giai đoạn 3:* Remotion + FFmpeg NVENC gộp âm thanh, hiệu ứng chữ và xuất file MP4 trong 15-30 giây.
3. **Chi phí tối ưu:** Toàn bộ quy trình chỉ tốn tiền thuê GPU (**~6.000đ – 10.000đ / giờ**), **0đ tiền API ngoài**.

---

## 4. Chiến lược Lưu trữ: Ổ cứng máy vs Network Volume

### 4.1. So sánh cốt lõi
* **Nếu dùng Ổ cứng riêng theo máy (Local Pod Disk):**
  * Máy mới tạo luôn **trống rỗng** thư mục model. Khách phải chờ 15-20 phút tải model.
  * Khi khách bấm **"Trả máy" (Terminate)**: Toàn bộ model vừa tải **bị xóa vĩnh viễn**. Khách sau thuê lại phải tải từ đầu.
* **Nếu dùng Ổ cứng mạng (Network Volume):**
  * Hoạt động như **ổ cứng cắm ngoài dùng chung (NAS)**.
  * Tải toàn bộ model vào đó **ĐÚNG 1 LẦN DUY NHẤT**.
  * **Dùng chung cho TẤT CẢ mọi người:** 10 hay 50 khách cùng thuê các dòng GPU khác nhau (RTX 3090, 4090, A40...) đều cắm chung vào 1 Network Volume này ở chế độ Đọc.
  * Máy GPU bật lên là có sẵn model, khách bấm tạo ngay lập tức không cần chờ tải.

### 4.2. Bảng phân bổ dung lượng lưu trữ Model AI

| Phân loại Model | Các model chi tiết | Dung lượng thực tế |
| :--- | :--- | :--- |
| **Dòng Video Wan (2.1 & 2.2)** | Wan 14B (T2V & I2V FP8), Wan 1.3B, Text Encoder T5, VAE, LoRA 4-step | **~45 – 60 GB** |
| **Dòng Video LTX-2 & Control** | LTX-2 base + 6 bộ ControlNet (PVG, Depth, Canny, Inpaint...) | **~20 – 30 GB** |
| **Dòng Video Hunyuan & khác** | Tencent Hunyuan Video + Encoders CLIP/Llama | **~30 – 40 GB** |
| **Dòng Ảnh (Flux & khác)** | FLUX.1 Dev/Schnell FP8, SDXL, Text Encoders, VAE | **~35 – 45 GB** |
| **Dòng Âm thanh & Nhạc** | ACE-Step (nhạc AI), Piper TTS (tiếng Việt), Whisper (phụ đề) | **~15 – 20 GB** |
| **AI Agent (Bộ não kịch bản)** | Qwen 2.5 Coder 7B & 14B (GGUF Q4/FP8 qua Ollama) | **~15 – 20 GB** |

> **Khuyến nghị dung lượng:**
> * **Gói chuẩn (Đủ 95% tính năng tối ưu):** **200 GB – 250 GB** (Chi phí lưu trữ RunPod chỉ ~$17 / tháng ≈ **440.000 VNĐ**).
> * **Gói Full "All-in":** **400 GB – 500 GB** (Chi phí lưu trữ ~$35 / tháng ≈ **880.000 VNĐ**).

---

## 5. Hạ tầng RunPod: Vùng Data Center & Giới hạn tài khoản

### 5.1. Quy tắc Vùng (Data Center Region)
* Network Volume thông thường nằm ở Data Center nào thì chỉ gắn được cho các máy GPU nằm ở **cùng Data Center đó**.
* **Hai thủ phủ GPU lớn nhất thế giới của RunPod (Nên đặt ổ cứng tại đây):**
  1. **`US-TX-3 / US-TX-4` (Texas, Mỹ):** Cụm có số lượng GPU dồi dào nhất, hiếm khi thiếu máy.
  2. **`EU-RO-1` (Bucharest, Romania):** Cụm lớn nhất Châu Âu, giá thuê thường rẻ nhất.
* **Tính năng Global Volume:** Là ổ cứng mạng toàn cầu (lưu trên Object Storage). Bất kỳ máy GPU ở bất kỳ châu lục nào cũng có thể mount chung tại `/workspace-global`, xóa bỏ hoàn toàn nỗi lo hết máy ở 1 vùng.

### 5.2. Giải bài toán giới hạn tài khoản $80 USD / giờ
* Với giá thuê card RTX 4090 (~$0.40/h) hoặc RTX 3090 (~$0.25/h), hạn mức **$80/h cho phép bạn chạy đồng thời 180 đến 300 máy GPU cùng lúc** — đủ năng lực phục vụ hàng nghìn video mỗi ngày.
* Hạn mức $80/h chỉ là mặc định ban đầu chống gian lận; gửi ticket hỗ trợ là RunPod nâng lên $200/h – $500/h dễ dàng.

---

## 6. Kế hoạch triển khai kỹ thuật (4 Bước thực hiện)

```mermaid
flowchart TD
    A["Khách bấm 'Thuê GPU' tại Tab Studio"] --> B["Cấp phát Pod GPU cắm sẵn Network Volume"]
    B --> C["Kích hoạt 3 dịch vụ nội bộ trên GPU:<br/>1. Ollama (Qwen Agent)<br/>2. Wan2GP API<br/>3. Remotion & FFmpeg NVENC"]
    C --> D["Mở khóa nút 'GPU' trên giao diện Montage"]
    D --> E["Khách nhập ý tưởng tại Montage"]
    E --> F["Qwen GPU viết kịch bản (3 - 5s)"]
    F --> G["Khách bấm 'Duyệt'"]
    G --> H["Wan2GP GPU sinh 10 cảnh quay (3 - 5 phút)"]
    H --> I["Remotion + FFmpeg GPU ghép nhạc, voice, chữ (30s)"]
    I --> J["Xuất file MP4 hoàn chỉnh để tải về"]
```

1. **Bước 1 (Đóng gói Docker Template Image trên RunPod):**
   * Cài sẵn ComfyUI + Wan2GP server (`/v1/generate`).
   * Cài sẵn Ollama phục vụ Agent (`/v1/chat/completions`).
   * Cài sẵn Node.js, Remotion, FFmpeg build kèm hỗ trợ CUDA/NVENC.
2. **Bước 2 (Viết Adapter `wangp_video.py` trong Montage):**
   * Đón đầu ra từ phân cảnh của Agent và tự động gọi API `/v1/generate` của Wan2GP trên Pod.
3. **Bước 3 (Liên thông Cloudflare Worker Backend):**
   * Khi phiên thuê Pod được cấp phát, lưu `pod_url` vào Session.
   * Tab Montage nhận `pod_url`, tự động chuyển nút GPU từ `disabled` sang `active`.
4. **Bước 4 (Frontend UI UX):**
   * Hiển thị trạng thái máy GPU đang kết nối rõ ràng (VD: `GPU: RTX 4090 - Đã sẵn sàng`).
   * Tự động điều phối kịch bản → sinh clip → hậu kỳ chỉ qua 1 lần bấm duyệt của người dùng.
