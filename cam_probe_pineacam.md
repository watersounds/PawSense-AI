# PawSense AI — 松果 CAM（PineaCam / MaixCAM2）Phase 0 实机探测报告

> 探测日期：2027-01-02（UTC）  
> 对应阶段：Phase 0（设备探测 — 补全 `hardware_probe.md` 中松果 CAM 实机未知项）  
> 连接方式：USB Type-C 虚拟 CDC-NCM 网卡 SSH（`usb1`，网段 `10.34.29.x/24`，未修改板端 `/maixapp/modelbest/` 目录，所有 `/tmp` 临时测试文件已在验证后清理）  
> 原则声明：本报告严格区分**已实测事实**、**推论 / 架构建议**与**仍需人工现场确认的项**；所有 API Key、Device Token、设备 ID、Wi-Fi SSID/密码、MAC 地址及局域网主机末段 IP 均已脱敏，禁止猜测任何未实测参数。

---

## 1. 已实测硬件与系统总览表

### 1.1 系统、芯片、内存与存储（已实测）

| 项目 | 实测值 | 备注 / 影响 |
|---|---|---|
| 主机名 / 设备名 | `maixcam2-943c` / `MaixCAM2` | Device Tree 型号 `MaixCAM2` |
| 主控芯片 / 板卡 ID | `AX630C_CHIP` / `AX630C_MAIXCAM2_SOM_1G` | `Ax_Version V3.0.0_20250319114413`，ISP `AX620E_ISP_V4.0.39` |
| 系统镜像版本（`/boot/ver`） | `maixcam2-2026-11-20-maixpy-v4.12.6` | Runtime `1.2.5`，MaixPy `4.12.6` |
| 操作系统 / 内核 / 架构 | `Ubuntu 22.04 LTS` / `Linux 4.19.125` / `aarch64` | `glibc 2.35`（`Ubuntu GLIBC 2.35-0ubuntu3`） |
| CPU / NPU 频率与待机温度 | 2 核 @ `1.2 GHz` / NPU `800 MHz` / `41.35 ℃` | `maix.sys.cpu_freq()` / `npu_freq()` / `cpu_temp()` |
| 物理总内存（`hw_total`） | `1024 MiB`（1 GiB） | 硬件切分为 `512 MiB` CMM + Linux 系统内存 |
| AX630C CMM 显存/媒体池 | `512.0 MiB` 总量（`0x60000000–0x7FFFFFFF`） | 桌面待机已用 `62.12 MiB`；720p 录像峰值 `116.72 MiB`；1080p 录像峰值 `127.05 MiB`；关闭后回落至 `62.15–67.46 MiB` |
| Linux 可见内存（`MemTotal`） | `447.0 MiB`（`468,717,568 B`） | **Swap = `0 B`**（无交换分区，须严格防 OOM） |
| Linux 实际可用内存（`MemAvailable`） | 待机 **`313.6–326.9 MiB`**；录像时最低 **`282.7 MiB`** | `launcher` 常驻占用 `24.4 MiB` RSS；`tailscaled` 常驻占用 `36.8 MiB` RSS（8.0%） |
| 内部 eMMC 存储（`/dev/mmcblk1`） | **`58.2 GiB`**（64GB 规格，非 32GB） | 无 TF 卡插入；`mmcblk1p1` `/boot`（vfat, 127M / 余 92M）；`mmcblk1p2` `/`（ext4, 57.9G / 已用 8.3G / **可用 `49.7–50 GiB`**） |
| 内存文件系统 `/tmp` | `tmpfs`，上限 `224 MiB` | **RAM 盘**，严禁将长期归档视频或大体积合并缓存放在 `/tmp` |
| 推荐事件存储路径 | `/`（`mmcblk1p2` ext4）下独立目录（如 `/var/lib/pawsense/` 或 `/root/pawsense_data/`） | 拥有约 50 GiB 持久空间，避免写入 `/maixapp/modelbest/`（OTA 托管）及 `/tmp` |

### 1.2 后台常驻进程与资源占用（已实测）

