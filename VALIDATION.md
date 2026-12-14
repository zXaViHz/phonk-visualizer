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
# Techno CPU export speed — 2026-11-26

## Actual Cyber / aligned VEED job follow-up

Read-only inspection of the active user job found `techno_mix`, effect `cyber`, style `veed_formation_thin_aligned`, white accent, bounce 1.2, sensitivity 1.35, shake 0.2, CPU fast, 1080p30, no timeline. Its FFmpeg log reported about 5.34x with zero dropped/duplicated frames. It used a full-frame 1920x1080 RGBA pipe, unlike the earlier 7.50x Mirror fixture. The Mirror result is not an equivalent benchmark of this user's configuration.

Added exact indexed transport for the two aligned VEED bar styles. The original drawing canvas and all beat/math/encoder settings remain intact. Those styles draw primary@242 alpha only; index 1 represents that exact RGBA value and index 3 carries the invisible green beat marker. Crop above 0.52 of original HUD height (even boundary) stays outside bars whose maximum extent starts at 0.53. Cyber 1080p transport drops from 8,294,400 bytes/frame to 999,424 bytes/frame including the palette (88% less); the full-frame background shake still runs. Python and browser geometry metadata agree. Other styles retain their paths.

Same real artwork, audio and settings, alternating 30-second runs while the user's original render continued: old 10.129/10.417 s, new 6.834/6.921 s; mean 10.273 → 6.878 s, **33% less wall time**. Absolute rates (about 2.92 → 4.36x) are affected by concurrent rendering and are not a solo-speed promise. No user job was cancelled, restarted, or edited. Evidence: `.validation/actual-cyber-transport/results.json`.

A separate lossless-encoding A/B on the same real artwork/audio/settings compared all 90 decoded 1080p YUV420 frames: **279,936,000 components, zero differences**. Evidence: `.validation/actual-cyber-fidelity/pixel-comparison.json`. The new regression covers both aligned styles, mix/cyber, 720p/1080p, white/pink, maximum bounce/sensitivity/shake: decoded palette transport reconstructs the full RGBA HUD exactly, including beat markers. All 12 Techno Mix tests passed in 19.4 s while the original render was active.

All seven additional affected checks passed in 155.627 s: FFT/PCM and pulse parity, expanded browser/Python geometry parity, all 15 VEED colors, draft/fast presets, clipped-bass containment, and the pairwise style/color/mode/effect/preset browser-to-MP4 matrix. These ran at below-normal process priority while the user render continued. Log: `.validation/veed-affected.log`. JavaScript syntax and diff whitespace checks passed. The full 79-test run below predates this aligned-VEED-specific change; it was not repeated wholesale.

## Follow-up: transport crop and 6–9x target

Legacy bottom-style transport now uses 0.32 of HUD height plus four guard pixels at all resolutions, rather than 0.68 at HD sizes. At 1080p the transported strip falls from 298 to 144 rows (51.7% fewer pixel bytes); 720p falls from 200 to 98 rows. Geometry stays even for YUV420 chroma. Removed the duplicate Python crop helper and synchronized the JavaScript geometry contract. No change to the FFT, kick envelope, bounce, sensitivity, shake trajectory, video dimensions, FPS, or encoder parameters in this follow-up. VEED/cyber styles keep their existing bounds.

`test_compact_hd_transport_preserves_every_pixel_at_maximum_controls` verifies all four legacy styles at 720p/24fps and 1080p/30fps, bounce 2, sensitivity 2, shake 1.5: reconstructing the compact RGBA transport matches every pixel and beat marker in the full HUD. Real lossless-compositor A/B runs cover bars/blocks/wave/mirror, both resolutions and shake 0/1.5 with timeline enabled: all 16 cases passed; 14 were pixel-identical, two 720p cases differed in just one chroma component by one 8-bit level. Evidence: `.validation/fidelity-round2/results.json`.

Two 120-second renderer runs per version with timeline enabled, mirror, shake 0.8, bounce 1.7 and sensitivity 1.6: old strip 15.278/15.617 s, compact strip 15.337/14.336 s. Means 15.447 → 14.837 s (about 4% improvement, within a small local sample), giving 7.82–8.37x for the new runs. Output size stayed approximately 124.46 MB. Evidence: `.validation/long-round2/results.json`. Thread count, larger pipe, zerolatency and AMD experiments did not reliably beat CPU defaults and were not adopted.

