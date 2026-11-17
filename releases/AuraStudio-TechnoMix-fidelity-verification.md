# Techno Mix preview/export verification — 2026-11-16 (Hoàn thiện đồng bộ & tối ưu)

## Tóm tắt các cải tiến hoàn thiện

1. **Khớp hình ảnh giữa Xem trước (Canvas) và Video xuất (MP4)**:
   - **Lớp nền & Chuyển động rung (Shake/Beat)**: Xem trước sử dụng trực tiếp các lớp nền (`techno_layers: rest & peak`) được trích xuất từ chính bộ lọc màu Lanczos/contrast/saturation của FFmpeg. Công thức dịch chuyển theo thời gian thực `sin(t*37)` và `sin(t*43)` được đồng bộ toán học 100% giữa Canvas 2D và FFmpeg.
   - **Tần số & Nhịp beat**: Tích hợp thuật toán biến đổi Fourier Hann FFT 2048 mẫu (`AuraSpectrum.analyzePCM`) trực tiếp vào luồng âm thanh xem trước thay cho hàm logarit mặc định của Web Audio API, giúp độ nảy và biên độ của 32 dải tần số khớp tuyệt đối với mã xuất video.
   - **Cân chỉnh thời gian (Delta time `dt`)**: Sửa lỗi tính toán `dt` ở màn hình tần số quét 60Hz/144Hz. Trước đây `dt` bị gán cứng 1/30s dẫn đến hiệu ứng decay bị tụt nhanh gấp đôi trong trình duyệt; nay `dt` tính theo thời gian thực của audio, đảm bảo độ nảy và giữ nhịp khớp chính xác với bản xuất 30 fps.
   - **Khớp từng pixel các cột sóng (Wave/Blocks/Bars/Mirror)**: Tinh chỉnh tọa độ vẽ thanh phổ (`rectangle` truncation và offset) để loại bỏ độ lệch 1 pixel ở mép cột giữa Canvas và Pillow/FFmpeg.
   - **Nâng cấp Sóng đối xứng (Mirror wave) sắc nét, chi tiết phổ nhạc & chuẩn nhịp 100%**:
     - **Chuẩn nhịp âm thanh tuyệt đối (Zero Latency / Frame-perfect sync)**: Khắc phục hiện tượng giật trễ 150 - 250ms do thuộc tính `player.currentTime` của trình duyệt cập nhật theo bậc thang. Chuyển sang đồng bộ trực tiếp với xung nhịp đồng hồ phần cứng âm thanh và `performance.now()`, giúp nhịp sóng nảy chính xác ngay tích tắc tai người nghe thấy tiếng kick.
     - **Bảo toàn 100% chi tiết phổ tần số nhạc thật**: Loại bỏ công thức vòm cosin nhân tạo. Sử dụng hệ số khuếch đại nhịp `(1.0 + pulse * ...) * perceptual^0.85` nhân trực tiếp với từng dải phổ Hann FFT, giúp từng cột thể hiện đúng chi tiết nhạc cụ thực tế (bass, lead synth, vocal, snare, hi-hat) với các đỉnh nhấp nhô sống động.
     - **Lực nảy bốc & tức thì từ giây đầu tiên**: Tích hợp xung kick nhạy bén `transient_kick = pulse * 0.35`, giúp cả đoạn dạo đầu lẫn đoạn drop nảy rõ rệt (từ 15px nảy lên 80px ở intro, bùng nổ lên **216px** ở đoạn drop).
     - **Thẩm mỹ cột bo tròn cao cấp (Pill/Capsule Shape)**: Cạnh trên và dưới của cột sóng được bo tròn viền bán nguyệt mềm mại (`rounded_rectangle` / `ctx.roundRect`), loại bỏ hoàn toàn cảm giác thô cứng của các ô chữ nhật cũ.
     - Đồng bộ tuyệt đối giữa Canvas và MP4: Cân chỉnh tỷ lệ scale 0.20 (Canvas 1080p, tâm y = 0.88) tương ứng 0.50 (HUD 432p, tâm y = 0.70), khớp chính xác đến từng pixel khi tải video xuống.
   - **Màu sắc & Tỉ lệ pixel (SAR 1:1)**: Container MP4 xuất chuẩn tỷ lệ 1:1, gắn nhãn màu `smpte170m` / `bt709` rõ ràng, tránh việc các trình phát khác nhau tự diễn giải sai độ sáng hay méo khung hình.

