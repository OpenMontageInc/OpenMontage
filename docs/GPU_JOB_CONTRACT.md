# Hợp đồng GPU job của Montage

Trạng thái: đặc tả thiết kế cho chế độ GPU đang tắt. Tài liệu này không có nghĩa là GPU worker, RunPod volume hoặc tích hợp tính phí đã hoạt động.

## Cấu hình pilot hiện hành (27/10/2026)

- Pilot dùng template Docker worker riêng, GPU **A5000**, **200 GB container disk tạm thời**, và **không gắn Global Volume hay Network Volume**.
- 200 GB chỉ tồn tại trong vòng đời Pod; model/runtime cache có thể phải tải lại ở phiên sau. Không lưu duy nhất project/artifact/output trên Pod. Phải chuyển và xác minh MP4 trong kho project Montage trước khi dừng/xóa Pod.
- Hạn mức tổng chi pilot đã được chủ tài khoản chấp thuận là **$3**. Server phải tính GPU lease và disk/chi phí phụ trợ trong cùng hạn mức; từ chối tạo Pod nếu không thể bảo đảm trần hoặc tự dừng trước khi chạm trần.
- Cấu hình này thay thế mọi tham chiếu vận hành trong phần dưới đến Global Volume/A40 cho pilot. Những ghi chú lịch sử vẫn được giữ để truy nguyên, nhưng không phải cấu hình của lần chạy mới.

## 1. Ranh giới tenant và lưu trữ

Với pilot không volume, tạo workspace cô lập theo tenant/job trên disk Pod và lưu đầu vào/output cuối ở kho bền vững của Montage. Disk Pod là scratch, không phải kho duy nhất. Trước khi thu hồi lease, worker phải flush artifact cần giữ ra ngoài Pod; nếu truyền tải thất bại thì dừng thu hồi và báo lỗi có thể khôi phục.

- RunPod Global Network Volume hiện có tên `formal_aqua_egret`; ảnh giao diện hiển thị Type Global, Location Any, 0B stored và 483 objects. Chưa kiểm tra nội dung hoặc việc volume đã gắn/chạy được với template Montage hay chưa. Global Volume **chỉ được dùng làm cache model/runtime dùng chung** sau khi xác minh; không dùng làm nơi lưu mặc định cho file khách hàng tải lên, bản render trung gian, log chứa prompt hoặc file xuất cuối.
- Nhà cung cấp mô tả Global Volume có thể gắn ở các region khác nhau, tránh phải nhân bản volume chỉ để tìm GPU khả dụng. Trước production, xác minh quyền truy cập, khả năng gắn theo region, dung lượng/đối tượng thực tế, hiệu năng và tính tương thích template.
- Lưu model trong các đường dẫn có phiên bản như `/models/<family>/<model-id>/<revision>`; tách runtime/cache sang các thư mục gốc `/runtime` và `/cache`. Nếu có thể, gắn trọng số ở chế độ chỉ đọc cho job; chỉ tiến trình bootstrap đáng tin cậy mới được cập nhật đường dẫn model dùng chung.
- Tạo workspace cô lập cho từng job, ví dụ `/work/<tenant-id>/<job-id>`, với quyền hạn chế và không cho truy cập đường dẫn chéo tenant. Worker phải phân giải mọi đường dẫn được yêu cầu và xác minh chúng vẫn nằm bên dưới thư mục gốc của job đó.
- Đầu vào/đầu ra khách hàng thuộc các đường dẫn object/storage bền vững theo chủ sở hữu, không nằm trong volume model dùng chung. Chỉ lưu storage key không thể suy đoán và metadata không bí mật trong bản ghi job.
- Xóa workspace tạm sau thời gian lưu có thể cấu hình. Chỉ giữ file xuất cuối theo gói của khách hàng; xóa job không được xóa file model dùng chung.
- Với job dùng video tham khảo, áp dụng cùng chính sách lưu/xóa theo chủ sở hữu cho clip gốc, khung hình trích xuất, transcript và manifest phân tích. Chỉ giữ công thức phong cách đã suy ra nếu khách hàng chọn lưu lại.
- Không bao giờ gắn cùng một workspace khách hàng có quyền ghi vào nhiều job chạy đồng thời. Ban đầu GPU được lập lịch tuần tự, nhưng vẫn bắt buộc cô lập đường dẫn.

