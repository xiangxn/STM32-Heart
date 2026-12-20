# STM32 心形灯 v1 — KiCad 10 PCB 工程

本目录是由根目录原理图（[schematic_is31fl3731.svg](../schematic_is31fl3731.svg)）和
Wokwi 布局（[diagram.json](../diagram.json)）生成的完整 KiCad 10 工程，包含原理图、PCB、
布线、覆铜、Gerber / 钻孔 / BOM / 坐标文件以及设计审查与验证报告。

- 工程文件：[heart_lamp.kicad_pro](heart_lamp.kicad_pro) ·
  [heart_lamp.kicad_sch](heart_lamp.kicad_sch) ·
  [heart_lamp.kicad_pcb](heart_lamp.kicad_pcb)
- 预览图：[3D 俯视](outputs/render_top.png) · [3D 等轴](outputs/render_iso.png) ·
  [3D 背面](outputs/render_bottom.png) · [顶层 2D](outputs/pcb_top.png) · [底层 2D](outputs/pcb_bottom.png) ·
  [原理图](outputs/heart_lamp_schematic.png)
- 制板文件：[heart_lamp_gerbers.zip](outputs/heart_lamp_gerbers.zip) ·
  [heart_lamp_bom.csv](outputs/heart_lamp_bom.csv) ·
  [heart_lamp_pos.csv](outputs/heart_lamp_pos.csv) ·
  [heart_lamp_pcb.pdf](outputs/heart_lamp_pcb.pdf)

![3D 俯视](outputs/render_top.png)

## 1. 本次需求与落实

| 需求 | 落实方式 |
|---|---|
| 按原理图和 `diagram.json` 的 LED 布局设计 PCB | 52 颗 LED 全部按 `diagram.json` 坐标放置，网表与原理图/设计文档 `design_is31fl3731.md` 第 4.2 节逐脚一致 |
| LED 布局严格按 `diagram.json` 坐标 | 整张布局**统一比例 1 px = 0.143 mm**（相对初版 0.2mm/px、8mm 留白以心形中心等比缩放 0.715×）、仅平移不旋转不缩放变形；独立验证最大误差 **7×10⁻⁶ px（≈0.000001 mm）** |
| U1 是 40 脚模块板 | 自绘 `heart_lamp:BluePill_STM32F103C8T6` 40 脚封装（2×20、2.54mm 间距、行距 15.24mm、53.34×22.86mm 外形；引脚顺序已对照实物照片核对）；紧凑版把 U1 **移到背面（B.Cu）并用排母架高安装**，不占正面 LED 区 |
| 板上不要电源开关，只留正负极接线端点 | 删除 SW1；BT1 改为 2 脚 3.81mm 螺钉接线端子并**放在背面（B.Cu）**，背面丝印标注 `+BAT` / `GND`，直接接电池盒（电池盒自带开关） |
| 电阻用直插，电容用贴片 | R1–R5 改为直插轴向 1/4W 电阻（DIN0207，P7.62mm）；C1/C4/C5/C6 为 0805 贴片 MLCC，C2 为 1206 贴片 MLCC，C3 为 EIA-6032 贴片钽电容 |
| 缩小到嘉立创免费券尺寸（≤100×100mm） | 紧凑 v2：LED 布局统一缩放到 0.143mm/px、板框偏移 4.0mm；U1 Blue Pill 移到**背面排母架高**、BT1 仍在背面；全部重新布局/布线。板尺寸 **99.17 × 92.25 mm**（可直接用 10×10cm 免费打样券） |
| 使用成熟度高的 KiCad skill，并安装到项目中 | 已在项目 `.claude/skills/` 安装 **aklofas/kicad-happy**（MIT，commit `84dd153`，2109★，11 个 skill），并用其 analyzer 对最终工程做审查（见第 7 节） |
| PCB 工程放在项目根目录的子目录 | 即本目录 `pcb/` |

## 2. LED 坐标映射（严格对应 diagram.json）

`diagram.json` 中每颗 `wokwi-led` 的 `left/top` 是 Wokwi 元件的左上角原点；所有 LED 尺寸/朝向
相同，所以原点偏移对相对布局无影响。映射公式（`common.py: wokwi_to_pcb`）：