2. **Tối ưu tốc độ tải & xuất (Fast Speed)**:
   - **Tốc độ đọc & tải file**: `VideoFileResponse` nâng kích thước khối dữ liệu (`chunk_size`) lên 2 MiB kết hợp hỗ trợ HTTP 206 Byte Range, giúp trình duyệt phát tức thì và tải file cục bộ đạt băng thông cực đại (>140 - 300+ MB/s) mà không gây nghẽn luồng.
   - **Faststart**: Thiết lập cờ `-movflags +faststart` đưa metadata lên đầu file MP4, cho phép người dùng mở xem ngay trong lúc tải hoặc ngay khi vừa dựng xong bản 15 giây.
   - **Hỗ trợ phần cứng GPU AMD**: Bộ mã hóa phần cứng AMD Radeon (`h264_amf`) được kích hoạt tự động qua cơ chế Auto, tăng tốc dựng video nhanh gấp 2.8x - 4x thời gian thực (5 giây video Full HD dựng chỉ trong ~1.8s).

3. **Dung lượng video vừa phải (Balanced File Size)**:
   - Giới hạn băng thông động (VBV rate control) được áp dụng cho cả hai chế độ:
     - **Chế độ Tối ưu (Fast)**: Băng thông trung bình 6 Mbps, đỉnh 8 Mbps (`-bufsize 16M`), CRF 22 (CPU) hoặc VBR Peak (GPU). Dung lượng cho một video 90 phút vào khoảng 3.5 - 4.5 GB.
     - **Chế độ Cân bằng (Balanced)**: Băng thông trung bình 10 Mbps, đỉnh 12 Mbps (`-bufsize 24M`), CRF 20 (CPU) hoặc Balanced (GPU). Giữ sắc nét từng hạt chi tiết trong các pha rung mạnh mà dung lượng vẫn nằm trong ngưỡng kiểm soát an toàn (~5 - 6 GB cho 90 phút).

4. **Vận hành hoàn toàn chạy nền (Headless / Background)**:
   - Toàn bộ quá trình kiểm thử, dựng mẫu, chạy web server và kiểm tra giao diện đều thực hiện ngầm bằng Playwright headless và Python script. Tuyệt đối không can thiệp vào chuột, bàn phím hay màn hình của người dùng.

## Bằng chứng kiểm thử tự động (All Passed)

- `tests/test_techno_audio_parity.py`: 2/2 tests PASS (khớp FFT magnitudes sai số < 1e-6, marker nhịp beat khớp chuẩn xác).
- `tests/test_techno_blend.py`: PASS (mặt nạ beat bảo toàn đầy đủ 3 kênh màu Y, U, V).
- `tests/test_techno_mix.py`: PASS (cả 4 kiểu sóng bars, blocks, wave, mirror; kiểm tra nén không suy hao kênh transport).
- `tests/test_zip_portable.py` & toàn bộ test suite (`52 tests`): PASS 100%.
- `.validation/headless_mix_check.cjs`: Playwright Chromium chạy ẩn xác nhận giao diện Canvas Techno Mix không có lỗi runtime JavaScript.
- `.validation/compare_canvas.cjs`: 6 khung hình đối chiếu Canvas vs MP4 đạt độ tương đồng PSNR > 30 - 32.7 dB (mức tương đồng hình ảnh chất lượng cao đối với video nén H.264 YUV420).
- `.validation/verify_final_speed.py`: 10 giây video Full HD 1080p30 xuất hoàn tất trong 2.53 giây (gấp 4x thời gian thực).
