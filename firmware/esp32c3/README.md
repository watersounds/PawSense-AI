# PawSense AI — ESP32-C3 黑 SuperMini 固件（Phase 1 · `v0.1.2-phase1`）

基于 **VS Code + PlatformIO**（底层 `framework = arduino`，即构建在 ESP-IDF + FreeRTOS 之上的官方 C++ SDK），负责采集 `JH-2009` 红外、`HLK-LD2410S` 24GHz 毫米波、`TW210-D150` 宠物异味模组数据并通过 Wi-Fi HTTP POST 上报。

**自 `v0.1.1-phase1` 起支持 NVS 持久化存储 + USB 串口命令行配网**，通用 `esp32c3_supermini` 完整固件无需 `secrets.h` 即可直接编译/刷写，上电后通过串口完成配网并永久保存。

---

## 1. 环境准备（VS Code + PlatformIO）

1. 在 VS Code 扩展商店安装 **PlatformIO IDE**（如果直接刷写预编译 `0x0` 固件包，可跳过 PlatformIO）。
2. 用 VS Code 打开仓库根目录（或在 PlatformIO 中打开 `firmware/esp32c3` 目录）。
3. 首次构建时 PlatformIO 会自动下载 `espressif32` 工具链与框架。

关键构建参数已在 [`platformio.ini`](platformio.ini) 中锁定：
- `board = esp32-c3-devkitm-1`、`board_build.flash_mode = dio`、`board_build.flash_size = 4MB`
- `-DARDUINO_USB_MODE=1`、`-DARDUINO_USB_CDC_ON_BOOT=1`（Type-C 原生 USB CDC 作调试与配网串口，不占用 `UART0`/`UART1`）
- `-std=gnu++17`

---

## 2. 上电前安全与接线检查（必看）

> 精确到引脚的交互式接线图（支持离线浏览器直接打开）：[`docs/pawsense_wiring_diagram.html`](../../docs/pawsense_wiring_diagram.html)

| 模块 | ESP32-C3 SuperMini 脚位 | 关键安全提醒 |
|---|---|---|
| `JH-2009`（已实测 `3–5V` IO 型，M01 为 Active-HIGH） | `3.3V`、`GND`、`GPIO3` | **必须接 `3.3V`（勿接 `5V`）**，确保触发高电平 `≤3.3V`；实测 M01 空旷 `raw=0`（`≈0V`）、靠近 `raw=1`（`≈3.3V`）。 |
| `HLK-LD2410S`（24GHz 毫米波） | `3.3V`、`GND`、`GPIO6(TX)→RX`、`GPIO7(RX)←OT1`、可选 `GPIO10←OT2` | `0–3.3V` TTL 直连；勿接 `5V`。如不接 `OT2`，将 `include/config.h` 中 `PIN_MMWAVE_OT2` 设为 `-1`。 |
| `TW210-D150`（宠物异味） | `5V(VBUS)`、`GND`、`GPIO5(UART0 RX)←电平转换←A(TX)` | **5V 供电无反接保护！`A(TX)` 为 5V 电平，严禁直连 GPIO5！** 推荐走 2 路电平转换模块 `Chan1 TXO→TXI`（`HV=5V, LV=3.3V, GND` 共地，勿用 `10k/10k` 的 `RXI/RXO`）；备用 `1kΩ+2kΩ` 分压。默认仅收主动上传（`PIN_ODOR_TX = -1`）；禁用硅胶/玻璃胶；正式采集前预热 `≥24h`（存放 1–6 个月 `≥48h`，>6 个月 `≥72h`）。 |

避开引脚：`GPIO2`、`GPIO8`（板载蓝灯 `CD2`，低电平亮）、`GPIO9`（`BOOT` 按键）、`GPIO18/19`（USB Serial/JTAG）。

---

## 3. 分步单传感器独立测试

在 `firmware/esp32c3/` 目录下执行（也可在 VS Code 底部 PlatformIO 环境切换栏选择对应环境点 Upload & Monitor）：

- **测试 `JH-2009` 红外**：`pio run -e test_ir -t upload && pio device monitor`
- **测试 `HLK-LD2410S` 毫米波**：`pio run -e test_mmwave -t upload && pio device monitor`（串口单键：`v`=固件版本、`p`=通用参数、`r`=触发门限、`h`=保持门限、`s`=标准模式、`m`=极简模式、`?`=帮助）
- **测试 `TW210-D150` 气味模组**：`pio run -e test_odor -t upload && pio device monitor`（输出 `level` 为相对等级 `1–500`，**非 `ppm`**）

---

## 4. 完整固件烧录与 NVS 串口配网（推荐，免改 `secrets.h`）