| 进程 | PID（探测时） | CPU / 内存 | 设备句柄占用情况 |
|---|---|---|---|
| `/maixapp/apps/launcher/launcher daemon` | `3731` | `~23.1% CPU` / `24.4 MiB RSS`（5.3%） | 持有 `/dev/ax_os_mem`、`/dev/ax_sys`、`/dev/ax_cmm`、`/dev/ax_pool`、`/dev/mem`（VO 占用 2 个 pool block 用于屏幕 UI）；**未持有** `/dev/video*` 或 `/dev/snd/*` |
| `/usr/sbin/tailscaled` | `2100` | `0.1% CPU` / `36.8 MiB RSS`（8.0%） | 监听 UDP `41641`，`tailscale0` 仅 link-local IPv6（未分配 IPv4） |
| `/usr/bin/maixvision_server` | `2825` | `0.0% CPU` / `3.6 MiB RSS` | 监听 TCP `*:7899` |
| `nginx`（1 master + 2 worker） | `2450/2454/2455` | `0.0% CPU` / 合计 `~15.1 MiB RSS` | 监听 TCP `0.0.0.0:80` / `[::]:80` |
| `ttyd` | `2103` | `0.0% CPU` / `3.8 MiB RSS` | 仅监听 `127.0.0.1:7681` |
| `systemd-journald` / `systemd-resolved` / `systemd-timesyncd` | — | 低 | 系统日志、DNS、NTP 同步 |
| `sshd` / `udhcpd`（`usb0`/`usb1`） / `udhcpc`（`wlan0`） | — | 低 | 远程管理、USB 虚拟网卡 DHCP、Wi-Fi DHCP |
| O5 Harness（`map_*_cam2`） | **未常驻运行** | — | 仅在用户主动切换进入对应 App 时启动 |

> **关键实测发现**：尽管 `launcher` 持有 `/dev/ax_pool` 并初始化了公共池（导致外部 Python 进程首次打开 `maix.camera` 时打印 `AX_POOL_Exit fail!! 0x800B0111` 与 `AX_POOL_SetConfig fail! 0x800B0115` 警告），但随后 `AX_VIN_SetPoolAttr success!`，**摄像头与硬件 H.264 编码器仍可正常运行**，且未干扰桌面退出。

### 1.3 Python 环境、预装依赖与多媒体工具（已实测）

- **Python**：`3.13.2`（`/usr/local/bin/python3`，`linux-aarch64`，GCC 11.4.0 构建）
- **pip**：`pip 26.2.1`，无 `EXTERNALLY-MANAGED`（PEP 668）限制，无自定义 `/etc/pip.conf`
- **`venv`**：`python3 -m venv` **可用**
- **编译工具链**：已装 `gcc`、`g++`、`make`、`pkg-config`；未装 `cmake`、`cargo`、`rustc`
- **已装包总数**：`104` 个
- **PyPI 网络连通性**：
  - `https://pypi.org/simple/fastapi/`：可达，HTTP `200`（`392.0 ms`）
  - `https://pypi.tuna.tsinghua.edu.cn/simple/fastapi/`：可达，HTTP `200`（`559.2 ms`）
  - 注：板子为 `linux-aarch64` + `glibc 2.35` + `CPython 3.13`，安装含 Rust/C 扩展的包时建议优先使用预编译 `manylinux` wheel，避免板端无 `cargo`/`rustc` 报错。

| Phase 2/3 关键 Python 包 | 是否已预装 | 实测版本 |
|---|---|---|
| `maix`（MaixPy） | **是** | `4.12.6` |
| `numpy` | **是** | `2.2.6` |
| `cv2`（OpenCV） | **是** | `4.12.0` |
| `av`（PyAV） | **是** | `18.0.0`（可替代缺失的 `ffprobe` 解析媒体流） |
| `PIL`（Pillow） | **是** | `12.0.0` |
| `fastapi` | **是** | `0.128.0` |
| `uvicorn` | **是** | `0.40.0` |
| `pydantic` | **是** | `2.13.4` |
| `httpx` | **是** | `0.28.1` |
| `requests` | **是** | `2.32.5` |
| `aiohttp` | **是** | `3.13.2` |
| `sqlite3` | **是** | `3.37.2` |
| `asyncio` / `wave` | **是** | 标准库内置 |
| `websockets` | **是** | `15.0.1` |

| 多媒体 / 系统命令行工具 | 状态 | 路径与说明 |
|---|---|---|
| `ffmpeg` | **已安装** | `/usr/local/bin/ffmpeg`（`n6.1.1`，`build_ax630c` 定制编译；支持 `aac`、`opus`、`mjpeg`、`pcm_s16le`、`h264_v4l2m2m`、`hevc_v4l2m2m`，**无 libx264 软编**；编译时加了 `--disable-ffprobe --disable-ffplay`） |
| `ffprobe` | 未安装 | 可直接用预装的 **PyAV (`av 18.0.0`)** 解析 MP4 封装、编码、帧数、时长与码率 |
| `gst-launch-1.0` / `v4l2-ctl` / `media-ctl` / `sox` | 未安装 | — |
| `arecord` / `aplay` / `amixer` / `alsamixer` | **已安装** | `/usr/bin/*` |

### 1.4 传感器、音频编解码、网络、时间同步与端口（已实测）

