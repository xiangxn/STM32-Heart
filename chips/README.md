# IS31FL3731 Wokwi 自定义芯片

Wokwi 没有内置 IS31FL3731，这里用 Wokwi Custom Chips C API 做了一个**仅用于仿真**的模型：

- `is31fl3731.chip.json` — 28 脚符号（每边 14 脚）：左侧 VCC、GND、SDA、SCL、SDB，
  右侧 CA1–CA9；其余脚位用空字符串占位，仅作显示用，不参与仿真。
- `is31fl3731.chip.c` — I2C 从机 0x74、命令/页寄存器、帧 PWM、软件关机、
  CA1–CA9 的 1/9 查理复用扫描（5ms 帧、32 级 PWM）。
- `is31fl3731.chip.wasm` — 预编译模型；`wokwi.toml` 已通过 `[[chip]]` 注册，
  `diagram.json` 使用 `chip-is31fl3731`。

实际硬件请使用真正的 IS31FL3731；该模型只实现本项目用到的寄存器子集，
不模拟电流、开路/短路检测、音频、blink、自动播放等。

## 重新编译

安装了 Wokwi CLI 后：

```sh
wokwi-cli chip compile chips/is31fl3731.chip.c -o chips/is31fl3731.chip.wasm
```

Wokwi CLI 安装：

```sh
curl -L https://wokwi.com/ci/install.sh | sh
```

编译只需要 Wokwi CLI（它会自动下载 WASI-SDK 和 `wokwi-api.h`）。本仓库的
`.wasm` 已经用同一接口和等价链接参数生成，正常情况下不需要重新编译。

## 与实物差异

- 仿真芯片的 VCC 接 3.3V（Wokwi 里没有 3×AAA + MCP1700 电池模型）；
  实物 U2 的 VCC 接 +BAT（4.5V），见 `../schematic_is31fl3731.svg`。
- 仿真用 5ms 扫描帧、32 级 PWM；实物 IS31FL3731 为 106µs 扫描、8-bit PWM。
- 仿真不模拟 LED 限流/正向压降；亮度和颜色以 Wokwi LED 模型为准。
