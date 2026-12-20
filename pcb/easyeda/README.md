# 嘉立创EDA 专业版工程（native remake）

本目录是从 KiCad 工程（`../heart_lamp.kicad_*`）**重制**出来的嘉立创EDA专业版
（EasyEDA Pro）原生工程，可直接在专业版里打开、编辑、DRC、下单打样。

- 工程入口：[heart_lamp/heart_lamp.eprj3](heart_lamp/heart_lamp.eprj3)（`.eprj3` 文件夹工程）
- 原理图：[heart_lamp/sch/Schematic1/P1.esch2](heart_lamp/sch/Schematic1/P1.esch2)
- PCB：[heart_lamp/pcb/PCB1.epcb2](heart_lamp/pcb/PCB1.epcb2)
- 客户端渲染截图：[screenshots/pcb.png](screenshots/pcb.png) · [screenshots/schematic.png](screenshots/schematic.png)
- 生成报告：[build_report.json](build_report.json)

## 环境

- 嘉立创EDA 专业版 **4.1.128**（macOS x64，已安装到 `/Applications/嘉立创EDA(专业版).app`）。
  该版本内置官方 CLI（`LCEDA-Pro`，≥4.1.70 才带 CLI），也支持 `LCEDA-Pro --mcp stdio` 作为 MCP server。
- 官方 `easyeda-cli` skill 已装在项目 `.claude/skills/easyeda-cli/`。
- 注意：旧的标准版 6.5.61 没有 CLI/MCP，也不支持 KiCad 10 格式导入，所以走专业版重制。

## 打开 / 下单

```bash
# 方式一：官方 CLI 打开工程（会弹出专业版编辑器窗口，磁盘改动双向同步）
CLI="/Applications/嘉立创EDA(专业版).app/Contents/MacOS/LCEDA-Pro"
"$CLI" open --path "$PWD/pcb/easyeda/heart_lamp/heart_lamp.eprj3"

# 方式二：直接双击 pcb/easyeda/heart_lamp/heart_lamp.eprj3，或在专业版里 文件 → 打开
```

打开后：PCB 文档里可直接 制造 → PCB下单（嘉立创）打样；已有的 Gerber 包
`pcb/outputs/heart_lamp_gerbers.zip` 也可直接上传嘉立创下单。

## 生成方式（可复现）

生成器：[pcb/scripts/eda/gen_eda.py](../scripts/eda/gen_eda.py)

```bash
cd pcb
python3 scripts/eda/gen_eda.py          # 重新生成 easyeda/heart_lamp/ 全部文件
```

数据来源全部是 KiCad 工程的权威数据：

| 内容 | 来源 |
|---|---|
| 69 个器件位号/型号/值/说明/封装 | `heart_lamp.kicad_sch` 符号属性 |
| 10 个符号图形 + 引脚 | `heart_lamp.kicad_sch` 的 `lib_symbols` |
| 11 个封装焊盘/丝印/占位框（含项目库 `heart_lamp:LED_D3.0mm` 紧凑 courtyard 与 `BluePill` 排母窄条 courtyard） | `scripts/pads.json`（KiCad pcbnew 导出的绝对焊盘）+ `heart_lamp.kicad_pcb` 封装图元 |
| 849 条走线 / 59 个过孔 / 板框 99.17×92.25mm / 底层 GND 覆铜 / 底层丝印文字 | `heart_lamp.kicad_pcb` |
| 167 个引脚网络 / 38 个 NC | `outputs/heart_lamp.net` |
| 板级层/规则等样板记录 | `scripts/eda/boilerplate.json`（取自官方 eprj3 示例） |

生成后，用专业版客户端做一次同步（写入 DRC/网表一致的规范元数据并重算覆铜）：

```bash
"$CLI" open --path "$PWD/pcb/easyeda/heart_lamp/heart_lamp.eprj3"   # 返回 sessionId
"$CLI" invoke --session <sessionId> --code-file scripts/eda/post_sync.js
"$CLI" invoke --session <sessionId> --code-file scripts/eda/verify_eda.js
```

