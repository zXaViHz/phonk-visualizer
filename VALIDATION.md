# Validation — 2026-11-04

## Timeline controls — 2026-11-06

Added persistent settings for progress-bar width (40–100%), vertical offset (−100 to +100 px), and elapsed/total labels. The shared timeline layout feeds the still artwork, browser canvas, FFmpeg graph and 720p output; the audio duration continues to drive the timeline. The preview cache key was versioned to render updated layouts. Python source parsing, JavaScript syntax, field wiring, timeline geometry and render-graph label toggling were checked. The running local server had an active user render at 56% with an estimated 4m49s remaining, so it was left untouched; restart to load this version after that export finishes.

## Portable resource packaging — 2026-11-05

Both initial builds and `ZIP_LAI.cmd` repacks include `web_resources.py` and run an import preflight with the packaged interpreter before writing a ZIP. The preflight checks FastAPI, Starlette, Uvicorn, Pillow, NumPy and server/resource/worker modules, rejecting imports resolved outside the portable folder. Extract the entire archive before starting; do not merge it into an older installation. A missing-module traceback alone does not establish that the archive omitted that package; compare the extracted files against `MANIFEST.json` before diagnosing extraction or copying problems.

## Speed-v6 — 2026-11-05

All **27 tests passed** in 12.127 seconds with actual FFmpeg integration. The encoded beat test now checks balanced, fast and native-720p draft outputs, including stronger kicks and quiet gaps. Timeline tests decode mixed-rate mono/stereo WAV/FLAC/MP3 inputs through the generated FFconcat manifest and verify the exact combined PCM sample count, final MP4 duration, moving progress, timers and spectrum. Web tests cover preview/full export, original-upload preservation, range playback/download and cancellation.

Paired benchmarks use the same 30-second real-audio segment, artwork, CPU and three runs per preset: v5 fast median **3.118s**, v6 **2.556s** (18% less rendering time); v5 draft **2.231s**, v6 **1.187s** (47% less). Fast output grows from 8,494,570 to 13,337,279 bytes; draft from 4,337,118 to 6,846,107 bytes. These gains include lighter x264 compression (`ultrafast`, CRF 23); balanced retains `veryfast`, CRF 20. Separately, preparing a six-minute, two-track synthetic FLAC playlist takes **2.468s → 0.445s** in one paired run. This measures audio preparation only. No whole multi-hour time guarantee is inferred. Scripts, baseline source snapshots, output files and JSON are under `.validation/speed-v6/`.

Draft now scales still artwork and decorations once, then draws and composites at 1280×720 throughout. The normal static-background path composites animated effects in a cropped lower strip before one full-frame overlay. Spectrum transport carries an 8-bit alpha plane instead of 32-bit RGBA, retaining the existing beat analysis and neon shape. Multiple tracks are read directly from normalized FLAC files through a generated FFconcat timeline; no full-playlist MP3 encode, lossy intermediate, or merged-file write is needed. Successful web renders remove owned temporary tracks and manifests while preserving uploads. CLI `--keep-temp` retains them for diagnosis.

The initial unchanged baseline test run exposed Windows cancellation leaving an FFmpeg descendant holding `ffmpeg.log`. Each render now has its own Windows Job Object nested under the server's process group. Cancellation terminates and waits for that group's descendants before returning. The full suite passes after this correction. Browser control could not attach because its access host was unavailable; API tests and decoded output frames provide verification, without a claim of interactive browser QA.

## Speed-v5 — 2026-11-05

All **27 tests passed** in 10.29 seconds with actual FFmpeg integration. New checks cover a real 720p/24 fps web export from a single audio upload, preserving the original upload byte-for-byte, skipping audio concat intermediates, GPU capability failure falling back to CPU in Auto mode, and a useful explicit-AMD error. Existing tests verify timers, progress clipping, two-hour timestamps, particles, audio normalization, beat dynamics, cancellation, downloads and packaging. JavaScript syntax passed.

Same 30-second input segment, same supplied 1080p artwork, on i5-12400F / Radeon RX 580 2048SP: old v4 CPU **8.257s**; new CPU balanced **4.257s**; new CPU fast **3.085s**; new CPU draft (720p24) **2.069s**; new AMD fast **7.735s**. The latter four runs use the optimized graph. Diagnostic logs and JSON timings are under `.validation/speed-v5/`. Timings exclude audio preparation and layout, intentionally isolating the renderer. The single-file path separately removes FLAC/MP3 preparation entirely. No whole two-hour performance claim is inferred from these short runs. AMD initialization and actual AMF rendering both succeeded; CPU was faster for this workload and remains the default. Auto checks GPU availability and falls back, without claiming to select by speed.

