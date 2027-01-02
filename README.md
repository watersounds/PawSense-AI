# PawSense AI

猫咪如厕行为多模态识别系统（MVP v1.0）：采集猫咪使用猫砂盆时的视频、音频及 ESP32-C3 传感器数据（红外 `JH-2009`、24GHz 毫米波 `HLK-LD2410S`、异味 `TW210-D150`），调用 MiniCPM 可替换适配层输出结构化分析，由 Home Assistant 校验后控制米家空气净化器 5 Pro，并保留原始事件与人工标签用于后续轻量模型训练。

## 双硬件文档入口

| 硬件节点 | 专用文档 | 说明 |
|---|---|---|
| **ESP32-C3 黑 SuperMini**（传感器采集节点） | [`firmware/esp32c3/README.md`](firmware/esp32c3/README.md) · [`docs/pawsense_wiring_diagram.html`](docs/pawsense_wiring_diagram.html) · [`hardware/README.md`](hardware/README.md) | 接线安全红线、单传感器单测、NVS 串口配网、`W1-H` PCB 与纯 ABS 3D 外壳 |
| **松果 CAM / MaixCAM2**（边缘音视频与服务主机） | [`docs/cam_service.md`](docs/cam_service.md) · [`cam_probe_pineacam.md`](cam_probe_pineacam.md) · [`hardware_probe.md`](hardware_probe.md) | 实机探测报告（`AX630C` / `ov_os04d10` / 447 MiB RAM）、Phase 2 服务部署与 API 契约 |

## 当前进度

- **Phase 0：设备探测** — **已完成远程实机探测（`d2bd3eb`）**
  - 完成云端开发环境探测与全部 5 个传感器硬件模块资料核查（[`hardware_probe.md`](hardware_probe.md)）
  - 完成 **松果 CAM / MaixCAM2（`AX630C_MAIXCAM2_SOM_1G`）** 实机 SSH 探测（[`cam_probe_pineacam.md`](cam_probe_pineacam.md)）：Ubuntu 22.04 `aarch64`、Python `3.13.2`、Linux `447 MiB` RAM（`Swap = 0 B`）+ `512 MiB` CMM、eMMC `/` 余 `49.7 GiB`、无 `/dev/video*`、走 `maix.camera`（`ov_os04d10`）+ `maix.video.Encoder("")` + `maix.audio.Recorder` + `ffmpeg n6.1.1`
  - 待现场补测：镜头 FOV/最近对焦、临时支架多机位视角测试、夜间画质与猫砂盆位底噪
- **Phase 1：ESP32-C3 采集固件（`v0.1.2-phase1`）** — **主机测试、云端交叉编译与 `JH-2009` 实机极性验证已完成**
  - 采用 **VS Code + PlatformIO**（`framework = arduino`，实际验证版本 `espressif32@9.0.0` / `framework-arduinoespressif32@4.40000.0 (4.0.0)`）
  - 已提供离线可用的精确引脚交互式接线图：[`docs/pawsense_wiring_diagram.html`](docs/pawsense_wiring_diagram.html)（含实选 2 路电平转换模块 `Chan1 TXO→TXI` 默认接法与备用电阻分压切换）
  - `JH-2009` 实机 `M01` 模式已确认 Active-HIGH（`IR_ACTIVE_LEVEL = 1`，空旷 `raw=0` / 靠近 `raw=1`，仍须由 `3.3V` 供电）
  - 支持 **NVS 持久化存储 + USB 串口命令行配网**（`set ssid/pass/url/token` + `save`），无需 `secrets.h` 即可编译并生成通用完整固件包
  - 核心解析、配网 CLI 与缓冲逻辑抽离为零 Arduino 依赖的纯 C++17 库 [`firmware/esp32c3/lib/pawsense_core/`](firmware/esp32c3/lib/pawsense_core/)，已修复 `HLK-LD2410S` 官方参考代码遇到负载字节 `0x6E`/`0xF4` 误重置的缺陷
  - 全部 4 个 ESP32-C3 构建环境（`test_ir`、`test_mmwave`、`test_odor`、`esp32c3_supermini`）已在云端零警告通过交叉编译，并配置 GitHub Actions `v*` 标签自动发布工作流
  - 提供 Phase 1 最小模拟接收服务 [`scripts/mock_telemetry_server.py`](scripts/mock_telemetry_server.py)
  - **待人工实测**：`JH-2009` 扫描速度调节与万用表电压复测、NVS 掉电持久化、`HLK-LD2410S` 与 `TW210-D150` 单测及预热、猫咪场景测试
- **硬件设计（`W1-H` PCB 与纯 ABS 3D 外壳）** — **已提交（`cad60e2` / `fde752b`）**
  - 已完成单板 `25.0 × 25.0 mm` 双层载板（KiCad 7 工程、JLCPCB 制造包与集成双路 `BSS138` 电平转换电路）及 `55.0 × 30.2 × 51.3 mm` 参数化纯 ABS 3D 打印外壳（含 `1.00 mm` 平面雷达透波窗与装配 STEP），详见 [`hardware/README.md`](hardware/README.md)
