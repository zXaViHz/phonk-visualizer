# Cấu trúc dự án Aura Studio

## Mở và chạy web

- `START.cmd`: điểm bắt đầu nhanh trên Windows; gọi `start-web.cmd`.
- `start-web.cmd`: cấu hình môi trường portable và chạy `web_server.py`.
- `web_server.py`: API, xem trước, upload và điều phối job.
- `web_worker.py`: xử lý một job render riêng.
- `web/`: giao diện trình duyệt video (`index.html`, `app.js`, `style.css`) và Thumbnail Studio (`thumbnail.html`, `thumbnail.js`, `thumbnail.css`), cùng preset sóng (`spectrum.js`, `techno_preset.js`).
- `/thumbnail`: trang thiết kế thumbnail canvas độc lập; nút gửi ảnh sẽ nạp ảnh PNG vào dự án Video Studio đang lưu trên trình duyệt.

## Xử lý media

- `audio_processor.py`: đọc, chuẩn hóa và ghép nhạc.
- `layout_builder.py`: dựng ảnh nền, chữ và bố cục tĩnh.
- `video_renderer.py`: tạo filter graph và gọi FFmpeg.
- `reactive_spectrum.py`, `techno_visualizer.py`: phân tích nhạc và hiệu ứng sóng.
- `config.py`: đường dẫn, cấu hình và công cụ dùng chung.
- `assets/fonts/`: font và giấy phép đi kèm.

## Kiểm tra và đóng gói

- `tests/`: kiểm tra các module và luồng xử lý.
- `build_portable.py`: tạo gói portable Windows từ mã nguồn.
- `zip_portable.py`, `ZIP_LAI.cmd`: đóng gói lại bản portable đã giải nén, bỏ qua dữ liệu cá nhân.
- `README.md`, `VALIDATION.md`, `CACH_ZIP_LAI.txt`: hướng dẫn sử dụng, kiểm tra và đóng gói.

## Dữ liệu cục bộ

Các mục này phục vụ máy đang phát triển hoặc chứa dữ liệu riêng; không đưa lên Git:

- `.runtime/`: Python nhúng, thư viện và model cần để chạy/đóng gói portable.
- `.tools/`: FFmpeg cục bộ nếu không dùng FFmpeg trong `PATH`.
- `input/music/`: nhạc đầu vào cho CLI.
- `output/web/`: ảnh, nhạc, video, preview và lịch sử của web. Dùng mục **Tài nguyên** trong Aura Studio để dọn dữ liệu này.
- `.validation/`: log và dữ liệu đối chiếu hiệu năng/QA đã tạo.
- `releases/`: ZIP portable và checksum được tạo tại máy.

`__pycache__/` và `*.pyc` là cache Python, có thể xóa hoặc để Python tự tạo lại.