Full-frame composition now stays YUV420. Still image conversion happens once before a one-frame `loop` filter. Fast mode reduces waveform raster width and interpolates to the same display rectangle while retaining 30 audio-analysis updates per second; draft runs at 24 fps. GPU selection is validated by opening the encoder, rather than just listing compiled codec names. Legacy NVIDIA flags are retained. The single-file audio result explicitly marks its source as non-temporary so worker cleanup cannot delete it. Fast CPU compression can make larger files; UI and README disclose this. Existing project data and completed exports are retained.

## Aura opacity-v4 controls

Final verification on 2026-11-05: all **24 tests passed** in 24.12 seconds with actual FFmpeg integration, covering adjustable heading brightness, MP4 rendering, beat response, upload/preview/download, cancellation and portable packaging. Both frontend JavaScript files pass syntax checks. Windows state reads retry transient sharing violations while render progress is updated.

The default heading opacity is now 50% across web, CLI, worker and compositor. A prominent panel directly below the heading input provides a 10–100% slider, a live percentage, and three quick buttons: 30%, 50%, 80%. Preset selection, slider changes, local persistence and render requests share the same `heading_opacity` setting. The controls are disabled with an explanation for ready thumbnails, whose baked-in text cannot be edited. The broad translucent typography and beat spectrum remain unchanged. Preview cache/versioned frontend assets were advanced to v4; old default values migrate once while explicitly adjusted values are retained.

## Aura soft-v3 typography and ZIP repacking

The latest supplied reference uses broad, oversized translucent AURA lettering. The new default is 30% white opacity, 360 px font size and a 1050 px letter viewport; the rightmost A intentionally extends past the card edge like the reference. The previous dark letter shadow and narrow 700 px fit were removed. Opacity is clamped after resampling so antialiasing does not exceed the selected setting. A magenta-background preview was rendered and visually inspected at `.validation/aura-soft-v3/aura-detail.png`.

Web, CLI and worker defaults now agree at 30%. Preview cache version 3 invalidates earlier renders; the browser migrates the old 78% default once while retaining explicitly adjusted values. The beat-v2 spectrum remains unchanged.

`ZIP_LAI.cmd` uses the embedded Python and `zip_portable.py` to regenerate a complete portable ZIP beside the app folder, without requiring another archiver. It includes runtime/tools/models/font and excludes all input/output media, history, environment files and bytecode. It verifies ZIP CRCs, regenerates the manifest and writes a SHA-256 sidecar. `CACH_ZIP_LAI.txt` explains both the button and Windows' manual ZIP command. Added tests cover inclusion/exclusion and refusing to mislabel an incomplete source folder as portable. Previous sections below describe historical releases.

## Beat-v2 update and portable release

The updated full suite passes **22 tests** (13.10 seconds on this machine), including actual FFmpeg exports and cancellation. `reactive_spectrum.py` reads mono PCM in 1/30-second hops, computes RMS / low-frequency energy and 48 FFT bands, applies a fast attack and short release, and writes one transparent neon layer at a time to the encoder. It does not accumulate audio or video frames for the duration of the mix. Every spectrum peak is tied to a frequency band; there is no time-driven horizontal phase.

An encoded four-second test uses quiet, medium and loud damped 80 Hz kicks separated by silence. Decoded MP4 pixels show wave heights **5 px, 37 px, 107 px, 0 px**, respectively. Assertions require a loud peak over 65 px, medium above quiet, and the silent gap below 8 px. The artifact is `.validation/beat-upgrade/beat-preview.mp4`; individual decoded frames and measurements are kept beside it. Direct DSP tests verify no fabricated motion in silence, rapid decay, stationary frequency peaks and the strength setting. The live preview uses matching band/loudness/attack/release logic in `web/spectrum.js`; JavaScript syntax and a quiet/loud/silence numerical check passed. Browser FFT windowing and display interpolation may differ slightly from the export.

AURA now defaults to 78% opacity, with a soft dark shadow and a 700 px text viewport entirely inside the card. A rendered-image test verifies the brighter default and that the final letter is not clipped. `Độ rõ chữ lớn` and `Độ nảy sóng theo beat` controls persist through project settings and apply to actual MP4 exports. Preview cache version was increased so earlier faint layouts are not reused.

`build_portable.py` packages embedded Python, dependencies, the cached u2netp model, the bundled font, FFmpeg/ffprobe, Windows runtime DLLs and local app source. It uses relative paths in the launcher and Python search file, excludes all user uploads/history/input media, verifies ZIP CRCs, and writes a file-hash manifest and ZIP SHA-256 sidecar. The portable launch target is `AuraStudio/START.cmd`.

