# PawSense AI — 松果 CAM（MaixCAM2）边缘服务文档（Phase 2 · `v0.2.0-phase2`）

> 本文档专门面向第二套硬件 **松果 CAM（PineaCam / MaixCAM2，`AX630C_MAIXCAM2_SOM_1G`）**，已于 **2027-01-02** 依据实机探测报告 [`cam_probe_pineacam.md`](../cam_probe_pineacam.md) 完成针对性适配。
>
> 原则声明：系统、内存、存储、音频、MaixPy 采集编码与网络参数均以 [`cam_probe_pineacam.md`](../cam_probe_pineacam.md) 实测为准；镜头光学参数（FOV/焦距/最近对焦）、支架多机位视角、夜间实拍及长稳压测仍待现场确认，**严禁提前定死摄像头安装位置**。

---

## 1. 双硬件架构与职责边界

PawSense AI 采用**双硬件解耦**设计：传感器盒与摄像头主机可分开安装，通过局域网 Wi-Fi HTTP 交换带时间戳的数据。

| 维度 | 硬件 A：ESP32-C3 黑 SuperMini（Phase 1） | 硬件 B：松果 CAM / MaixCAM2（Phase 2 骨架） |
|---|---|---|
| 核心职责 | 采集红外 `JH-2009`、24GHz 毫米波 `HLK-LD2410S`、异味 `TW210-D150` 原始数据并上报 | 接收并归档 telemetry、维护事件索引与人工标签；Phase 3+ 负责 MaixPy 常驻采集、GOP 环形缓冲、MiniCPM 分析与 HA 联动 |
| 硬件 / 系统 | RISC-V MCU，PlatformIO / Arduino C++17，NVS 串口配网 | **`AX630C_MAIXCAM2_SOM_1G`**（2 核 1.2 GHz，`aarch64`，Ubuntu 22.04，Linux 4.19.125，`glibc 2.35`） |
| 内存与存储 | 4MB Flash | `1024 MiB` 物理内存切分为 `512 MiB` CMM + **`447.0 MiB` Linux RAM（`Swap = 0 B`）**；`/` eMMC 可用 **`49.7–50 GiB`** |
| 网络与通信 | Wi-Fi 客户端，定时 `HTTP POST /api/v1/telemetry`（断网 64 条环形缓冲补发） | `wlan0`（`192.168.0.x`）与 `usb0`/`usb1` 并存；端口 `8088` 空闲无防火墙；可选 `X-PawSense-Token` + 幂等去重 |
| 时间同步 | NTP（未同步时 `ntp_synced: false`、`timestamp_utc: null`，保留 `uptime_ms`） | `systemd-timesyncd` active（`Asia/Shanghai`）；记录 `cam_received_at_utc` 与 `estimated_offset_ms` |
| 专用文档入口 | [`firmware/esp32c3/README.md`](../firmware/esp32c3/README.md)、[`pawsense_wiring_diagram.html`](pawsense_wiring_diagram.html) | 本文档（[`docs/cam_service.md`](cam_service.md)）、[`cam_probe_pineacam.md`](../cam_probe_pineacam.md)、[`hardware_probe.md`](../hardware_probe.md) |

---

## 2. 实机探测结论与 Phase 2 适配清单

基于 [`cam_probe_pineacam.md`](../cam_probe_pineacam.md) 实测结果，已对 Phase 2 代码做出以下针对性调整：