> 说明：`post_sync.js` 执行的 `importChanges` 只同步属性/网表（不改器件位置、走线、过孔、铺铜边框），
> 再调用 `rebuildAllCopperRegions` 重算覆铜。等价地，在专业版界面里执行一次
> “设计 → 更新 PCB”并重建覆铜也可以。

## 验证结果（专业版 4.1.128 客户端实测）

| 检查 | 结果 |
|---|---|
| `LCEDA-Pro format validate`（原理图 / PCB） | 0 error（PCB 在客户端同步写盘后，校验器对 3 条客户端自写 PRIMITIVE 缺省 `display` 报 3 条 schema 提示，客户端自身加载/DRC 正常） |
| 元件 | 69 个，位号与 KiCad 完全一致 |
| 焊盘几何 | 207 个焊盘坐标与 KiCad pcbnew 比对：最大偏差 **0.067 mil（0.0017 mm）**，焊盘号/网络 0 不一致 |
| 网络 | 20 个：`GND +BAT +3V3 SCL SDA SHDN INT BTN TX RX R_EXT C_FILT CA1–CA8` |
| 走线 / 过孔 / 覆铜 | 849 段 / 59 个 / 1 个覆铜（B.Cu GND，重建后 42 块填充） |
| 背面器件 | U1 Blue Pill（架高安装）与 BT1 均在 `layerId=2`（顶层 67 / 背面 2）；BT1 1=+BAT 在右、2=GND 在左，与 KiCad 一致 |
| PCB DRC（`checkDetailed`） | **passed，0 violation**（含原理图↔PCB 网表一致性） |
| 原理图 DRC（`sch_Drc.check`） | 通过 |
| 原理图 vs PCB 网表 | 69 个元件、167 个相连引脚网络逐脚一致 |
| 丝印 | 元件位号、底层 `+BAT` / `GND` / 板名文字、LED 极性标记等由 KiCad 封装图元转换；紧凑 v2 的丝印避让（D34/D37/D49/D52、C4/C5/C6、R3、BT1 位号及电池标签）同步生效 |

## 与 KiCad 原版的差异（有意取舍）

- **原理图连线**：保留 KiCad 的元件摆放位置与 36 条文字注释；引脚用“短引出线 + 网络标签”连接
  （同名网络标签全局互连），因此不再绘制 KiCad 的 169 条导线和 36 个电源符号（+BAT/+3V3/GND 直接作为
  网络标签），38 个未用引脚打 No-Connect。
- **封装**：焊盘形状/尺寸/钻孔、丝印、占位框（CrtYd）已转换；未转换 `F.Fab` 层图形，无 3D 模型；
  封装库中不包含焊盘旁的自动装配标记（Component Marking）。
- **板框**：32 段心形板框按紧凑 v2 坐标闭合重建，外形 **99.17 × 92.25 mm**（嘉立创 10×10cm 免费券尺寸）；
  Blue Pill 与电池端子位于背面，模块以排母架高安装在背面 LED 矩阵上方。
- **覆铜**：由 KiCad zone 轮廓转换，填充由嘉立创EDA 客户端按自身规则重新计算（42 块）。
- **丝印裁切**：紧凑布局下背面 Blue Pill 丝印外框与 4 颗 LED 的丝印弧线会与通孔焊盘相交
  （KiCad 项目中将 `silk_over_copper` 设为 ignore）；嘉立创制板时会自动裁掉焊盘上的丝印，不影响电气连接。
- **设计规则**：沿用官方两层层压默认规则（线宽 0.25mm 由走线本身指定），未搬运 KiCad 自定义规则文本。

## 相关文件

- 生成器与脚本：[pcb/scripts/eda/](../scripts/eda/)
  - `gen_eda.py` — KiCad → `.eprj3` 生成器
  - `kicad_parse.py` — KiCad S-expression 解析
  - `boilerplate.json` — 板级/封装样板记录
  - `post_sync.js` / `verify_eda.js` — 客户端内同步与校验（`LCEDA-Pro invoke` 执行）
