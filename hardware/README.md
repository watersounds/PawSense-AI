# PawSense AI — `W1-H` 硬件设计文档

本目录包含经确认锁定的 **`W1-H`** 紧凑型一体化硬件工程：
- **单板载板 PCB**：`25.0 × 25.0 × 1.6 mm` 双层 FR-4（集成双路 `BSS138` 双向 `5V ↔ 3.3V` 电平转换、ESP32-C3 SuperMini 双兼容焊盘、`C3` 天线严格净空区）。
- **纯 ABS 3D 打印外壳**：外轮廓 `55.0 (Y) × 30.2 (X) × 51.3 (Z) mm`，纯平左侧 `X=0` 粘贴面，无热熔螺母（全部使用 M2 / M2.5 自攻螺丝）。

> **坐标系约定（右手系，mm）**：`+X` = 右（朝猫砂盆内，`X=0` 为纯平左贴壁面）、`-Y` = 前（USB-C 水平出线）、`+Y` = 后（`JH-2009` 竖向感应窗朝猫砂盆入口）、`+Z` = 上（顶部检修盖）。

---

## 目录结构

```text
hardware/
├── README.md
├── pcb/
│   ├── pawsense_w1h.kicad_pro          # KiCad 7 工程文件（JLCPCB 2 层规则）
│   ├── pawsense_w1h.kicad_sch          # 完整原理图（内嵌符号库 + PWR_FLAG）
│   ├── pawsense_w1h.kicad_pcb          # 25×25 mm 双层布线完成版（0 违规 / 0 未连）
│   ├── generate_pawsense_pcb.py        # 可复现 KiCad 工程生成脚本
│   ├── verify_pcb.py                   # 基于 pcbnew 的几何 DRC / 净空 / 连通 / 网表校验脚本
│   ├── export_fabrication.py           # Gerber / BOM / CPL / PDF / SVG / STEP 导出脚本
│   └── fabrication/
│       ├── pawsense_w1h_gerbers.zip    # JLCPCB 直接上传的 Gerber + Excellon 钻孔包
│       ├── jlcpcb_bom.csv              # 背面 SMD 贴片 BOM（含立创商城编号）
│       ├── jlcpcb_cpl.csv              # 背面 SMD 贴片坐标（11 个器件）
│       ├── pawsense_w1h_bom_full.csv   # 含插件/直焊模块的全量 BOM 参考
│       ├── pawsense_w1h.net            # KiCad 网表
│       ├── pawsense_w1h_schematic.pdf  # 原理图 PDF（另附 .png 预览）
│       ├── pawsense_w1h_pcb_top.svg    # 顶层预览（另附 .png）
│       ├── pawsense_w1h_pcb_bottom.svg # 底层镜像预览（另附 .png）
│       ├── pawsense_w1h_pcb.step       # PCB 3D STEP 模型
│       ├── erc_report.json             # 原理图网表一致性报告（0 错误）
│       └── drc_report.json             # 几何 DRC 与连通性报告（0 违规 / 0 未连）
└── enclosure/
    ├── generate_w1h_enclosure.py       # CadQuery 参数化外壳生成与校验脚本
    ├── pawsense_w1h_body.stl           # 主体（已按 X=0 纯平面贴床旋转）
    ├── pawsense_w1h_top_lid.stl        # 顶盖（已顶面朝下免支撑旋转，含 10° 倒角、JH-2009 压爪与顶缝封盖）
    ├── pawsense_w1h_radome_1mm.stl     # 23.2×23.2×1.00 mm 平面纯 ABS 透波窗
    ├── pawsense_w1h_baffle.stl         # 25.8×20.2×1.20 mm 可拆卸水平隔热/气密隔板
    ├── pawsense_w1h_body.step          # 主体 STEP（装配坐标）
    ├── pawsense_w1h_top_lid.step       # 顶盖 STEP（装配坐标）
    ├── pawsense_w1h_radome_1mm.step    # 透波窗 STEP（装配坐标）
    ├── pawsense_w1h_baffle.step        # 可拆卸隔板 STEP（装配坐标）
    ├── pawsense_w1h_assembly.step      # 含传感器/主板/隔板参考件的完整装配 STEP
    ├── enclosure_report.json           # STL 水密性 / 单连通体 / 左背板与台阶隔墙实心 / 顶插净空与零干涉校验报告
    └── renders/                        # 多角度预览图与修复特写图（w1h_fixes_closeup.png）
```

