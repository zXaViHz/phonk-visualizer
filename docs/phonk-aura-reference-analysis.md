# phonk AURA — đối chiếu tham chiếu

Các phép đo bố cục và chuyển động dưới đây thuộc video Berserk. Phần đối chiếu màu theo từng video của kênh nằm trong [bảng màu EpicMix](epicmix-colors.md).

Video dài 20 phút 29 giây (1229,141 s). Chrome giải mã bản phát 854 × 480. Độ phân giải và FPS của bản master thuộc nhóm UNKNOWN. [Video tham chiếu](https://www.youtube.com/watch?v=yy-UWb6GIr4)

## Phương pháp

Đối chiếu ảnh chụp trình phát ở các mốc yêu cầu 5, 15, 30, 60, 300, 600, 900 và 1220 giây. Một số ảnh có vòng tải hoặc giữ nguyên hình sau khi tua. Chỉ dùng chuỗi đang phát ở 4,636–5,701 giây để đo chuyển động. Số liệu dưới đây dùng khung chụp 880 × 495 và quy đổi sang bố cục 1920 × 1080. Bìa che khuất phần giữa sóng.

| Thành phần | X, Y từ góc trái (px ở 1080p) | Rộng × cao | Điểm neo | Độ đục | Lớp | Phân loại |
|---|---|---|---|---|---|---|
| Nền xám tối | 0, 0 | 1920 × 1080 | Giữa | Ảnh phủ kín | 0 | MEASURED |
| Đường sóng trắng | 0, khoảng 540 | 1920 × biến thiên | Đường giữa | Lõi gần trắng | 1 | MEASURED |
| Bìa vuông | khoảng 633, 213 | khoảng 654 × 654 | Giữa (0,5; 0,5) | Gần 1 | 2 | MEASURED |
| Chữ PHONK | khoảng 810, 780 | khoảng 300 × 85 | Trong bìa | Theo hình gốc | Trong lớp 2 | ESTIMATED |
| Dấu hiệu kênh | Góc trên trái và dưới phải | Nhỏ so với bìa | Theo góc | Chưa đo | Trên nền | ESTIMATED |

![Bố cục chuẩn hóa](phonk-aura-layout.svg)

## Sóng và chuyển động

Phần trắng là đường bao đặc liên tục với các thùy phía trên và dưới đường giữa. Hai bên trái/phải có biên độ khác nhau. Trong ảnh chụp 880 × 495, lấy các cột x=2…275 và 607…874, đếm số pixel có kênh đỏ trên 200 trong khoảng y=200…299. Giá trị là độ dày cực đại theo cột ở mỗi bên (MEASURED).

| Thời điểm phát (s) | Trái (px) | Phải (px) |
|---:|---:|---:|
| 4,636 | 17 | 9 |
| 4,941 | 53 | 12 |
| 5,181 | 11 | 4 |
| 5,456 | 21 | 7 |
| 5,701 | 20 | 35 |

Nền tối, phi bão hòa và bìa sáng hơn. Bìa có biến thiên tỉ lệ nhẹ (ESTIMATED). Mặc định giữ vị trí giữa khung, cho phép phóng theo bass. Chữ trong ảnh và biểu trưng góc thuộc bản gốc. Người dùng có thể bật lớp chữ riêng.

| Thông số dựng | Mặc định | Phân loại |
|---|---|---|
| Nền, bìa | Độ sáng nền 0,22 và tương phản 1,15. Mặc định giữ màu media (bão hòa 1). Để tái hiện bản Berserk với ảnh có màu, chọn **Đen trắng** (bão hòa 0) | IMPLEMENTATION |
| Spectrum | 64 điểm tuyến tính 25–350 Hz, đường bao nội suy 512 điểm | IMPLEMENTATION |
| Phân tích | Mono 44,1 kHz, cửa sổ Hann 2048 mẫu, đệm số 0 tới FFT 4096, 60 lần/giây | IMPLEMENTATION |
| Động học | Attack 15 ms, release 100 ms, suy giảm đỉnh 35 ms, biên độ tối đa mỗi phía 11% chiều cao, phóng bìa tối đa 3,5% mặc định | IMPLEMENTATION |
| Tín hiệu gốc | FFT, ánh xạ stereo, đường cong nén, blend và thông số camera của tác giả | UNKNOWN |

Chưa xác minh chuyển cảnh giữa các bài hoặc động học ở đoạn kết. Để so chuyển động từng khung tại những đoạn đó cần bản tham chiếu phát được tại đúng timestamp và cùng đoạn âm thanh.

Đối chiếu bổ sung dùng 264 ảnh mẫu đã lưu của 88 video. Trong 55 video có ít nhất hai mẫu nhận diện được dải sáng gần ngang giữa ở cả hai phía, trung vị độ dày thấp nhất và cao nhất qua các mẫu của từng video lần lượt khoảng 7,4% và 15,6% chiều cao. Phép ước lượng lấy phân vị 95 của bề dày vùng sáng liên tục ở các cột hai bên; họa tiết nền sáng có thể làm tăng kết quả. Ảnh mẫu rời không đo được độ trễ theo tiếng kick.

Ở bản phân tích 6, từng dải tần theo dõi mức bass duy trì trong khoảng 180 ms. Phần năng lượng tăng nhanh tạo đỉnh; bass giữ lâu chỉ còn một đường mảnh. Với hai kick tổng hợp cách nhau 300 ms, kick mạnh đạt đỉnh sau khoảng 50 ms. Biên độ một phía ở 1080p khoảng 23 px cho kick nhẹ và 82 px cho kick mạnh.

So cùng đoạn 05:10–05:20 của một bản mix trong Studio, với thông số mặc định và chỉ tính hai phần sóng nhìn thấy ngoài bìa: độ dày trung vị ở 1080p giảm từ 162 xuống 26 px; phân vị 99 giảm từ 239 xuống 173 px. Các số này mô tả hình học đường sóng trước khi thêm quầng sáng. Với dự án đã lưu, chọn **Áp dụng sóng bắt kick** để nạp lại biên độ và thời gian đáp ứng.
