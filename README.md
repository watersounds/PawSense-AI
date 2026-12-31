# PawSense AI

猫咪如厕行为多模态识别系统（MVP v1.0）：采集猫咪使用猫砂盆时的视频、音频及 ESP32-C3 传感器数据（红外 `JH-2009`、24GHz 毫米波 `HLK-LD2410S`、异味 `TW210-D150`），调用 MiniCPM 可替换适配层输出结构化分析，由 Home Assistant 校验后控制米家空气净化器 5 Pro，并保留原始事件与人工标签用于后续轻量模型训练。

## 当前进度

- **Phase 0：设备探测** — **已提交（`db92881`）**
  - 完成云端开发环境探测与全部 5 个硬件模块资料核查（含 2 路电平转换模块）
  - 提供无外部依赖的只读探测脚本 [`scripts/probe_cam.py`](scripts/probe_cam.py) 与报告 [`hardware_probe.md`](hardware_probe.md)
  - 待人工补测：在松果 CAM 上运行探测脚本并完成临时支架多机位视角测试
- **Phase 1：ESP32-C3 采集固件（`v0.1.2-phase1`）** — **主机测试、云端交叉编译与 `JH-2009` 实机极性验证已完成**
  - 采用 **VS Code + PlatformIO**（`framework = arduino`，实际验证版本 `espressif32@9.0.0` / `framework-arduinoespressif32@4.40000.0 (4.0.0)`）
  - 已提供离线可用的精确引脚交互式接线图：[`docs/pawsense_wiring_diagram.html`](docs/pawsense_wiring_diagram.html)（含实选 2 路电平转换模块 `Chan1 TXO→TXI` 默认接法与备用电阻分压切换）
  - `JH-2009` 实机 `M01` 模式已确认 Active-HIGH（`IR_ACTIVE_LEVEL = 1`，空旷 `raw=0` / 靠近 `raw=1`，仍须由 `3.3V` 供电）
  - 支持 **NVS 持久化存储 + USB 串口命令行配网**（`set ssid/pass/url/token` + `save`），无需 `secrets.h` 即可编译并生成通用完整固件包
  - 核心解析、配网 CLI 与缓冲逻辑抽离为零 Arduino 依赖的纯 C++17 库 [`firmware/esp32c3/lib/pawsense_core/`](firmware/esp32c3/lib/pawsense_core/)，已修复 `HLK-LD2410S` 官方参考代码遇到负载字节 `0x6E`/`0xF4` 误重置的缺陷
  - 全部 4 个 ESP32-C3 构建环境（`test_ir`、`test_mmwave`、`test_odor`、`esp32c3_supermini`）已在云端零警告通过交叉编译，并配置 GitHub Actions `v*` 标签自动发布工作流
  - 提供 Phase 1 最小模拟接收服务 [`scripts/mock_telemetry_server.py`](scripts/mock_telemetry_server.py)
  - **待人工实测**：`JH-2009` 扫描速度调节与万用表电压复测、NVS 掉电持久化、`HLK-LD2410S` 与 `TW210-D150` 单测及预热、猫咪场景测试

## 当前仓库结构

```text
PawSense-AI/
├── .github/workflows/
│   └── firmware-release.yml
├── .gitignore
├── README.md
├── hardware_probe.md
├── docs/
│   └── pawsense_wiring_diagram.html
├── firmware/esp32c3/
│   ├── platformio.ini
│   ├── README.md
│   ├── include/               # config.h, secrets.example.h, 硬件模块头文件
│   ├── src/                   # main.cpp 及各传感器/Wi-Fi/NTP/Telemetry 实现
│   ├── lib/pawsense_core/     # 纯 C++17 协议解析、去抖、环形缓冲、JSON 序列化
│   └── test/test_pawsense_core/
├── scripts/
│   ├── probe_cam.py
│   ├── package_firmware.py
│   └── mock_telemetry_server.py
└── tests/
    ├── test_probe_cam.py
    ├── test_package_firmware.py
    └── test_firmware_core.py
```

> 暂未创建 Phase 2+ 的 `app/`（FastAPI/SQLite/MiniCPM/HA）目录；所有密钥、`secrets.h`、真实音视频及采集日志均已由 `.gitignore` 忽略。

## 常用命令

### 1. 主机端测试（探测脚本 + C++17 核心库 + 模拟接收端）
```bash
pytest -v
```

### 2. 松果 CAM 实机探测
```bash
python3 scripts/probe_cam.py --format markdown --output cam_probe_local.md
```

### 3. ESP32-C3 固件烧录与单测
详见 [`firmware/esp32c3/README.md`](firmware/esp32c3/README.md)。

### 4. 硬件设计（`W1-H` PCB 与纯 ABS 3D 外壳）
已完成单板 `25.0 × 25.0 mm` 双层载板（KiCad 7 工程、JLCPCB 制造包与集成双路 `BSS138` 电平转换电路）及 `55.0 × 30.2 × 51.3 mm` 参数化纯 ABS 3D 打印外壳（含 `1.00 mm` 平面雷达透波窗与装配 STEP），详见 [`hardware/README.md`](hardware/README.md)。

