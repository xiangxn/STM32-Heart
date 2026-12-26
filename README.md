# STM32 心形灯 v1 — 3×AAA + IS31FL3731

52 颗红色 LED 组成 8×7 双心形矩阵，Blue Pill 主控，IS31FL3731 通过 I2C
恒流驱动，无串联限流电阻。固件把动画逻辑拆到了 `src/` 下的独立模块。

- 硬件：[design_is31fl3731.md](design_is31fl3731.md) + [schematic_is31fl3731.svg](schematic_is31fl3731.svg)
- 固件：根目录 [sketch.ino](sketch.ino)（应用入口 / 按键）+ [src/](src/)（驱动、灯效、参数）
- Wokwi：[diagram.json](diagram.json) 使用自定义芯片模型
  [chips/is31fl3731.chip.c](chips/is31fl3731.chip.c) / `.wasm`，已在 [wokwi.toml](wokwi.toml) 注册。

## 依赖一览

### 编译固件

| 依赖 | 本仓库已验证版本 | 获取方式 |
|------|------------------|----------|
| Python 3 | 3.13.2 | 系统安装（pip 安装 PlatformIO 时使用） |
| PlatformIO Core（`pio`） | 6.2.0 | `pip install platformio`，或 VS Code 的 PlatformIO IDE 扩展 |
| PlatformIO platform `ststm32` | 20.1.0 | 首次编译自动安装 |
| `framework-arduinoststm32` | 4.30100.0（Arduino Core 3.1.0） | 首次编译自动安装 |
| `toolchain-gccarmnoneeabi` | 12.3.1 | 首次编译自动安装 |

- **无第三方 Arduino 库**。`<Wire.h>` 使用 STM32 Arduino Core 自带的 Wire，
  [libraries.txt](libraries.txt) 也记录了“无外部库”。
- [platformio.ini](platformio.ini) 的 `lib_extra_dirs` 只是把 Library Dependency
  Finder 指向框架自带的库目录，不是额外依赖。Windows 下如 `HOME` 未定义，
  把 `${sysenv.HOME}` 改成 `${sysenv.USERPROFILE}`。
- `platform = ststm32` 未锁定版本；如需复现当前环境，可改成
  `platform = ststm32@20.1.0`。

### 仿真 / 芯片模型（可选）

| 依赖 | 已验证版本 | 用途 / 获取方式 |
|------|------------|------------------|
| Wokwi VS Code 扩展 `wokwi.wokwi-vscode` | 5.0.0 | 运行 `diagram.json`；VS Code 扩展市场安装并激活许可证 |
| Wokwi CLI | — | 仅重新编译 `chips/is31fl3731.chip.c` 时需要；`curl -L https://wokwi.com/ci/install.sh \| sh` |

`chips/is31fl3731.chip.wasm` 已预编译并提交，正常使用仿真不需要 Wokwi CLI。
芯片模型的详细说明见 [chips/README.md](chips/README.md)。

### 硬件

编译和仿真不需要实物。实物 BOM、电流核算和 52 颗 LED 接线表见
[design_is31fl3731.md](design_is31fl3731.md)；关键连接见文末“硬件连接摘要”。

## 安装与编译

### 1. 安装 PlatformIO

任选一种：

- **VS Code**：安装 `PlatformIO IDE` 扩展（自带 PlatformIO Core）。
- **命令行**：

  ```sh
  python3 -m pip install --user platformio
  ```

  如果提示找不到 `pio`，确认 `~/.local/bin` 在 `PATH` 中，或直接用
  `~/.local/bin/pio` 代替下面的 `pio`。

### 2. 编译固件

在项目根目录执行：

```sh
pio run -e bluepill_f103c8
```

首次编译会自动下载 `ststm32` platform、Arduino Core 和 ARM 工具链。
编译成功后会生成：

- `.pio/build/bluepill_f103c8/firmware.bin`
- `.pio/build/bluepill_f103c8/firmware.elf`

VS Code 也可以点底部状态栏的 ✓（Build），或 `F1` → `PlatformIO: Build`。
需要完整重编时先 `pio run -e bluepill_f103c8 -t clean`。

### 3. 在 Wokwi 中仿真

1. 安装 `wokwi.wokwi-vscode` 扩展，按 `F1` → `Wokwi: Request a New License`
   激活许可证。
2. 按 `F1` → `Wokwi: Start Simulator`。

扩展会监视 `.pio/build/bluepill_f103c8/firmware.bin` / `firmware.elf`，
重新编译后自动加载新固件；如果没有刷新，重新执行 `Wokwi: Start Simulator`。