## 2. Kiểm tra trước khi chạy và giới hạn tài nguyên

Mọi giới hạn phải lấy từ chính sách phía máy chủ, không lấy từ giá trị trình duyệt gửi lên. Phải cấu hình giá trị production chính xác trước khi bật chế độ GPU; nếu thiếu giới hạn bắt buộc thì từ chối an toàn.

Mỗi job phải chọn rõ chế độ thực thi: `managed_queue` (hàng đợi GPU do Montage quản lý) hoặc `direct_rental` (khách thuê worker để render trực tiếp). Không tự đổi chế độ nếu khách chưa chọn.

Phiên **GPU workspace tương tác** là một sản phẩm/lifecycle riêng với job render: khách nhấn `Bắt đầu phiên GPU`, chấp thuận giá/trần chi/chính sách idle, backend cấp Pod riêng và mở Montage + OpenChatCut cùng Qwen controller trên GPU. Không biến phiên này thành job hàng đợi. Ghi `gpu_session_id`, owner, project, thời điểm yêu cầu cấp máy, provider lease start/end, thời gian tính phí, đơn giá, mức chi tối đa, heartbeat và trạng thái (`requested`, `provisioning`, `ready`, `stopping`, `stopped`, `failed`, `recoverable`). Đồng hồ tính phí phải đối soát theo mốc RunPod thực sự bắt đầu tính lease; UI tách thời gian provisioning khỏi thời gian bị tính phí. Nếu chính sách nhà cung cấp tính phí trong provisioning, nêu mốc đó trước nút xác nhận. Thời gian Pod rảnh nhưng phiên còn mở vẫn tính theo lease; cảnh báo và nút `Dừng phiên` phải luôn dễ thấy. Dừng phiên phải idempotent, kết thúc Pod, đối soát ledger và giữ nguyên project/artifact đã lưu bền.

Qwen trong phiên này là **LLM trợ lý chỉnh sửa**, chỉ có thể tạo đề xuất/patch timeline có schema và gọi tool allowlist; thao tác được preview/undo và cần khách duyệt trước khi áp dụng hoặc render. Không cho Qwen gọi shell tùy ý, thay đổi quyền/chi phí, tạo Pod hay bỏ qua gate. LLM controller là model tách biệt khỏi model media trong Wan2GP (video/ảnh/âm thanh).

Kiểm tra trước khi chạy phải xác thực các mục sau trước khi xếp hàng:

- Chủ sở hữu đã đăng nhập, pipeline được hỗ trợ và đầu vào bắt buộc riêng của pipeline;
- Giới hạn prompt tối đa, số file tải lên, byte mỗi file, tổng byte tải lên, thời lượng media, số cảnh, thời lượng đầu ra, tỷ lệ khung hình và độ phân giải;
- Hạn mức lưu trữ đầu ra của tài khoản và dung lượng trống trên volume dùng chung đủ cho bootstrap/cập nhật model đã ghim;
- Model ID chính xác trong profile đã chọn, revision đã cài, quyền/xác nhận giấy phép nếu cần và khả năng tương thích với A40/driver/CUDA/template;
- Nếu pipeline nhận URL video tham khảo: host được phép, DNS/IP công khai sau mỗi lần redirect, loại nội dung, giới hạn byte/thời lượng, phương thức lấy dữ liệu được phép và xác nhận quyền nguồn. Từ chối đích đến riêng tư/link-local và URL cần thông tin đăng nhập/cookie trước khi tạo job;
- Hạn mức hàng đợi/job đang chạy, giới hạn chi tiêu và sự đồng ý của khách hàng với phí thuê GPU/lưu trữ;
- Ước tính trạng thái sẵn sàng của model. Tải model lần đầu là bước thiết lập/bootstrap, không được âm thầm tính như render đã sẵn sàng.

Nếu kiểm tra bị từ chối, phải trả lý do theo từng trường và **không tạo job**, không thuê GPU, không giữ trước số dư.

## 3. Tính phí và kiểm soát chi tiêu