| 实测事实（MaixCAM2） | 风险 / 限制 | 已落地的代码与配置调整 |
|---|---|---|
| Linux 仅 `447.0 MiB` RAM，**`Swap = 0 B`**（待机余 `314–327 MiB`、录像中余 `283–294 MiB`） | 多 worker 或高缓存易触发 OOM | `app/main.py` 强制 **`workers=1`**；新增 `app/system_metrics.py` 与 `resources.min_free_mem_mb: 80` 启动告警及 `/api/v1/status` 内存/CMM 监控 |
| **`/tmp` 是 `224 MiB` `tmpfs` 内存盘** | 写入 `/tmp` 直接吞噬 RAM | `is_path_on_tmpfs()` 自动检测并在启动时打印警告、在 `/api/v1/status` 暴露 `storage.storage_on_tmpfs` |
| **`/maixapp/modelbest/` 为 OTA 托管目录** | 写入可能破坏更新或被清空 | `StorageConfig` 增加校验，**直接拒绝**任何指向 `/maixapp/modelbest` 的存储/日志/数据库路径 |
| eMMC（`/`，`mmcblk1p2` ext4）可用 **`49.7–50 GiB`** | 高频同步刷盘增加写放大 | `SQLiteEventIndex` 在 `WAL` 模式下启用 **`PRAGMA synchronous=NORMAL`** |
| **无 `/dev/video*`、无 `v4l2-ctl`、无 `gst-launch-1.0`、无 `ffprobe`、无 `libx264`**；真实采集为 **`maix.camera` (`ov_os04d10`) + `maix.video.Encoder("")` + `maix.audio.Recorder`** + `/usr/local/bin/ffmpeg`（`n6.1.1`，无软编）+ `av 18.0.0` | 原假设 V4L2 与裸 venv 会直接失效；`Encoder.encode(img, pcm)` 会静默丢音轨；反复重建 MP4 `Encoder` 会阻塞 `0.9–2.0 s` 并掉到 `9 fps` | `config/config.example.yaml` 预填 `maixpy_ax630c` 基线（`1280×720@30`、`gop=30`、`2 Mbps`、`16kHz/1ch/vol=80`、`/usr/local/bin/ffmpeg`、`12s` 环形缓冲）；`app/capture/base.py` 新增常驻管线钩子 `start_pipeline()`/`stop_pipeline()` 与只读 `maix`/`ffmpeg`/`av` 可用性探测 |
| Python `3.13.2` 已预装 `fastapi 0.128.0`、`uvicorn 0.40.0`、`pydantic 2.13.4`、`httpx 0.28.1`、`maix 4.12.6`、`av 18.0.0`、`cv2 4.12.0`、`numpy 2.2.6`；**`PyYAML` 未确认预装**，且无 `cargo`/`rustc`、`git` | 裸 `python3 -m venv` 会隐藏厂商 `maix` 包；强依赖 `PyYAML` 无法零安装启动 | `app/config.py` 改为**惰性加载 `PyYAML`**，并原生支持零依赖 **`.json` 配置文件**（自动依次查找 `config/config.yaml` → `config/config.json`） |
| `systemd-timesyncd` active | 个别精简镜像 `timedatectl show` 行为差异 | `SensorRegistry.get_cam_ntp_synced()` 增加 `timedatectl status` 回退解析 |

---

## 3. 在 MaixCAM2 上的部署与启动

### 3.1 上传代码（板端未预装 `git`）

可通过 USB 虚拟网卡（`10.34.29.x`）或局域网 Wi-Fi（`wlan0` `192.168.0.x`）同步仓库，忽略本地构建/数据目录：

```bash
rsync -avz --exclude '.git' --exclude '.pio' --exclude 'data' --exclude 'logs' \
  --exclude '.env' --exclude 'config/config.yaml' --exclude 'config/config.json' \
  --exclude 'hardware' --exclude '__pycache__' --exclude '.pytest_cache' \
  ./ root@<MaixCAM2_IP>:/root/PawSense-AI/
```

（如无 `rsync`，也可使用 `scp -r`。）

### 3.2 Python 运行方式（严禁使用裸 `venv`！）

> [!WARNING]
> **不要执行不带参数的 `python3 -m venv .venv`**——那会隔离掉系统预装的 `maix 4.12.6`、`av 18.0.0`、`cv2 4.12.0`、`fastapi 0.128.0` 等包，且板端无 `cargo`/`rustc` 容易触发编译报错。

