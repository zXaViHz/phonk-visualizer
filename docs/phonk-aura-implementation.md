# Preset phonk AURA trong Aura Studio

## Sử dụng

1. Mở Studio bằng START.cmd. Chọn **Preset hiệu ứng → phonk AURA**.
2. Thêm thumbnail và nhạc. Thumbnail cung cấp cả bìa và nền. Mục **Bìa riêng** và **Nền riêng** có thể ghi đè từng lớp; nút **Dùng ảnh thumbnail** trả lớp đó về ảnh chính. Nền video lặp theo thời gian của playlist.
3. Nhấn phát hoặc tua. **Giữ màu ảnh gốc** dùng màu của media cho cả nền và bìa. **Đen trắng** đặt độ bão hòa của hai lớp về 0. Hai nút giữ các chỉnh sửa âm thanh, bố cục và màu sóng hiện tại. Với dự án cũ đang đen trắng, bấm **Giữ màu ảnh gốc** để đổi. Có thể chỉnh riêng từng lớp trong **Nền**, **Bìa** và **Sóng**.
4. Chọn độ phân giải và FPS ở **Xuất video** trong bảng preset. Dùng nút xuất thử của Studio trước khi dựng toàn bộ playlist.
5. Dự án tự lưu trong trình duyệt. Có thể lưu preset theo tên, khôi phục mặc định, xuất hoặc nhập JSON phiên bản 2. ID media trong JSON trỏ đến thư viện tải lên trên máy hiện tại.

## Dữ liệu và kết xuất

Ảnh nền, sprite bìa và chữ được xử lý một lần cho mỗi cấu hình lớp. Video nền được crop hoặc pad, chỉnh màu và mã hóa một lần khi tạo preview. Khi xuất, worker có thể dùng lại các lớp đã lưu. Spectrum và pulse đọc cùng bộ dữ liệu phân tích theo ID nhạc và timestamp. Bộ phân tích chia đoạn 10 giây, khởi tạo lại với tối đa 4 giây nhạc đệm trước mỗi đoạn. Renderer gửi từng khung cho FFmpeg. Việc ghép hình vẫn dùng CPU ngay cả khi chọn bộ mã hóa GPU.

Cấu hình mặc định, thứ tự các lớp, thông số phổ và giới hạn đo từ nguồn được mô tả trong [phân tích tham chiếu](phonk-aura-reference-analysis.md) và [preset JSON](../phonk-aura.defaults.json).

## Kiểm chứng

| Kiểm tra thực tế | Kết quả |
|---|---|
| Đổi thumbnail trong Chrome headless | Hai ảnh đầu vào tạo hai Canvas khác nhau |
| Phát, dừng, tua, tải lại | Phổ có tín hiệu ở 0,5 s, dự án và nền video phục hồi; không có lỗi console trong kịch bản |
| Tốc độ preview mặc định | Chrome headless trên máy Studio ghi nhận 90 lần vẽ trong 1,515 s khi phát nhạc ở 1080p, khoảng 59 fps. Phép đo dùng một ảnh tĩnh và một đoạn âm thanh thử |
| Canvas so với MP4 CPU tại giây 0,5 | Hai khung RGB 1920 × 1080. Sai số tuyệt đối trung bình 0,755/255; phân vị 99 là 10/255 |
| Job MP4 gồm hình và audio | FFprobe xác nhận 720p, 1080p, 1440p, 2160p, mỗi cỡ ở 30 và 60 fps (clip 0,3 s) |
| Video nền | Clip 0,4 s làm nền cho MP4 0,8 s |
| Nhạc dài | Nguồn FLAC 2 giờ 2 giây. Đọc được phổ tại mốc 2 giờ và xuất thử 60 giây ở 720p/24 fps |
| Preset tùy chỉnh trong Chrome | Nạp JSON đổi màu và biên độ, lưu theo tên, reset, nạp lại rồi xuất JSON đúng giá trị |
| Hồi quy Studio | Ngày 05/12/2026, bộ 83 test chạy trong 319,5 s với FFmpeg 9.1 và Chrome. 82 đạt, 1 bỏ qua, 0 lỗi |
| Test riêng | Ba bài kiểm tra mặc định JSON, thay thumbnail và phổ tại ranh giới đoạn |

Chưa đo tốc độ preview với mọi GPU hoặc nền video, xuất trọn 2 giờ ở 4K hoặc so khớp beat từng khung với audio gốc YouTube. Bộ lọc và FFT gốc của tác giả chưa xác định. Phép so Canvas–MP4 dùng ảnh và nhạc thử cục bộ.

## Các tệp tham gia triển khai

- Thêm bộ preset: `phonk_aura_settings.py`, `phonk_aura.py`, `web/phonk_aura.js`, `phonk-aura.defaults.json`.
- Giao diện và API: `web/index.html`, `web/app.js`, `web/style.css`, `web_server.py`.
- Xuất và quản lý media: `web_worker.py`, `video_renderer.py`, `web_resources.py`. Đường tương thích cũ có trong `config.py`, `layout_builder.py`, `techno_visualizer.py`.
- Đóng gói: `build_portable.py`, `zip_portable.py`.
- Kiểm chứng và tài liệu: `tests/test_phonk_aura.py`, `docs/phonk-aura-reference-analysis.md`, `docs/phonk-aura-layout.svg`, `docs/phonk-aura-implementation.md`.