| 项目 | 实测结果 |
|---|---|
| 图像传感器（Sensor） | **`ov_os04d10`**（OmniVision OS04D10，原生 **`2560 × 1440`** 4MP，`RAW10` RGGB，2-lane MIPI D-PHY `720 Mbps`，I2C-0 地址 `0x3c`，MCLK `24 MHz`） |
| 屏幕与补光灯（`/boot/board`） | `st7701_lct024bsi20`，`cam_flip=1`、`cam_mirror=1`，`cam_light_io=B25` |
| 视频节点 | **无 `/dev/video*`、无 `/dev/media*`**；视频硬件设备为 `/dev/ax_*`（`ax_mipi_rx`, `ax_proton`, `ax_venc`, `ax_jenc`, `ax_cmm`, `ax_pool` 等） |
| 音频设备（ALSA） | `card 0: Audio [Axera Audio]`；采集 `pcmC0D0c`（`6051000.i2s_slv-actt 23f2000.audio_codec-0`）；播放 `pcmC0D1p`（`6050000.i2s_mst-actt 23f2000.audio_codec-1`）；内核日志显示注册了 `es7243l` 与 `es8311` 驱动模块（具体板载焊接型号待从原理图/实测增益进一步确认） |
| 网络接口并存 | **`usb0`（`10.34.28.x/24`，RNDIS）、`usb1`（`10.34.29.x/24`，CDC-NCM）、`wlan0`（`192.168.0.x/24`，RFC1918 LAN + IPv6 global）三者同时 UP 在线**；默认路由走 `wlan0`（已脱敏，未记录 SSID/密码/MAC） |
| 时间同步与时区 | 时区 `Asia/Shanghai (CST, +0800)`，`System clock synchronized: yes`，`NTP service: active`（`systemd-timesyncd`），`RTC in local TZ: no` |
| 板端与本机时钟误差 | RTT `650 ms` 下测量：`board - host_mid ≈ +2.70 s`（`±0.33 s`）。因无第三方基准，暂无法判定偏差来自板端还是本机 PC；Phase 2 日志应统一使用板端 NTP UTC 时间并定期比对 ESP32-C3 上报时间戳 |
| 端口与防火墙 | `iptables` `INPUT/FORWARD/OUTPUT` 策略均为 `ACCEPT`（无 `nftables`）；**TCP 端口 `8088` 空闲未占用**（现占端口：`22`、`80`、`7899`、`127.0.0.1:7681`） |
| `https://api.modelbest.cn` 连通性 | DNS+TCP `55.9 ms` → TLSv1.3 握手 `120.3 ms` → 无鉴权根路径 `HEAD` 返回 HTTP `404`（`144.3 ms`，网络层完全可达，未发送任何密钥） |

### 1.5 OTA 状态、忙碌锁、MAP 绑定凭证结构与本地 NPU 模型（已脱敏实测）

- **OTA 状态**（`python3 /maixapp/modelbest/boot.py status`，已脱敏）：
  - `current`: `"1.0.6"`，`updater.version`: `"2.0.0"`，`boot_ok`: `true`，`idle`: `true`
  - `config.server`: `"https://pineapi2.openbmb.cn"`，`channel`: `"stable"`（`device_id`、`device_token` 已脱敏）
- **忙碌锁机制现状**：
  - `/maixapp/modelbest/run/` 目录**已存在**（目前为空），`/maixapp/modelbest/run/busy` **当前不存在**（待机状态无锁定文件）。
  - `/maixapp/modelbest/` 顶层包含 `.flush.lock`、`.job.lock`、`.outbox.lock`、`boot.py`、`config.json`、`current/`、`releases/`、`run/`、`staging/`、`updater/`。
- **MAP 绑定凭证文件结构（仅键名与类型，未读取/输出明文）**：
  - `/root/o5_config.json`：不存在
  - `/maixapp/modelbest/config.json`：**存在**（`130 B`，权限 `0o600`），顶层 `dict`：
    - `server`: `<str, non-empty, len=27>`
    - `device_token`: `<str, non-empty, len=43>`
    - `channel`: `<str, non-empty, len=6>`
  - `/maixapp/modelbest/updater/` 下另存在 `boot.json`、`profile.json`、`trust.json`（均仅核查键名结构，含公钥/版本元数据）。
  - `/maixapp/modelbest/releases/1.0.6/apps/` 下包含：`map_ocr_cam2`、`map_omni_cam2`、`map_vision_cam2`、`map_voxcpm_cam2`、`modelbest_update`。