An isolated web API full job (120-second synthetic audio and fixture artwork) completed in **15.996 seconds, 7.50x**, measured from POST /api/jobs until completed, including preparation but excluding uploads. Settings used `techno_mix`, mirror, accent #FF3366, bounce 1.7, sensitivity 1.6, shake 0.8, fast, auto → libx264, timeline width 82 and offset -15 with bar/timers shown. The completed job retained every supplied setting. FFprobe confirmed H.264 1920x1080/30fps, 3,600 frames, duration 120s, AAC stereo. Download byte ranges returned HTTP 206 and the requested 128 bytes. Evidence: `.validation/api-long-round2/results.json`. This establishes the 6–9x target for that local fixture, not all artwork, effects, audio or hour-long mixes.

Final complete discovery with real FFmpeg, Playwright and headless Chrome: **79 tests in 264.168 seconds, OK (78 passed, one skipped for Windows symlink privileges)**. This includes the full browser style/color/effect/preset matrix, clipped bass, silence, browser-to-MP4 parity and reference rubric, plus the new maximum-control crop regression. `node tests/test_techno_preview.cjs` and JavaScript syntax checks passed. Log: `.validation/round2-tests.log`.

Fast Techno exports now use x264 `ultrafast` instead of `superfast`, retaining CRF 21, VBV maxrate 8M/bufsize 16M, 1080p30 and AAC stereo 192k. Balanced, draft and GPU encoder settings are unchanged. The browser copy describes speed and quality tradeoffs without fixed hardware-specific speed promises.

Sequential A/B benchmark, same 24-second synthetic kick audio and artwork, mirror style, shake 0.8, timeline disabled: superfast 7.688/7.664 s; ultrafast 4.404/4.583 s. Mean wall time fell 41.5%; mean output size rose 1.8% (25.580 to 26.042 MB). FFprobe confirmed H.264, 1920x1080, 30/1 fps and 720 frames. This short local CPU benchmark does not establish long-video performance or identical compression quality. Evidence: `.validation/encode-20261126/`.

Initial run before configuring Playwright: 78 tests, 63 passed, one skipped (Windows symlink privilege), 14 browser tests failed because Playwright was not on the module path. All non-browser checks passed. Supplying the existing Playwright installation and Chrome through `NODE_PATH` and `E2E_CHROMIUM_PATH` fixed the environment. The follow-up above records the final complete suite, including the full browser matrix.


## Hard Techno Cyber · 2026-12-14

- Tested on i5-12400F, Radeon RX 580 2048SP, Python 3.11, PyAV 18.1.1, FFmpeg 9.1, CPU x264. The optimized path keeps 1920×1080, 30 fps, H.264 yuv420p, AAC 44.1 kHz stereo at 192 kbps. It applies to Cyber Dual Wave and both aligned VEED styles without a timeline. The existing FFmpeg graph handles other settings.
- Source change inventory: `cyber_mix.c`, `cyber_mix.py`, `video_renderer.py`, `techno_visualizer.py`, `veed_bars_styles.py`, `veed_styles_core.py`, `web_server.py`, `web/app.js`, `web/index.html`, `web/techno_preset.js`, `web/veed_bars_styles.js`, `web/veed_styles_core.js`, `build_portable.py`, `zip_portable.py`, `tests/test_cyber_parity.py`, `tests/e2e_browser_verify.cjs`, `tests/test_techno_mix.py`, `tests/test_web.py`, `README.md`, `VALIDATION.md`. Runtime additions are PyAV under `.runtime/python/Lib/site-packages` and `.runtime/cyber_mix_v3.dll`.
- Corrected the missing Cyber HUD on VEED, aligned lightning seeds, crop, wave phase, 192 control points and gradients. The browser now fetches 30 Hz analysis, with a five-second warm-up on seeks. On a 120 s WAV, 1,200 rows from seconds 0–10, 10–20, 60–70 and 110–120 matched continuous Thin Aligned analysis exactly. Compressed duration metadata, compressed seeking and Web Audio fallback can still differ. Canvas antialiasing, YUV chroma subsampling and lossy compression preclude pixel equality.
- Same 12 s local artwork/audio renderer benchmark, 1080p30 fast, bounce .75, sensitivity .95, shake .25. Dual Wave 2.96× → 7.24×, Thin Aligned 4.67× → 7.57×. These are video seconds per wall second, single runs, and include the change in bitrate. The new CPU path retains CRF 21 but raises VBV 8→32 Mbps. On detailed artwork at frame 300 the mean absolute RGB difference vs Chrome fell from 19.28 to 6.75/255. The 12.173 s download grew from 14.2 MB to 41.4 MB. The quality preset uses CRF 18 and a 48 Mbps ceiling for CPU Cyber.
- Isolated full job after upload, real artwork and 120 s audio excerpt with original Thin Aligned settings: 17.846 s (6.72×), 3,600 frames, both streams 120 s, download 488,165,822 bytes in 0.616 s over loopback. 15–20× was not reached. Re-encoding 720 in-memory frames without effects, audio or muxing measured 9.75–11.17× across 6/10/12/16 x264 threads. This is a comparison, not a universal hardware ceiling.
- 78-test run including 15-style web/export parity: 77 passed, one Windows symlink privilege skip. The expanded two-test Cyber module also passed, including a seek across 10 s, 21 Canvas vs downloaded MP4 frame comparisons, HTTP 206, 48 frames per clip and native-path checks. Six additional exports with native acceleration disabled covered 720p24 and both 1080p30 presets. Chrome static smoke and Node preview checks passed.
- Local evidence: `.validation/cyber-final-tests.log`, `.validation/cyber-dec/actual.json`, `.validation/cyber-dec/actual-ffmpeg.log`, `.validation/cyber-dec/actual.mp4`. The 60:33 job started before final tuning and is excluded from speed comparisons. It completed with 109,004 frames, no dropped/duplicated frames and 10 ms stream duration difference. Start, middle and end decoded correctly.

