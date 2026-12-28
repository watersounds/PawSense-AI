# PawSense AI

猫咪如厕行为多模态识别系统（MVP v1.0）：采集猫咪使用猫砂盆时的视频、音频及 ESP32-C3 传感器数据（红外 `JH-2009`、24GHz 毫米波 `HLK-LD2410S`、异味 `TW210-D150`），调用 MiniCPM 可替换适配层输出结构化分析，由 Home Assistant 校验后控制米家空气净化器 5 Pro，并保留原始事件与人工标签用于后续轻量模型训练。

## 当前进度

- **当前阶段**：`Phase 0：设备探测`
- **已完成**：
  - 当前云端开发环境（`devbox`）实机探测（注：非松果 CAM 实体设备）
  - Google Drive `PawSense AI/docs/` 全部 4 个硬件模块资料核查（文档已核实，待上电实测）
  - 编写无外部依赖的只读探测脚本 [`scripts/probe_cam.py`](scripts/probe_cam.py) 及单元测试 [`tests/test_probe_cam.py`](tests/test_probe_cam.py)
  - 输出探测报告 [`hardware_probe.md`](hardware_probe.md)
- **待人工实测 / 确认**：
  - 在松果 CAM 上运行探测脚本并补充临时支架多机位视角测试
  - 万用表核实 `JH-2009` 电平与触发极性、`TW210-D150` 5V→3.3V 转换及预热
  - `HLK-LD2410S` 首次串口固件版本/门限编码核对及猫咪场景实测
  - 确认 MiniCPM API 能力、HA 净化器实体 ID 与 ESP32-C3 开发框架偏好

## Phase 0 文件清单

```text
PawSense-AI/
├── .gitignore
├── README.md
├── hardware_probe.md
├── scripts/
│   └── probe_cam.py
└── tests/
    └── test_probe_cam.py
```

> 暂不创建 `app/`、`firmware/`、`config/` 等 Phase 1–6 目录；所有密钥、真实音视频、传感器日志与本地配置均已由 `.gitignore` 忽略。

## 使用方法

### 1. 在松果 CAM 上执行只读硬件探测

`scripts/probe_cam.py` 仅使用 Python 3 标准库，无需安装额外依赖，默认不采集 Wi-Fi SSID、IP 地址或 MAC 地址。

```bash
# 生成 Markdown 报告
python3 scripts/probe_cam.py --format markdown --output cam_probe_local.md

# 生成 JSON 报告
python3 scripts/probe_cam.py --format json --output cam_probe_local.json
```

### 2. 运行单元测试

```bash
pytest -v
```