> Wokwi 在线编辑器对自定义芯片支持有限，推荐使用上面的 VS Code 扩展。
> 如必须在线打开，需要把 `sketch.ino` 和 `src/` 下的模块一起加入项目，
> 并且不要包含 `src/main.cpp`（那是 PlatformIO 专用入口，避免和
> `sketch.ino` 重复定义）。

### 4. 烧录到实物（可选）

通过 ST-Link 连接 Blue Pill 的 SWD（3V3、GND、SWDIO、SWCLK），然后：

```sh
pio run -e bluepill_f103c8 -t upload
```

Blue Pill 只从 3V3 供电，不要把 4.5V 接进 VIN/5V。

### 5. 重新编译自定义芯片模型（可选）

只有修改 `chips/is31fl3731.chip.c` 时才需要：

```sh
wokwi-cli chip compile chips/is31fl3731.chip.c -o chips/is31fl3731.chip.wasm
```

## 灯效

灯效严格按原方案的 ①–⑦ 分成七个动画组：

| # | 模式 | 说明 |
|---|------|------|
| ① | BOOT | 心尖 D17 起逐层蓄能点亮（间隔越来越短）→ 全亮保持 → 内外交替闪 4 组 → 外层慢收尾变暗 |
| ② | COLLISION | 正向：内层顶部→底部、外层底部→顶部；反向：内层底部→顶部、外层顶部→底部；之后快闪 3 下，再进入 ③ |
| ③ | FLOW | 默认全关，只留间隔光点：每隔 4 颗亮 1 颗并逐颗移位；外圈顺时针、内圈逆时针；LOW/MED 慢档，HIGH 快档 |
| ④ | BREATH NESTED | 外层先渐亮到全亮，内层保持全灭（外亮内灭）；内层随后亮起；外层先暗、内层后暗；演示连续 4 个呼吸周期 |
| ⑤ | HEARTBEAT | 声音柱：内层两路从底部向上、外层两路从顶部向下，按心跳双脉冲分段填充；顶部略暗、底部略亮；LOW/MED 慢、HIGH 快 |
| ⑥ | GROUP SWEEP | 内外圈各分 4 组同时逐颗扫，4 个动作轮换方向与关闭顺序：外顺内逆 + 顺向关闭 → 外逆内顺 + 顺向关闭 → 内外同向顺/逆 + 逆向回缩关闭；总 5.8 秒 |
| ⑦ | BUILD | 内圈逐颗点亮 → 外圈从顶部逐颗点亮 → 全亮后进入下一轮（第 3 轮后停在 ④） |

上电后不按键：按 ①→②→③→④→⑤→⑥→⑦ 自动循环播放 **3 次**，每组播完自动进入
下一组；3 次完成后停在 ④ 呼吸嵌套常驻。循环中途短按会立即跳到下一组，自动
播放继续；3 次完成并停在 ④ 后再短按，会从 ① 重新开始 3 次循环并把计数清零。

每组在自动演示中的停留时长由 `src/effects_config.h` 的 `DEMO_*_MS` 控制，
循环次数由 `DEMO_PASSES` 控制；④ 的演示周期数由 `BREATH_DEMO_CYCLES` 控制。
按当前参数，一轮约 70.3 秒，3 轮约 211 秒。

### 按键

- **短按**（< 600 ms）：演示中跳到下一组；停在 ④ 后短按则从 ① 重新开始演示。
- **长按**（≥ 600 ms）：切换亮度档位 **LOW → MED → HIGH → …**。
- 上电默认亮度为 **MED**。
- ③ 和 ⑤ 的速度档跟随亮度：LOW/MED 为慢档，HIGH（展示/拍照档）为快档。

### 开机动画参数（`src/effects_config.h`）

所有时间都是毫秒常量，打样后直接改数值重新编译即可：

| 参数 | 默认值 | 含义 |
|------|--------|------|
| `BOOT_CHARGE_FIRST_GAP_MS` | 160 | 蓄能第 0→1 层点亮间隔（最慢） |
| `BOOT_CHARGE_LAST_GAP_MS` | 30 | 蓄能最后一层前的点亮间隔（最快） |
| `BOOT_CHARGE_INNER_START_LAYER` | 3 | 外圈亮到第 3 层（D14/D20 行）时内圈 D43 同时点亮 |
| `BOOT_HOLD_MS` | 250 | 全亮保持，随后直接熄灭 |
| `BOOT_FLASH_GROUPS` | 4 | 内外交替闪的组数（建议 3–5） |
| `BOOT_INNER_FLASH_MS` | 200 | 内层单次点亮 |
| `BOOT_OUTER_FLASH_MS` | 350 | 外层单次点亮 |
| `BOOT_FLASH_GAP_MS` | 60 | 两次闪烁之间的黑屏间隔 |
| `BOOT_OUTER_FADE_IN_MS` | 850 | 收尾：外层从暗到最亮 |
| `BOOT_OUTER_HOLD_MS` | 500 | 收尾：最亮保持 |
| `BOOT_OUTER_FADE_OUT_MS` | 1500 | 收尾：缓慢变暗，形成“心跳落下” |