### Follow-up on M4A and MP4 finalization

The complete 120 s AAC-LC 48 kHz stereo excerpt rendered in 17.920 s (6.70×), 3,600 frames, 491,293,308 bytes, loopback download in 0.575 s. Encoded source/output AAC packet SHA-256 matched. The maximum signal difference across four 10-second windows compared with continuous analysis was 0.000454 on compressed input. MP4 index space is reserved before encoding for direct exports up to four hours, eliminating the second file relocation pass. The six targeted Cyber, encoder and web tests passed after this change. Evidence is in `.validation/cyber-m4a/actual.json`, `.validation/cyber-m4a/actual-ffmpeg.log` and `.validation/cyber-m4a/actual.mp4`.

On 240 in-memory frames the local AMD AMF encoder reached 4.21×, x264 9.40×. Decoded PSNR relative to those input frames was 32.13 vs 36.03 dB respectively. Removing the VBV limit at CRF 19 increased file size and reduced end-to-end performance on the 12 s clip, so the 32 Mbps limit was kept.

### Playlist seeks and transitions

The Cyber preview now uses the ordered playlist clock and preserves FFT and envelope history across tracks. The regression test joins 9.95 s and 1.25 s of PCM, so the transition occurs halfway through frame 298. All 336 Thin Aligned analysis rows agreed with the export FLAC concat timeline within 1e-5. For compressed tracks, upload duration and decoded sample count can differ.

A separate Chrome run uploaded two tracks split at 9.95 s, sought both ways, exported a full MP4 and checked a byte range (HTTP 206). H.264 had 366 frames at 30 fps, audio was 12.173 s. Canvas vs decoded MP4 mean absolute RGB errors at frames 7, 125, 299, 300, 301, 348 and 32 were 2.198, 1.917, 6.648, 6.746, 6.710, 8.313 and 1.906 out of 255. Local evidence is in `.validation/cyber-dec/playlist.mp4` and `.validation/cyber-dec/playlist*.png`.

Final regression run after playlist changes took 160.632 s. Of 81 tests, 80 passed and one was skipped for missing Windows symlink privileges. The separate Chrome static page and Node preview checks passed. FFprobe 9.1 read the playlist MP4 duration successfully.

### Portable v11

The Thin Aligned path caches the geometry of all 96 bars. The v3 compositor uses AVX2 pairwise multiply-adds for this style. The exhaustive blend check matched the previous integer formula for all 16,777,216 pairs of byte values and blend weights. The earlier direct MP4 mux experiment did not show a consistent benefit and is excluded from this release.