The delivered `D:/CODING/releases/AuraStudio-Portable-Windows-x64-Beat-v2.zip` was extracted into a different folder containing spaces, Vietnamese characters and an apostrophe. All 6,171 manifest file hashes matched. Its actual `START.cmd` launched the app with a minimal PATH and intentionally invalid development FFmpeg environment paths; the launcher correctly selected the bundled executables. With outbound proxies pointing at a closed port, the app uploaded image/audio, ran the cached u2netp foreground extraction offline, generated the new layout, and rendered a real three-second 1920×1080 MP4. Byte-range playback returned HTTP 206. New strength/opacity settings were retained in the completed job. The temporary verification server was stopped after testing. The archive's `.verification.json` and `.zip.sha256.txt` sidecars record results and the checksum. No user media/history was included.

## Local Aura Studio web app

The finished web app runs at `http://127.0.0.1:8877` through `start-web.cmd`, using FastAPI, a buildless Vietnamese interface, and the existing Pillow/FFmpeg pipeline. The launcher automatically opens the browser, reuses an existing instance, and chooses the next local port when needed. A lock prevents two render queues from sharing the same data directory.

The complete suite now has **17 passing tests** with real FFmpeg integration enabled. The final run completed in 10.16 seconds. Additional web checks cover:

- Streaming image/audio uploads, image validation and limits, decoded duration metadata, original filenames, WAV/M4A inputs, corrupt-file rejection, unsupported extensions, and invalid asset IDs.
- Local Host/Origin restrictions and static HTML, JavaScript and font delivery.
- Actual preview PNG generation with custom headings/titles; changing the title produces a different image and cache key.
- A real render worker subprocess producing H.264 1920×1080 MP4, exactly two seconds for the test preview. Tracklists retain human-readable uploaded names rather than storage IDs.
- HTTP byte-range playback and download endpoints, progress file generation and persisted job history.
- Cancellation during an active 120-second render stops the owned process tree and prevents video downloads/publication. A second queued render can be cancelled before it starts.
- Restarting the job manager marks an unfinished render as interrupted and preserves its design metadata. Completed videos remain available; interrupted work is rerendered from its saved design, not resumed from an encoded frame.
- A Windows Job Object owns render workers. A dedicated test verifies that closing the owning handle terminates its child process; this also protects against orphan FFmpeg processes if the server console is closed abruptly.

JavaScript syntax and the page's 85 unique element IDs / 59 direct JavaScript bindings were checked. The interface includes image upload, all three title fields, palette/color picker, three image modes, live audio playback/seeking and FFT visualization, track reorder/remove, preview/full render controls, cancellation, error details, result player, MP4/tracklist downloads, local project restoration and render history.

Chrome verification: the initial automation attempt was blocked because the tool could not establish the current URL. On the continued task, the local page opened successfully and its accessibility state and screenshots were inspected. The page displayed the selected 2560×1440 thumbnail and updated custom title in the preview; controls and local URL were present. The user was actively changing the design, so no automated input was sent to that live editing surface. Full browser upload/play/export clicks and narrow-screen screenshots have not been exercised; API integration tests verify the underlying real upload/render/download/cancellation flow. Browser FFT visualization is a live approximation; the rendered 15-second MP4 uses the actual final FFmpeg spectrum.

`pip check` reported no broken requirements. `requirements-lock-win-py311.txt` includes web dependencies; `requirements-dev.txt` adds the HTTP test client. Starlette emits a test-client deprecation warning for httpx, but all assertions pass. No one-hour export or successful NVENC export has been verified; the GPU limitation below still applies.

To install test dependencies on another machine:

```powershell
python -m pip install -r requirements-dev.txt
```

Uploaded assets and render history live under `output/web/` and are intentionally retained for reuse. The app is a local service, not a cloud deployment.

## Earlier CLI and reference checks

Tested on Windows with Python 3.11.9 and the workspace FFmpeg 9.0.2 build. The isolated runtime is `.runtime/python`; installed package versions are recorded in `requirements-lock-win-py311.txt`. `pip check` reports no broken requirements.

The original nine pipeline tests pass:

- Color validation, timestamp boundaries (including 25 hours), hour-format tracklists, filename cleanup, reproducible shuffle, and failed-tool log retention.
- Actual x264 render of a 3.6-second mix from 22.05 kHz mono WAV, 48 kHz stereo FLAC, and 44.1 kHz stereo MP3. Decoded total equals 3.6 seconds after normalization. FFprobe verifies H.264, 1920×1080, 30 fps, yuv420p and AAC stereo at 44.1 kHz.
- Decoded frames verify progress fill changes from grey to neon at the expected position, stays clipped to its viewport, and both elapsed timer and spectrum change with time/audio.
- Actual render with a 01:15:00 total timestamp, purple theme and a looping particle input shorter than the output.
- Preview audio stops decoding after the required tracks and preserves the full mix duration.
- YouTube preset renders at the new card/progress coordinates. Decoded pixels verify that the unfilled grey track stays visible, progress advances, and the shallow spectrum does not add an opaque rectangle above the bottom edge.