---

## 一、PCB 打样与贴片（嘉立创 / JLCPCB）

| 参数 | 推荐取值 |
| --- | --- |
| 尺寸 | `25.0 × 25.0 mm`（圆角 `R=1.0 mm`） |
| 层数 / 板厚 / 铜厚 | 2 层 FR-4 / `1.6 mm` / `1 oz` |
| 阻焊 / 表面处理 | 任意（推荐黑/哑绿油 + 沉金 ENIG 或无铅喷锡 HASL） |
| 生产文件 | 上传 `pcb/fabrication/pawsense_w1h_gerbers.zip` |
| 可选 SMT（仅背面 Bottom） | 上传 `jlcpcb_bom.csv` + `jlcpcb_cpl.csv`；**若选 PCBA，请在嘉立创 3D 预览中重点核对 `Q1`/`Q2`（`SOT-23` `BSS138`）的 1 脚朝向** |

### PCB 校验说明（透明披露）

当前云端环境的 **KiCad `7.0.11` CLI** 不包含内置 `sch erc` 与 `pcb drc` 子命令；因此采用原生 KiCad `pcbnew` API 编写了 [`pcb/verify_pcb.py`](pcb/verify_pcb.py) 执行全套检查，结果如下：
- **网表导出**：`kicad-cli sch export netlist` 零注解警告，原理图与 PCB 100% 引脚/网络一致（含 `GND` `PWR_FLAG`）。
- **几何 DRC**：线距/焊盘距/过孔距 `≥ 0.15 mm`、板边间距 `≥ 0.30 mm`、覆铜区填充成功（`zone_fill_ok: true`）。
- **`C3` 陶瓷天线净空**：`X∈[8.5, 16.5], Y∈[19.0, 25.0]` 双层零走线、零过孔、零覆铜采样命中（`0`）。
- **连通性**：全网络并查集检查 `0` 处断连；`U1` 两排钻孔间距实测 `15.240 mm`（`4.880` / `20.120`）。
- 如需二次复核，可在本机 KiCad 8/9 GUI 打开 `.kicad_pro` 一键运行 ERC/DRC。

---

## 二、BOM 与手焊指南

### 1. 背面 SMD 元件（可手焊或嘉立创 SMT）

| 位号 | 型号 / 规格 | 封装 | 数量 | 立创编号（LCSC） | 用途 |
| --- | --- | --- | --- | --- | --- |
| `Q1, Q2` | `BSS138` | `SOT-23-3` | 2 | `C78284` | 双路 `5V ↔ 3.3V` 双向电平转换 |
| `R1–R4` | `10 kΩ` | `0805` | 4 | `C17414` | 电平转换高低侧上拉 |
| `R5` | `1 kΩ` | `0805` | 1 | `C17513` | `JH-2009` 输出串接限流保护 |
| `C1, C2` | `100 nF` | `0805` | 2 | `C49678` | `3.3V` / `5V` 高频去耦 |
| `C3, C4` | `10 µF` | `0805` | 2 | `C15850` | `3.3V` / `5V` 储能去耦 |

> `Q1`/`Q2` 背面丝印朝向（面向 `B.Cu` 焊接面视角）：左下 `Pin 1 (G) = +3V3`、右下 `Pin 2 (S) = 3.3V 侧信号`、上中 `Pin 3 (D) = 5V 侧信号`。

### 2. 顶面与边缘直焊模块