- **本地 NPU 模型盘点（`/root/models/`，共 41 个 `.mud` 模型）**：
  - **含 `cat` 类别标签的现成目标检测/分割模型（已核查 `.mud` 的 `labels`）**：
    - `yolo11n.mud`（`has_cat_label: true`）
    - `yolo11s.mud`（`has_cat_label: true`）
    - `yolo11n_seg.mud`（`has_cat_label: true`）
    - `yolo26n.mud`（`has_cat_label: true`）
    - `yolov5s.mud`（`has_cat_label: true`）
  - 其他预装模型：`yolo-world_1_class.mud` / `yolo-world_4_class.mud`（开放词表）、`mixformer_v2.mud`（目标跟踪）、`depth_anything_v2_vits.mud`、`smolvlm`、`qwen2.5`、`sensevoice`、`melotts-zh`、OCR 系列与人脸/手部模型。

---

## 2. 音视频实测结果对比

### 2.1 可用采集方案总对比（已实测）

| 采集路径 | 可用性 | 硬件加速 | 实测结论 |
|---|---|---|---|
| **MaixPy `maix.camera` + `maix.video.Encoder`** | **可用（推荐）** | AX630C ISP + 硬件 VENC（H.264/H.265） | 原生支持 `1280×720@30`、`1920×1080@30` 硬件编码；支持 `path=""` 内存输出 Annex-B H.264 帧（`fr.to_bytes()`），**最适合 5–10 秒 RAM 环形预录缓冲** |
| **MaixPy `maix.video.VideoRecorder`** | API 存在（未做实录） | AX630C 硬件编码 | 暴露 `bind_camera()` / `bind_audio()` / `record_start()` / `record_finish()`，支持绑定音视频；但无法在触发前做无损环形预录 |
| **MaixPy `maix.audio.Recorder`** | **可用（推荐）** | AX630C AI + ALSA | 16k/48k 1ch/2ch `S16_LE` 均稳定，默认 `volume=80`，有效电平清晰（RMS 约 `-40 dBFS`） |
| **V4L2（`/dev/video*`）** | **不可用** | — | 系统无 `/dev/video*` 节点，也未安装 `v4l2-ctl` |
| **ALSA `arecord`** | 可用（备用） | — | `plughw:0,0`（16k/1ch）与 `hw:0,0`（48k/2ch）可录，但默认增益比 `maix.audio.Recorder` 低约 `24 dB`（RMS `-64.5 dBFS`），且实测 `arecord -d 3` 在 `1.55s` 返回（疑似缓冲/时钟行为差异，需谨慎使用） |
| **FFmpeg（`/usr/local/bin/ffmpeg`）** | **仅用于后处理封装/合并（推荐）** | 无软编 libx264；仅含 `v4l2m2m` 与音频编码 | 无 `/dev/video*` 无法直接采视频；但 **`-c:v copy` 无损封装 H.264 + AAC 音频编码极快**（4s 音视频合并仅 `493 ms`，3 段 MP4 拼接仅 `214 ms`，原始 H.264 封装 MP4 仅 `257 ms`） |

### 2.2 视频单录与二次重开实测（`maix.camera` + `maix.video.Encoder`）

| 测试项 | 实测分辨率 / 帧率 | 编码 / Profile | 实测帧数 / 时长 | 码率 / 文件体积 | CPU 平均 / 峰值 | 进程 RSS 峰值 | `MemAvailable` 最低 | `cmm_used` 峰值 |
|---|---|---|---|---|---|---|---|---|
| **720p@30 单录 4s** | `1280×720` / **`30.48 fps`**（容器平均 `30.29`） | H.264 Main（`yuvj420p`） | 采 `122` / 落盘 `120` 帧，`3.962 s` | `2208.3 kbps` / `1,093,678 B`（`1.04 MiB`） | `49.6%` / `72.6%` | `69.99 MiB` | `283.87 MiB` | `116.72 MiB` |
| **1080p@30 单录 3s** | `1920×1080` / **`30.29 fps`**（容器平均 `30.14`） | H.264 Main（`yuvj420p`） | 采 `91` / 落盘 `89` 帧，`2.953 s` | `4360.9 kbps` / `1,609,725 B`（`1.54 MiB`） | `37.7%` / `44.1%` | `80.78 MiB` | `289.72 MiB` | `127.05 MiB` |
| **内存编码 `Encoder("")` 720p@30 3s** | `1280×720` / **`29.87 fps`** | Annex-B H.264（SPS 起始 `00000001274d4034`） | `90` 帧，`3.013 s` | `2151.1 kbps` / `810,115 B`（`0.77 MiB`） | — | — | — | — |
| **关闭后二次重开校验** | `1280×720` / 1s 采 `28` 帧 | — | 打开+读帧 `1178.4 ms` | — | — | `75.08 MiB` | `297.21 MiB` | 开 `117.49` → 关 `67.46 MiB` |