```
x_pcb_mm = (left_px − 461.3) × 0.143 + 26.1659
y_pcb_mm = (top_px  − (−294.4)) × 0.143 + 24.5129
```

- `461.3 / −294.4` 是 52 个 LED 的最小 `left/top`。紧凑 v2 的边距 `26.1659 / 24.5129` 等价于把
  初版（0.2 mm/px、8mm 留白）以心形中心为基准整体等比缩放 **0.715×**，因此 LED 之间相对布局与
  `diagram.json` 完全一致，只是整体变小；板尺寸从 139.51×129.97mm 降到 **99.17 × 92.25 mm**。
- KiCad 与 Wokwi 的 Y 轴都向下，因此 **不翻转 Y**；XY 使用同一比例 0.143 mm/px。
- 坐标对应 LED 灯体中心；封装 `heart_lamp:LED_D3.0mm`（`LED_THT:LED_D3.0mm` 的项目本地副本，
  收紧 courtyard 到 4.40×3.20mm 以适应紧凑间距）原点在焊盘 1（K），灯体中心在其 +1.27mm 处，
  所以封装原点 = `(x_pcb − 1.27, y_pcb)`，旋转 0°。
- 朝向与 Wokwi 一致：所有 LED 左侧方形焊盘 = 阴极 K（pin 1），右侧圆形焊盘 = 阳极 A（pin 2）。
- `0.143 mm/px` 的选择：紧凑 LED 间距约 8–9mm，刚好容纳 3mm LED（焊盘旁保持 0.5mm 以上净空）；
  Blue Pill 不再占中心区域（移到背面架高），因此内圈可以收紧到 ≤100×100mm。
- 板框：外圈 LED 中心多边形（D1–D32）向外等距偏移 **4.0mm**，形成心形板框（32 段闭合 `Edge.Cuts`）。

验证脚本 `scripts/verify_board.py` 从最终 `.kicad_pcb` 反算每颗 LED 的 Wokwi 坐标并与
`diagram.json` 比较，结果见 `outputs/verification.json`（status = PASS）。

## 3. 原理图与网络

- 原理图文件 `heart_lamp.kicad_sch`（A2 单页）：电源、U1 Blue Pill（40 脚符号，未用引脚标
  no-connect）、U2 IS31FL3731（28 脚全引脚）、控制外围 R1–R5 / C1–C6 / SW2 / J1、8×7 LED 矩阵
  （R8C1/R8C2/R8C6/R8C7 为空位）。**ERC：0 违规**（`--severity-all`）。
- 原理图导出网表（`outputs/heart_lamp.net`）已与 `design_is31fl3731.md` / BOM 第 5 节逐网络
  比对：20 个网络、169 个已连接焊盘、38 个 NC 焊盘全部一致。
- 关键网络：`+BAT`（BT1.1、U2.2 VCC、U3.2 VIN、C1.1、C3.1+、C4.1）、`+3V3`（U3.3、U1.3/40、
  R2.2/R4.1/R5.1、C2.1、J1.1）、`GND`（BT1.2、U2.5/17/18、U3.1、U1.1/2/39、R1.2/R3.2、
  C1–C6 负端、SW2.2、J1.2）、`SCL`（U1.34 PB6、U2.20、R5.2）、`SDA`（U1.35 PB7、U2.19、R4.2）、
  `SHDN`（U1.33 PB5、U2.3、R1.1）、`INT`（U1.15 PA1、U2.4、R2.1）、`BTN`（U1.16 PA0、SW2.1、C6.1）、
  `TX`/`RX`（U1.26/27 PA9/PA10 → J1.3/4）、`R_EXT`（U2.6、R3.1）、`C_FILT`（U2.16、C5.1）、
  `CA1–CA8`（U2.21–28 + 52 颗 LED 的 K/A 焊盘，按 4.2 节接线表）。
- 电源与电平与原设计一致：U2 VCC = `+BAT`（LED 恒流源电源），逻辑/上拉/SHDN/INT 用 3.3V；
  U1 只从 3V3 引脚供电，5V/VIN/USB 不接。C3 钽电容 + 接 `+BAT`。

### U1 Blue Pill 40 脚封装引脚顺序（`heart_lamp:BluePill_...`）

