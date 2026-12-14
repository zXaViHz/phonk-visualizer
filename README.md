# Phonk Visualizer Pipeline

CLI Python tạo video mix Aura/Phonk **1920×1080, 30fps** từ ảnh riêng và thư mục nhạc. Preset mặc định `youtube` được chỉnh theo [video mẫu](https://www.youtube.com/watch?v=fsQvT9r0UP8&t=5s): card lớn 1500×840, nền mờ sáng, nhân vật bên trái, chữ AURA lớn mờ phía sau, hai dòng chữ đậm bên phải, thanh tiến độ bo tròn và đường sóng xanh thấp sát đáy. Hỗ trợ MP3/WAV/FLAC, xáo trộn nhạc, CPU và NVIDIA NVENC.

Font Montserrat Black đã có trong `assets/fonts/`, kèm giấy phép SIL OFL. Preset `classic` giữ bố cục 1440×810 theo đặc tả ban đầu.

Xem [bản đồ cấu trúc dự án](PROJECT_STRUCTURE.md) để tìm nhanh mã nguồn web, bộ dựng video, kiểm tra và dữ liệu cục bộ.

## Bản portable — giải nén rồi bấm START

Bản `AuraStudio-Portable-Windows-x64.zip` kèm Python 3.11, thư viện, FFmpeg/ffprobe, font và model tách nền `u2netp`. Giải nén toàn bộ, mở thư mục `AuraStudio` và nhấp đúp **START.cmd**. Không cần cài Python/FFmpeg/Node hoặc tải model mặc định. Dùng trên Windows 10/11 64-bit; không chạy trực tiếp trong file ZIP. Tệp cá nhân và lịch sử dựng không được đưa vào gói.

### Sóng theo beat và chữ AURA rõ hơn

Sóng phiên bản mới đo năng lượng bass, phổ tần và RMS âm lượng mỗi khung hình. Nhịp mạnh bật lên nhanh, tiếng nhỏ hạ thấp và im lặng thì sóng về sát đáy. Không có pha sóng giả chạy ngang theo thời gian. Đường sóng có viền neon và phần tô mờ, dùng gần trọn vùng cao 120 px ở đáy card. Mặc định **Độ nảy sóng theo beat = 1.25×**, có thể chỉnh từ 0.5× đến 2.5× trên web. Cùng thông số áp dụng khi xuất MP4.

Chữ AURA theo ảnh mẫu mới: **khổ lớn, nét rộng, trắng trong suốt**, hòa màu nền và hơi tràn mép phải của card. Mặc định **50%** để dễ nhìn hơn. Ngay dưới ô “Chữ lớn phía sau”, khung **Độ rõ chữ AURA** cho phép kéo 10–100% hoặc bấm nhanh **Mờ 30% / Vừa 50% / Rõ 80%**. Chọn 25–35% nếu muốn chữ mờ gần mẫu, 50–80% khi ảnh nền nhiều chi tiết. Thay đổi hiện trong preview và được áp dụng khi xuất MP4. Với thumbnail đã có chữ, các thông số này không sửa được chữ đã nằm trong pixel của ảnh; hãy chọn “Giữ ảnh & thêm chữ” để thêm chữ AURA mới.

Trong **Thiết lập video → Chỉnh thanh thời gian**, bạn có thể đổi độ dài thanh, nâng/hạ vị trí và ẩn/hiện thời gian đã chạy cùng tổng thời lượng. Preview và MP4 dùng cùng vị trí. Tổng thời lượng tự lấy từ nhạc để thanh tiến độ luôn khớp video.

### Cách ZIP lại

Trong bản portable đã giải nén, đóng app rồi nhấp đúp **ZIP_LAI.cmd**. ZIP mới được tạo ngay bên ngoài thư mục `AuraStudio`, giữ đủ runtime/model/FFmpeg và tự bỏ qua ảnh, nhạc, video, lịch sử cá nhân. Xem `CACH_ZIP_LAI.txt` để biết cách thao tác thủ công bằng Windows. Khi nén thủ công, phải nén **cả thư mục AuraStudio**, gồm `.runtime` và `.tools`, để người nhận giải nén rồi bấm START là chạy.

### Hard Techno Cyber · 14/12/2026

Chọn **Techno Mix → Hard Techno Cyber → Tối ưu 1080p/30 fps → CPU**. Máy có từ 8 luồng chọn **Tự động** cũng dùng CPU. Với Cyber Dual Wave, VEED Formation Thin Aligned và Formation Aligned, ứng dụng ghép trực tiếp từng khung YUV vào bộ mã hóa khi có PyAV và thư viện AVX2. Cần tắt thanh thời gian để dùng đường dựng này. Các máy khác vẫn dựng bằng FFmpeg. Số đo bản 26/11 bên dưới là lịch sử của bản cũ.

Tín hiệu preview lấy theo đoạn 10 giây, có 5 giây phân tích trước mốc tua. Trong lúc chưa có dữ liệu, preview dùng Web Audio. Với ba kiểu sóng trên, preview tính nhịp liên tục theo thứ tự playlist, kể cả khi chuyển bài giữa hai khung hình. Thời lượng khai báo của nhạc nén có thể lệch số mẫu giải mã thực tế. Cyber 1080p dùng giới hạn VBV CPU 10 Mbps ở Tối ưu (CRF 23, bật CABAC/deblock/8x8dct, bframes=0 để tăng tốc) và 16 Mbps ở Ưu tiên chất lượng (CRF 20) để giữ chi tiết mà dung lượng gọn (~3,6–4,5 GB/giờ). Kiểu **VEED · Formation Thin Aligned** giữ khung HUD góc và bỏ hai tia điện giật ở góc trên. Dung lượng thực phụ thuộc vào chuyển động. H.264 4:2:0 vẫn nén mất dữ liệu.

Khi xuất nguyên bài M4A chỉ chứa một luồng AAC-LC stereo 44,1 hoặc 48 kHz bắt đầu từ giây 0, đường dựng CPU trực tiếp giữ nguyên gói âm thanh. Khi cắt bản thử, ghép nhiều bài hoặc nguồn không phù hợp, ứng dụng mã hóa AAC stereo 44,1 kHz ở 192 kbps. MP4 có bảng chỉ mục ở đầu để xem và tua ngay khi mở.

Bản chạy cục bộ đã cài PyAV. Khi dựng lại từ mã nguồn trên Windows x64, dùng Python 3.11 cùng kiến trúc với Python nhúng và Zig có trong PATH, chạy ở gốc dự án khi chưa xuất video.

```powershell
python -m pip install --only-binary=:all: --target .runtime/python/Lib/site-packages av==18.1.1
zig cc -O3 -march=x86_64_v3 -shared cyber_mix.c -o .runtime/cyber_mix_v3.dll
```

Kiểm tra bằng `tests/test_cyber_parity.py` với FFmpeg, FFprobe, Node, Playwright và biến `E2E_CHROMIUM_PATH` trỏ đến Chrome. Bài kiểm thử chạy server riêng, tự đóng, tải MP4 qua API và so Canvas cùng ảnh, nhạc, FPS và timestamp.

### Techno Mix: xuất nhanh hơn (26/11/2026)

**Cyber + VEED Formation Thin Aligned / Formation Aligned:** có tối ưu riêng bằng bảng màu không mất dữ liệu và chỉ truyền vùng chứa cột sóng. Giữ nguyên khung vẽ, màu/alpha, độ rung và beat. Tốc độ 7,5× trong bài đo Mirror bên dưới không đại diện cho mọi kiểu hiệu ứng: Cyber trước đây truyền RGBA toàn màn hình, nặng hơn nhiều. Thử A/B 30 giây bằng ảnh/nhạc/cấu hình thực tế Cyber + Thin Aligned cho thời gian trung bình **10,27 → 6,88 giây (giảm 33%)**. Phép đo chạy trong khi một video khác vẫn đang dựng, nên không dùng các tốc độ tuyệt đối đó để hứa 6–9×. Clip đối chiếu lossless 90 khung hình giống từng pixel. Tối ưu áp dụng cho job mới; không sửa hoặc khởi động lại job đang chạy.

Lượt tối ưu tiếp theo thu gọn phần trong suốt của sóng **bars / blocks / wave / mirror** trước khi truyền sang FFmpeg: vùng sóng 1080p giảm từ 298 xuống 144 hàng pixel (khoảng 52% dữ liệu sóng), không giảm độ phân giải video, FPS, độ cao sóng hay lực rung. Công thức beat và cấu hình nén giữ nguyên. Các kiểu VEED/cyber giữ vùng vẽ riêng để không cắt hiệu ứng.

Đã thử một job **Techno Mix 2 phút qua API web**: hoàn tất trong **16,0 giây (~7,5× thời gian thực)**, gồm chuẩn bị và dựng sau khi upload. Cấu hình thử: Full HD nhanh, Tự động → CPU, mirror, rung 0.8, lực beat 1.7, độ nhạy 1.6, màu hồng, thanh thời gian rộng 82% / lệch -15. MP4 đủ 3.600 khung hình ở 1080p/30fps, có AAC stereo; các giá trị tùy chỉnh được giữ lại và tải theo byte-range hoạt động. Đây là ảnh/âm thanh thử tổng hợp, không cam kết mọi video đều đạt 6–9×. Bằng chứng: `.validation/api-long-round2/results.json`.

Chọn **Tốc độ xuất video → Tối ưu · Full HD 1080p / 30 fps** và **Bộ dựng video → CPU** hoặc **Tự động**. Bộ nén CPU của chế độ Techno dùng `ultrafast` thay cho `superfast`, giữ nguyên độ phân giải, FPS, phân tích beat và hiệu ứng. AAC stereo vẫn ở 192 kbps; bitrate video giữ giới hạn VBV 8 Mbps. Nén nhanh có thể giảm chi tiết khi chuyển động mạnh; chọn **Ưu tiên chất lượng** để dùng cấu hình nén kỹ hơn.

Đo cùng clip thử 24 giây, Techno Mix / mirror, độ rung 0.8, CPU, không thanh thời gian: trung bình hai lượt **7.676 → 4.494 giây**, giảm khoảng **41%** thời gian dựng. File **25.58 → 26.04 MB**, tăng khoảng **1.8%**. Đây là phép đo clip ngắn trên máy hiện tại, chưa phải kết quả cho video dài hoặc mọi kiểu sóng. Log nằm trong `.validation/encode-20261126/`.

Thay đổi giúp video được tạo xong sớm hơn; tốc độ sao chép MP4 về máy còn phụ thuộc dung lượng file và ổ đĩa. Tải lại trang để nhận mô tả mới; các job mới dùng worker mới, job đang chạy giữ cấu hình cũ. Nếu cần nhanh hơn nữa, chọn **Nhanh nhất · HD 720p / 24 fps**, chấp nhận giảm độ chi tiết và độ mượt.

### Xuất video nhanh hơn — bản Speed v6

Tối ưu bổ sung: cộng dồn năng lượng FFT thay cho 48 phép tổng riêng mỗi khung hình, tái sử dụng tọa độ sóng và ghép độ sáng neon bằng Pillow thay cho mảng ảnh trung gian. Không giảm độ phân giải, FPS hoặc bỏ hiệu ứng; kiểm thử đối chiếu lớp sóng cho kết quả giống từng pixel. Đo cùng clip 30 giây, Full HD Nhanh, CPU, trung vị 3 lần trên máy này: **2,393 → 2,165 giây** (giảm khoảng **9,5%**); dung lượng MP4 giữ nguyên **13.337.279 byte**. Đây là phép đo clip ngắn, không phải cam kết cho video dài hoặc máy khác. Các lượt dựng mới trên web tự dùng mã tối ưu vì mỗi lượt khởi chạy worker riêng; lượt đang chạy không thay đổi.

Trên web, chọn **Tốc độ xuất video**:

- **Nhanh · Full HD 1080p / 30 fps**: mặc định, giảm chi phí dựng và dùng nén `ultrafast`. Tệp có thể lớn hơn đáng kể; đường sóng được vẽ ở nửa độ rộng rồi nội suy, vẫn phân tích âm thanh mỗi khung hình.
- **Ưu tiên chất lượng · 1080p / 30 fps**: sóng vẽ đủ độ rộng, nén CRF 20 trên CPU.
- **Nhanh nhất · 720p / 24 fps**: dựng trực tiếp các lớp ở 720p thay vì dựng 1080p rồi thu nhỏ từng khung hình; ít chi tiết và chuyển động kém mượt hơn Full HD.

**Bộ dựng video** hỗ trợ CPU, GPU AMD AMF và NVIDIA NVENC. “Tự động” thử mở encoder GPU rồi dự phòng CPU nếu không có GPU phù hợp; đây là kiểm tra khả năng chạy, không phải phép đo chọn bộ dựng nhanh nhất. Với i5-12400F + RX 580 trên máy kiểm tra, **CPU tối ưu + Nhanh** chạy nhanh hơn AMD, nên CPU là mặc định. GPU cần driver tương thích; không phải máy nào dùng GPU cũng nhanh hơn.

Đo đối chiếu v5/v6 trên máy này, cùng đoạn nhạc 30 giây và cùng ảnh, lấy trung vị 3 lần: Full HD Nhanh **3,118 → 2,556 giây** (giảm **18%**); 720p/24 fps **2,231 → 1,187 giây** (giảm **47%**). Tệp MP4 tương ứng lớn hơn khoảng **57–58%** do nén nhẹ hơn. Chuẩn bị playlist tổng 6 phút, gồm hai file FLAC thử nghiệm: **2,468 → 0,445 giây** (giảm **82%**, riêng bước audio, một lần đo). Đây là phép đo ngắn, chưa phải thời gian xuất video nhiều giờ. Log và phép đo nằm trong `.validation/speed-v6/`.

Bộ giải mã sóng tái tạo timestamp từ số mẫu âm thanh (`asetpts=N/SR/TB`), tránh lỗi `non monotonically increasing dts` khi xuất PCM từ M4A có timestamp trùng hoặc bị làm tròn. Không thay đổi tốc độ phát, cao độ hay bỏ qua lỗi giải mã thực sự.

Với **một file audio**, app dựng trực tiếp từ file gốc. Với nhiều file, app chuẩn hóa từng bài thành FLAC rồi đọc playlist trực tiếp; bỏ bước nén toàn playlist sang MP3 trung gian. Âm thanh được mã hóa AAC một lần trong MP4, file tải lên được giữ nguyên. Các file FLAC tạm được dọn sau khi xuất thành công. Ảnh nền được chuyển màu một lần; chỉ vùng đồng hồ/thanh tiến trình/sóng được ghép động rồi đặt lên nền. Luồng sóng chỉ truyền độ trong suốt, giảm 75% dữ liệu giữa Python và FFmpeg so với RGBA.

CLI tương ứng: `--encoder cpu --render-preset fast`; đổi thành `--render-preset draft` để xuất 720p/24 fps hoặc `--encoder amd` để thử GPU AMD. `--gpu` cũ vẫn dùng NVIDIA.

## Mở giao diện web — cách dễ nhất

**Nhấp đúp `start-web.cmd` trong thư mục dự án.** Chrome/trình duyệt mặc định sẽ tự mở Aura Studio. Hoặc chạy:

```powershell
cd D:\CODING\phonk_visualizer
.\start-web.cmd
```

Web mặc định tại **http://127.0.0.1:8877**. Nếu cổng đang bận, ứng dụng chọn cổng kế tiếp. Nếu studio đã chạy, mở launcher sẽ mở lại giao diện đó.

1. Bấm **Thả ảnh vào đây** để chọn thumbnail của bạn.
2. Sửa **Chữ lớn phía sau**, **Tiêu đề chính**, **Dòng phụ** và chọn màu.
3. Chọn **Preset hiệu ứng**: Phonk giữ kiểu hiện tại; Techno phủ ảnh kín khung, thêm HUD chữ neon, hai hàng sóng đối xứng bung từ giữa ra ngoài và hạt sáng. Chọn thêm Beat Pulse, Digital Glitch, Dream Bloom hoặc Night Drive; chỉnh riêng lực kick, độ rung và độ nhạy sóng.
4. Bấm **Thêm nhạc** hoặc kéo thả một/nhiều tệp audio. Web tự đọc thời lượng và hiện danh sách; dùng mũi tên để đổi thứ tự.
5. Nhấn nút phát dưới khung hình để nghe và xem hiệu ứng trực tiếp từ audio.
6. Bấm **Thử 15 giây** để xuất clip thử, hoặc **Tạo video** để dựng hết nhạc. Khi xong, xem video và tải **MP4** / **tracklist** ngay trên web.

Để tự thiết kế thumbnail theo phong cách Majelpi, mở **Thumbnail Studio** trên thanh điều hướng hoặc vào `http://127.0.0.1:8877/thumbnail`. Chọn ảnh, chỉnh HUD/chữ/màu/zoom/grunge rồi tải PNG 1920×1080; **Dùng trong Video Studio** sẽ tải ảnh vào dự án hiện tại và giữ playlist đã chọn.

Ba cách dùng ảnh:

| Chế độ | Khi dùng |
| --- | --- |
| **Giữ ảnh & thêm chữ** | Mặc định, nhanh; giữ ảnh gốc và thêm các tiêu đề bạn nhập |
| **Tự tách nhân vật, chữ phía sau** | Ảnh chưa có chữ; tách nhân vật sang trái và đặt chữ lớn phía sau như mẫu |
| **Thumbnail đã có chữ** | Giữ nguyên chữ trong ảnh; các ô sửa tiêu đề được tắt vì chữ đã nằm trong pixel của ảnh |

Audio hỗ trợ MP3, WAV, FLAC, M4A, AAC, OGG, OPUS. Một tệp mix dài cũng dùng được. Công cụ phân tích và dựng sóng từ âm thanh; tên bài trong tracklist lấy từ tên file, không dùng dịch vụ nhận diện bài hát. Video có độ dài bằng tổng audio.

Đóng tab không dừng bản dựng. Mở lại sẽ khôi phục ảnh/nhạc đang chọn và tiến trình; **Video đã tạo** lưu các kết quả và cho dùng lại thiết kế. **Hủy dựng** dừng cả worker và FFmpeg. Nếu tắt cửa sổ máy chủ, bản đang chạy được đánh dấu gián đoạn; có thể dùng lại thiết kế để dựng từ đầu.

Giữ cửa sổ máy chủ mở trong lúc xử lý. File tải lên, ảnh xem trước và video nằm tại `output/web/`; audio được đọc/ghi theo luồng. Giới hạn mỗi ảnh 30 MB / 20 megapixel, mỗi audio 20 GB, tối đa 300 tệp cho một bản dựng. Dữ liệu này được giữ trên đĩa để mở lại; cần đủ dung lượng. Dựng một video mỗi lần, các bản khác chờ trong hàng đợi. Lần đầu tách nhân vật có thể tải model rembg; ảnh/nhạc được xử lý cục bộ.

Máy hiện tại đã cài dependencies web. Trên máy mới, cài `requirements.txt`, cấu hình FFmpeg rồi chạy launcher. Không cần Node/npm. `requirements-dev.txt` bổ sung thư viện kiểm thử API.

YouTube split-card intro: the outer background stays still while the 2-second frosted-panel reveal runs inside the card. Choose the character side and crop zoom in Aura Studio. CLI options: `--char-side left|right`, `--char-zoom 1.35`, and `--brand "Empire Phonk"`.

## Dùng ảnh riêng theo phong cách video mẫu

Đặt **ảnh riêng chưa có chữ** tại `input/thumbnail.jpg`, nhạc tại `input/music/`, rồi chạy:

```powershell
.\run.cmd --style youtube --raw-image --test 15 --output output\preview.mp4
```

Xem preview rồi render cả mix:

```powershell
.\run.cmd --style youtube --raw-image --output output\aura_mix.mp4
```

Nhân vật được tách nền và đặt về bên trái, chữ AURA trắng mờ phía sau, DOMINANCE xanh và AURA BOOSTER trắng cỡ lớn. Nên dùng ảnh nhân vật rõ nét, còn đủ đầu/thân và chưa có chữ. Màu sắc, ánh sáng và chi tiết giáp của ảnh đầu vào vẫn quyết định diện mạo; preset không tự biến ảnh khác thành hiệp sĩ xanh.

Nếu ảnh đã có chữ hoàn chỉnh, dùng `--ready-thumbnail`. Có thể truyền `--background-image "anh-nen-khong-chu.jpg"` để dùng ảnh nền riêng cho vùng ngoài card. Điều này giúp nền ngoài không phóng lớn chữ sẵn trong thumbnail.

Clip đối chiếu đã xuất tại `output/youtube-style-preview.mp4`, ảnh tại `output/youtube-style-preview.png`. Clip này sử dụng hình trích từ video tham chiếu và âm thanh tổng hợp để kiểm tra bố cục/hiệu ứng. Ảnh đầu vào mặc định `input/thumbnail.jpg` dành cho ảnh riêng của bạn.

## Chạy trên máy hiện tại

Đã chuẩn bị Python 3.11 riêng trong `.runtime/python`, dependencies và `run.local.cmd` trỏ đến FFmpeg có sẵn trong workspace.

1. Đặt ảnh tại `input/thumbnail.jpg`.
2. Đặt các bài nhạc tại `input/music/`.
3. Chạy bản xem trước:

```powershell
cd D:\CODING\phonk_visualizer
.\run.cmd --test 15 --output output\preview.mp4
```

Render đầy đủ:

```powershell
.\run.cmd --ready-thumbnail --output output\aura_mix.mp4
```

Ảnh thô cần tách nhân vật và thêm chữ:

```powershell
.\run.cmd --raw-image --title "DOMINANCE" --subtitle "AURA BOOSTER" --color "#A020F0"
```

Đặt ảnh tùy ý, nhạc tùy ý:

```powershell
.\run.cmd --image "D:\Art\my thumbnail.jpg" --music-dir "D:\Music\Phonk" --test 15
.\run.cmd --shuffle --seed 42 --color "#00CCFF" --output output\cyan.mp4
.\run.cmd --dry-run
```

## Cài trên máy khác

Cần Python 3.11+ và FFmpeg/ffprobe có `drawtext`, `showfreqs`, `libmp3lame`, `libx264`. Dự án đã kèm font Montserrat Black; có thể thay bằng `--font`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --test 15
```

`requirements-lock-win-py311.txt` ghi lại toàn bộ phiên bản đã kiểm thử; dùng thay `requirements.txt` để tái tạo dependencies trên Windows/Python 3.11.

Nếu FFmpeg chưa nằm trong PATH, truyền `--ffmpeg "C:\tools\ffmpeg.exe" --ffprobe "C:\tools\ffprobe.exe"`, hoặc đặt biến môi trường `FFMPEG_BINARY` và `FFPROBE_BINARY`. `run.local.cmd` chứa đường dẫn riêng của máy hiện tại và không được commit.

Mode ảnh sẵn chỉ cần Pillow và numpy. Mode `--raw-image` cần thêm rembg/onnxruntime; lần đầu tự tải model `u2netp` nhỏ và lưu vào cache rembg. Có thể chọn model khác bằng `--rembg-model u2net`; chất lượng tách phụ thuộc ảnh và model, model lớn tốn thời gian/RAM hơn.

## Tùy chọn

| Cờ | Tác dụng |
| --- | --- |
| `--style youtube` | Phong cách video mẫu, mặc định; neon xanh `#00FF00` |
| `--style classic` | Bố cục ban đầu 1440×810; neon `#00FF55` |
| `--ready-thumbnail` | Giữ chữ có sẵn trong ảnh; chế độ mặc định |
| `--raw-image` | Tách nhân vật, đặt AURA phía sau, thêm hai dòng chữ |
| `--text-overlay` | Giữ ảnh gốc, thêm chữ mà không tách nhân vật |
| `--color "#00FF55"` | Màu neon; có thể dùng đỏ `#FF0033`, tím `#A020F0`, cyan `#00CCFF` |
| `--heading`, `--title`, `--subtitle` | Chữ lớn, tiêu đề chính và dòng phụ trong mode thêm chữ |
| `--wave-strength 1.25` | Độ nảy theo beat/âm lượng, từ 0.5 đến 2.5 |
| `--heading-opacity 0.50` | Độ rõ chữ lớn, từ 0.1 đến 1; mặc định 0.5 |
| `--font PATH` | Font TTF tùy chỉnh |
| `--background-image PATH` | Ảnh nền ngoài riêng, hữu ích khi thumbnail đã có chữ |
| `--shuffle`, `--seed N` | Xáo trộn; seed giúp lặp lại thứ tự |
| `--gpu` | NVENC `p4`, 6 Mbps; kiểm tra encoder/driver trước khi xử lý nhạc |
| `--test 15` | Chỉ giải mã/render phần đầu, tối đa 15 giây |
| `--dry-run` | Kiểm tra đầu vào và liệt kê kế hoạch, không tạo video |
| `--particles PATH` | Lặp video hạt trên nền ngoài card |
| `--no-particles` | Bỏ qua `assets/particles.mp4` tự phát hiện |
| `--keep-temp` | Giữ PNG, MP3 ghép, filtergraph, log trong thư mục `.phonk-*` |
| `--overwrite` | Cho phép thay video đầu ra đã có |

## Thời lượng và đầu ra

Video có thời lượng bằng **tổng các bài trong thư mục**; muốn mix một giờ, cung cấp khoảng một giờ nhạc. Công cụ không tự lặp hoặc kéo giãn bài. Thứ tự mặc định là tên file, không phân biệt hoa thường. Tên tracklist lấy từ tên file và thay dấu gạch dưới bằng khoảng trắng.

`output/aura_mix.mp4` đi kèm `aura_mix.tracklist.txt` và `tracklist.txt`. `tracklist.txt` luôn là bản của lần render thành công gần nhất trong thư mục đó. Bản preview vẫn hiện tổng thời lượng mix và tiến độ tương ứng; mốc các bài chưa giải mã lấy từ ffprobe, có thể lệch nhẹ do padding MP3. Bản đầy đủ đo thời lượng sau chuẩn hóa theo số mẫu để tránh cộng dồn sai số.

Nhạc được chuẩn hóa từng bài thành FLAC stereo 44.1 kHz rồi ghép thành MP3 192 kbps; không đưa cả mix vào RAM. Cần đủ đĩa cho nhạc trung gian và video. Hình tĩnh dùng Pillow, các lớp chuyển động chạy trong FFmpeg. Preset `youtube` có card tại `(210,120)`, thanh tiến độ tại `(1000,765)`, đường sóng thấp được làm mượt sát mép dưới `y=960`. Timer bên trái đếm MM:SS rồi chuyển HH:MM:SS khi đạt một giờ; timer tổng bên phải hiện đủ thời lượng. Preset `classic` giữ vùng phổ tần `(240,825,1440,120)`.

CPU dùng x264 `veryfast`, CRF 20; âm thanh đầu ra AAC 192 kbps, pixel format yuv420p, MP4 faststart. `--test 15` giới hạn thời lượng video; thời gian xử lý thực tế phụ thuộc máy, model tách nền và encoder, không đảm bảo hoàn thành trong 5 giây.

Đầu ra được encode vào file tạm trước khi chuyển sang tên cuối. Khi lỗi hoặc Ctrl+C, giữ thư mục tạm và log để kiểm tra; chạy lại không tự tiếp tục. Mặc định dọn file tạm khi thành công.

## Quản lý tài nguyên Aura Studio

Mở **Tài nguyên** trên thanh điều hướng để xem tên, mã và dung lượng thực tế rồi xóa từng mục sau khi xác nhận:

- **Video và lịch sử**: xóa cả MP4, tracklist, lịch sử, log và thư mục dựng của bản đó.
- **Ảnh và nhạc tải lên**: xóa dữ liệu và metadata; thiết kế cũ dùng tệp này cần tải lên lại. Không xóa tệp gốc ngoài studio.
- **Ảnh tách nền, xem trước và tệp dựng tạm**: xóa cache tách nền, từng bộ xem trước hoặc thư mục `work` của bản dựng đã dừng. Xóa `work` giữ video/tracklist/lịch sử nhưng mất thumbnail và một số dữ liệu chẩn đoán. Dung lượng `work` đã nằm trong tổng bản dựng, không cộng hai lần.

Xóa là vĩnh viễn, không có thùng rác hay dọn tự động hàng loạt. Danh sách và lịch sử được cập nhật sau mỗi thao tác. Chỉ quản lý dữ liệu studio trong `output/web` (hoặc `--data-dir`), không dọn `input`, model hay đầu ra CLI. Tệp tải lên dở dang/không có metadata không được tự động xóa.

Bản dựng chờ/chạy và mọi ảnh/nhạc/cache tách nền đang được dùng đều bị khóa xóa; xem trước bị khóa khi còn bất kỳ bản dựng hoạt động nào (cache cũ chưa lưu liên kết ảnh nguồn). Tạo bản dựng, tạo xem trước và xóa dùng chung khóa để tránh tranh chấp. Trạng thái hỏng sẽ khóa xóa an toàn; liên kết, junction và đường dẫn thoát khỏi vùng dữ liệu bị từ chối. Không sửa trực tiếp thư mục dữ liệu trong lúc studio hoạt động. Nếu tệp đang mở hoặc bị khóa, thao tác có thể chỉ xóa được một phần: thông báo nêu dung lượng đã xóa, giữ metadata lịch sử khi có thể, rồi tải lại và thử lại sau khi đóng tệp. Không có cơ chế hoàn tác các tệp đã xóa thành công.

**Nạp mã máy chủ mới an toàn:** chờ toàn bộ hàng đợi hoàn tất (hoặc chủ động hủy từ giao diện), nhấn `Ctrl+C` trong cửa sổ máy chủ, đợi tiến trình thoát, mở lại `start-web.cmd`, rồi `Ctrl+F5` trong trình duyệt. Chỉ mở lại launcher khi máy chủ cũ còn chạy sẽ mở phiên cũ, không nạp Python mới. Dừng máy chủ giữa chừng sẽ đánh dấu bản dựng đang chạy là gián đoạn.

Kiểm thử tài nguyên chỉ tạo fixture riêng trong `.validation/resources-*`, không khởi động worker hay đụng dữ liệu thật:

```powershell
.\.runtime\python\python.exe -m unittest discover -s tests -p test_resources.py -v
```

## Techno Mix

Chọn trực tiếp **Techno Mix · ảnh và beat** trong **Preset hiệu ứng**. Đây là preset riêng bên cạnh Phonk và Techno · Nocturn Dark. Ảnh chiếm toàn khung, beat nằm ở đáy và không phủ tiêu đề mới.

Mục **Kiểu beat nhạc** có khối nhịp, cột phổ, đường sóng và sóng đối xứng. Kéo **Rung theo beat** từ 0 đến 1.5×; 0 tắt chuyển động ảnh, mức cao tăng zoom và rung. **Lực nảy kick** điều chỉnh phản ứng nhịp; **Độ nhạy sóng** điều chỉnh biên độ beat. Các lựa chọn được lưu theo dự án và dùng cho preview lẫn MP4.

## Kiểm thử

```powershell
.\.runtime\python\python.exe -m unittest discover -s tests -v
```

Xem `VALIDATION.md` để biết phạm vi kiểm tra thực tế.

Tham chiếu: [FFmpeg filters](https://ffmpeg.org/ffmpeg-filters.html), [rembg library](https://github.com/danielgatis/rembg#usage-as-a-library).