- `close()` 稳定性：显式 `del enc` → `cam.close()` → `gc.collect()` 后，`cmm_used` 正常释放回 `62.15–67.46 MiB`，二次打开无崩溃、`ok: true`。
- **注意**：`del enc` 触发封装落盘/释放编码器时存在 **`0.89–2.01 s` 阻塞**（见 2.4 节 `b3c` 与 `inmem_encoder.close_ms = 1942.0 ms`）。

### 2.3 音频单录与信号质量实测（S16_LE PCM WAV）

| 后端与参数 | 实测时长 / 字节 | 非零占比 | 直流偏移 | 峰值（dBFS） | 整体 RMS（dBFS） | 噪声底 P10（dBFS） | 中位 P50 / P90（dBFS） | CPU 均值 / 峰值 |
|---|---|---|---|---|---|---|---|---|
| `maix.audio.Recorder` `16k / 1ch`（vol=80） | `3.600 s` / `115,244 B` | `98.82%` | `-19.99` | `-18.87` | **`-40.10`** | **`-45.67`** | `-42.39` / `-37.41` | `12.6%` / `16.5%` |
| `maix.audio.Recorder` `48k / 1ch`（vol=80） | `3.600 s` / `345,644 B` | `98.88%` | `-23.66` | `-17.73` | **`-40.26`** | **`-45.25`** | `-42.87` / `-37.94` | `15.3%` / `15.3%` |
| `maix.audio.Recorder` `16k / 2ch`（vol=80） | `3.600 s` / `230,444 B` | `98.38%` | `-8.28` | `-27.54` | `-45.29`（L `-45.26` / R `-45.32`） | `-47.93` | `-46.56` / `-42.96` | `16.8%` / `29.6%` |
| `arecord plughw:0,0` `16k / 1ch` | `3.000 s` / `96,044 B` | `49.05%` | `-0.88` | `-38.90` | `-64.48` | `-68.91` | `-67.47` / `-62.35` | — |
| `arecord hw:0,0` `48k / 2ch` | `3.000 s` / `576,044 B` | `49.38%` | `-0.75` | `-40.77` | `-61.80`（L `-61.82` / R `-61.79`） | `-65.61` | `-63.36` / `-58.08` | — |

- **结论**：麦克风采集到了真实有效的环境声音信号（非全零静音）。`maix.audio.Recorder` `16kHz / 1ch / S16_LE`（`32 KB/s`）已具备充足音量与清晰度；双麦 L/R RMS 几乎一致（差 `0.06 dB`），若仅用于事件声音分析与多模态 API 上传，**单声道 16 kHz 可节省一半体积**。

### 2.4 并发音视频录制与预录切片实测

| 测试模式 | 实测结果 | 耗时 / 音画偏差 | CPU 均值 / 峰值 | `MemAvailable` 最低 | 关键发现 |
|---|---|---|---|---|---|
| **B3a：原生 `Encoder.encode(img, pcm)` 直出 MP4**（720p + 48k/1ch） | **无音轨**（video `36` 帧 / audio **`0`** 帧），`9.44 fps`，`394,843 B` | `4.026 s` | `21.0%` / `25.8%` | `293.61 MiB` | `VideoType.VIDEO_H264` 写 `.mp4` 时传入 `pcm` **被静默丢弃**（未封装音轨） |
| **B3b：双线程分离录（MP4 + WAV）+ `ffmpeg` 合并**（720p + 16k/1ch） | **成功输出带音轨 MP4**（H.264 `34` 帧 + AAC `58` 帧，`16k/1ch`，`410,517 B`），音频线程零报错 | 合并仅 **`493.4 ms`**；视频 `3.699 s` vs 音频 `3.648 s`（偏差 **`51 ms`**） | `18.4%` / `29.2%` | `292.11 MiB` | 音视频硬件无冲突；`ffmpeg -c:v copy -c:a aac -b:a 64k -movflags +faststart` 开销极小 |
| **B3c：3×2s 分段切片 MP4 轮转 + `ffmpeg concat`** | 3 段分别 `20`/`19`/`20` 帧（`196/160/164 KB`），合并成功（`53` 帧 / `5.86 s` / `519,665 B`） | 开段 `2.4–3.3 ms`，**关段阻塞 `894.8–2010.8 ms`**；concat 仅 `213.8 ms` | — | — | **不推荐反复新建/销毁 MP4 `Encoder` 做切片轮转**，关段阻塞 1–2 秒会造成明显丢帧空窗 |
| **C4：独立新进程 `Camera` + `audio.Recorder(block=False)`**（无反复重启） | **`28.37 fps`**，`pcm_bytes = 79,040` vs 理论 `80,070`（完整度 **`98.7%`**） | `2.502 s` | — | — | 证明**单进程持久复用句柄**时并发音视频不会掉到 9 fps |

