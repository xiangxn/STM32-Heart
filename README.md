# STM32 心形灯 — 3×AAA + IS31FL3731 方案（V3）

> **V3（当前）**：硬件与固件已改为 IS31FL3731 恒流矩阵驱动。
> - 硬件：[design_is31fl3731.md](design_is31fl3731.md) + [schematic_is31fl3731.svg](schematic_is31fl3731.svg)
> - 固件：根目录 [sketch.ino](sketch.ino)（I2C，地址 0x74）
> - Wokwi：[diagram.json](diagram.json) 使用自定义芯片模型 [chips/is31fl3731.chip.c](chips/is31fl3731.chip.c) / `.wasm`，已在 [wokwi.toml](wokwi.toml) 注册。
> - 下文 V2 的 74HC595 说明保留作历史参考。

52 颗红色 LED 组成 8×7 双心形矩阵，Blue Pill 主控，IS31FL3731 通过 I2C
恒流驱动，无串联限流电阻。

## V3 文件说明

- `design_is31fl3731.md` — V3 硬件设计：电流/电阻/电容核算、BOM、52 颗 LED 接线表
- `schematic_is31fl3731.svg` / `.png` — V3 完整原理图（中文标注）
- `chips/is31fl3731.chip.c` / `.chip.json` / `.chip.wasm` — Wokwi 自定义芯片模型
- `diagram.json` — V3 Wokwi 电路；52 颗 LED 位置保持不变

## V2 文件说明
- `diagram.json` — Wokwi 电路：52 颗 LED + 2×74HC595 + 7×1kΩ + MODE 按键 + 电源开关
- `sketch.ino` — Arduino 固件（唯一代码源）
- `src/main.cpp` — PlatformIO 入口，编译根目录的 `sketch.ino`
- `platformio.ini` — PlatformIO STM32 Blue Pill 构建配置
- `wokwi.toml` — Wokwi VS Code 扩展的固件路径
- `design_lowpower.md` — 完整设计：电源、电流预算、BOM、装配
- `pro.md` — 硬件设计摘要（V2.0，与 `design_lowpower.md` 一致）
- `schematic_v2.svg` — 原理图源文件（V2.0，74HC595 低电流方案）
- `STM32心形灯8×7矩阵硬件原理图_v2.png` — 原理图图片（3600×2800）
- `libraries.txt` — 无外部库依赖

## 编译与仿真

### Wokwi 在线
上传 `diagram.json` 和 `sketch.ino`。固件用 GPIO 位敲 74HC595（PA5/PA7/PB0），
不依赖 SPI 库；MODE 按键循环切换 12 种效果。

注意：

- Wokwi 官方**没有电池、电容、稳压器元件**。不要在 `diagram.json` 里放
  `wokwi-battery-aa` / `wokwi-capacitor`：未知元件会导致整张图加载失败，所有灯都不亮。
  仿真用 Blue Pill 的 3V3（经 SW2）代表稳压后的 3.3V；实物按 `design_lowpower.md`
  用 3×AAA + MCP1700。
- Wokwi Blue Pill 的引脚键是板级命名 `A0`、`A5`、`A7`、`B0`、`GND.1`、`3V3.1`，
  不是芯片名 `PA5`/`PB0`；写成芯片名不会真正连上 MCU。
- 104 根 LED 行列线用空颜色隐藏，心形布局保持干净；电气连接仍然有效。
- 仿真假象：SW2 只断 595 的 VCC，Blue Pill 仍由 USB 供电并驱动 595 输入，
  所以关掉 SW2 后灯可能仍然微亮/不灭。实物 SW2 在电池总线上，会同时断掉 MCU，
  不受影响。

### Wokwi VS Code 扩展
1. 编译固件：`~/.local/bin/pio run -e bluepill_f103c8`
2. 安装扩展 `wokwi.wokwi-vscode` 并激活许可证
   （F1 → `Wokwi: Request a New License`）。
3. F1 → `Wokwi: Start Simulator`。

扩展会监视 `.pio/build/bluepill_f103c8/firmware.bin` 和 `firmware.elf`，
重新编译后自动加载。

## 仿真电路
- STM32F103C8T6 Blue Pill
- U2 = 列寄存器（近端），U3 = 行寄存器（远端），74HC595 级联
- 7 × 1kΩ 列限流电阻
- 52 颗红色 LED，8×7 矩阵，4 个空位
- MODE 按键接 PA0 → GND（内部上拉，下降沿中断 + 200ms 锁定）
- SW2 滑动开关串在 3V3 → 595 VCC/MR 路径上（代表电源开关）
- 12 种效果：常亮、同步呼吸、内外交替呼吸、心跳双闪、外圈顺时针流水、
  内圈顺时针流水、双圈同向流水、双圈反向流水、双圈追逐光带、流水渐亮渐灭、
  外圈亮内圈追逐、随机闪烁+呼吸

## 引脚映射
- PA5 → 两颗 74HC595 的 SHCP（11）
- PA7 → U2 的 DS（14）
- PB0 → 两颗 74HC595 的 STCP（12）
- U2 Q7S（9）→ U3 DS（14）
- U2 Q0..Q6 → 1kΩ → COL1..COL7（列低有效）
- U3 Q0..Q7 → ROW1..ROW8（行高有效）
- PA0 → MODE 按键 → GND
- 两颗 OE（13）→ GND；MR（10）→ +BAT（仿真中经 SW2）；
  VCC（16）→ +BAT；GND（8）→ GND

## 固件
- 8×7 扫描，52 颗 LED，16 级逐颗 PWM，约 250Hz 刷新
- `COL_ACTIVE_LOW = 1`：列输出灌电流（直接驱动）
- `heartMask` 决定哪些位置有 LED
  （1 基空位：R1C4、R8C1、R8C2、R8C7）
- PA0 下降沿中断（200ms 锁定），循环切换 12 种效果
- 74HC595 用 GPIO 位敲，没有 SPI 依赖

## 实物设计（详见 `design_lowpower.md`）
- 3×AAA（4.5V）→ SW2 → +BAT → 74HC595 的 VCC/MR 和 LED 阳极
- +BAT → MCP1700-3302E/TO（TO-92，3.3V）→ Blue Pill 的 3V3
- Blue Pill 板载 AMS1117 不参与供电；VIN/5V/USB 不接
- 7 × 1kΩ 列限流；LED 阳极接行、阴极接列
- 单颗峰值电流约 2.2mA，一行约 15mA，远低于 74HC595 的电流上限
- MCP1700 和两颗 595 就近放 10µF + 100nF 去耦

## 注意事项
- 装配前确认 LED 极性与 Vf（红色约 1.8–2.2V）。
- 不要用 220Ω 列电阻：整行电流会接近 74HC595 的整颗上限。
- Blue Pill 只从 3V3 供电，不要把 4.5V 接进 VIN。