## YouTube reference preset update

Inspected actual 1080p frames from 5–10 seconds of the [supplied reference](https://www.youtube.com/watch?v=fsQvT9r0UP8&t=5s). The default CLI style is now `youtube`: 1500×840 card at (210,120), brighter outer blur, bundled Montserrat Black, oversized translucent AURA, bold subtitles, 666×16 rounded progress track, grey timers, and a shallow smoothed green spectrum along the lower border. `--style classic` keeps the previous geometry. `--background-image` supports separate outer artwork when the thumbnail contains text.

Created `output/youtube-style-preview.mp4` and `output/youtube-style-preview.png` for visual comparison. The 15-second clip uses a cropped reference frame, retaining its static knight artwork and title text, with the old player controls removed in the local fixture and our live progress/timer/spectrum rendered over it. Its audio is synthetic pink noise. This comparison clip validates the ready-thumbnail path; it is not a demonstration of recreating the knight artwork from an unrelated photo. The final preview was visually inspected.

Separately ran the actual rembg raw-image path on a synthetic subject with `--style youtube`; verified the enlarged subject sits on the left and the generated condensed Montserrat titles sit on the right. A thresholded alpha bounding box avoids tiny model-mask noise affecting subject placement. The original subject position is blurred in the backdrop before repositioning the cutout. A raw source image without existing text is recommended. No user image or music has been supplied; `input/thumbnail.jpg` remains available for the user's own artwork.

FFprobe confirms the comparison clip is 15.000 seconds, H.264 1920×1080 at 30fps/yuv420p, with stereo AAC at 44.1 kHz. Montserrat's SIL OFL license is bundled with the font. The updated nine-test suite passes with real FFmpeg integration enabled.

Integration fixtures and output paths contain spaces, apostrophes and Vietnamese characters. The font is copied from the absolute Windows font path into the render workspace, avoiding filtergraph path escaping.

Additional manual CLI checks:

- Ready-thumbnail mode rendered a two-second preview through `run.cmd`.
- Raw-image mode downloaded and ran the compact `u2netp` model on a synthetic character fixture, generated layered AURA/DOMINANCE/AURA BOOSTER text, and rendered a one-second preview. The model remains cached under `.runtime/models` for `run.cmd`.
- `--test 15` rendered an actual 15-second preview from a 23.6-second synthetic mix. End-to-end command wall time was approximately 5.85 seconds on this machine. FFprobe reports exactly 15.000 seconds, 1920×1080, 30 fps, H.264/yuv420p and AAC stereo 44.1 kHz.
- Inspected the static raw-mode composition and decoded preview frames: centered card, subject above AURA, subtitles, progress/timer placement, outer blur/vignette, border and bottom-aligned spectrum.
- CLI checks reject nonfinite preview duration and invalid colors, protect an existing MP4 without `--overwrite` (SHA-256 unchanged), run a shuffled dry run without creating output, and reject the unavailable GPU encoder without publishing a video.

Review artifacts (generated, ignored by git):

- `.validation/preview-15s.mp4`
- `.validation/preview-15s.png`
- `.validation/cli-raw.mp4`
- `.validation/.phonk-*/` contains kept layouts, merged audio, graphs and FFmpeg logs.

Limitations:

- NVENC preflight fails on this machine with `Cannot load cuMemAllocAsync` from the installed NVIDIA driver. The CLI reports the encoder failure before normalizing audio. CPU encoding works. A successful GPU encode has not been verified here.
- No complete one-hour render was run. Audio is decoded track by track and video is generated by streaming FFmpeg filters; no whole-mix arrays or frame accumulation are used. Long-run memory behavior has not been measured.
- Fixtures use generated artwork and tones/noise. No user thumbnail or music was supplied. Foreground quality with real artwork depends on the selected rembg model.
- No universal five-second render-time guarantee: hardware, artwork/model and audio inputs affect speed.

To repeat the complete suite in PowerShell:

```powershell
cd D:\CODING\phonk_visualizer
$env:FFMPEG_BINARY = 'D:\CODING\REUP\.tools\ffmpeg\ffmpeg-9.0.2-essentials_build\bin\ffmpeg.exe'
$env:FFPROBE_BINARY = 'D:\CODING\REUP\.tools\ffmpeg\ffmpeg-9.0.2-essentials_build\bin\ffprobe.exe'
$env:PYTHONUTF8 = '1'
.\.runtime\python\python.exe -m unittest discover -s tests -v
```

Without those two environment variables, the logic/store tests run and the real FFmpeg integration tests are skipped. Install `requirements-dev.txt` for the web API tests.