- Hiển thị riêng từng khoản: thời gian chạy GPU, Network Volume bền vững, lưu trữ/thời hạn lưu đầu ra khách hàng và mọi API ngoài được chọn rõ ràng. Không mô tả dịch vụ là chỉ tốn GPU nếu có khoản phí khác.
- Trước khi xếp hàng, tính mức chi tối đa được cho phép dựa trên đơn giá nhà cung cấp đã cấu hình và giới hạn tài nguyên của job. Giữ trước số tiền đó một cách nguyên tử khi tạo job; từ chối nếu số dư/tín dụng không đủ.
- Ghi các mục sử dụng chỉ được thêm, không sửa/xóa, gồm job, chủ sở hữu, thành phần, bộ đo của nhà cung cấp, thời điểm bắt đầu/kết thúc, số lượng, đơn giá/phiên bản, số tiền ước tính và số tiền thực đã đối soát. Không suy ra chi phí GPU từ token model.
- Đối soát thời lượng GPU lease và mức dùng lưu trữ thực tế sau khi hoàn tất/hủy. Giải phóng phần giữ trước chưa dùng. Xác định cách tính khoảng thời gian tính phí tối thiểu của nhà cung cấp và thời gian khởi động/tắt máy, đồng thời hiển thị trước khi khách hàng xác nhận.
- Khi khách hàng hủy, dừng nhanh các công việc tiếp theo nhưng UI phải giải thích chi phí tối thiểu/lượt dùng đã phát sinh. Không thu phí job bị từ chối trước khi xếp hàng.
- Tách đơn giá/phiên bản do quản trị viên cấu hình khỏi chi phí thô của nhà cung cấp. Lưu cả hai để có thể kiểm toán job cũ khi giá thay đổi.

Không đưa nhãn A40 của nhà cung cấp, ID host/pod, ID volume hoặc ánh xạ phần cứng backend vào UI/API job của khách hàng. Thay vào đó, hiển thị kế hoạch xử lý GPU và chi phí ở cấp sản phẩm.

## 4. Hàng đợi bền vững, idempotency và khôi phục

Mỗi bản ghi GPU job phải có:

- `id`, `owner_id`, `execution_mode` (`managed_queue` hoặc `direct_rental`), idempotency key, phiên bản request/profile/schema và timestamp;
- Trạng thái (`preflight`, `queued`, `provisioning`, `ready`, `running`, `cancelling`, `completed`, `failed`, `cancelled`, `recoverable`);
- Công đoạn hiện tại, số thứ tự sự kiện tăng đơn điệu, tiến độ/thông báo, heartbeat, số lần thử và ID/thời điểm hết hạn worker lease;
- Phiên bản pipeline/model/công cụ đã ghim, artifact key đầu vào/đầu ra theo công đoạn, kết quả QA và mã lỗi có cấu trúc;
- Khoản chi được giữ trước, tham chiếu sổ cái sử dụng và chi phí thực đã đối soát cuối cùng;
- Khoảng thời gian cho chờ hàng đợi, cấp phát pod, khởi động/health readiness, tải/nạp model, từng công đoạn pipeline, chờ duyệt, QA cuối, tải lên/giao kết quả và tổng thời gian; ghi cả thời gian thực lẫn thời gian GPU hoạt động nếu đo được.

Quy tắc khôi phục:

- Ban đầu chỉ cho phép một GPU lease hoạt động. Nhận job một cách giao dịch; worker phải gia hạn lease và heartbeat. Lease hết hạn chuyển sang trạng thái có thể khôi phục, không tự động tạo lần render thứ hai chạy đồng thời.
- Trước khi bắt đầu công đoạn tốn kém, lưu đầu vào, model/profile chính xác và attempt ID. Khi thành công, lưu artifact đầu ra và trạng thái hoàn tất công đoạn trước khi chuyển tiếp.
- Khi pod/server khởi động lại, tiếp tục từ checkpoint đã xác minh gần nhất. Nếu chưa rõ thao tác đã hoàn tất hay chưa, kiểm tra artifact/trạng thái nhà cung cấp trước khi thử lại để tránh generation tính phí trùng.
- Chỉ thử lại công đoạn/cảnh lỗi với số lần và mức chi tối đa hữu hạn cho từng công đoạn. Mặc định không chạy lại toàn video.
- Hủy phải đánh dấu job ngay, dừng điều phối công đoạn mới, yêu cầu worker/nhà cung cấp đang chạy dừng, ghi lại tác vụ không thể ngắt, giải phóng lease và đối soát phí.
- Chỉ giữ artifact job lỗi trong thời gian chẩn đoán ngắn, chỉ chủ sở hữu được truy cập; che prompt/secret khỏi log. Khi thử lại, dùng cùng profile đã ghim, trừ khi người dùng chủ động chọn profile mới.