USB 接口在左侧（−X）。验证依据：实物照片与 stm32-base / Embarcados 引脚表。

| 排 | 焊盘 | 从 USB 端到 SWD 端（左→右） |
|---|---|---|
| 上排 (y=−7.62) | 1–20 | GND, GND, 3V3, NRST, PB11, PB10, PB1, PB0, PA7, PA6, PA5, PA4, PA3, PA2, PA1, PA0, PC15, PC14, PC13, VBAT |
| 下排 (y=+7.62) | 21–40 | PB12, PB13, PB14, PB15, PA8, PA9, PA10, PA11, PA12, PA15, PB3, PB4, PB5, PB6, PB7, PB8, PB9, 5V, GND, 3V3 |

使用到的引脚：PB6=SCL（焊盘 34）、PB7=SDA（35）、PB5=SHDN（33）、PA1=INT（15）、PA0=BTN（16）、
PA9=TX（26）、PA10=RX（27）、3V3（3/40）、GND（1/2/39）。焊盘 1（GND，USB 端上排左）为方形并带
USB/40-PIN 丝印标记；封装丝印标出 `USB` 方向，F.Fab 标出全部 40 脚名称。

## 4. 封装选择

| 位号 | 封装 | 说明 |
|---|---|---|
| U1 | `heart_lamp:BluePill_STM32F103C8T6`（项目库，自绘） | 40 脚，2×20 排针孔 1.0mm 钻孔 / 1.7mm 焊盘；USB 端 −X；courtyard 为两排排针窄条（背面排母架高安装，允许下方 LED 焊盘） |
| U2 | `Package_SO:SSOP-28_5.3x10.2mm_P0.65mm` | IS31FL3731-SALS2（SSOP-28，0.65mm 间距，已核对数据手册） |
| U3 | `Package_TO_SOT_THT:TO-92_Inline` | MCP1700-3302E/TO；1=GND 2=VIN 3=VOUT |
| R1–R5 | `Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal` | 直插轴向 1/4W 电阻，P7.62mm，1% |
| C1/C4/C5/C6 | `Capacitor_SMD:C_0805_2012Metric` | 贴片 0805 MLCC X7R |
| C2 | `Capacitor_SMD:C_1206_3216Metric` | 贴片 1206 MLCC X7R（4.7µF/10V） |
| C3 | `Capacitor_Tantalum_SMD:CP_EIA-6032-28_Kemet-C` | 贴片钽 EIA-6032（6.0×3.2mm）22µF/16V，+ 脚接 +BAT |
| SW2 | `Button_Switch_THT:SW_PUSH_6mm` | 6×6mm 轻触按键 |
| BT1 | `TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1-2-3.81_1x02_P3.81mm_Horizontal` | 2 脚 3.81mm 螺钉端子，1=+BAT 2=GND，**放在背面（B.Cu，翻转贴装）** |
| J1 | `Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical` | 调试串口 1=+3V3 2=GND 3=TX 4=RX |
| D1–D52 | `heart_lamp:LED_D3.0mm`（`LED_THT:LED_D3.0mm` 项目本地副本） | 3mm 红色 LED，3AR2UD；方形焊盘 1=K，圆形焊盘 2=A；courtyard 收紧为 4.40×3.20mm |

## 5. 布局与布线

**布局**（紧凑 v2：除背面 U1、BT1 外所有器件在顶层；板尺寸 **99.17 × 92.25 mm**，心形）：

- **背面**：U1 Blue Pill 排母架高安装，中心 (71.74, 54.00)，模块外形 53.34×22.86mm 覆盖
  X 45.07–98.41 / Y 42.57–65.43，USB 端在板右侧（x≈98.4，靠近 D37/D38）；40 个通孔焊盘
  全部避开了 LED 通孔焊盘（最小焊盘间隙 0.50mm），背面丝印轮廓与 LED 焊盘相交处由制板厂自动裁切。
  BT1 电池接线端子 (35.00, 56.50) 也在背面，通孔焊盘 1=+BAT 在右（x=35.00）、2=GND 在左（x=31.19），
  背面丝印 `+BAT` / `GND` 在端子下方（已镜像）。