- **Phase 2：CAM 服务骨架（`v0.2.0-phase2`）** — **已按 MaixCAM2 实测完成适配（待上板部署实测）**
  - 建立模块化解耦结构 [`app/`](app/)（`api`、`schemas`、`storage`、`sensors`、`event_manager`、`capture`、`analyzer`、`ha_client`、`system_metrics`）
  - 针对 MaixCAM2 实测限制适配：强制单 worker、惰性加载 `PyYAML` 并原生支持零依赖 `.json` 配置、拦截 `/maixapp/modelbest/` OTA 目录、检测 `/tmp` tmpfs 告警、SQLite `WAL + synchronous=NORMAL`、监控 Linux RAM/RSS/CMM 与 `maix`/`ffmpeg`/`av` 可用性、`timedatectl status` 回退解析
  - 实现 `/health`、`/api/v1/status`、`/api/v1/telemetry`、`/api/v1/sensor-event`、`/api/v1/events*`（`/analyze` 占位 `501`），统一错误 JSON、请求体限流与可选 `X-PawSense-Token` 鉴权
  - 提供无外部依赖的 ESP32-C3 遥测模拟脚本 [`scripts/simulate_esp32.py`](scripts/simulate_esp32.py)，并与纯 C++17 `pawsense_core` 导出的真实 JSON 完成端到端互通测试
  - 尚未启用真实音视频采集（Phase 3：MaixPy 常驻 GOP 环形缓冲）、MiniCPM 适配（Phase 4）与 Home Assistant 控制（Phase 5）

## 当前仓库结构

```text
PawSense-AI/
├── .github/workflows/
│   └── firmware-release.yml
├── .env.example
├── .gitignore
├── README.md
├── hardware_probe.md          # Phase 0 总报告与传感器模块核查
├── cam_probe_pineacam.md      # 松果 CAM / MaixCAM2 实机探测报告
├── requirements.txt
├── requirements-dev.txt
├── app/                       # Phase 2 松果 CAM FastAPI 服务骨架
│   ├── main.py                # 应用工厂、lifespan 恢复/告警、单 worker 入口
│   ├── config.py              # JSON/YAML(惰性) + .env 加载、OTA 目录保护、秘密脱敏
│   ├── system_metrics.py      # Linux RAM / RSS / AX630C CMM / tmpfs 检测
│   ├── exceptions.py          # 统一错误 JSON 异常处理
│   ├── logging_setup.py       # UTC 结构化日志与 event_id ContextVar
│   ├── api/                   # health / status / telemetry / sensor-event / events 路由
│   ├── schemas/               # 版本化 Pydantic 模型（拒绝 ppm）
│   ├── storage/               # SQLite(WAL+NORMAL) 索引、JSONL 存储与原子事件文件
│   ├── sensors/               # 传感器在线快照、LRU 去重与 NTP 回退检测
│   ├── event_manager/         # Phase 3 状态机占位骨架
│   ├── capture/               # Phase 3 MaixPy 常驻管线抽象接口（只读探针）
│   ├── analyzer/              # Phase 4 MultimodalAnalyzer 抽象接口（未配置）
│   └── ha_client/             # Phase 5 受限 HA 客户端抽象接口（noop）
├── config/
│   └── config.example.yaml
├── docs/
│   ├── cam_service.md         # 松果 CAM / MaixCAM2 部署与适配文档
│   └── pawsense_wiring_diagram.html
├── firmware/esp32c3/          # Phase 1 ESP32-C3 黑 SuperMini 固件
├── hardware/                  # W1-H KiCad 7 PCB 与纯 ABS 3D 外壳
├── scripts/
│   ├── probe_cam.py
│   ├── package_firmware.py
│   ├── mock_telemetry_server.py
│   └── simulate_esp32.py      # Phase 2 无硬件 ESP32-C3 遥测模拟脚本
└── tests/
    ├── test_probe_cam.py
    ├── test_package_firmware.py
    ├── test_firmware_core.py
    ├── test_hardware_deliverables.py
    ├── test_cam_config_and_logging.py
    ├── test_cam_storage.py
    ├── test_cam_api.py
    └── test_simulate_esp32.py
```

> 所有密钥、`.env`、`config/config.yaml`、`config/config.json`、`secrets.h`、真实音视频、`data/` 与 `logs/` 均已由 `.gitignore` 忽略。

## 常用命令

### 1. 主机端全部测试（Phase 0 + Phase 1 C++17 核心库 + W1-H 硬件 + Phase 2 CAM 服务）
```bash
pytest -v
```

### 2. 松果 CAM / MaixCAM2 实机探测与服务启动
详见 [`docs/cam_service.md`](docs/cam_service.md)（板端复用 `/usr/local/bin/python3`，强制 `--workers 1`，勿将 data 放 `/tmp` 或 `/maixapp/modelbest/`）：
```bash
python3 scripts/probe_cam.py --format markdown --output cam_probe_local.md
/usr/local/bin/python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8088 --workers 1
```

### 3. 无硬件模拟 ESP32-C3 上报
```bash
python3 scripts/simulate_esp32.py --dry-run --scenario defecation --count 3
python3 scripts/simulate_esp32.py --url http://127.0.0.1:8088/api/v1/telemetry --scenario defecation --count 10
```

### 4. ESP32-C3 固件烧录与单测 / 硬件设计
详见 [`firmware/esp32c3/README.md`](firmware/esp32c3/README.md) 与 [`hardware/README.md`](hardware/README.md)。