| 位号 | 模块 | 连接方式 | 引脚顺序（方焊盘为 Pin 1） |
| --- | --- | --- | --- |
| `U1` | `ESP32-C3 SuperMini` | 椭圆双兼容焊盘（`2.50×1.65 mm`，适配 `8.5 mm` 标准母座、`5 mm` 矮母座或邮票孔直焊） | 左侧 `GPIO5/6/7/10` 等；右侧 `5V/GND/3V3/GPIO4/GPIO3` 等（与 [`firmware/esp32c3/include/config.h`](../firmware/esp32c3/include/config.h) 一致） |
| `J1` | `TW210-D150` | 剪短自带 `XH2.54-4P` 单头线束，经隔板左前穿线缺口直焊（无插座） | `1=GND, 2=+5V, 3=ODOR_TX_5V (TW A), 4=ODOR_RX_5V (TW B 预留)` |
| `J2` | `HLK-LD2410S` | **`B2` 方案**：保留排针塑料座、剪短针脚 `2 mm`，插入 `H=5.0 mm` 矮母座（折弯焊脚侧焊）并用细软无硅线连至 `J2` | `1=+3V3, 2=GND, 3=MMW_RX (OT1→G7), 4=MMW_TX (RX←G6), 5=MMW_OT2 (→G10)` |
| `J3` | `JH-2009-G-100-N` | 剪短原厂 3 芯线直焊 | `1=+3V3 (红), 2=GND (黑), 3=IR_OUT_RAW (黄)` |

---

## 三、关键安全警告与上电前检测

> [!CAUTION]
> 1. **严禁任何有机硅材料**：壳内及线束**禁止使用硅胶线、禁止使用 RTV 硅酮密封胶**。挥发硅氧烷会不可逆毒化 `TW210-D150` 金属氧化物气敏层！请选用 **`28AWG` 铁氟龙（PTFE/FEP）线** 或 **无硅 `UL1571/1007` PVC 线**；透波窗边缘若需防潮密封，仅可用 **ABS 丙酮胶浆** 或 **丙烯酸胶水**。
> 2. **`TW210-D150` 无防反接保护**：供电必须为 **`5V ± 0.2V`**，接线前务必核对 `J1.1 (GND)` 与 `J1.2 (+5V)`；其串口输出为 **`1–500` 相对异味等级**，并非 `ppm` 绝对浓度。
> 3. **`JH-2009-G-100-N` 仅限 `3.3V` 供电**：实测 `M01` 模式输出为 **Active-HIGH（高电平有效）**，`J3.1` 严禁接入 `5V`。

### 上电前 `TP1–TP4` 万用表检测清单（先不接传感器，仅插 USB-C）

1. **断电蜂鸣档**：确认 `TP1 (+5V)`、`TP2 (+3V3)` 对 `TP3 (GND)` 无短路，且 `TP1` 与 `TP2` 之间无短路。
2. **确认 `J1–J3` 线序**：核对 `J1.2 = +5V`、`J2.1/J3.1 = +3V3`、`J1.1/J2.2/J3.2 = GND` 与线色一一对应。
3. **空载上电电压档**（以 `TP3 (GND)` 为黑表笔）：
   - `TP1`：`4.85 – 5.20 V`
   - `TP2`：`3.20 – 3.40 V`
   - `TP4 (ODOR_RX_3V3)`：约 `3.3 V`（由 `R1 10 kΩ` 上拉至 `3.3V`）
4. **电平转换静态检查**：确认 `J1.3 (ODOR_TX_5V)` 约 `5.0 V`（由 `R2` 上拉）；断电后再焊接/插接三路传感器。

---

## 四、纯 ABS 3D 打印与装配指南

### 1. 材料与切片参数

- **耗材要求**：**纯实心无金属/无碳纤填充 ABS**（严禁碳纤、玻纤金属填充或深色金属粉耗材，会严重衰减 24 GHz 毫米波信号）。
- **层高 / 喷嘴**：`0.20 mm` 层高，`0.4 mm` 喷嘴，喷嘴 `245–260 °C`、热床 `100–110 °C`，建议封箱打印防翘边。
- **各部件摆放与填充**：