- **正面中部**（Blue Pill 下方/周围）：U2 IS31FL3731（71.74, 69.50）；左侧三颗直插电阻
  R1 (63.60, 64.50)、R2 (63.60, 67.90)、R3 (65.20, 72.50)（均旋转 180°，1 脚信号端朝右靠近 U2）；
  U2 下方 C3（钽 6032，71.74, 78.50，+ 脚左/接 +BAT、− 脚右/接 GND）与 C4（0805，63.80, 78.50）；
  U2 右侧 C5（0805，79.50, 74.00）；R4/R5（I2C 上拉，直插，78.50, 55.80 / 59.20；
  位于 U1 通孔排之间的顶面区域，与背面架高的 Blue Pill 不干涉）；SW2 模式按键 (58.00, 53.80)
  与贴片 C6 (70.00, 58.50)。
- **左上叶**：电源部分，U3 MCP1700（38.00, 35.00）、C1（0805，44.50, 34.50）、C2（1206，45.50, 39.00）。
- **右侧走廊**：J1 调试串口排针 (104.10, 56.00)。
- 52 颗 LED 的外圈/内圈位置严格来自 `diagram.json`（统一缩放 0.143mm/px），丝印位号 D1–D52 与
  原理图/固件对应；D34/D37/D49/D52 的位号移到 LED 下方以避让 U1 通孔焊盘。

**布线规则**（`.kicad_pro` 与布线器一致）：

- 2 层板（F.Cu / B.Cu），板厚 1.6mm；线宽 0.25mm，最小间距 0.20mm（布线器按 +0.02mm 安全
  余量检查），过孔 0.60/0.30mm，铜到板边 ≥ 0.50mm。
- 结果：**849 段走线、总长 2628.3 mm（F.Cu 1269.8 / B.Cu 1358.5），59 个过孔**。
- B.Cu 整板 GND 铺铜（距板边 0.6mm 内缩，填充 2793.1 mm²，焊盘全连接），顶层无铺铜。
  紧凑布局下 B.Cu 走线较密，铺铜被分割为多个区域；布线器已用显式走线把 U2 右侧 GND 过孔
  (77.00, 72.00) 通过 A* 桥接到左侧主 GND 树（经 4 个换层过孔绕行），其余 GND 焊盘全部连到
  主树/铺铜，DRC 0 未连接。
- **U2 周围手工布线 + 栅格布线禁区**（避免 0.65mm 间距引脚出口拥挤/走线穿过 U2 焊盘）：
  - U2 右侧 8 根 CA 引脚（21–28）用“F.Cu 扇出 + 交错过孔 + B.Cu 阶梯总线 + yard 垂直抽头”：
    F.Cu 从焊盘水平走到 x=77.25..84.25 的竖槽，下到过孔 (77.25..84.25, 64.50..69.75)（每根
    1 个过孔）；B.Cu 从过孔水平走到 x=68.10..75.10，再垂直向下伸入 U2/C3/C4 下方的
    B.Cu 空区（终点 y=79.50..84.75 呈斜阶梯排布）。整条总线及抽头加入对应 CA 网络的布线树，
    栅格布线器可从抽头任意位置搭接；未被搭接的尾部在布线结束后自动剪除（本次 CA5 尾部由
    24.15mm 剪到 19.15mm，其余网络正好在端点搭接）；
  - U2 右侧控制脚：C_FILT（pin16→C5.1）、SCL/SDA（pin20/19→手工引出到 (86.50,70.50)/
    (86.25,71.25) 端点）、GND（pin17/18→过孔 (77.00,72.00)→A* 桥接主 GND 树）；
  - U2 左侧 pin2–6 直接手工连到就近无源件：pin2 +BAT→经过孔 (66.50,65.25)/(67.25,77.00)→C3.1、
    pin3 SHDN→R1.1、pin4 INT→R2.1、pin6 R_EXT→R3.1、pin5 GND→过孔 (66.00,69.25)→B.Cu 主地网；
  - F.Cu 栅格布线禁区只保留 U2 本体/焊盘/扇出区域 (67.35,63.95)–(76.15,75.10)；B.Cu 不设禁区，
    让 yard 抽头和 GND 桥接可通过；
  - 其余网络（CA1–CA8、GND、+BAT、+3V3、SHDN、INT、SCL、SDA、BTN、TX、RX）使用自写的
    8 方向 A* 双层栅格布线器（`scripts/router.py`，栅格 0.25mm，含避障、过孔、阻挡无网络焊盘）。
    网络优先级：+BAT → SHDN → INT → R_EXT → C_FILT → SCL → SDA → +3V3 → BTN → TX → RX →
    CA7 → CA4 → CA5 → CA8 → CA6 → CA1 → CA2 → CA3 → GND。
