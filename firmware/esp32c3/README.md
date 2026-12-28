# PawSense AI — ESP32-C3 黑 SuperMini 固件（Phase 1）

基于 **VS Code + PlatformIO**（底层 `framework = arduino`，即构建在 ESP-IDF + FreeRTOS 之上的官方 C++ SDK），负责采集 `JH-2009` 红外、`HLK-LD2410S` 24GHz 毫米波、`TW210-D150` 宠物异味模组数据并通过 Wi-Fi HTTP POST 上报。

---

## 1. 环境准备（VS Code + PlatformIO）

1. 在 VS Code 扩展商店安装 **PlatformIO IDE**。
2. 用 VS Code 打开仓库根目录（或在 PlatformIO 中打开 `firmware/esp32c3` 目录）。
3. 首次构建时 PlatformIO 会自动下载 `espressif32` 工具链与框架。

关键构建参数已在 [`platformio.ini`](platformio.ini) 中锁定，无需手动勾选菜单项：
- `board = esp32-c3-devkitm-1`、`board_build.flash_mode = dio`、`board_build.flash_size = 4MB`
- `-DARDUINO_USB_MODE=1`、`-DARDUINO_USB_CDC_ON_BOOT=1`（Type-C 原生 USB CDC 作调试日志，不占用 `UART0`/`UART1`）
- `-std=gnu++17`

---

## 2. 上电前安全与接线检查（必看）

| 模块 | ESP32-C3 SuperMini 脚位 | 关键安全提醒 |
|---|---|---|
| `JH-2009`（已确认 `3–5V` IO 型，Active-LOW） | `3.3V`、`GND`、`GPIO3` | **必须接 `3.3V`（勿接 `5V`）**，确保空闲高电平 `≤3.3V`；接黄线前用万用表确认空闲 `≈3.3V`、触发 `≈0V`。 |
| `HLK-LD2410S`（24GHz 毫米波） | `3.3V`、`GND`、`GPIO6(TX)→RX`、`GPIO7(RX)←OT1`、可选 `GPIO10←OT2` | `0–3.3V` TTL 直连；勿接 `5V`。如不接 `OT2`，将 `include/config.h` 中 `PIN_MMWAVE_OT2` 设为 `-1`。 |
| `TW210-D150`（宠物异味） | `5V(VBUS)`、`GND`、`GPIO5(UART0 RX)←分压/电平转换←A(TX)` | **5V 供电无反接保护！`A(TX)` 为 5V 电平，严禁直连 GPIO5！** 必须经 5V→3.3V 电平转换或电阻分压（如 `1kΩ` 串联 + `2kΩ` 对地）。默认仅收主动上传（`PIN_ODOR_TX = -1`）；禁用硅胶/玻璃胶；正式采集前预热 `≥24h`（存放 1–6 个月 `≥48h`，>6 个月 `≥72h`）。 |

避开引脚：`GPIO2`、`GPIO8`（板载蓝灯 `CD2`，低电平亮）、`GPIO9`（`BOOT` 按键）、`GPIO18/19`（USB Serial/JTAG）。

---

## 3. 分步单传感器独立测试（无需 `secrets.h`）

在 `firmware/esp32c3/` 目录下执行（也可在 VS Code 底部 PlatformIO 环境切换栏选择对应环境点 Upload & Monitor）：

### 3.1 测试 `JH-2009` 红外
```bash
pio run -e test_ir -t upload && pio device monitor
```
用手在探头前遮挡并移开，确认 `state=1 / triggered=true`（对应 `raw=0`）与 `count` 递增。

### 3.2 测试 `HLK-LD2410S` 毫米波
```bash
pio run -e test_mmwave -t upload && pio device monitor
```
观察极简/标准帧解析与 `OT2` 电平。在串口监视器中输入单键可发配置查询指令：
- `v`：读取固件版本（`0x0000`，确认 `V1.1.1` vs 旧版）
- `p`：读取通用参数（`0x0071`）
- `r`：读取触发门限（`0x0073`）
- `h`：读取保持门限（`0x0077`）
- `s`：切换为标准数据模式（含 16 距离门 dB 能量值）
- `m`：切回极简数据模式
- `?`：查看帮助

### 3.3 测试 `TW210-D150` 气味模组
```bash
pio run -e test_odor -t upload && pio device monitor
```
每秒应收到 1 帧 9 字节主动上传帧，观察 `level`（相对等级 `1–500`，**非 `ppm`**）、`csum_err` 与 `warmup_s`。

---

## 4. 完整 Telemetry 固件与联调测试

### 4.1 创建本地配置文件（已被 `.gitignore` 忽略）
```bash
cd firmware/esp32c3
cp include/secrets.example.h include/secrets.h
```
编辑 `include/secrets.h`，填入 Wi-Fi SSID/密码以及目标接收端 URL（先填你电脑的局域网 IP + `:8088/api/v1/telemetry`）。

### 4.2 在电脑上启动 Phase 1 模拟接收服务（仓库根目录）
```bash
python3 scripts/mock_telemetry_server.py --host 0.0.0.0 --port 8088 --jsonl-out data/bench_telemetry.jsonl
```
若在 `secrets.h` 中配置了 `PAWSENSE_API_TOKEN`，启动时加上 `--token "<相同令牌>"`。

### 4.3 烧录并监控完整固件
```bash
cd firmware/esp32c3
pio run -e esp32c3_supermini -t upload && pio device monitor
```
预期行为：
- 板载蓝灯慢闪（约 1s）表示 Wi-Fi 已连接，快闪（约 200ms）表示未连接/重连中。
- 串口每 5s 输出 `[hb]` 心跳（Wi-Fi、RSSI、NTP、sent/buf/drop/fail 与传感器帧计数）。
- 断网时记录自动缓存至 64 条环形缓冲，恢复后按批补发；缓冲满时显式丢弃最旧记录并递增 `dropped_count`。

---

## 5. 主机端单元测试

- 方式 A（仓库根目录，使用 `g++ -std=c++17 -Wall -Wextra -Werror` 与 `pytest`）：
  ```bash
  pytest -v
  ```
- 方式 B（在 `firmware/esp32c3/` 目录用 PlatformIO `native`）：
  ```bash
  pio test -e native
  ```

---

## 6. ESP32-C3 SuperMini 烧录排障提示

- **找不到端口 / 下载失败**：按住 `BOOT` → 按下并松开 `RESET` → 松开 `BOOT` 手动进入下载模式后再点 Upload；上传完成后按一次 `RESET` 运行。
- **串口无输出**：确认使用的是本工程 `platformio.ini`（已强制 `-DARDUINO_USB_CDC_ON_BOOT=1`）。
- **Wi-Fi 断流/连不上**：SuperMini 陶瓷天线板默认满功率有时会出现电源跌落或耦合问题，`include/config.h` 已默认设为 `WIFI_POWER_11dBm`；如信号较弱可在 `config.h` 中调整 `PAWSENSE_WIFI_TX_POWER`。
