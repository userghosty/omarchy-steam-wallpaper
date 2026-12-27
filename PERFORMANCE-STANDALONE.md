# Standalone video performance

This study compares the video service on `feature/standalone` at `f680f86` with the same renderer after deferring video object creation for stills. The only application change is in [wallpaper.qml](wallpaper.qml). All numbers are local observations. No clean Arch, laptop, battery, multi-GPU or physical 4K display result is implied.

## Findings

- Keep the existing renderer for now. CUDA hardware decode works. The measured Qt path downloads decoded frames and allocates video textures per output. This makes high-resolution sources and duplicate players the most important follow-up targets.
- At 720p30, original Quickshell used 3.50% of a core, 386.1 MiB RSS, 269.6 MiB PSS, 237.1 MiB private and 236.6 MiB GPU memory. Adding a second virtual output increased PSS by 143.9 MiB and GPU memory by 221.5 MiB. The native sharing experiment reduced both, but does not establish a safe QML implementation.
- For a static Gaming mode poster, skipping the inactive player reduced median PSS by 67.7 MiB and saved about a second on the measured still startup path. The change does not address the memory cost of playing video.
- After 90 virtual output cycles and recovery, PSS remained 31.1 MiB above warmup. The evidence does not establish a continuous leak. See [stability](#stability-and-output-changes).

## Environment and test design

- Ryzen 5 3600, amd-pstate-epp performance, GeForce RTX 3060 Ti 8 GiB, NVIDIA 620.85.02. Nested Hyprland 0.57.2 on Omarchy. The host desktop remained active.
- Quickshell 0.3.2.r7.g2b4501a, Qt Multimedia 6.12.1 with FFmpeg 9.1, OWE 0.2.20 and mpv 0.42.0. Qt used NVIDIA OpenGL ES. OWE used OpenGL and libmpv. Both mpv paths reported NVDEC.
- A virtual 1920×1080 output, 60 Hz, scale 1, same compositor configuration per run. A second identical output was added only for multi-output tests. 720p is upscaled, 1080p is native and 3840×2160 is decoded and downscaled. Testing 4K sources here does not measure a 4K scanout.
- Each renderer read the **same local MP4** in each cell. Six-second looping H.264 Constrained Baseline, 8-bit 4:2:0, no audio, fixed frame rate, two-second GOP. Generated test patterns stress motion but do not cover HEVC, AV1, HDR or variable frame rates. No Steam traffic, catalog, conversion or live screen recorder in the measurement window.
- One fresh process per client and source per pass, one at a time. Quickshell and owe-render were actual layer clients. The comparison mpv ran fullscreen on the same virtual output. It is a decode/display reference, not a wallpaper service. OWE was driven through its own private renderer socket because the nested session did not run Omarchy Shell. Daemon, startup policy and the Omarchy bar are excluded. The standalone service was also exercised via the actual CLI and systemd separately.
- Two full passes, nine inputs × three clients each. The order rotated by FPS. The second pass reversed the initial order and included a presentation feedback probe for all clients. Short windows, different instrumentation and background GPU clocks can affect deltas. There is only one run per cell per pass. Use the paired still tests to judge the optimization.

## Reading the data

[Full matrix](docs/performance/matrix.csv) includes both passes plus nine matched Quickshell reruns and two extra dual-output measurements. The two-output rows report memory and CPU for the process, and frame timing for the busiest surface. Data columns use commas as separators and a dash for missing counters.

- Start timing uses CLOCK_REALTIME before process creation through the second non-null Wayland buffer attachment on the busiest surface. Qt may first attach a blank buffer. This common proxy includes startup and queuing, not the physical time to light. For a static image, the diagnostic timing instead spans the first Wayland message to the only image attachment.
- Allow 2.6 s for startup. Sample seven times, one second apart. CPU is the change in user + kernel ticks in /proc/PID/stat divided by CLK_TCK and actual elapsed seconds. 100% means one logical CPU. Memory is the median of seven snapshots of smaps_rollup in MiB. RSS includes shared mappings in full. PSS apportions shared pages. Private memory (USS here) is Private_Clean + Private_Dirty. Pss_Anon and Pss_File exclude Pss_Shmem.
- NVML device 0, graphics process memory (framebuffer, median and sampled high), plus per-process SM and decoder utilization. Process samples were polled about every 250 ms, deduplicated by PID and driver timestamp, restricted to the test process and time interval. The first pass and dual-output series matched by working directory, executable name and time with at most one matching PID per window. Later passes also checked the saved PID. The external sampler started partway through pass one. NVML sometimes returned no sample, or just one. Sparse readings are weak evidence. SM measures active streaming multiprocessors, not all GPU work. GPU and CPU mappings can overlap. **Do not add RSS, PSS and VRAM.**
- WAYLAND_DEBUG=client tracked buffer IDs, attachment counts, and longest inter-attachment interval. Deficit is rounded nominal frame count minus attachments within the time window. A one-frame difference can come from the boundaries. Extra attachments are possible. Deficit is not a decoder drop counter.
- Pass two requested wp_presentation feedback immediately before EGL swaps and counted presented and discarded responses by request timestamp. A discarded commit is distinct from a frame dropped before rendering. mpv also exposes frame-drop-count and decoder-frame-drop-count via IPC. Qt and OWE did not expose equivalent decoder counters here. No claims about physical display loss or unique frames based solely on swap counts.

## Video results

### Quickshell before and after

Each pair reads original → updated. Both series (`base` and `paired`) used the same logging without the presentation probe. CPU is percent of a logical core, memory in MiB, startup in ms. Source names are height in pixels and FPS.

| Source | CPU | RSS | PSS | Private | GPU FB | Start |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 720-15 | 2.0 → 2.0 | 386.8 → 384.7 | 270.0 → 267.8 | 237.8 → 235.6 | 236.6 → 236.6 | 1353 → 1348 |
| 720-30 | 3.5 → 3.5 | 386.1 → 388.4 | 269.6 → 271.4 | 237.1 → 239.3 | 236.6 → 236.6 | 1318 → 1341 |
| 720-60 | 6.33 → 6.33 | 393.0 → 393.3 | 276.1 → 276.3 | 243.9 → 244.1 | 236.6 → 236.6 | 1332 → 1319 |
| 1080-15 | 2.5 → 2.66 | 422.9 → 422.6 | 306.0 → 305.7 | 273.8 → 273.5 | 291.7 → 291.7 | 1342 → 1350 |
| 1080-30 | 4.49 → 4.33 | 427.2 → 427.2 | 310.2 → 310.4 | 278.0 → 278.2 | 291.7 → 291.7 | 1365 → 1346 |
| 1080-60 | 6.49 → 6.49 | 433.8 → 435.3 | 317.0 → 318.4 | 284.8 → 286.2 | 291.7 → 291.7 | 1344 → 1335 |
| 2160-15 | 4.82 → 4.83 | 628.2 → 633.4 | 511.4 → 516.6 | 479.3 → 484.4 | 516.7 → 516.7 | 1384 → 1400 |
| 2160-30 | 9.15 → 8.98 | 635.1 → 644.2 | 518.2 → 527.5 | 485.9 → 495.3 | 516.7 → 516.7 | 1405 → 1391 |
| 2160-60 | 13.81 → 12.81 | 633.9 → 633.5 | 517.1 → 516.7 | 485.0 → 484.5 | 516.7 → 516.7 | 1392 → 1410 |

Ordinary playback shows no consistent savings. All nine FB medians match. PSS changes range from −2.2 to +9.3 MiB. The lower 4K60 CPU in the paired run did not repeat with the feedback probe. These single short samples cannot establish a speedup or a small regression.

### Comparison with presentation feedback

Series `final` uses the updated Quickshell client (QS), owe-render (OWE) and fullscreen mpv. GPU columns show SM and decoder percentages with the sample count in parentheses. Read isolated zeroes as individual observations. FB is median GPU memory in MiB. Rate is submissions per second. Shown/lost counts are matched to the time of the feedback request. Boundary events can differ by one from the Wayland attach log.

| Source | Client | CPU % | SM/Dec % (n) | RSS | PSS | Private | FB | Start ms | Rate | Shown/lost |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 720-15 | QS | 2.0 | 0/0 (1) | 384.6 | 267.7 | 235.4 | 236.6 | 1330 | 14.98 | 90/0 |
| 720-15 | OWE | 1.67 | – | 266.0 | 171.0 | 151.9 | 250.9 | 339 | 14.99 | 90/0 |
| 720-15 | mpv | 1.5 | 0.7/4.7 (23) | 282.0 | 184.8 | 166.4 | 306.4 | 433 | 14.99 | 90/0 |
| 720-30 | QS | 3.33 | – | 387.4 | 270.6 | 238.4 | 236.6 | 1330 | 29.96 | 180/0 |
| 720-30 | OWE | 2.66 | 0/1.5 (2) | 266.3 | 171.3 | 152.3 | 232.9 | 338 | 29.98 | 179/0 |
| 720-30 | mpv | 2.83 | 0/1 (1) | 281.7 | 184.9 | 166.6 | 282.4 | 415 | 30.14 | 181/0 |
| 720-60 | QS | 5.49 | 1.3/7.7 (23) | 391.8 | 274.9 | 242.7 | 236.6 | 1320 | 60.1 | 361/0 |
| 720-60 | OWE | 4.66 | 0/8.1 (24) | 267.4 | 172.7 | 153.7 | 232.9 | 338 | 59.95 | 360/0 |
| 720-60 | mpv | 5.33 | 2.7/7.6 (23) | 282.8 | 185.7 | 167.3 | 282.4 | 401 | 59.78 | 359/0 |
| 1080-15 | QS | 2.5 | – | 424.6 | 307.8 | 275.6 | 291.7 | 1318 | 15.15 | 90/0 |
| 1080-15 | OWE | 2.0 | 0/6.7 (24) | 281.9 | 187.2 | 168.3 | 330.6 | 352 | 14.99 | 89/0 |
| 1080-15 | mpv | 1.67 | 0/0 (1) | 297.8 | 200.7 | 182.3 | 398.6 | 456 | 14.99 | 90/0 |
| 1080-30 | QS | 4.49 | 0/1 (1) | 427.1 | 310.4 | 278.2 | 291.7 | 1332 | 29.96 | 180/0 |
| 1080-30 | OWE | 2.83 | – | 282.6 | 188.0 | 169.0 | 312.6 | 346 | 29.97 | 180/0 |
| 1080-30 | mpv | 2.66 | 6.1/8.8 (16) | 297.9 | 201.1 | 182.8 | 380.6 | 421 | 30.14 | 181/0 |
| 1080-60 | QS | 6.16 | 8.5/0 (4) | 434.0 | 317.1 | 284.9 | 291.7 | 1352 | 59.93 | 360/0 |
| 1080-60 | OWE | 5.0 | 4.7/13.8 (23) | 286.2 | 191.2 | 172.2 | 312.6 | 349 | 59.95 | 360/0 |
| 1080-60 | mpv | 4.83 | – | 299.6 | 202.8 | 184.5 | 380.6 | 413 | 59.94 | 360/0 |
| 2160-15 | QS | 5.32 | 0/2 (1) | 629.2 | 512.4 | 480.2 | 502.7 | 1381 | 15.14 | 90/0 |
| 2160-15 | OWE | 3.66 | 0/2 (1) | 370.5 | 275.4 | 256.3 | 677.6 | 362 | 14.98 | 89/0 |
| 2160-15 | mpv | 2.33 | 1.5/13.6 (14) | 389.4 | 292.3 | 273.9 | 895.6 | 467 | 14.82 | 89/0 |
| 2160-30 | QS | 8.65 | 0/21.7 (23) | 635.8 | 518.9 | 486.7 | 516.7 | 1397 | 29.95 | 180/0 |
| 2160-30 | OWE | 5.66 | 0/23 (24) | 373.1 | 278.2 | 259.2 | 675.6 | 362 | 29.97 | 180/0 |
| 2160-30 | mpv | 3.66 | 5.5/22.3 (24) | 390.5 | 293.5 | 275.1 | 893.6 | 437 | 29.97 | 180/0 |
| 2160-60 | QS | 13.98 | 14.4/39.6 (23) | 634.3 | 517.5 | 485.3 | 516.7 | 1404 | 59.9 | 360/0 |
| 2160-60 | OWE | 9.82 | 0.3/8 (7) | 380.6 | 285.8 | 266.8 | 675.6 | 369 | 59.93 | 360/0 |
| 2160-60 | mpv | 9.16 | 9.9/38.7 (24) | 398.4 | 301.6 | 283.3 | 893.6 | 401 | 59.77 | 359/0 |

Across the 27 feedback runs the compositor reported no discarded requests in the sample windows. Both mpv drop counters remained at zero. OWE reported zero swap failures. The 4K60 Qt run submitted 360 times in 6.0104 s with a longest gap of 18.4 ms. This does not exclude losses before submission, long-run jitter or wakeup costs when the wallpaper is hidden.

At 4K60 QS used 231.7 MiB more PSS and 4.16 more percentage points of one CPU than OWE, but 158.9 MiB less median framebuffer memory. Its sampled FB high was 656.7 MiB. The renderers make different memory trade-offs. Replacing the backend based on RSS alone would miss this.


## Where the memory goes

The reported starting point was 3% CPU, 494 MiB RAM and 252 MiB VRAM for one output, and 692 MiB RAM and 482 MiB VRAM for two. The RAM accounting method for those readings is unknown. The lab used a fixed output geometry, an isolated home and process-level sampling. The original source file was unavailable. Even repeated launches of one renderer can retain different allocations.

A single smaps snapshot at the end of the original 720p30 direct Quickshell run gave the following breakdown. Groups are assigned by mapping name. Kernel per-mapping rounding makes PSS totals approximate.

| Mapping group | RSS MiB | PSS MiB | Private MiB |
| --- | ---: | ---: | ---: |
| Device-backed mappings, mostly NVIDIA | 119.0 | 119.0 | 119.0 |
| Anonymous, heap and stacks | 95.1 | 95.1 | 95.1 |
| NVIDIA and CUDA shared objects | 72.2 | 20.9 | 9.8 |
| Qt and Quickshell | 33.5 | 15.5 | 3.5 |
| Media libraries | 8.6 | 3.7 | 1.5 |
| Shared memory | 0.9 | 0.9 | 0.9 |
| Other mappings | 57.7 | 15.2 | 8.3 |

The largest mapping was /dev/nvidiactl, about 107 MiB. Mapping names cannot distinguish decoder queues, allocator caches and Qt objects within the heap. In the same grouping OWE used 87 MiB of device mappings and 45 MiB of anonymous mappings. Some of the RSS gap disappears when accounting for shared libraries. The rest is material even in PSS.

### Decode, textures and buffers

Qt reported `Selected format cuda for hw cuda`. Both mpv-based renderers reported `nvdec`. A separate short diagnostic counted successful FFmpeg hardware frames by codec context and frame pool, GPU-to-host transfers and OpenGL 2D texture allocations. That diagnostic was excluded from timing. An early instrumentation attempt crashed the instrumented client because the probe could not resolve the FFmpeg entry point. Explicitly linking the diagnostic against the installed libraries fixed it. Uninstrumented clients did not exhibit this failure.

| Input | Decode contexts | Distinct hardware data addresses | Observed video texture planes | Visible NV12 payload per frame |
| --- | ---: | ---: | --- | ---: |
| 720p30 | 1 | 5 | 1280×720 R8 + 640×360 RG8 | 1.32 MiB |
| 1080p30 | 1 | 5 | 1920×1080 R8 + 960×540 RG8 | 2.97 MiB |
| 2160p30 | 1 | 5 | 3840×2160 R8 + 1920×1080 RG8 | 11.87 MiB |
| 720p30, two outputs | 2 | 4 + 5 | Two pairs in separate GL contexts | 2 × 1.32 MiB |

Each single-output capture saw 83–84 hardware frames and 80–81 successful transfers from CUDA to NV12. The two-output capture saw 160 frames and 154 transfers. The decoder is hardware accelerated, but this path copies video back to host memory. Raw 4K60 NV12 alone represents about 712 MiB/s per full-frame copy direction, excluding pitch and synchronization. This is a calculation, not measured PCIe throughput. The FFmpeg 1080p pool used 1088 aligned lines.

The hardware pools reported dynamic allocation. Distinct addresses indicate reuse during the sample, not the exact count of simultaneously live decoder surfaces. Wayland also cycled through three different buffer IDs per observed surface. Three uncompressed 1920×1080 RGBA8 images would occupy about 23.7 MiB before alignment. Neither that estimate nor the two plane textures accounts for all VRAM. Driver contexts, internal decoder surfaces and intermediate allocations cannot be attributed precisely by NVML. No memory budget was set using those estimates.

### Two screens and shared decoding

The original two-output Quickshell process at 720p30 used 8.15% CPU, 530.5 MiB RSS, 413.5 MiB PSS, 381.3 MiB private and 458.1 MiB median framebuffer. OWE used 4.00%, 266.2, 171.4, 152.3 and 252.9 MiB respectively. One Quickshell process still creates a MediaPlayer for every Variants delegate. The second player adds real decode and buffering work.

A throwaway native Qt experiment created two fullscreen Quick windows on the same pair of virtual outputs. Two QMediaPlayers were compared with one player that forwarded QVideoFrame references from the first QVideoSink to the second. Both outputs changed on successive captures. The two-player control used 7.66% CPU, 580.3 MiB RSS, 461.1 MiB PSS, 428.0 MiB private and 458.1 MiB framebuffer. Forwarding used 6.45%, 385.1, 271.0, 241.2 and 269.9 MiB respectively. A separate instrumented repeat counted two decoder contexts, 264 frames and 258 transfers versus one context, 135 frames and 132 transfers. These are short feasibility measurements on the prototype only.

The installed Qt 6.12 QVideoSink exposes videoFrameChanged but setVideoFrame is not a QML-invokable method. A MediaPlayer has one video output. A native bridge would require build and distribution changes, lifetime and synchronization tests across render contexts, and handling loss of the source screen. The prototype is confined to the optional lab sources below. No software decode override, forced CUDA selection, lower quality, frame cap or change to Omarchy was introduced.

## Optimization and trade-offs

Gaming mode was already replacing video with a PNG. Even for a still, each screen constructed a MediaPlayer with an empty source and a VideoOutput. Qt's FFmpeg backend probed hardware devices before the first image was attached. In the baseline log, the scan alone lasted about 0.97 s. A Loader now creates the video subtree only for video. This leaves the image path, crop, player loop, pause callbacks, frame readiness and existing Omarchy widget unchanged.

Three alternating launches per version with a fixed 1920×1080 PNG on one screen gave the following direct-client results. Each launch settled for 2.6 s before three memory samples one second apart. Values are medians across launches.

| Direct still | RSS MiB | PSS MiB | Private MiB | GPU FB MiB | FDs | First attachment, ms |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Original | 272.3 | 159.0 | 128.8 | 46.4 | 83 | 1244, 1230 |
| Deferred video objects | 183.3 | 91.3 | 70.4 | 36.9 | 60 | 253, 243 |

The coldest original process reached 334.1 MiB RSS, so the median understates that worst observation. The repeatable still savings were about **89 MiB RSS, 68 MiB PSS, 58 MiB private, 9.5 MiB GPU and 23 descriptors**. No savings are assumed for ordinary moving video. Resuming video requires initializing Qt Multimedia in a new process. The first cold captures differed in the compositor overlay region. After the compositor settled, four interleaved original/updated captures of the same PNG each matched the reference across all 6,220,800 RGB bytes. This check covers the poster, not frame-by-frame video color accuracy.

### Service-level regression

[Service measurements](docs/performance/service.csv) cover the real CLI and systemd user services in a separate nested session. Each version imported 720p30 and 1080p30 clips and alternated six applies. The selected ID was checked each time, as was disappearance of the preceding process. Pause and resume via the fullscreen handler kept the PID and retained the video allocations. Gaming mode switched to a separate poster process and back three times. The harness called the handler directly with true and false, so it measured transitions independently of window detection. Each restore selected the expected ID. Toggle stopped the service.

| Median per version | Original | Updated |
| --- | ---: | ---: |
| Apply, s | 1.590 | 1.589 |
| Enter Gaming mode, s | 1.528 | 0.577 |
| Restore video, s | 1.414 | 1.465 |
| Poster RSS / PSS / private, MiB | 273.3 / 159.7 / 129.1 | 183.6 / 91.0 / 70.0 |
| Poster GPU FB, MiB | 46.4 | 36.9 |

These are blocking operation times including service changes. Memory was sampled 0.8 s after completion and 1 s after pause or resume. Restore was 51 ms slower in this sample. Three transitions are insufficient to establish the cause. The last measurement in the updated sequence coincided with the start of a separate diagnostic build.

## Stability and output changes

[Playback and hotplug samples](docs/performance/soak.csv) cover a single updated process. During 900 s of looping 1080p30 the first and last minute median PSS were 298.9 and 299.2 MiB. From 60 s onward PSS ranged from 297.1 to 300.8 MiB with a least-squares slope of +0.048 MiB/min. CPU averaged 4.29% of one core. FB held at 331.7 MiB, with 113 descriptors and 29 threads. This was about 150 loops with Qt decoder logging enabled.

Next, 30 virtual connect/disconnect cycles included ten pauses. Both layers appeared on every connection. After the last removal PSS was 349.3 MiB. At 65 s it was 321.8 MiB, with 335.7 MiB FB, 113 descriptors and 29 threads. Most of the transient increase subsided, but PSS remained 22.2 MiB above the last pre-cycle sample.

An [independent repeat](docs/performance/cycles.csv) used one new process for 90 cycles with a 60 s warmup. This time each block of 30 was followed by 65 s of playback on one output. CPU seconds in both CSV files are cumulative. The two and one labels indicate the samples during each cycle. Settle marks the recovery samples.

| Completed cycles | PSS after 1.5 s | PSS after another 65 s | Private after recovery | GPU FB after recovery | FDs / threads after recovery |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 | – | 298.2 | 265.8 | 331.7 | 113 / 29 |
| 30 | 350.9 | 326.3 | 293.6 | 331.7 | 113 / 29 |
| 60 | 349.0 | 326.2 | 293.5 | 335.7 | 113 / 29 |
| 90 | 353.2 | 329.3 | 296.6 | 335.7 | 113 / 29 |

All memory columns are in MiB. Row zero is the warmup endpoint. The largest retained increase followed the first block. The following 60 cycles added about 3 MiB net, mostly in anonymous mappings. Device-backed PSS by mapping name held at about 130.7 MiB across the three recovery snapshots. Descriptor and thread counts returned to baseline every time. The observed retention merits follow-up. Neither a persistent per-cycle leak nor complete release is established. Allocator reuse and live objects cannot be distinguished from these counters alone.

The two tests covered 120 virtual connections and removals and 40 pause/resume pairs. These are short stress and soak tests, not overnight leak tests. Physical cable changes, suspend, mixed refresh rates and a real gaming workload remain untested. For a stronger leak check, extend baseline and recovery to several hours with logging disabled and compare live allocations over repeated blocks before changing object lifetimes or allocator settings.

## Regression checks

All 137 unittest cases passed. The opt-in nested Hyprland test passed twice after the change. It checks paused pixels on a new output, a stable nonblank Gaming mode poster, moving frames after restore, state loss and forced process termination. The first version of the new assertion captured a transition 0.5 s after readiness. The test now waits up to five seconds for stable poster pixels and checks them again.

Python compilation, plugin validation, desktop entry validation, Bash syntax and both QML checks completed. Standalone qmllint still warns that PanelWindow is not creatable. The tested Quickshell runtime created the layers. No separate Python type checker is configured. The optional probes built with warnings treated as errors and ran against the local clients.

## Reproduction

Run in a disposable nested Hyprland session with no competing wallpaper client on its outputs. The shell harness in [tests/live_hyprland.sh](tests/live_hyprland.sh) demonstrates the separate HOME, XDG paths, child PID verification and socket selection. Never run the monitor configuration commands against a normal login. Keep OWE on a private render socket. The following commands assume a checkout, Bash, Python 3, existing Qt/Quickshell, FFmpeg, Hyprland, systemd user manager, NVIDIA driver, mpv and owe-render.

```bash
lab="$PWD/docs/performance"
work=$(mktemp -d)
git show f680f86:wallpaper.qml > "$work/original.qml"
cp wallpaper.qml "$work/updated.qml"
cd "$work"
mkdir clips
for height in 720 1080 2160; do
  for rate in 30 15 60; do
    ffmpeg -nostdin -loglevel error -f lavfi \
      -i "testsrc2=size=$((height*16/9))x${height}:rate=$rate" -t 6 -an \
      -c:v libx264 -preset ultrafast -crf 18 -g "$((rate*2))" \
      -pix_fmt yuv420p -threads 6 -movflags +faststart "clips/$height-$rate.mp4"
  done
done
ffmpeg -v error -i clips/720-30.mp4 -frames:v 1 -vf scale=1920:-2 poster.png
```

On this machine the nested compositor initially named its parent-facing output WAYLAND-1. Create a headless output with `hyprctl output create headless PERF`. Set the following rules in the **child's temporary Lua config only**, then reload that child. Verify `hyprctl -j monitors` before measuring. For dual-output tests create another headless output named SECOND.

```lua
hl.monitor({output = "", mode = "1920x1080@60", position = "auto", scale = 1})
hl.monitor({output = "WAYLAND-1", disabled = true})
```

Use one command at a time, capturing stderr in a separate log for each run. Keep the same clip and display across engines. For stills use poster.png and LWM_STILL=1. Use a fresh socket path per run.

```bash
clip="$PWD/clips/720-30.mp4"
uri=$(python3 -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).as_uri())' "$clip")
export WAYLAND_DEBUG=client
export QT_LOGGING_RULES='qt.multimedia.ffmpeg.hwaccel=true;qt.multimedia.ffmpeg.streamdecoder=true'
LWM_SOURCE="$uri" qs -p "$PWD/updated.qml"
owe-render --socket "$PWD/owe.sock"
mpv --no-config --no-audio --no-osc --osd-level=0 --loop-file=inf --fullscreen \
  --hwdec=nvdec --vo=gpu --gpu-context=wayland --input-ipc-server="$PWD/mpv.sock" "$clip"
```

For OWE, from the same directory in another terminal, send this command as soon as the private socket appears. Poll `{"cmd":"status"}` for readiness, hwdec, outputs and swap failures. Do not send commands to the login daemon.

```python
import json
import socket
from pathlib import Path

with socket.socket(socket.AF_UNIX) as client:
    client.settimeout(3)
    client.connect("owe.sock")
    message = dict(cmd="load", path=str(Path("clips/720-30.mp4").resolve()), kind="video")
    client.sendall((json.dumps(message, separators=(",", ":")) + "\n").encode())
    print(client.recv(4096))
```

### Sampling and diagnostics

Start sampling relative to process creation. For each fresh process record the renderer PID, excluding wrappers, the compositor, the systemd manager and the sampler. For example, the following snippet takes seven snapshots when started immediately after launching the renderer. Pass its PID as the first argument. Capture the launch timestamp separately for startup measurements.

```python
import os
import sys
import time
from pathlib import Path

proc = Path("/proc") / str(int(sys.argv[1]))
start = time.monotonic()
for i in range(7):
    time.sleep(max(0, start + 2.6 + i - time.monotonic()))
    lines = (proc / "smaps_rollup").read_text().splitlines()[1:]
    kb = {line.split(":")[0]: int(line.split()[1]) for line in lines}
    fields = (proc / "stat").read_text().rsplit(")", 1)[1].split()
    cpu = sum(map(int, fields[11:13])) / os.sysconf("SC_CLK_TCK")
    private = kb["Private_Clean"] + kb["Private_Dirty"]
    print(time.time(), cpu, kb["Rss"]/1024, kb["Pss"]/1024, private/1024,
          len(list((proc / "fd").iterdir())), len(list((proc / "task").iterdir())))
```

For GPU memory use `nvmlDeviceGetGraphicsRunningProcesses_v3` and divide the matching PID's usedGpuMemory by 1048576. For utilization use `nvmlDeviceGetProcessUtilization` with a one-second lookback every 250 ms. Retain unique PID/timestamp records inside the sample interval and take arithmetic means of smUtil and decUtil. `nvidia-smi pmon -i 0 -s um -d 1` offers a coarser manual cross-check. It cannot replace missing NVML samples.

Count non-null `wl_surface#N.attach(wl_buffer#M,` log entries, grouped by surface. Match timestamps to the same wall clock and select the half-open interval from the first to last memory snapshot. Compute the maximum gap from consecutive entries inside that interval. Query mpv's IPC properties at both endpoints. In the CSV, mpv_drops sums the two drop counter deltas. mpv_discards counts raw discard messages by arrival time. The separate discarded column uses the feedback request time for all three clients.

The [probe sources](docs/performance/) are optional local experiments for this 64-bit Linux EGL stack. They are outside the application. Use matching local headers and libraries. Build in the temporary working directory above. Scope each probe to **one disposable process**. Never export LD_PRELOAD or add these files to the login environment. A mismatched ABI can crash the instrumented client.

```bash
cp "$lab"/{present.c,textures.c,fanout.cpp} .
xml=/usr/share/wayland-protocols/stable/presentation-time/presentation-time.xml
wayland-scanner client-header "$xml" p.h
wayland-scanner private-code "$xml" p.c
gcc -Wall -Werror -fPIC -shared -o present.so present.c p.c -ldl -Wl,--no-as-needed -lEGL -lwayland-egl -lwayland-client
gcc -Wall -Werror -fPIC -shared -o textures.so textures.c -ldl -Wl,--no-as-needed -lEGL -lavcodec -lavutil
g++ -Wall -Werror -O2 -fPIC fanout.cpp -o fanout $(pkg-config --cflags --libs Qt6Multimedia Qt6Quick)
# Run each example separately, stopping the client before starting the next.
LD_PRELOAD="$PWD/present.so" LWM_SOURCE="$uri" qs -p "$PWD/updated.qml" 2>feedback.log
LD_PRELOAD="$PWD/textures.so" LWM_SOURCE="$uri" qs -p "$PWD/original.qml" 2>textures.log
# Only with two fixed outputs in the child
./fanout "$clip" separate
./fanout "$clip" shared
```

Use present.so only for single-window, single-output runs. Apply the same prefix to the mpv and owe-render commands. Count PERFSTAMP lines by their first numeric field in Unix microseconds. The textures probe records successful hardware frames (PERFDEC), transfers (PERFCOPY) and level-zero 2D image or storage calls at least 64 pixels wide (PERFTEX). Group by decoder address, pool and data pointer, or by GL context and texture ID. These hooks miss allocations through other APIs. For the native comparison sample once per second for four seconds after the same startup delay. Verify both outputs change with `grim -o PERF -t ppm - | sha256sum` and the equivalent for SECOND.

For the soak, use the updated client without probes, a single 1080p30 source and no Wayland debug trace. Begin after 2.6 s, sample every 10 s for 900 s, then repeat 30 times with the same PID. Create SECOND, wait 1.7 s, verify the client layer on both outputs via `hyprctl -j layers`, sample, remove SECOND, wait 1.5 s and sample again. Every third cycle pause before connecting with `qs ipc --pid "$pid" call video pause true` and resume with false before removal. Take 13 more samples five seconds apart. Use [the live test](tests/live_hyprland.sh) to repeat the service-level pause, Gaming mode and recovery checks independently.
