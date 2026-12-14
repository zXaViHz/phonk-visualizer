# phonk_visualizer — Tài liệu dự án Aura Studio

Ngày đối chiếu: **30/11/2026**. Tài liệu dựa trên mã nguồn trong `D:\CODING\phonk_visualizer`, cấu hình launcher và các báo cáo kiểm thử có sẵn. Chưa chạy lại ứng dụng hoặc toàn bộ kiểm thử trong lượt soạn tài liệu này. Khi tài liệu cũ khác mã nguồn, các thông số dưới đây ưu tiên mã nguồn.

## 1. Mục đích

Aura Studio là công cụ Python tạo video nhạc từ ảnh và một hoặc nhiều tệp audio. Dự án có giao diện web tiếng Việt chạy cục bộ, CLI, trình thiết kế thumbnail và công cụ đóng gói portable Windows.

Ứng dụng dựng nền/chữ, phân tích âm thanh để tạo sóng và hiệu ứng theo nhạc, xuất MP4 cùng tracklist. Tên bài trong tracklist lấy từ tên file; ứng dụng không nhận diện bài hát trong một bản mix dài.

## 2. Tính năng có trong mã nguồn

- Video Studio: tải ảnh/nhạc, sắp xếp playlist, xáo trộn, xem trước, dựng thử và xuất toàn bộ.
- Chế độ hình ảnh web: `overlay` (giữ ảnh và thêm chữ), `raw` (tách nhân vật), `ready` và `clear` (các nhánh sử dụng ảnh không thêm phần chữ/intro như chế độ overlay).
- Chế độ visualizer web: `phonk`, `techno`, `techno_mix`.
- Techno có các lựa chọn hiệu ứng `pulse`, `glitch`, `dream`, `strobe`, `mix`, `cyber`; worker ánh xạ Techno Mix sang `mix` hoặc `cyber` khi dựng.
- Các kiểu sóng gồm classic, bars, blocks, wave, mirror, cyber_wave và 15 kiểu mang tiền tố `veed_` trong schema API.
- Chỉnh chữ, màu, kích thước/vị trí tiêu đề, phía nhân vật, độ zoom, thanh thời gian, lực sóng, độ nhạy và độ rung theo chế độ.
- Thumbnail Studio tại `/thumbnail`: thiết kế thumbnail trên trình duyệt, xuất PNG và chuyển ảnh sang Video Studio.
- Lưu job, tiến trình và kết quả trên đĩa; có hủy dựng, tải video/tracklist và quản lý tài nguyên.

CLI `main.py` cung cấp các tùy chọn Phonk/Aura. CLI hiện không có tham số `--visualizer-mode` hoặc `--techno-*`; để dùng Techno/Techno Mix hãy dùng web/API.

## 3. Đầu vào, đầu ra và giới hạn

| Hạng mục | Giá trị theo mã nguồn |
| --- | --- |
| Audio | MP3, WAV, FLAC, M4A, AAC, OGG, OPUS |
| Ảnh upload web | JPG, JPEG, PNG, WEBP |
| Giới hạn ảnh web | 30 MiB/tệp và tối đa 20.000.000 pixel |
| Giới hạn audio web | 20 GiB/tệp |
| Playlist một yêu cầu render web | 1–300 tệp |
| Clip thử qua API | Trên 0 đến 60 giây; mặc định 15 giây |
| Video | MP4, H.264, yuv420p |
| Âm thanh xuất | AAC stereo, 44.100 Hz, 192 kbps |
| `fast` | 1920 × 1080, 30 fps |
| `balanced` | 1920 × 1080, 30 fps, ưu tiên chất lượng |
| `draft` | 1280 × 720, 24 fps |

Video đầy đủ theo tổng thời lượng playlist. Clip thử chỉ dựng phần đầu; timeline/tracklist vẫn có thể biểu diễn tổng bản mix. CLI quét các tệp trực tiếp trong thư mục nhạc, sắp theo tên trước khi xáo trộn; không quét đệ quy thư mục con.