- 载流校核：全部走线 0.25mm（1oz 铜约可承载 0.5A 以上，10°C 温升），全亮总电流约 195mA，
  GND 另有整板铺铜，满足原设计电流要求。

## 6. 验证结果（全部 PASS）

| 检查 | 工具 / 脚本 | 结果 |
|---|---|---|
| 原理图 ERC（含所有严重级） | `kicad-cli sch erc --severity-all` | **0 违规**（`outputs/erc_report.json`） |
| PCB DRC（含原理图一致性、全部严重级） | `kicad-cli pcb drc --schematic-parity --severity-all` | **0 违规 / 0 未连接 / 0 一致性差异**（`outputs/drc_report.json`；`silk_over_copper` 在 `.kicad_pro` 中设为 ignore：仅背面 Blue Pill 丝印轮廓/4 颗 LED 丝印弧线与另一面通孔焊盘相交，制板厂会自动裁切焊盘上丝印，见第 11 节） |
| 原理图网表 vs 设计文档 | 自定义比对 | 20 网络 / 169 个已连接焊盘 / 38 NC 全部一致 |
| 原理图 ↔ PCB 焊盘网络 | `scripts/verify_board.py` | 0 不一致（含 NC 网络 `unconnected-(...)`） |
| LED 坐标 vs `diagram.json` | `scripts/verify_board.py` | 最大误差 7×10⁻⁶ px（D39，浮点舍入），所有 52 颗一致 |
| 布局碰撞 | `scripts/check_placement.py` | 无同面 courtyard 重叠（架高的 U1 只检查模块外形不碰背面 BT1、40 个通孔避让所有焊盘）；焊盘/器件均在板框内且满足板边间距；焊盘最小间隙 0.50mm |
| 板尺寸 | `scripts/verify_board.py` / `check_placement.py` | **99.17 × 92.25 mm ≤ 100 × 100 mm**（嘉立创免费券尺寸）；背面器件 U1、BT1 |
| 构建可复现 | `scripts/build.sh` | 可从零重新生成全部文件 |

`outputs/verification.json` / `verification.txt` 为独立验证输出（status: PASS）。复跑：

```bash
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3.9 scripts/verify_board.py
```

## 7. kicad-happy skill 审查摘要

安装位置：项目级 `.claude/skills/`（`kicad, spice, emc, datasheets, bom, digikey, mouser, lcsc,
element14, jlcpcb, pcbway`；来源 `aklofas/kicad-happy`，MIT，commit 记录在
`.claude/skills/kicad-happy.COMMIT`）。本次用于设计与审查的脚本及输出在 `analysis/2026-12-20_2337/`
（`schematic.json / pcb.json / cross_analysis.json / thermal.json / emc.json / gerber.json`）。

**已运行**：`analyze_schematic.py`、`analyze_pcb.py --full --schematic`、`cross_analysis.py`、
`analyze_thermal.py`、`analyze_emc.py`、`analyze_gerbers.py`。**未运行**：datasheet 同步
（未配置 DigiKey/Mouser 等 API key）、lifecycle（需 API key）、SPICE（未安装 ngspice；本电路为
开关式 LED 驱动 + LDO，无模拟滤波/反馈网络需要验证）。

关键结果与判断：