## 5. Vòng đời và trạng thái sẵn sàng của worker A40

- Dịch vụ hàng đợi/điều khiển không được tính là suy luận GPU. Cả hai chế độ cấp worker cho công đoạn dùng GPU và có thể gắn Global Volume đã xác minh làm cache model/runtime. `direct_rental` gắn worker với job khách và gửi job khi worker/model sẵn sàng, không chờ hàng đợi GPU Montage; `managed_queue` nhận job theo thứ tự và tự cấp phát/đánh thức worker.
- Vòng đời/tắt worker khác nhau theo lựa chọn: thuê trực tiếp phải hiển thị thời gian thuê, phí và cách dừng/giữ máy; chế độ quản lý tự dừng worker sau khoảng rảnh đã cấu hình khi không còn job hoạt động.
- Không nhận việc cho đến khi health check xác minh model/tên GPU, khả năng tương thích driver/CUDA, template digest, volume đã gắn, dung lượng đĩa trống, revision model bắt buộc, API Wan2GP, phiên bản worker và khả năng encoder.
- Mỗi lần chỉ xếp lịch một model nặng. Giải phóng vùng nhớ model giữa các giai đoạn agent, ảnh, video, giọng nói/nhạc và QA; dừng công đoạn nếu VRAM trống đo được thấp hơn ngưỡng an toàn của profile.
- Công đoạn được cấu hình là chạy GPU phải xác minh thực tế đang dùng GPU. Không âm thầm fallback sang CPU cho suy luận/tạo nội dung hoặc mã hóa theo GPU profile; nếu GPU không khả dụng, làm công đoạn thất bại và giải thích rõ cho người dùng. Điều phối hàng đợi, lưu trữ, truyền mạng và thao tác filesystem thông thường có thể dùng CPU vì chúng không phải suy luận/render media.
- Giữ trạng thái hàng đợi bền vững bên ngoài pod tạm thời. Mất pod không được làm mất hàng đợi, sổ cái sử dụng hoặc artifact đã hoàn tất.
- Ghi template digest và profile revision trong mỗi job. Chỉ đưa cập nhật template/model thành mặc định sau khi triển khai thử và benchmark.

Phiên GPU workspace phải có lifecycle độc lập với vòng đời job: lúc cấp máy có thể hiện `Đang chuẩn bị`; chỉ đánh dấu `Sẵn sàng` sau health check Qwen và các tool edit. Khi khách biên tập, Pod được giữ nóng và lease tiếp tục tính phí theo chính sách đã xác nhận. Khi dừng phiên, dừng lease sau khi flush/sync dữ liệu Montage đã lưu bền; không xóa model cache trên Global Volume hay project/artifact của khách.

## 6. Hành vi hiển thị cho khách hàng

- Trước khi gửi, hiển thị pipeline, chế độ đã chọn (thuê trực tiếp/hàng đợi), tên GPU profile/model, thông số đầu ra, lưu ý cấp máy/khởi động lạnh, thời hạn lưu trữ, khoản phí tối đa ước tính và nguyên nhân có thể dẫn đến thử lại. Chế độ trực tiếp phải nêu thời gian thuê và đơn giá trước khi khách xác nhận.
- Khi đang chạy, hiển thị trạng thái cấp GPU, vị trí hàng đợi nếu thuộc chế độ quản lý, công đoạn hiện tại, checkpoint, thời gian đã chạy, chi phí ước tính so với thực tế và lý do lỗi có thể xử lý. Tách thời gian chờ cấp máy, chờ hàng đợi/duyệt và GPU đang render; không hiển thị thời gian chờ như tốc độ render. Không để job hiển thị 95% nếu đã lỗi preflight hoặc chưa tạo artifact.
- Khi hoàn tất, xác minh file cuối phát được và đưa file vào project/thư viện Montage cùng bộ chọn Publish. Chỉ sau đó mới đánh dấu GPU job hoàn tất.
- Cho khách hàng các nút hủy, tải xuống, xóa đầu ra và thử lại công đoạn lỗi đủ điều kiện. Không để lộ hostname nhà cung cấp, ánh xạ phần cứng, ID volume, đường dẫn cache model hoặc dữ liệu khách hàng khác.
- Cung cấp cho quản trị viên phân tích thời gian từng job và dashboard tổng hợp theo profile để xác định công đoạn chậm và chỉ so sánh đầu ra đã qua QA.