## 4. Chạy nhanh trên máy hiện tại

```powershell
cd D:\CODING\phonk_visualizer
.\START.cmd
```

`START.cmd` gọi `start-web.cmd`. Web mặc định mở tại `http://127.0.0.1:8877`; launcher kiểm tra tối đa 20 cổng từ cổng được yêu cầu và có thể mở lại phiên studio đang chạy. Máy chủ bind vào `127.0.0.1`.

Launcher ưu tiên Python theo thứ tự `.venv\Scripts\python.exe`, `.runtime\python\python.exe`, rồi `python` trong PATH. Thư mục hiện có `.runtime/python` và `.runtime/models`.

`run.local.cmd` hiện trỏ FFmpeg/ffprobe sang:

```text
D:\CODING\REUP\.tools\ffmpeg\ffmpeg-9.0.2-essentials_build\bin\ffmpeg.exe
D:\CODING\REUP\.tools\ffmpeg\ffmpeg-9.0.2-essentials_build\bin\ffprobe.exe
```

Đây là cấu hình riêng của máy. Nếu có bộ FFmpeg trong `.tools/ffmpeg/` của dự án, launcher sẽ ưu tiên lại bộ đi kèm sau khi đọc `run.local.cmd`. Khi chuyển thư mục sang máy khác, cần kiểm tra đường dẫn này hoặc dùng gói portable hoàn chỉnh.

Quy trình sử dụng:

1. Chọn ảnh và chế độ xử lý ảnh.
2. Chọn Phonk, Techno hoặc Techno Mix; chỉnh chữ, màu và hiệu ứng.
3. Thêm nhạc, kiểm tra thứ tự playlist.
4. Xem/nghe thử rồi xuất clip 15 giây để kiểm tra.
5. Dựng toàn bộ và tải MP4/tracklist.

Giữ tiến trình máy chủ chạy trong lúc dựng. Đóng tab trình duyệt không đồng nghĩa hủy job; tắt máy chủ có thể làm job gián đoạn. Việc mở lại lịch sử không có nghĩa tiếp tục encode từ khung hình đã dừng.

## 5. Cài từ mã nguồn trên máy mới

Yêu cầu Python 3.11+, FFmpeg và ffprobe. Giao diện chính dùng HTML/CSS/JavaScript thuần; chạy ứng dụng không cần Node/npm.