| 来源 | 发现 | 结论 / 处理 |
|---|---|---|
| schematic `SS-001` (error) | 唯一器件 MPN 覆盖率 4/14（<50%），判定为“sourcing blocker” | 采购/报价前需补全 R/C/SW/BT/J1 的 MPN 或供应商料号；不影响电气设计。原 BOM 也是通用规格，无强制 MPN |
| schematic `DS-002` (warning) | 无 `datasheets/` 目录（55/69 个器件已有 MPN） | 未做数据手册级引脚核验；本次关键封装/引脚（Blue Pill、IS31FL3731 SSOP-28、MCP1700）已用数据手册/实物核对。可按需运行 datasheet skill 同步 |
| PCB `routing_complete` | True；0 unrouted | 与 DRC 0 未连接一致 |
| PCB `DFM-001` (info) | 板尺寸 139.51×129.97mm 超过 100×100mm 价格档 | **已解决（紧凑 v2）**：LED 布局统一缩放到 0.143mm/px + 板框偏移 4.0mm，Blue Pill 移到背面架高安装，现板尺寸 99.17×92.25mm，可走嘉立创 10×10cm 免费打样券 |
| PCB `FD-001` / `TE-001` (warning) | 7 个 SMD 器件、无 fiducial、无测试点 | 本板手工焊接/无需 SMT 贴片对位，可接受；J1 提供 UART 调试口 |
| PCB `OR-001` (info) | 2 个贴片无源件朝向偏离 0° 多数（初版 C3、C4 旋转 90°） | 紧凑 v2 中 C3/C4 已改为 0° 水平放置；其余布局为避让 LED/通孔有意调整 |
| PCB `CC-DET` (info) | +BAT/+3V3/GND 最小线宽 0.25mm | 计算电流约 195mA（LED 168mA + MCU/驱动静态），0.25mm 足够；GND 另有铺铜 |
| PCB `TS-DET` (info) | GND 铺铜经多个过孔换层 | 紧凑 v2 中 B.Cu 铺铜被走线分割，布线器显式桥接 GND 岛并保留完整走线树，DRC 0 未连接 |
| EMC `DC-002` (error) | 未在 U1 附近检测到去耦电容 | U1 为 Blue Pill 模块，模块自带 4×100nF + 10µF 去耦（原设计文档已说明并明确不外加）；C2/C3/C4 为 3V3/+BAT 总线去耦 |
| EMC `GP-001` / `RP-001` | 2 层板无完整参考平面导致 14 条信号跨分割（另 3 条 warning）；换层处无 GND 缝合过孔（13 条警告 + 1 条 info）；EMC 预合规评分 67/100 | 1kHz 级 LED 扫描 + 低速 I2C/UART 的电池供电小板，风险低；若追求更好 EMC/回流，可加 GND 缝合过孔或改 4 层板。未修改，以保持 2 层低成本 |
| thermal | 0 findings | 无需处理；U2 功耗约 0.27–0.42W（SSOP-28），LED 占主要面积 |
| gerber `GR-004` (warning) | F.Paste 闪数 40 vs 铜层 284（14%） | 正常：仅 U2 + 6 颗贴片电容（共 7 个 SMD 器件）有 F.Paste，其余 62 个为通孔件；如手焊可不用钢网 |

所有 kicad-happy 检查运行于最终 `.kicad_sch` / `.kicad_pcb` / Gerber 文件；其 EMC/thermal 为启发式
筛查，不等同于合规测试。

## 8. 制板与装配说明

- **制板参数**：2 层，1.6mm 板厚，1oz 铜，最小线宽/间距 0.25/0.20mm，最小过孔 0.6/0.3mm；
  心形板框 **99.17 × 92.25 mm**（嘉立创 ≤100×100mm 免费券尺寸）。可直接上传
  `outputs/heart_lamp_gerbers.zip`（含 Gerber、钻孔、drill report）。
- **贴片/焊接**：顶层 SMD 共 7 个——U2（SSOP-28 0.65mm）与 C1–C6（C1/C4/C5/C6 为 0805，
  C2 为 1206，C3 为 EIA-6032 钽电容），需要回流焊或热风枪 + 细头烙铁；其余 **62 个为通孔件**
  （52 颗 LED、R1–R5 直插轴向电阻、U3、SW2、J1、BT1 端子及 U1 排针孔）。F.Paste 只包含这 7 个
  SMD 器件的焊盘，如需钢网可用此层。