> [!IMPORTANT]
> **实测异常记录（须在 Phase 3 重点关注）**：在 `probe_b.py` 同一进程内连续经历了 `b1_720p → reopen → b1_1080p → 3 次 audio.Recorder 开关` 之后，后续 `b3a / b3b / b3c` 的视频帧率从 `~30 fps` 骤降至 **`8.9–9.4 fps`**（每帧耗时稳定在 `111 ms`）；而在**全新进程** `probe_c.py` 中，`Camera + Encoder("")` 恢复为 **`29.87 fps`**、`Camera + audio.Recorder` 达到 **`28.37 fps`**。此现象的具体根因（可能是多次重开后 AX/ISP/AE 或 `audio.Recorder` 状态残留）尚待长稳压测复现定位；**工程上应严格避免频繁关闭并重开摄像头/编码器/麦克风。**

---

## 3. 对 PawSense AI Phase 2 / 3 / 4 的直接架构建议与风险点

### 3.1 内存余量与资源预算评估（推论/建议，基于实测基线）

- 扣除 CMM（`512 MiB`）与系统常驻（`launcher` 24M + `tailscaled` 37M + 基础服务）后，**Linux 实际剩余可用内存为 `314–327 MiB`（录像中约 `283–294 MiB`），且 Swap 为 0**。
- 预估 Phase 2–4 主机服务总常驻 RSS 预算：

| 组件 | 预估占用 | 说明 |
|---|---|---|
| FastAPI + Uvicorn + asyncio + Pydantic + SQLite（WAL） | `~45–65 MiB` | 单 worker（**禁止多 worker**） |
| MaixPy `Camera` + `Encoder("")` + `audio.Recorder` | `~25–40 MiB`（Linux RSS）+ `~55 MiB`（CMM） | 单进程持久持有 |
| **10 秒 A/V RAM 环形预录缓冲**（720p@30 2.15 Mbps + 16k/1ch PCM） | **`~3.0 MiB`** | 视频 `~2.69 MiB` + 音频 `~0.31 MiB` |
| 触发时临时 `ffmpeg` 封装合并（短时） | `~15–25 MiB` | 时长约 `0.3–0.6 s` |
| 合计新增 / 安全余量 | **`~88–133 MiB`** / 仍余 **`~180–225 MiB`** | **足以稳定运行**（建议监控 RSS，避免在同进程同时加载 `cv2` 大图或重型 NPU 模型） |

- **风险与建议**：
  - 若后续不依赖 Tailscale 远程访问，或遇到内存吃紧，可考虑按需管理 `tailscaled`（实测占用 `36.8 MiB` RSS）；但在 Phase 2 阶段暂无需关闭。
  - **切勿在 `/tmp` 写入事件音视频**（`tmpfs` 直接吃 Linux 宝贵 RAM），应写入 `/`（`mmcblk1p2` ext4，有约 `50 GiB` 可用空间）并配置定期保留策略（如按天/按总容量滚动清理）。
  - 所有 Python 依赖（`fastapi`、`uvicorn`、`pydantic`、`httpx`、`sqlite3`、`av`、`numpy`、`cv2`）**已全部预装**，Phase 2 可直接零安装启动验证（如需隔离环境，可用 `python3 -m venv --system-site-packages` 复用 `maix`/`av`/`cv2`）。

### 3.2 5–10 秒触发前循环缓存（Pre-record Ring Buffer）最稳实现方案

**推荐方案：内存 GOP 环形缓冲（零断帧）+ 事件触发后异步 `ffmpeg` 无损封装。**

1. **常驻采集管线（单进程、单实例、不频繁开关）**：
   - 视频：`maix.camera.Camera(1280, 720, FMT_YVU420SP, fps=30)` + `maix.video.Encoder(path="", width=1280, height=720, type=VIDEO_H264, framerate=30, gop=30, bitrate=2000000)`（实测 `29.87 fps`，`gop=30` 即每 `1 s` 一个 IDR 关键帧）。
   - 音频：`maix.audio.Recorder(path="", sample_rate=16000, format=FMT_S16_LE, channel=1, block=False)`（或独立音频读线程按 `50–100 ms` 拉取）。