## 7. Tối ưu thời gian và chất lượng

- Ghi khoảng thời gian từng công đoạn cùng job/profile/model/template revision. Bao gồm chờ hàng đợi, khởi động lạnh, tải/nạp model, suy luận/tạo nội dung, ghép/mã hóa, QA, truyền tải, chờ người duyệt và tổng thời gian; báo cáo riêng thời gian xử lý chủ động và thời gian khách chờ.
- Theo dõi p50 và p95 theo pipeline, thời lượng/độ phân giải đầu ra, profile/model revision và trạng thái QA thành công. Tính cả job lỗi/thử lại để profile nhanh nhưng hay lỗi không bị hiểu nhầm là tối ưu.
- Benchmark từng profile trên bộ đầu vào đại diện cố định. Ghép thời gian/chi phí trực tiếp với điểm QA về độ trung thực hình ảnh, độ rõ/đồng bộ âm thanh, độ chính xác phụ đề, khả năng phát và số lần khách sửa/thử lại.
- Chỉ tối ưu sau khi xác định công đoạn chậm. Biện pháp có thể gồm chính sách khởi động nóng/lạnh model, gom nhóm cảnh, lấy mẫu khung, preview chi phí thấp, xử lý CPU song song, mã hóa NVENC và chỉ thử lại cảnh lỗi. Giữ nguyên cổng chất lượng khi so sánh profile.
- Mọi thay đổi profile chất lượng/tốc độ phải được khai báo và quản lý phiên bản. Khách hàng có thể chọn tốc độ/chất lượng ở nơi có ý nghĩa; không âm thầm giảm độ phân giải, số khung hình, chất lượng âm thanh hoặc QA để cải thiện chỉ số thời gian.
- Hiển thị khoảng thời gian ước tính dựa trên các job tương tự đã thành công trước đây, gồm cả thời gian chờ/khởi động. Ghi rõ đây là ước tính và cập nhật bằng số liệu production; không hứa thời gian render cố định trước khi có dữ liệu benchmark.

## 8. Cấu hình máy chủ bắt buộc trước khi bật

Dùng thiết lập phía máy chủ tường minh cho template ID/digest, Global Network Volume ID/region/trạng thái sẵn sàng, database hàng đợi/backend lease, worker health URL, A40 profile được hỗ trợ, giới hạn request tối đa, hạn mức hàng đợi theo chủ sở hữu, chính sách dừng worker, đơn giá/mức tính tối thiểu của nhà cung cấp, hạn mức/thời hạn lưu trữ, mức chi tối đa mỗi job, giữ trước/đối soát phí, thời gian lưu timing span và benchmark/QA profile version. UI GPU phải tiếp tục tắt trừ khi mọi thiết lập bắt buộc và readiness check đều đạt.

Dùng thiết lập phía máy chủ tường minh cho template ID/digest, Global Network Volume ID/region/trạng thái sẵn sàng, database hàng đợi/backend lease, worker health URL, A40 profile được hỗ trợ, giới hạn request tối đa, hạn mức hàng đợi theo chủ sở hữu, chính sách dừng worker, đơn giá/mức tính tối thiểu của nhà cung cấp, hạn mức/thời hạn lưu trữ, mức chi tối đa mỗi job và cơ chế giữ trước/đối soát phí. UI GPU phải tiếp tục tắt trừ khi mọi thiết lập bắt buộc và readiness check đều đạt.