- **方案 A（推荐：直接复用系统 Python `/usr/local/bin/python3`，零安装启动）**：
  - 预装依赖已涵盖 `fastapi`、`uvicorn`、`pydantic`、`httpx`、`sqlite3`、`maix`、`av`、`cv2`。
  - 若不想安装 `PyYAML`，可直接使用 **`config/config.json`** 或默认配置启动（不放 `config/config.yaml` 即可零依赖启动）。
  - 若要使用 `config/config.yaml`，只需额外执行 `pip3 install PyYAML`。
- **方案 B（如需隔离依赖）**：
  ```bash
  /usr/local/bin/python3 -m venv --system-site-packages .venv
  source .venv/bin/activate
  pip install PyYAML   # 仅在使用 .yaml 配置时需要
  ```

### 3.3 准备配置文件与存储目录（避开 `/tmp` 与 `/maixapp/modelbest/`）

建议把持久数据放到 `/`（`mmcblk1p2` ext4，约 `49.7 GiB` 可用）下的独立目录，例如 `/var/lib/pawsense`：

```bash
mkdir -p /var/lib/pawsense/events /var/lib/pawsense/telemetry /var/lib/pawsense/logs
cp .env.example .env
chmod 600 .env
```

零依赖 `.json` 配置示例（保存为 `config/config.json`，已加入自定义运行路径）：

```json
{
  "app": { "host": "0.0.0.0", "port": 8088, "timezone": "Asia/Shanghai", "log_level": "INFO" },
  "auth": { "require_token": true },
  "resources": { "min_free_mem_mb": 80 },
  "storage": {
    "data_dir": "/var/lib/pawsense",
    "events_dir": "/var/lib/pawsense/events",
    "telemetry_dir": "/var/lib/pawsense/telemetry",
    "sqlite_path": "/var/lib/pawsense/pawsense.db",
    "logs_dir": "/var/lib/pawsense/logs"
  },
  "capture": {
    "enabled": false,
    "backend": "maixpy_ax630c",
    "width": 1280,
    "height": 720,
    "fps": 30,
    "ffmpeg_bin": "/usr/local/bin/ffmpeg"
  }
}
```

（若已安装 `PyYAML`，也可直接 `cp config/config.example.yaml config/config.yaml` 并修改 `storage.*` 路径。）

安全红线：
- 在 `.env` 中配置 `PAWSENSE_API_TOKEN`（开启 `auth.require_token: true` 后若缺失将 fail-closed 返回 `503 auth_misconfigured`）。
- 仅限局域网内访问，**严禁暴露到公网**。
- 切勿读取、打印或提交 `/maixapp/modelbest/config.json` 中的绑定凭证。
- `TW210-D150` 异味单位固定为 **`relative_level_1_500`**，Pydantic 层强制拒绝 `ppm`。

### 3.4 启动服务（强制单 worker）

方式 A（推荐）：

```bash
/usr/local/bin/python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8088 --workers 1
```

方式 B（已内置 `workers=1`）：

```bash
/usr/local/bin/python3 -m app.main
```

快速自检：

```bash
curl -s http://127.0.0.1:8088/health | python3 -m json.tool
curl -s -H "X-PawSense-Token: <你的令牌>" http://127.0.0.1:8088/api/v1/status | python3 -m json.tool
```

在 `/api/v1/status` 中重点核对：
- `cam.maix_available: true`、`cam.ffmpeg_available: true`、`cam.pyav_available: true`
- `cam.mem_available_mb`、`cam.process_rss_mb`、`cam.cmm_total_mb` / `cam.cmm_used_mb`、`cam.low_memory: false`
- `cam.cam_ntp_synced: true`
- `storage.storage_on_tmpfs: false`、`storage.sqlite_ok: true`

> 模块导入安全：`import app.main` 不会创建 `data/` 或 `logs/`；目录初始化、SQLite 建表、挂载点/内存告警与未完成事件 `interrupted` 恢复仅在 `lifespan` 中执行。

---

## 4. 与 ESP32-C3 联调及无硬件模拟测试