其余效果的时间参数、亮度值、流光速度也都集中在
[src/effects_config.h](src/effects_config.h)。

## 项目结构

### 固件

- `sketch.ino` — 应用入口：自动演示状态机、短按/长按按键、10 ms 帧调度
- `src/heart_layout.h` / `.cpp` — 8×7 点阵掩码、内外两条链条顺序、顶部亮度权重
- `src/heart_display.h` / `.cpp` — IS31FL3731 初始化与帧写入（含亮度档位缩放）
- `src/heart_effects.h` / `.cpp` — 全部灯效；新增效果只需加一个渲染函数和一行模式表
- `src/effects_config.h` — 所有可调时间/亮度参数
- `src/main.cpp` — PlatformIO 入口，编译根目录的 `sketch.ino`

### 硬件 / 仿真

- `design_is31fl3731.md` — 硬件设计：电流/电阻/电容核算、BOM、52 颗 LED 接线表
- `bom_is31fl3731.md` — 器件表：位号、型号、封装、数量与功能说明
- `schematic_is31fl3731.svg` / `.png` — 完整原理图（中文标注）
- `pcb/` — KiCad 10 PCB 工程（原理图、PCB、Gerber/BOM、验证与审查报告；52 颗 LED 严格按 `diagram.json` 坐标以 0.2 mm/px 布局，U1 为 40 脚 Blue Pill 模块，板上无电源开关、仅背面留 +BAT/GND 接线端子，电阻直插、电容贴片），见 [pcb/README.md](pcb/README.md)
- `chips/` — Wokwi 自定义芯片模型（源码、json、预编译 wasm、说明）
- `diagram.json` — Wokwi 电路
- `platformio.ini` — PlatformIO STM32 Blue Pill 构建配置
- `wokwi.toml` — Wokwi VS Code 扩展的固件 / 自定义芯片路径

## 仿真电路

- STM32F103C8T6 Blue Pill
- U2 = IS31FL3731 自定义芯片模型（I2C 0x74，CA1–CA8 驱动 52 颗 LED）
- 52 颗红色 LED，8×7 矩阵，4 个空位（R8C1、R8C2、R8C6、R8C7）
- LED 走线在 Wokwi 中隐藏（连接项颜色为空字符串），电气连接不变：同一共阴行的
  阴极脚串成链，阳极按 CA 网络串成链，U2 每个 CA 脚只引 1 条主干线；走线路径
  仍保留在 `diagram.json` 中，填回 CA 网络颜色即可恢复显示（颜色对照见
  `design_is31fl3731.md` 第 8 节）
- MODE 按键：PA0 → GND（内部上拉，软件消抖）
- I2C1：PB6 = SCL，PB7 = SDA
- PB5 = SHDN，高电平使能

## 硬件连接摘要

- 3×AAA（4.5V）→ SW2 → IS31FL3731 的 VCC / LED 供电
- 3×AAA → MCP1700-3302E（3.3V）→ Blue Pill 的 3V3
- Blue Pill 的 VIN/5V/USB 不接；板载 AMS1117 不参与供电
- IS31FL3731：I2C 0x74（AD 接地），R_EXT 设定 52 颗 LED 的恒流
- 52 颗 LED 按 `design_is31fl3731.md` 的接线表接到 CA1–CA8，无串联电阻
- 电容共 6 颗（C1–C6 连续编号，均为贴片）：C1 1µF/≥10V（0805，U3 输入）、C2 4.7µF/≥10V（1206，U3 输出）、C3 22µF/16V 钽（EIA-6032，U2 VCC，+ 接 +BAT）、C4 100nF/16V（0805，U2 高频）、C5 100nF/16V（0805，C_FILT）、C6 100nF/16V（0805，PA0 去抖）

## 注意事项

- 装配前确认 LED 极性（红色 Vf 约 1.8–2.2V）。
- 未使用的矩阵位置 PWM 必须保持 0；固件只写 8×7 区域。
- 不要把 4.5V 接进 Blue Pill 的 VIN。