2. **环形缓冲结构**：
   - 视频 `deque`：按 `(monotonic_ts, is_idr, h264_bytes)` 存储最近 `12 秒`（留 2 秒以对齐上一个 IDR 关键帧），上限约 `3.3 MiB`；实测首字节 `00000001 27...`（Annex-B SPS/PPS+IDR），可直接拼接写出 `.h264`。
   - 音频 `deque`：按 `(monotonic_ts, pcm_bytes)` 存储最近 `12 秒` 16kHz 16-bit mono PCM，上限约 `0.38 MiB`。
3. **事件触发与落盘**：
   - 触发时刻向过去回溯 `5–10 s` 并对齐至最近的 IDR 关键帧（误差 `≤1 s`），同时继续追加触发后录像至事件结束；
   - 将切片写入持久盘（如 `/var/lib/pawsense/tmp/<event_id>.h264` 与 `.wav`），**不中断后台采集线程**，在后台用 `asyncio.create_subprocess_exec` 调用：
     ```text
     ffmpeg -y -r 30 -i pre_post.h264 -i pre_post.wav -c:v copy -c:a aac -b:a 64k -movflags +faststart event.mp4
     ```
   - 实测无损封装仅 `257 ms`、音视频合并仅 `493 ms`，CPU 开销极低，且 `event.mp4` 兼容绝大多数播放器与多模态 API。
4. **为什么不推荐 MP4 分段切片轮转**：实测每次销毁重建 MP4 `Encoder` 会阻塞 **`0.9–2.0 s`**，导致预录时间轴出现严重空洞。
5. **备选验证项**：Phase 3 实施前，建议补充一次 30 分钟长稳测试，验证持续 `Encoder("")` + `audio.Recorder("")` 在 `28–30 fps` 下无帧率跌落与内存泄漏。

### 3.3 与桌面 `launcher`、O5 Harness 及 OTA 的协作与冲突规避

1. **与 `launcher` 共存**：探测实测 `launcher daemon` 常驻占 VO/显示池但不占用摄像头或麦克风，PawSense 服务可与其并发采集。唯一注意点是初始化时会打印两次无害的 `AX_POOL_Exit/SetConfig fail`（`0x800B0111` / `0x800B0115`），业务代码应仅以 `Camera.read()` / `Encoder.encode()` 异常为准，不应误判为启动失败。
2. **与 O5 Harness App 抢占防冲突**：若用户手动在屏幕上打开 `camera` 或 `map_*_cam2` 等 App，会抢占摄像头或麦克风。建议 PawSense 服务启动时检测进程/设备状态，在发生硬件独占异常时进入优雅退避重试 + 记录 `status` 告警，而非死循环崩溃；同时**避免在采集期间人工开启相机类 App**。
3. **保护 OTA 更新（`busy` 锁与目录隔离）**：
   - 严禁将 PawSense 代码、配置、SQLite 或录像写入 `/maixapp/modelbest/`。
   - 如需防止后台 OTA 在关键事件录制期间重启应用，可在 Phase 2/3 进一步核对 `/maixapp/modelbest/updater/` 源码对 `run/busy` 的具体锁协议（本次探测仅确认 `/maixapp/modelbest/run/` 目录存在、当前空闲无 `busy` 文件，未改动其任何内容）。
4. **本地 NPU 模型辅助潜力（可选）**：
   - `/root/models/` 已预装含 `cat` 标签的 **`yolo11n.mud` / `yolo26n.mud` / `yolo11n_seg.mud`**。在 Phase 3/4 可选将 `yolo11n` 作为低帧率（如 `1–2 fps`）本地辅助门控，帮助在传感器误报时二次确认「画面中是否有猫」，降低不必要的云端 API 调用成本（需注意 NPU 会额外占用 CMM，实测待 Phase 3 评估）。
5. **Phase 4 网络与时间风险**：
   - `api.modelbest.cn` HTTPS TLSv1.3 连通性实测 `120–144 ms`，8088 端口空闲无防火墙，适合直接托管 `/api/v1/telemetry`（ESP32-C3 走 `wlan0` 局域网 `192.168.0.x` 访问）。
   - 若后续使用 `maix.app` / O5 绑定凭证，切勿在代码/日志/Git 中打印 `/maixapp/modelbest/config.json` 内容；建议 PawSense 使用独立环境变量或受限权限配置文件（`chmod 600`）。

---

## 4. 仍需人工现场确认的项

以下光学、声学与实际猫砂盆场景参数无法通过远程 SSH 探测获取，须人工现场补测后关闭 `hardware_probe.md` 对应条目：