| 文件 | 推荐贴床方向 | 支撑 | 填充 / 壁厚 | 特殊说明 |
| --- | --- | --- | --- | --- |
| `enclosure/pawsense_w1h_body.stl` | **纯平 `X=0` 左侧壁朝下**（导出已旋转好） | 少量局部支撑（视桥接能力） | 3–4 圈壁 / `25%` | **必加 `5–8 mm` Brim** 防 ABS 翘角 |
| `enclosure/pawsense_w1h_top_lid.stl` | **顶面朝下**（导出已旋转好） | 免支撑 | 3 圈壁 / `30%` | 顶面平整光滑，匹配主体 `10°` 后斜角，含 `Ø2.5 mm GPIO8` LED 孔、`JH-2009` 压爪与顶缝封盖 |
| `enclosure/pawsense_w1h_radome_1mm.stl` | **平铺于热床**（厚 `1.00 mm`） | 免支撑 | **100% 实心直线填充（恰好 5 层 × `0.2 mm`）** | 严禁在 `±60°` 辐射锥内打孔或加金属螺丝 |
| `enclosure/pawsense_w1h_baffle.stl` | **平铺于热床**（厚 `1.20 mm`） | 免支撑 | `100%` 实心（6 层 × `0.2 mm`） | 可拆卸水平隔热/气密隔板，含 `B.Cu` 电容避让槽与左前穿线缺口 |

### 2. 自攻螺丝清单（共 6 颗，无需热熔螺母）

| 安装部位 | 螺丝规格 | 数量 | ABS 底孔直径 |
| --- | --- | --- | --- |
| 顶盖固定 | `M2.5 × 8` 沉头自攻螺丝 | 3 | `Ø2.1 mm`（深 `6.5 mm`） |
| `TW210-D150` 原厂角孔固定 | `M2.5 × 6` 自攻螺丝 | 1 | `Ø2.1 mm`（左前 `(5.60, 5.05)` 对准原厂 `Ø3.0 mm` 孔，右边缘设 2 处防转限位挡块，无需垫片压板） |
| 主载板 `Main_PCB`（`H1/H2`） | `M2 × 6` 自攻螺丝 | 2 | `Ø1.7 mm`（深 `5.0 mm`） |
| `JH-2009`（`Pitch 0°` 竖扫，`Yaw 10°` 内偏） | 全顶部贯通直插 T 型卡槽 + 顶盖一体压爪与顶缝封盖 | 0 | —（顶部无横梁遮挡，无需侧拧螺丝） |
| `1.00 mm` 雷达透波窗 | 免金属卡槽嵌装（两侧留撬槽） | 0 | — |

### 3. 自上而下 5 步装配顺序

1. **装 `TW210-D150`**：从顶部宽口（`Y∈[6.5, 26.5]`）竖直放过顶部螺丝柱（`Z≥40.5`），在 `Z<39.6` 处前移 `4.5 mm` 落座到 4 个角托及左前 `(5.60, 5.05)` 立柱上（右侧双挡块防转），经原厂 `Ø3.0 mm` 角孔拧紧 `1× M2.5 × 6` 自攻螺丝，`XH2.54-4P` 4 芯无硅线束从左上方引出。
2. **放可拆卸隔板**：将 `pawsense_w1h_baffle.stl`（浅槽面朝上、穿线缺口 `X∈[2.1,6.6], Y∈[6.5,12.5]` 对准 `XH2.54-4P` 插头与 `J1`）平放至左右内壁 `0.9 mm` 托条上（无前挡边，净宽 `24.4 × 20.4 mm`），线束穿过缺口引向上方。
3. **装 `HLK-LD2410S` 与 `JH-2009`**：`LD2410S` 按 `B2` 方案引线并落座斜腔；`JH-2009`（3 芯线朝下）沿后部全顶部贯通 T 型卡槽竖直滑入到底（中心底槽自然留出线缆空间）。
4. **装主载板 `Main_PCB`**：依次直焊 `J1 (TW210)`、`J2 (LD2410S)`、`J3 (JH-2009)`，放平至 `H1/H2` 立柱并拧紧 `2× M2 × 6` 自攻螺丝。
5. **合盖与嵌透波窗**：扣上 `top_lid`（内侧止口已避让 `10°` 斜后墙并实现零干涉，后侧压爪与顶缝封盖同步封闭并压稳 `JH-2009` 顶部），拧紧 `3× M2.5 × 8` 沉头螺丝，最后将 `1.00 mm` 平面透波窗从外侧嵌平至雷达斜面卡槽。