### 4.1 对接 ESP32-C3 实机（通过 USB 串口命令行）

将 ESP32-C3 上报地址指向 MaixCAM2 的 `wlan0` 局域网 IP（`192.168.0.x`）：

```text
set url http://<MaixCAM2_wlan0_IP>:8088/api/v1/telemetry
set token <与 .env PAWSENSE_API_TOKEN 一致；未启用可省略>
save
```

### 4.2 使用 `scripts/simulate_esp32.py` 模拟联调

仅依赖 Python 3 标准库，生成与 ESP32-C3 `pawsense_core` 完全一致的 `schema_version: "1.0"` JSON（含有效 `TW210-D150` 校验和与 `HLK-LD2410S` 原始帧）：

```bash
python3 scripts/simulate_esp32.py --dry-run --scenario defecation --count 3 --mmwave-mode standard
python3 scripts/simulate_esp32.py --url http://<MaixCAM2_IP>:8088/api/v1/telemetry --scenario defecation --count 10 --token <令牌>
python3 scripts/simulate_esp32.py --url http://<MaixCAM2_IP>:8088/api/v1/telemetry --scenario ntp_unsynced --count 3 --token <令牌>
python3 scripts/simulate_esp32.py --url http://<MaixCAM2_IP>:8088/api/v1/telemetry --scenario duplicate_retry --count 3 --token <令牌>
```

支持场景：`idle`、`visit`、`urination`、`defecation`、`ntp_unsynced`、`duplicate_retry`。

---

## 5. HTTP API 契约与数据落盘说明

| 方法 | 路径 | 鉴权 | Phase 2 状态与说明 |
|---|---|---|---|
| `GET` | `/health` | 否 | 已实现：存活探针及 SQLite `ping` 状态 |
| `GET` | `/api/v1/status` | 可选/按配置 | 已实现：CAM 状态、内存/CMM/RSS、`maix`/`ffmpeg`/`av` 可用性、`storage_on_tmpfs`、磁盘余量、事件统计、传感器在线快照与能力标志（无秘密字段） |
| `POST` | `/api/v1/telemetry` | 可选/按配置 | 已实现：接收 ESP32 `1.0` 全量或最小报文，体积限制、校验、LRU 幂等去重（`(device_id, seq, uptime_ms, timestamp_utc)` 防重启误判）、按日 JSONL 与事件 `sensors.jsonl` 追加 |
| `POST` | `/api/v1/sensor-event` | 可选/按配置 | 已实现记录：写入 SQLite `sensor_events` 表，`state_machine_active: false` |
| `GET` | `/api/v1/events` | 可选/按配置 | 已实现：支持 `status`、`event_type`、`human_label`、`limit`、`offset` 筛选分页 |
| `GET` | `/api/v1/events/{event_id}` | 可选/按配置 | 已实现：返回索引记录、`event_info.json`、`ai_result.json`、`human_label.json` 及文件存在状态 |
| `POST` | `/api/v1/events/{event_id}/analyze` | 可选/按配置 | 占位：不存在返回 `404`；存在返回 `501 not_implemented`（MiniCPM 留待 Phase 4） |
| `POST` | `/api/v1/events/{event_id}/label` | 可选/按配置 | 已实现：校验 5 类枚举，原子写入 `human_label.json` 并同步更新 SQLite 索引 |

统一错误返回格式：

```json
{"error": {"code": "validation_error", "message": "..."}}
```

存储目录结构（运行时生成，均被 `.gitignore` 忽略；板端推荐放在 `/var/lib/pawsense/`）：

```text
<data_dir>/
├── pawsense.db                          # SQLite WAL + synchronous=NORMAL
├── telemetry/
│   └── telemetry_YYYY-MM-DD.jsonl       # 按 UTC 日期滚动的原始遥测流
└── events/
    └── event_000001/
        ├── event_info.json              # 原子写入，重启恢复标记 interrupted
        ├── sensors.jsonl
        ├── ai_result.json               # Phase 4 写入
        └── human_label.json             # 人工真值标签（原子写入）
<logs_dir>/
└── pawsense_cam.log                     # RotatingFileHandler（5MB × 5），含 UTC 与 [event_id=...]
```