- [ ] 镜头实际水平 / 垂直视场角（FOV）及等效焦距
- [ ] 最近对焦距离与猫砂盆典型距离（30–120 cm）画面清晰度
- [ ] 临时支架多机位/多角度视角测试（入口覆盖、蹲坐/转身/扒砂/掩埋可见性、遮挡评估；**禁止提前定死安装在入口正上方**）
- [ ] 夜间 / 低照度环境画质实拍与补光需求评估（`cam_light_io=B25` 补光对猫咪应激影响）
- [ ] 猫砂盆真实安装位置的环境底噪（如空气净化器运行噪声、刨砂声与排泄声的辨识度）
- [ ] 长期（≥24 小时）在猫砂盆旁持续 `720p@30` 采集时的机身温升与 Wi-Fi 信号稳定性
- [ ] 与 ESP32-C3（`192.168.0.x` 局域网）实机联调时的端到端 NTP 时间偏差与丢包率
- [ ] `b3a/b3b` 复测确认：在**同一长稳进程**中连续运行 30 分钟是否保持 `~30 fps` 而不会掉到 `9 fps`
- [ ] `map_vision_cam2` / OpenBMB MAP 账号可用模型清单、直传视频/音频大小与时长限制、鉴权方案
- [ ] Home Assistant Webhook / REST API 地址与米家空气净化器 5 Pro 实体 ID

---

## 5. `scripts/probe_cam.py` 原始输出摘要

以下为 `python3 /tmp/probe_cam.py --format markdown --output /tmp/probe_cam_raw.md` 在松果 CAM（`maixcam2-943c`）上的完整原始输出（已核查不含敏感信息）：

```markdown
# PawSense AI 硬件与环境实机探测报告（probe_cam.py 输出）

- Schema 版本：`1.0`
- 探测时间（UTC）：`2027-01-02T04:07:19.262519Z`

## 1. 系统与资源

- 主机名：`maixcam2-943c`
- 操作系统：`Ubuntu 22.04 LTS`
- 内核：`Linux 4.19.125`
- 架构：`aarch64`
- CPU 核心数：`2`
- CPU 型号：`未检测到`
- 内存总量 / 可用 / Swap：`447.0 MiB` / `326.9 MiB` / `0.0 B`
- 磁盘 `/`（总 / 已用 / 可用）：`57.9 GiB` / `8.2 GiB` / `49.7 GiB`
- 磁盘 `/root`（总 / 已用 / 可用）：`57.9 GiB` / `8.2 GiB` / `49.7 GiB`

## 2. Python 与命令行工具

- Python 版本：`3.13.2`（`/usr/local/bin/python3`）
- pip：`已安装：/usr/local/bin/pip3`

| 工具 | 状态 | 路径 |
|---|---|---|
| `ffmpeg` | 已安装 | `/usr/local/bin/ffmpeg` |
| `ffprobe` | 未安装 | — |
| `gst-launch-1.0` | 未安装 | — |
| `v4l2-ctl` | 未安装 | — |
| `arecord` | 已安装 | `/usr/bin/arecord` |
| `pactl` | 未安装 | — |
| `lsusb` | 已安装 | `/usr/bin/lsusb` |
| `esptool.py` | 未安装 | — |
| `pio` | 未安装 | — |
| `idf.py` | 未安装 | — |
| `pytest` | 未安装 | — |
| `git` | 未安装 | — |

## 3. 视频设备（V4L2）

- 检测到的设备节点：未检测到 `/dev/video*`
- `v4l2-ctl`：未安装

## 4. 音频设备（ALSA）

- `/dev/snd`：`/dev/snd/by-path`、`/dev/snd/controlC0`、`/dev/snd/pcmC0D0c`、`/dev/snd/pcmC0D1p`、`/dev/snd/timer`
- `/proc/asound/cards`：

0 [Audio          ]: Axera_Audio - Axera Audio
                      Axera Audio

**** List of CAPTURE Hardware Devices ****
card 0: Audio [Axera Audio], device 0: 6051000.i2s_slv-actt 23f2000.audio_codec-0 [6051000.i2s_slv-actt 23f2000.audio_codec-0]
  Subdevices: 1/1
  Subdevice #0: subdevice #0

## 5. 串口与 USB 设备

- 串口节点：未检测到 `/dev/ttyUSB*` 或 `/dev/ttyACM*`
- `/dev/serial/by-id`：未检测到

## 6. 时间与同步状态

- 当前 UTC 时间：`2027-01-02T04:07:24.338224Z`
- 当前本地时间：`2027-01-02T12:07:24.338241+08:00`（时区：`CST`）

Local time: Sat 2027-01-02 12:07:24 CST
           Universal time: Sat 2027-01-02 04:07:24 UTC
                 RTC time: Sat 2027-01-02 04:07:25
                Time zone: Asia/Shanghai (CST, +0800)
System clock synchronized: yes
              NTP service: active
          RTC in local TZ: no
```