- **极性/方向**：
  - LED 3AR2UD：长脚 = 阳极 A（圆形焊盘，右侧/编号 2），短脚/平边 = 阴极 K（方形焊盘，左侧/编号 1）；
    LED 位号 D1–D52 已印在每颗 LED 上方（D33/D16/D40/D46 微调；D34/D37/D49/D52 移到 LED 下方以避让 U1 通孔）。
  - C3 贴片钽电容：+ 脚（pin1）接 `+BAT`，− 脚（pin2）接地；装反会短路。紧凑 v2 中 C3 水平放置
    （0°），+ 焊盘在左（x=69.27, y=78.50）、− 焊盘在右（x=74.21, y=78.50）；C4 在其左侧 0805 水平放置。
  - BT1（在背面）：pin1（+BAT）为右侧通孔焊盘（x=35.00mm, y=56.50mm），pin2（GND）为左侧焊盘
    （x=31.19mm, y=56.50mm）；背面丝印 `+BAT` 在右、`GND` 在左（从背面看为镜像）。接电池盒（带开关）
    输出，注意极性。端子本体在板的背面，正面只露出两个焊盘，不占正面空间。
  - U1 Blue Pill（在背面、排母架高）：USB 口在板右侧（x≈98.4，朝 D37/D38 方向）；方形焊盘 1 = GND
    在右上角（靠近 USB 端）。需要在背面焊接 2×20 排母（建议 8.5mm 以上高排母，使模块底面高出背面
    LED 焊点/元件），排母引脚从正面穿过 U1 通孔焊盘焊接；Blue Pill 从背面插入后排母。模块只从 3V3
    引脚供电，**不要同时接 USB/5V 与电池**。SWD 排针在模块左端（远离 USB 的一端）。
  - U2 pin1 在封装左上角。
  - R1–R5 直插电阻无极性；R1–R3 在 U2 左侧上下排列，R4/R5 位于 Blue Pill 通孔排之间的顶面
    （78.50, 55.80 / 59.20），与背面架高的模块不干涉。
- **装配后检查**（沿用原设计文档）：先不装 LED 上 4.5V 限流电源，测 +BAT≈4.5V、+3V3=3.3V、
  C3 极性与 U2 pin2=VCC=+BAT；I2C 扫描 0x74；再逐颗装 LED。

## 9. 目录结构

```
pcb/
├── heart_lamp.kicad_pro / .kicad_sch / .kicad_pcb   # KiCad 10 工程
├── heart_lamp.kicad_sym                              # 项目自定义符号库 (+BAT, BluePill, IS31FL3731, MCP1700)
├── heart_lamp.pretty/BluePill_STM32F103C8T6.kicad_mod  # 项目自定义 40 脚封装（背面排母架高）
├── heart_lamp.pretty/LED_D3.0mm.kicad_mod              # LED_D3.0mm 项目本地副本（紧凑 courtyard）
├── fp-lib-table / sym-lib-table                      # 项目库表
├── scripts/
│   ├── common.py            # 唯一数据源：LED 映射、网表、封装、布局、板框
│   ├── gen_project.py       # 生成 .kicad_pro（设计规则/网类）
│   ├── gen_schematic.py     # 生成 .kicad_sch、符号库、库表
│   ├── gen_footprints.py    # 生成 BluePill/LED 封装、fp-lib-table
│   ├── dump_pads.py         # pcbnew 读取焊盘 → pads.json（KiCad 自带 Python 3.9）
│   ├── router.py            # 2 层 0.25mm 栅格 A* 布线器 → routes.json
│   ├── gen_board.py         # pcbnew 组装 PCB、铺铜、保存（KiCad 自带 Python 3.9）
│   ├── verify_board.py      # 独立验证（坐标、网络、统计、DRC/ERC 报告）
│   ├── check_placement.py   # 布局 courtyard/板边检查
│   ├── simplepng.py         # 调试用无依赖 PNG 画图
│   ├── build.sh             # 一键重建全部文件
│   ├── pads.json / routes.json / router.log
├── easyeda/                                         # 嘉立创EDA专业版原生工程与验证（见 easyeda/README.md）
├── outputs/
│   ├── gerbers/ (+ heart_lamp_gerbers.zip)          # Gerber X2、Excellon 钻孔、drill report
│   ├── heart_lamp_bom.csv / heart_lamp_pos.csv      # BOM、贴片坐标
│   ├── heart_lamp_schematic.pdf/.svg/.png           # 原理图
│   ├── heart_lamp_pcb.pdf / pcb_top.png/.svg / pcb_bottom.png/.svg
│   ├── render_top.png / render_iso.png / render_bottom.png  # 3D 渲染（含背面 BT1 端子）
│   ├── drc_report.json / erc_report.json / verification.json/.txt
│   └── heart_lamp.net                               # 原理图网表
├── analysis/2026-12-20_2337/                        # kicad-happy 分析结果
└── README.md
```