---

## 6. `systemd` 常驻服务参考模板（待板端实测）

```ini
[Unit]
Description=PawSense AI CAM Edge Service (MaixCAM2)
After=network-online.target time-sync.target
Wants=network-online.target

[Service]
Type=simple
User=root
WorkingDirectory=/root/PawSense-AI
EnvironmentFile=/root/PawSense-AI/.env
ExecStart=/usr/local/bin/python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8088 --workers 1
Restart=on-failure
RestartSec=5
MemoryHigh=140M
MemoryMax=180M

[Install]
WantedBy=multi-user.target
```

> 说明：`MemoryHigh`/`MemoryMax` 按 `cam_probe_pineacam.md` 3.1 节预算（Phase 2–4 合计新增约 `88–133 MiB`）设定，防止异常泄漏拖垮整机（`Swap = 0 B`）。尚未在 MaixCAM2 实体上启用验证。

---

## 7. Phase 3 采集管线基线与仍待现场确认事项

### Phase 3 已验证设计方向（依据 `cam_probe_pineacam.md` 3.2–3.3 节）
- **单进程常驻采集 + RAM GOP 环形缓冲**：`maix.camera.Camera(1280, 720, FMT_YVU420SP, fps=30)` + `maix.video.Encoder(path="", width=1280, height=720, type=VIDEO_H264, framerate=30, gop=30, bitrate=2000000)`（实测 `29.87 fps`，12 秒约 `3.3 MiB`）+ `maix.audio.Recorder(path="", sample_rate=16000, format=FMT_S16_LE, channel=1, block=False)`（12 秒约 `0.38 MiB`）。
- **无损后封装**：事件结束后异步调用 `/usr/local/bin/ffmpeg -y -r 30 -i pre_post.h264 -i pre_post.wav -c:v copy -c:a aac -b:a 64k -movflags +faststart event.mp4`（实测合并仅 `~493 ms`）；用预装 `av 18.0.0`（PyAV）替代缺失的 `ffprobe` 校验媒体元数据。
- **避坑**：不要用 `Encoder.encode(img, pcm)` 直出 MP4（实测静默丢音轨）；不要频繁销毁重建 MP4 `Encoder`（实测关段阻塞 `0.9–2.0 s` 且反复重开后曾掉至 `9 fps`）；忽略初始化时 `launcher` 共存打印的无害 `AX_POOL_Exit/SetConfig fail` 日志，但避免采集期间人工打开屏幕上的相机类 App。

### 仍需人工现场确认的项（对应 `cam_probe_pineacam.md` 第 4 节）
- [ ] 在 MaixCAM2 实机启动 Phase 2 服务并核对 `/api/v1/status`（`maix_available`、`cmm_total_mb`、`cam_ntp_synced`、`storage_on_tmpfs`）。
- [ ] 镜头 FOV、等效焦距、最近对焦距离（30–120 cm 清晰度）。
- [ ] 临时支架多机位/多角度视角测试（**严禁提前定死入口正上方**）及夜间/低照度画质（含补光灯 `cam_light_io=B25` 对猫应激评估）。
- [ ] 猫砂盆真实安装位置的环境底噪（如净化器开启噪声）。
- [ ] 同一常驻进程 30 分钟以上长稳测试（验证持续 `720p@30` 不掉到 `9 fps`、无内存泄漏、温升与 Wi-Fi 稳定性）。
- [ ] ESP32-C3 与 MaixCAM2（`wlan0` `192.168.0.x`）实机联调及端到端 NTP 偏差统计。
- [ ] Phase 4（MiniCPM API 模型清单、音视频大小限制与 `MultimodalAnalyzer`）及 Phase 5（HA Webhook / 米家空气净化器 5 Pro 实体控制）。