### 4.1 烧录完整固件
```bash
cd firmware/esp32c3
pio run -e esp32c3_supermini -t upload && pio device monitor
```
（或直接从 GitHub Release / Google Drive 下载 `pawsense-esp32c3_supermini-*-merged-0x0.bin` 从 `0x0` 刷入。）

### 4.2 在电脑上启动 Phase 1 模拟接收服务（仓库根目录）
```bash
python3 scripts/mock_telemetry_server.py --host 0.0.0.0 --port 8088 --jsonl-out data/bench_telemetry.jsonl
```
若需校验令牌，启动时加 `--token "<你的令牌>"`。

### 4.3 通过 USB 串口（`115200`，换行 `LF`/`CRLF`）配网并持久化到 NVS
```text
set ssid 你的WiFi名称
set pass 你的WiFi密码
set url http://你的电脑或CAM局域网IP:8088/api/v1/telemetry
set token 可选令牌（无则省略）
save
```
常用串口命令：

| 命令 | 作用 |
|---|---|
| `help` / `?` | 显示全部命令 |
| `show` | 查看当前配置（密码与 token 自动脱敏为 `*** (len=N)`） |
| `status` | 立即打印一次心跳状态 |
| `set ssid <值>` | 设置 Wi-Fi SSID（1–32 字节，支持中间空格） |
| `set pass <值>` | 设置 Wi-Fi 密码（0–64 字节，回显自动脱敏） |
| `set url <值>` | 设置上报 URL（`http://` 或 `https://`，无空格） |
| `set token <值>` | 设置可选 `X-PawSense-Token`（回显自动脱敏） |
| `set device_id <值>` | 设置 `device_id`（1–64 字符，无空格） |
| `set ntp1 <主机>` / `set ntp2 <主机>` | 设置主/备 NTP 服务器 |
| `unset <ssid\|pass\|token>` | 清空指定字段（需再执行 `save` 生效） |
| `save` | 写入 ESP32 NVS（掉电不丢）并立即重连生效 |
| `clear` | 清空 NVS 并恢复默认配置 |
| `reboot` | 重启 ESP32-C3 |

> **可选编译期默认值**：`include/secrets.h` 现已改为可选。如果你仍想在编译期预填默认值，可复制 `include/secrets.example.h` 为 `include/secrets.h`（已被 `.gitignore` 忽略）；运行期通过串口 `save` 保存到 NVS 的配置优先级更高。

预期行为：
- 板载蓝灯慢闪（约 1s）表示 Wi-Fi 已连接，快闪（约 200ms）表示未连接/未配网/重连中。
- 串口每 5s 输出 `[hb]` 心跳（设备 ID、Wi-Fi、RSSI、NTP、sent/buf/drop/fail 与传感器帧计数）。
- 断网时记录缓存至 64 条环形缓冲，恢复后按批补发；缓冲满时显式丢弃最旧记录并递增 `dropped_count`。

---

## 5. 主机端单元测试

- 方式 A（仓库根目录，`g++ -std=c++17 -Wall -Wextra -Werror` + `pytest`）：`pytest -v`
- 方式 B（`firmware/esp32c3/` 目录）：`pio test -e native`

---

## 6. ESP32-C3 SuperMini 烧录排障提示

- **找不到端口 / 下载失败**：按住 `BOOT` → 按下并松开 `RESET` → 松开 `BOOT` 手动进入下载模式后再点 Upload；上传完成后按一次 `RESET` 运行。
- **串口无输出**：确认使用本工程 `platformio.ini`（已强制 `-DARDUINO_USB_CDC_ON_BOOT=1`）。
- **Wi-Fi 断流/连不上**：`include/config.h` 已默认设为 `WIFI_POWER_11dBm`；如信号较弱可在 `config.h` 中调整 `PAWSENSE_WIFI_TX_POWER`。

---

## 7. GitHub Actions 自动构建与发版

仓库已配置 [`.github/workflows/firmware-release.yml`](../../.github/workflows/firmware-release.yml)（调用 [`scripts/package_firmware.py`](../../scripts/package_firmware.py)）：

- **自动发布 Release**：推送任意 `v*` 标签即可自动跑 `pytest`（含 `g++ -Wall -Wextra -Werror` 单测）、编译全部 4 个 ESP32-C3 环境、合并 `0x0` 镜像并发布 GitHub Release（带 `-` 的标签如 `v0.1.2-phase1` 自动标记为 Pre-release）：
  ```bash
  git tag v0.1.2-phase1
  git push origin v0.1.2-phase1
  ```
- **手动试跑（不发版）**：在 GitHub 仓库 **Actions → ESP32-C3 Firmware Build & Release → Run workflow** 手动触发，产物会上传至 Workflow Artifacts（保留 14 天）。