## 10. 重新构建

依赖：KiCad 10.0.9（`/Applications/KiCad/KiCad.app`，提供 `kicad-cli` 与带 `pcbnew` 的
Python 3.9）、系统 `python3`。在本目录执行：

```bash
./scripts/build.sh
```

步骤依次为：生成封装/工程/原理图 → 导出焊盘几何 → 栅格布线（约 10s）→ 生成 PCB 并填充
B.Cu 地平面 → ERC/DRC → 导出 Gerber/钻孔/BOM/坐标/PDF/SVG/netlist → 独立验证。
也可以直接在 KiCad 10 中打开 `heart_lamp.kicad_pro` 查看/编辑。

## 11. 已知限制与后续可选改进

- 所有走线统一 0.25mm（包括 +BAT/+3V3/GND），满足 195mA 最大电流；如需更低阻抗可把电源主干
  加宽到 0.4–0.5mm（需调整路由器规则并重跑）。
- U1 Blue Pill 通过背面排母架高安装：模块底面与板背面之间需要 ≥8mm 排母高度，容纳背面 LED 引脚焊点；
  如需正面安装 Blue Pill 或不用排母架高，需要放大板尺寸并重新布局布线。
- BT1 接线端子安装在背面，正面仅见两个通孔焊盘；如需正面接线，可在 KiCad 中把 BT1 翻回
  顶层并重新运行 DRC/布线。
- 未加安装孔/Fiducial/测试点；需要外壳固定或 SMT 贴片时可再添加。
- B.Cu GND 铺铜被走线分割为多个区域，但布线器已显式连接所有 GND 焊盘并把孤立的 GND 过孔桥接到主树
  （DRC 0 未连接）；铺铜死铜岛按 KiCad 默认规则自动移除。
- 丝印规则：`.kicad_pro` 将 `silk_over_copper` 设为 ignore——紧凑布局下背面 Blue Pill 丝印外框和
  4 颗 LED 的丝印弧线必然与另一面通孔焊盘相交；嘉立创制板时会自动裁掉焊盘上的丝印，不影响功能。
  其他丝印冲突（位号重叠/字高过小）均已修正，DRC 其余规则为 0 违规。
- 无源器件 MPN 未指定（沿用原 BOM 的通用规格），批量生产前请按供应商补全 MPN；
  kicad-happy `SS-001` 即指此项。
- 布局按“LED 严格跟随 diagram.json + 手焊友好”优化，未做信号完整性/EMC 合规级优化。

## 12. 嘉立创EDA 专业版工程（重制版）

标准版 6.5.61 不支持 KiCad 10 导入且没有 CLI/MCP，因此使用 **嘉立创EDA 专业版 4.1.128**
（内置官方 CLI `LCEDA-Pro`）从 KiCad 数据**原生重制**了一套专业版工程：

- 工程入口：[easyeda/heart_lamp/heart_lamp.eprj3](easyeda/heart_lamp/heart_lamp.eprj3)
- 说明与验证结果：[easyeda/README.md](easyeda/README.md)（截图：[easyeda/screenshots/pcb.png](easyeda/screenshots/pcb.png)、
  [easyeda/screenshots/schematic.png](easyeda/screenshots/schematic.png)）
- 生成器：[scripts/eda/gen_eda.py](scripts/eda/gen_eda.py)（`python3 scripts/eda/gen_eda.py` 可重建）
- 客户端实测（紧凑 v2）：**69 器件（顶层 67 / 背面 2：U1 Blue Pill、BT1）** / 20 网络 / **849 走线 / 59 过孔** /
  1 覆铜（42 块填充）/ 3 条丝印文字，207 焊盘与 pcbnew 最大偏差 0.067 mil；PCB DRC **0 违规**
  （含原理图↔PCB 网表一致性），原理图 DRC 通过。板框 99.17×92.25mm。