### 4. 可选屏蔽与猫砂盆贴装

- **可选背面屏蔽槽**：主体 `X=0` 左侧壁内表面预留 `24 × 24 × 0.5 mm` 凹槽（`Y∈[26,50], Z∈[2,26]`），位于 `HLK-LD2410S` 正后方，可贴薄铜/铝箔抑制背瓣干扰（注意边缘远离走线并绝缘）。
- **安装位置**：猫砂盆盖内侧入口旁垂直壁面，使用 **`3M VHB` 双面泡棉胶** 贴合纯平 `X=0` 左侧壁；确保 `USB-C` 朝向盆外/前方走线、`JH-2009` 纯垂直竖窗内偏 `10°` 朝入口（前方无任何凸出檐口遮挡）、`HLK-LD2410S` 斜面向盆内下方、`TW210` 底部百叶进气格栅无猫砂遮挡。

### 5. `JH-2009` 安装角度变更记录（便于回退/微调）

| 版本 | `Pitch` / `Yaw` | 基准点 `jh_c` (mm) | 法向 `jh_n` / 横轴 `jh_u` | 变更说明 |
| --- | --- | --- | --- | --- |
| 基线（`cad60e2`） | `Pitch 28° Down` / `Yaw 15° Right` | `(16.2, 46.8, 34.4)` | `jh_n = norm([0.2285, 0.8529, -0.4695])`<br>`jh_u = norm([-0.9659, 0.2588, 0.0])` | 旧内缩位置：下台阶与顶盖上檐会部分遮挡竖向扫描视场 |
| **当前版本** | **`Pitch 0°` / `Yaw 10° Right`** | `(15.2, 53.45, 37.0)` | `jh_n = norm([sin(10°), cos(10°), 0.0])`<br>`jh_u = norm([-cos(10°), sin(10°), 0.0])` | 贴齐后斜面并采用全贯通凸半空间斜切（切穿主体与顶盖），实现 `±90°` 零遮挡与全顶部贯通直插 T 型卡槽 |

> **如何恢复或微调角度**：编辑 [`enclosure/generate_w1h_enclosure.py`](enclosure/generate_w1h_enclosure.py) 中的 `sensor_frames()` 参数（如需查看旧基线完整代码，可运行 `git show cad60e2:hardware/enclosure/generate_w1h_enclosure.py`），随后重新运行 `python3 hardware/enclosure/generate_w1h_enclosure.py` 与 `pytest -v`。注意：若重新引入向下俯角（`Pitch > 0°`），需同步复核顶部上檐遮挡及全顶部直插 T 型卡槽的装配净空。

---

## 五、重新生成与自动化测试

```bash
# 重新生成并校验 KiCad PCB 与嘉立创制造包
python3 hardware/pcb/generate_pawsense_pcb.py
kicad-cli sch export netlist --format kicadsexpr --output hardware/pcb/fabrication/pawsense_w1h.net hardware/pcb/pawsense_w1h.kicad_sch
/usr/bin/python3 hardware/pcb/verify_pcb.py
python3 hardware/pcb/export_fabrication.py

# 重新生成 CadQuery 纯 ABS 外壳与渲染图（需要 cadquery, trimesh, matplotlib）
python3 hardware/enclosure/generate_w1h_enclosure.py

# 无外部 CAD 依赖的交付物完整性测试
pytest -v tests/test_hardware_deliverables.py
```