```powershell
cd D:\CODING\phonk_visualizer
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Các dependency khai báo trực tiếp:

```text
Pillow>=10.4,<13
numpy>=1.26,<3
rembg>=2.0.60,<3
onnxruntime>=1.20,<2
fastapi>=0.115,<1
uvicorn>=0.30,<1
```

Đặt FFmpeg/ffprobe trong PATH hoặc thiết lập `FFMPEG_BINARY`, `FFPROBE_BINARY`. Nếu cấu hình riêng bằng biến môi trường, chạy trực tiếp Python để tránh `run.local.cmd` ghi đè:

```powershell
$env:FFMPEG_BINARY = 'C:\ffmpeg\bin\ffmpeg.exe'
$env:FFPROBE_BINARY = 'C:\ffmpeg\bin\ffprobe.exe'
$env:U2NET_HOME = "$PWD\.runtime\models"
.\.venv\Scripts\python.exe web_server.py
```

Thay đường dẫn FFmpeg bằng vị trí cài thật. Chế độ tách nhân vật dùng rembg, model mặc định `u2netp`; nếu chưa có cache, lần dùng đầu có thể cần tải model. Font Montserrat Black và giấy phép SIL OFL nằm trong `assets/fonts/`.

## 6. Lệnh CLI đã đối chiếu với parser

Đặt ảnh tại `input/thumbnail.jpg` và nhạc tại `input/music/`, hoặc chỉ định đường dẫn khác qua tham số.

Kiểm tra đầu vào mà chưa dựng:

```powershell
.\run.cmd --image "input\thumbnail.jpg" --music-dir "input\music" --dry-run
```

Dựng thử bằng thumbnail đã có chữ:

```powershell
.\run.cmd --image "input\thumbnail.jpg" --music-dir "input\music" --ready-thumbnail --test 15 --encoder cpu --render-preset fast --output "output\preview.mp4"
```

Dựng đầy đủ, giữ ảnh và thêm chữ:

```powershell
.\run.cmd --image "input\thumbnail.jpg" --music-dir "input\music" --text-overlay --heading "AURA" --brand "Empire Phonk" --subtitle "AURA BOOSTER" --color "#0066FF" --encoder cpu --render-preset fast --output "output\aura_mix.mp4"
```

Tách nhân vật, dùng cấu hình ưu tiên chất lượng:

```powershell
.\run.cmd --image "input\thumbnail.jpg" --music-dir "input\music" --raw-image --char-side right --char-zoom 1.35 --encoder cpu --render-preset balanced --output "output\aura_raw.mp4"
```

Các tham số hữu ích khác:

| Tham số | Ý nghĩa |
| --- | --- |
| `--style youtube\|classic` | Bố cục; mặc định `youtube` |
| `--shuffle --seed 42` | Xáo trộn có thể lặp lại |
| `--wave-strength` | Lực sóng 0,5–2,5; mặc định 1,25 |
| `--heading-opacity` | Độ rõ chữ lớn 0,1–1,0; CLI mặc định 0,50 |
| `--background-image` | Ảnh nền ngoài riêng |
| `--encoder auto\|cpu\|amd\|nvidia` | Chọn encoder; CLI mặc định CPU |
| `--gpu` | Tùy chọn cũ, chọn NVIDIA |
| `--render-preset draft` | Bản nháp 720p/24 fps |
| `--keep-temp` | Giữ file trung gian và log |
| `--overwrite` | Cho phép thay video đầu ra đã có |
| `--ffmpeg`, `--ffprobe` | Chỉ định executable cho CLI |

CLI xuất thêm `<tên-video>.tracklist.txt` và `tracklist.txt` trong thư mục đầu ra. Không thêm `--overwrite` nếu cần giữ MP4 đã tồn tại.

## 7. Giá trị mặc định và khác biệt cần biết

| Thiết lập | CLI | Schema API web |
| --- | --- | --- |
| Kiểu bố cục | `youtube` | `youtube` |
| Xử lý ảnh | Ready thumbnail nếu không có cờ | `overlay` |
| Encoder | `cpu` | `auto` |
| Preset render | `fast` | `fast` |
| Chữ lớn | AURA | AURA |
| Brand/title | Empire Phonk | Empire Phonk |
| Dòng phụ | AURA BOOSTER | AURA BOOSTER |
| Độ rõ chữ lớn | 0,50 | 0,30 |
| Phía nhân vật | `right` | `right` |
| Zoom | 1,35 | 1,35 |

Giao diện có thể gửi giá trị đang lưu trong trình duyệt; mặc định schema API không đảm bảo bằng trạng thái giao diện của một phiên đã dùng trước đó.

`config.py` hiện đặt cả card `classic` và `youtube` là **1440 × 810**, vị trí **(240, 135)** trên khung 1920 × 1080. Thông tin card 1500 × 840 trong phần mô tả README cũ không khớp cấu hình hiện tại.

Trong web worker, `auto` ưu tiên CPU nếu máy có từ 8 bộ xử lý logic; các máy khác đi qua hàm dò encoder. Khi GPU lỗi ở các nhánh được xử lý, worker có cơ chế thử encoder khác hoặc dựng lại bằng CPU. Không nên diễn giải `auto` là phép benchmark chọn thiết bị nhanh nhất.

CPU hiện dùng x264 `veryfast`/CRF 20 cho `balanced`, `superfast`/CRF 21 cho Phonk `fast`, `ultrafast`/CRF 21 cho Techno `fast`, và `ultrafast`/CRF 23 cho `draft`. Do đó mô tả mọi chế độ `fast` đều dùng `ultrafast` là chưa chính xác.

## 8. Kiến trúc và cấu trúc thư mục

```text
phonk_visualizer/
├── START.cmd / start-web.cmd   # Mở giao diện web
├── run.cmd / main.py           # CLI
├── config.py                   # Layout, màu, font, executable
├── audio_processor.py          # Quét, đo thời lượng, xử lý playlist
├── layout_builder.py           # Nền, nhân vật và chữ
├── intro_animator.py           # Intro động
├── reactive_spectrum.py        # Sóng Phonk theo âm thanh
├── techno_visualizer.py        # Renderer hiệu ứng Techno
├── veed_styles_core.py         # Logic chung cho các kiểu VEED
├── veed_bars_styles.py         # Các kiểu cột
├── veed_wave_styles.py         # Các kiểu sóng
├── video_renderer.py           # Ghép lớp và encode qua FFmpeg
├── web_server.py               # FastAPI, upload, preview, API
├── web_store.py                # Lưu dữ liệu và quản lý job
├── web_worker.py               # Tiến trình dựng riêng cho job
├── web_resources.py            # Thống kê, dọn tài nguyên
├── web/                       # UI video, thumbnail và preview JS
├── assets/fonts/               # Montserrat Black và giấy phép
├── input/music/                # Nhạc đầu vào CLI
├── output/                     # Sản phẩm và dữ liệu web
├── tests/                      # Kiểm thử Python và trình duyệt
├── .runtime/                   # Python/model và dữ liệu runtime
├── .validation/                # Bằng chứng kiểm thử đã lưu
├── releases/                   # Bản đóng gói đã tạo
├── build_portable.py           # Tạo bản portable
└── zip_portable.py             # Nén lại portable
```

Luồng web: trình duyệt → FastAPI → lưu yêu cầu/job → worker Python → xử lý ảnh/audio → FFmpeg → MP4 và tracklist.

Với một file audio, pipeline dùng trực tiếp file nguồn. Với nhiều file, pipeline chuẩn hóa từng bài sang FLAC rồi đọc playlist, tránh nén cả playlist sang MP3 trung gian. File gốc được giữ lại. Các file audio tạm được dọn sau khi dựng thành công.

Dữ liệu web mặc định nằm tại `output/web/`; `web_server.py --data-dir` cho phép đổi nơi lưu. Thư mục hiện có thêm `.runtime/web_data`; sự tồn tại của thư mục này không làm thay đổi đường dẫn mặc định trong mã.

## 9. API chính

| Method | Đường dẫn | Chức năng |
| --- | --- | --- |
| GET | `/api/health` | Trạng thái công cụ và giới hạn upload |
| PUT | `/api/uploads` | Upload ảnh/audio |
| GET | `/api/uploads/{upload_id}` | Metadata upload |
| GET | `/api/uploads/{upload_id}/file` | Nội dung upload |
| POST | `/api/preview` | Tạo preview bố cục |
| POST | `/api/jobs` | Tạo job preview/full |
| GET | `/api/jobs` | Danh sách job |
| GET | `/api/jobs/{job_id}` | Trạng thái job |
| POST | `/api/jobs/{job_id}/cancel` | Hủy job |
| GET | `/api/jobs/{job_id}/files/{kind}` | Tải `video`, `tracklist` hoặc `layout` |
| GET | `/api/resources` | Thống kê tài nguyên |
| DELETE | `/api/resources/{kind}/{resource_id}` | Xóa tài nguyên được phép |
| POST | `/api/resources/cleanup` | Dọn tài nguyên theo yêu cầu |

API tắt trang Swagger/ReDoc mặc định. Schema yêu cầu nằm trong `Settings`, `PreviewRequest`, `RenderRequest` của `web_server.py`.

## 10. Kiểm thử và bằng chứng hiện có

`tests/` chứa kiểm tra pipeline, API, tài nguyên, transient Phonk, spectrum, vị trí chữ, Techno, VEED, đóng gói, tốc độ và đối chiếu browser/MP4.

Lệnh khám phá kiểm thử Python:

```powershell
.\.runtime\python\python.exe -m unittest discover -s tests -v
```

Để chạy đầy đủ cần dependency phát triển trong `requirements-dev.txt`, FFmpeg/ffprobe và môi trường Node/Playwright/Chrome cho các kiểm tra trình duyệt. Báo cáo có dùng `NODE_PATH` và `E2E_CHROMIUM_PATH` để trỏ tới bộ công cụ đã cài.

Theo `VALIDATION.md`, lượt đầy đủ được ghi nhận ngày 26/11/2026 chạy **79 bài kiểm thử trong 264,168 giây: 78 đạt, 1 bỏ qua do quyền symlink Windows**. Đây là kết quả đã ghi trong dự án, chưa được tái xác nhận trong lượt viết này.

Các phép đo hiệu năng lưu sẵn gồm job API Techno Mix tổng hợp 120 giây hoàn tất khoảng 16 giây và phép đo Cyber + Thin Aligned giảm thời gian trung bình khoảng 33%. Các số này thuộc cấu hình, dữ liệu và điều kiện máy cụ thể; không phải cam kết cho mọi bản mix hoặc video dài.

## 11. Portable và trạng thái bản phát hành

Trong `releases/` hiện có ZIP v2 ngày 11/11/2026 và v10 ngày 17/11/2026, cùng tệp SHA-256. Một số mã nguồn đã được sửa ngày 26/11/2026. Vì vậy chưa có cơ sở coi ZIP v10 là bản chứa toàn bộ thay đổi mới nhất; cần build và kiểm tra lại nếu muốn phân phối mã hiện tại.

`build_portable.py` tạo gói có Python nhúng, dependency, FFmpeg/ffprobe, model và font. `zip_portable.py`/`ZIP_LAI.cmd` dùng để đóng gói lại một bản portable đầy đủ, có kiểm tra runtime và loại dữ liệu cá nhân theo danh sách đóng gói. Chỉ nén thư mục mã nguồn hiện tại không tự biến nó thành bản portable hoàn chỉnh.

## 12. Giới hạn và xử lý lỗi thường gặp

- Thiếu FFmpeg/ffprobe: kiểm tra PATH, biến môi trường, `run.local.cmd` và `.tools/ffmpeg/`.
- Tách nền lần đầu chậm: kiểm tra model trong `.runtime/models`; chất lượng phụ thuộc ảnh và model.
- MP4 đầu ra đã tồn tại trên CLI: đổi tên file hoặc dùng `--overwrite` khi chủ đích thay file.
- Chữ đã có trong pixel ảnh không sửa được qua ô nhập chữ; dùng ảnh chưa có chữ nếu cần tự thiết kế tiêu đề.
- GPU phụ thuộc driver/encoder; CPU có thể nhanh hơn GPU tùy cấu hình và hiệu ứng.
- Preset nhanh có thể tăng dung lượng hoặc giảm hiệu quả nén; `draft` giảm cả độ phân giải và FPS.
- Dữ liệu upload, lịch sử và video được lưu trên đĩa; dùng phần tài nguyên để dọn khi cần dung lượng.
- Chưa chạy lại render thực, kiểm tra GPU hoặc kiểm thử thời lượng nhiều giờ trong lượt soạn tài liệu này.

## 13. Nguồn đối chiếu trong dự án

Các nội dung trên được đối chiếu từ `config.py`, `main.py`, `web_server.py`, `web_worker.py`, `audio_processor.py`, `video_renderer.py`, `start-web.cmd`, `run.cmd`, `run.local.cmd`, `requirements.txt`, `build_portable.py`, `zip_portable.py`, cấu trúc thư mục thực tế, `PROJECT_STRUCTURE.md`, `README.md` và `VALIDATION.md`.
