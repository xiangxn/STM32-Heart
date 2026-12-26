/*
 * 灯效可调参数。
 *
 * 所有参数都是编译期常量，打样后改数值重新编译即可生效。
 * 时间单位均为毫秒（ms），亮度 / 等级为 0..255。
 * 凡是下面由分项相加/相乘得到的 *_MS 常量（Phase 总时长等）都只读，
 * 调时长时改前面的分项即可自动重算。
 */
#pragma once

#include <stdint.h>

#include "heart_layout.h"

namespace heart {
namespace config {

// ---------------------------------------------------------------------------
// 全局
// ---------------------------------------------------------------------------

constexpr uint16_t FRAME_MS = 10;  // 渲染 / I2C 刷新帧间隔（10 ms = 100 Hz）

// 亮度档位（0..255）。写入 IS31FL3731 时作为主亮度系数，把 8×7 的
// 灯效亮度统一缩放到 0..255。长按按键在 LOW -> MED -> HIGH 之间循环，
// 上电默认 MED；HIGH 档同时启用 ③ / ⑤ 的快速版本。
constexpr uint8_t BRIGHTNESS_LOW = 48;    // 夜间氛围，最暗档
constexpr uint8_t BRIGHTNESS_MED = 128;   // 日常使用，上电默认档
constexpr uint8_t BRIGHTNESS_HIGH = 255;  // 拍照 / 展示档，不缩放且切换到快档

// 短按判定下限：按下持续时间必须达到该值（30 ms）才算有效短按，
// 用来滤掉按键抖动；短于这个时间的按下会被忽略。
constexpr uint16_t BUTTON_DEBOUNCE_MS = 30;
// 长按判定阈值：按住达到或超过该时间（600 ms）切换亮度档位；
// 介于 BUTTON_DEBOUNCE_MS 与它之间松开则视为短按（切换灯效）。
constexpr uint16_t BUTTON_LONG_PRESS_MS = 600;

// ---------------------------------------------------------------------------
// 开机动画：心尖蓄能点亮（效果 ①）
// ---------------------------------------------------------------------------

// 第一阶段“蓄能”：从心尖 D17 开始，沿外圈两侧对称向上逐层点亮。
// 第 k 层点亮外圈索引 (16-k) 与 (16+k) 两颗（第 0 层只有 D17，
// 第 16 层只有顶部凹口 D1），外圈共 17 层。
// 外圈亮到第 3 层（D14 / D20 这一行）时，内圈心尖 D43 同时点亮，
// 之后内圈也逐层向上（D42/D44、D41/D45…），与外圈同步推进直到全亮。
// 层与层之间的间隔从 FIRST 线性缩短到 LAST，形成越来越快的加速充能感。
constexpr uint8_t BOOT_CHARGE_STEPS = (uint8_t)(OUTER_COUNT / 2 + 1);  // 外圈层数：17
constexpr uint8_t BOOT_CHARGE_INNER_START_LAYER = 3;  // 外圈亮到第几层时内圈 D43 加入（D14/D20 行）
constexpr uint32_t BOOT_CHARGE_FIRST_GAP_MS = 160;  // 第 0→1 层的点亮间隔（最慢）
constexpr uint32_t BOOT_CHARGE_LAST_GAP_MS = 30;    // 最后一层前的点亮间隔（最快）
// 蓄能阶段总时长 = 16 个等差间隔之和（当前 1520 ms）。
constexpr uint32_t BOOT_CHARGE_TOTAL_MS =
    (uint32_t)(BOOT_CHARGE_STEPS - 1) *
    (BOOT_CHARGE_FIRST_GAP_MS + BOOT_CHARGE_LAST_GAP_MS) / 2;

// 蓄能到全亮后短暂保持，随后直接熄灭进入交替闪烁。
constexpr uint32_t BOOT_HOLD_MS = 250;
constexpr uint8_t BOOT_FLASH_GROUPS = 4;          // 内外交替闪烁组数（3..5）
constexpr uint32_t BOOT_INNER_FLASH_MS = 200;     // 交替闪烁中内层每次点亮的时长
constexpr uint32_t BOOT_OUTER_FLASH_MS = 350;     // 交替闪烁中外层每次点亮的时长
constexpr uint32_t BOOT_FLASH_GAP_MS = 60;        // 每次点亮前后的黑屏间隔

constexpr uint32_t BOOT_OUTER_FADE_IN_MS = 850;   // 收尾：外层从暗到最亮的渐亮时间
constexpr uint32_t BOOT_OUTER_HOLD_MS = 500;      // 收尾：外层最亮保持时间
constexpr uint32_t BOOT_OUTER_FADE_OUT_MS = 1500; // 收尾：外层缓慢变暗到全灭的时间

// 一组交替闪烁的总时长 = 间隔 + 内层点亮 + 间隔 + 外层点亮。
constexpr uint32_t BOOT_ALTERNATE_GROUP_MS =
    BOOT_FLASH_GAP_MS + BOOT_INNER_FLASH_MS +
    BOOT_FLASH_GAP_MS + BOOT_OUTER_FLASH_MS;
// 交替闪烁阶段总时长 = 单组时长 × 组数。
constexpr uint32_t BOOT_ALTERNATE_TOTAL_MS =
    BOOT_ALTERNATE_GROUP_MS * (uint32_t)BOOT_FLASH_GROUPS;
// ① 总时长 = 心尖蓄能 + 全亮保持 + 交替闪烁 + 外层渐亮 + 保持 + 渐暗。
constexpr uint32_t BOOT_TOTAL_MS =
    BOOT_CHARGE_TOTAL_MS + BOOT_HOLD_MS + BOOT_ALTERNATE_TOTAL_MS +
    BOOT_OUTER_FADE_IN_MS + BOOT_OUTER_HOLD_MS + BOOT_OUTER_FADE_OUT_MS;

// ---------------------------------------------------------------------------
// 双向对撞心动（效果 ②）
//
// 本组只播放一次，包含：
//   正向：内层顶部→底部、外层底部→顶部，汇合后全亮闪一下；
//   反向：内层底部→顶部、外层顶部→底部，再次汇合、全亮、回落；
//   结尾：整颗心快速闪 3 下，然后本组结束，自动演示接着进入 ③ FLOW。
// ---------------------------------------------------------------------------

constexpr uint32_t COLLIDE_TRAVEL_MS = 800;  // 光流从出发点运动到汇合点的时间
constexpr uint32_t COLLIDE_FLASH_MS = 180;   // 汇合后整颗心全亮“咚”一下的时长
constexpr uint32_t COLLIDE_DECAY_MS = 220;   // 全亮后快速回落到全灭的时间
constexpr uint32_t COLLIDE_DARK_MS = 350;    // 下一轮开始前的全黑停顿
constexpr uint8_t COLLIDE_FILL_FAR = 55;     // 光流身后远端（起点处）已点亮部分的亮度
constexpr uint8_t COLLIDE_FILL_NEAR = 145;   // 光流头部后方已点亮部分的亮度（越靠近头部越亮）
constexpr uint16_t COLLIDE_HEAD_X256 = 300;  // 高亮头部宽度，单位 1/256 颗 LED（300 ≈ 1.2 颗）
constexpr uint8_t COLLIDE_PEAK = 255;        // 光流头部与整心爆闪的最高亮度

// 结尾快闪：整颗心全亮 / 全灭交替 COLLIDE_FINALE_COUNT 次。
constexpr uint8_t COLLIDE_FINALE_COUNT = 3;      // 快闪次数
constexpr uint32_t COLLIDE_FINALE_ON_MS = 150;   // 每次快闪点亮的时长
constexpr uint32_t COLLIDE_FINALE_GAP_MS = 100;  // 两次快闪之间的熄灭时长

// 单轮（正向或反向一次）时长 = 光流 + 爆闪 + 回落 + 停顿。
constexpr uint32_t COLLIDE_CYCLE_MS =
    COLLIDE_TRAVEL_MS + COLLIDE_FLASH_MS + COLLIDE_DECAY_MS + COLLIDE_DARK_MS;
// 结尾快闪总时长 = 次数 ×（点亮时长 + 熄灭时长）。
constexpr uint32_t COLLIDE_FINALE_MS =
    COLLIDE_FINALE_COUNT * (COLLIDE_FINALE_ON_MS + COLLIDE_FINALE_GAP_MS);
// ② 总时长 = 正反向两轮 + 结尾快闪。
constexpr uint32_t COLLIDE_TOTAL_MS =
    2 * COLLIDE_CYCLE_MS + COLLIDE_FINALE_MS;

// ---------------------------------------------------------------------------
// 链条流光：外圈顺时针、内圈逆时针（效果 ③）
// 每隔 FLOW_SPACING 颗点亮一颗，图案每次移动 1 颗，形成间隔点流动。
// LOW/MED 亮度使用慢速档，HIGH 使用快速档。
// ---------------------------------------------------------------------------

constexpr uint32_t FLOW_SLOW_MS_PER_LED = 140;  // 慢档：光点移动 1 颗 LED 的间隔（LOW/MED）
constexpr uint32_t FLOW_FAST_MS_PER_LED = 45;   // 快档：光点移动 1 颗 LED 的间隔（HIGH）
constexpr uint8_t FLOW_SPACING = 3;        // 每隔几颗点亮 1 颗（3 = 每 3 颗亮 1 颗，1 亮 2 灭）
constexpr uint8_t FLOW_BASE_LEVEL = 0;     // 链条底色亮度，0 = 默认全关，只显示移动光点
constexpr uint8_t FLOW_DOT_LEVEL = 255;    // 流光点的亮度

// ---------------------------------------------------------------------------
// 呼吸嵌套渐变（效果 ④）
//
// 一个精确的 8.4 秒呼吸周期（各阶段时长是上一版的两倍）：
//   0~2000ms   外层渐亮，内层全灭；
//   2000~3000ms 外层全亮、内层仍全灭（外亮内灭窗口）；
//   3000~4000ms 外层保持全亮，内层开始渐亮；
//   4000~6400ms 外层先变暗；
//   4800~7200ms 内层随后变暗；
//   7200~8400ms 全灭，等待下一轮。
// ---------------------------------------------------------------------------

// 外层：渐亮 -> 全亮保持 -> 渐暗。
constexpr uint32_t BREATH_OUTER_RISE_MS = 2000;  // 外层从灭到全亮的渐亮时间
constexpr uint32_t BREATH_OUTER_HOLD_MS = 2000;  // 外层全亮保持时间
constexpr uint32_t BREATH_OUTER_FALL_MS = 2400;  // 外层从全亮回落到灭的时间

// 内层：在 3000ms 才开始，保证前面有一段“外亮内灭”。
constexpr uint32_t BREATH_INNER_START_MS = 3000; // 内层开始渐亮的时刻（相对周期起点）
constexpr uint32_t BREATH_INNER_RISE_MS = 1600;  // 内层从灭到全亮的渐亮时间
constexpr uint32_t BREATH_INNER_HOLD_MS = 200;   // 内层全亮保持时间
constexpr uint32_t BREATH_INNER_FALL_MS = 2400;  // 内层从全亮回落到灭的时间

constexpr uint32_t BREATH_DARK_MS = 1200;        // 内外都熄灭后的全黑等待时间

// 外层动画结束时刻（相对周期起点） = 渐亮 + 保持 + 渐暗。
constexpr uint32_t BREATH_OUTER_END_MS =
    BREATH_OUTER_RISE_MS + BREATH_OUTER_HOLD_MS + BREATH_OUTER_FALL_MS;
// 内层动画结束时刻（相对周期起点） = 起始偏移 + 渐亮 + 保持 + 渐暗。
constexpr uint32_t BREATH_INNER_END_MS =
    BREATH_INNER_START_MS + BREATH_INNER_RISE_MS + BREATH_INNER_HOLD_MS +
    BREATH_INNER_FALL_MS;
// 一个完整呼吸周期 = 内外层较晚结束的时刻 + 全黑等待（当前 8400 ms）。
constexpr uint32_t BREATH_PERIOD_MS =
    (BREATH_OUTER_END_MS > BREATH_INNER_END_MS ? BREATH_OUTER_END_MS
                                               : BREATH_INNER_END_MS) +
    BREATH_DARK_MS;
constexpr uint8_t BREATH_OUTER_PEAK = 255;  // 外层呼吸的峰值亮度
constexpr uint8_t BREATH_INNER_PEAK = 235;  // 内层呼吸的峰值亮度（略低于外层，保持主次层次）

// 自动演示中 ④ 连续播放的呼吸周期数（4 个周期 ≈ 33.6 s）。
constexpr uint32_t BREATH_DEMO_CYCLES = 4;

// ---------------------------------------------------------------------------
// 心跳声音柱（效果 ⑤）
//
// 内心左右两路从底部向上填充，外心左右两路从顶部向下填充；
// 柱高由心跳双脉冲驱动，用整颗 LED 的亮灭分段表现，不靠常亮底光。
// 顶部灯珠略暗、底部略亮，形成垂直层次。
// LOW/MED 亮度使用慢心跳，HIGH 使用快心跳。
// ---------------------------------------------------------------------------

// 慢心跳（LOW/MED）：一个周期 = 两次搏动（lub-dub）+ 一段全黑等待。
constexpr uint32_t HEART_SLOW_PERIOD_MS = 3500;  // 一个完整心跳周期（含两次搏动）的时长
constexpr uint32_t HEART_SLOW_SECOND_MS = 680;   // 第二次搏动相对周期起点的开始延迟
constexpr uint32_t HEART_SLOW_RISE_MS = 90;      // 单次搏动：柱高从 0 升到最高的时间
constexpr uint32_t HEART_SLOW_HOLD_MS = 150;     // 单次搏动：柱高保持最高的时间
constexpr uint32_t HEART_SLOW_FALL_MS = 280;     // 单次搏动：柱高从最高回落到 0 的时间

// 快心跳（HIGH，拍摄 / 展示档）：含义同慢档，整体周期更短。
constexpr uint32_t HEART_FAST_PERIOD_MS = 1960;  // 快心跳一个完整周期的时长
constexpr uint32_t HEART_FAST_SECOND_MS = 400;   // 快心跳第二次搏动的开始延迟
constexpr uint32_t HEART_FAST_RISE_MS = 56;      // 快心跳单次搏动：上升时间
constexpr uint32_t HEART_FAST_HOLD_MS = 100;     // 快心跳单次搏动：保持时间
constexpr uint32_t HEART_FAST_FALL_MS = 170;     // 快心跳单次搏动：回落时间

// 声音柱的垂直亮度：顶部暗一点，底部亮一点。
constexpr uint8_t HEART_TOP_LEVEL = 175;     // 链条顶端灯珠亮度（外圈顶部 / 内圈顶部）
constexpr uint8_t HEART_BOTTOM_LEVEL = 255;  // 链条底端灯珠亮度（外圈底部 / 内圈底部）

// ---------------------------------------------------------------------------
// 四组同步逐颗扫（效果 ⑥）
//
// 内外圈各分成 SWEEP_GROUPS 个连续组（外圈每组 8 颗、内圈每组 5 颗），
// 4 组同时逐颗推进。单个“动作”= 点亮 -> 全亮保持 -> 关闭 -> 全灭停顿。
// 一共 4 个动作，保持轻快的步进速度，靠方向与关闭顺序的组合做出动感：
//   1. 外圈顺时针 + 内圈逆时针；全亮后从每组第一颗顺向逐颗关闭（原第一阶段）
//   2. 外圈逆时针 + 内圈顺时针；全亮后顺向逐颗关闭（原第二阶段，方向反过来）
//   3. 内外圈都顺时针（同向）；全亮后从每组最后一颗逆向回缩关闭
//   4. 内外圈都逆时针（同向）；全亮后逆向回缩关闭
// 内圈按颗数比例调整步进（外圈 80 ms/颗、内圈 140 ms/颗），
// 让内外两圈在同一时刻点亮最后一颗、也在同一时刻熄灭最后一颗。
// ---------------------------------------------------------------------------

constexpr uint8_t SWEEP_GROUPS = 4;              // 内外圈各分成几组
constexpr uint8_t SWEEP_ACT_COUNT = 4;           // 动作个数（见 heart_effects.cpp 的动作表）
constexpr uint32_t SWEEP_STEP_MS = 80;           // 外圈每颗的步进间隔（内圈按颗数比例放缓）
constexpr uint8_t SWEEP_OUTER_PER_GROUP = (uint8_t)(OUTER_COUNT / SWEEP_GROUPS);  // 外圈每组 8 颗
constexpr uint8_t SWEEP_INNER_PER_GROUP = (uint8_t)(INNER_COUNT / SWEEP_GROUPS);  // 内圈每组 5 颗

// 点亮阶段时长 =（每组颗数 - 1）× 步进间隔（当前 560 ms）：
// 第 1 颗在 t=0 点亮，最后一颗在 t=SWEEP_FILL_MS 时点亮。
constexpr uint32_t SWEEP_FILL_MS =
    (uint32_t)(SWEEP_OUTER_PER_GROUP - 1) * SWEEP_STEP_MS;
// 内圈步进：与外圈同时点亮最后一颗（当前 560 / 4 = 140 ms/颗）。
constexpr uint32_t SWEEP_INNER_STEP_MS =
    SWEEP_FILL_MS / (uint32_t)(SWEEP_INNER_PER_GROUP - 1);
// 全亮保持时间（当前 180 ms）。
constexpr uint32_t SWEEP_HOLD_MS = 180;
// 关闭阶段时长 = 点亮阶段时长（当前 560 ms）。
constexpr uint32_t SWEEP_OFF_MS = SWEEP_FILL_MS;
// 全灭后的黑屏停顿（当前 150 ms），把前后两个动作分开。
constexpr uint32_t SWEEP_DARK_MS = 150;
// 单个动作 = 点亮 + 全亮保持 + 关闭 + 黑屏（当前 1450 ms）。
constexpr uint32_t SWEEP_PHASE_MS =
    SWEEP_FILL_MS + SWEEP_HOLD_MS + SWEEP_OFF_MS + SWEEP_DARK_MS;
// 整组效果 = 动作数 × 单个动作（当前 5800 ms）。
constexpr uint32_t SWEEP_TOTAL_MS = SWEEP_ACT_COUNT * SWEEP_PHASE_MS;

// ---------------------------------------------------------------------------
// 逐链点亮成型：沿链条逐颗点亮（效果 ⑦）
// ---------------------------------------------------------------------------

constexpr uint32_t BUILD_STEP_MS = 70;       // 每颗 LED 的点亮间隔
constexpr uint32_t BUILD_LAYER_GAP_MS = 200; // 内圈点完到外圈开始之间的停顿
constexpr uint32_t BUILD_HOLD_MS = 600;      // 全亮保持时间
constexpr uint32_t BUILD_FADE_OUT_MS = 800;  // 最后从全亮平滑淡出到黑的时间

// 内圈逐颗点亮总时长 = 间隔 × 内圈 LED 数（20 颗）。
constexpr uint32_t BUILD_INNER_MS = BUILD_STEP_MS * (uint32_t)INNER_COUNT;
// 外圈逐颗点亮总时长 = 间隔 × 外圈 LED 数（32 颗）。
constexpr uint32_t BUILD_OUTER_MS = BUILD_STEP_MS * (uint32_t)OUTER_COUNT;
// ⑦ 总时长 = 内圈 + 层间停顿 + 外圈 + 保持 + 淡出。
constexpr uint32_t BUILD_TOTAL_MS =
    BUILD_INNER_MS + BUILD_LAYER_GAP_MS + BUILD_OUTER_MS +
    BUILD_HOLD_MS + BUILD_FADE_OUT_MS;

// ---------------------------------------------------------------------------
// 自动演示
//
// 不按键时，①..⑦ 按顺序循环 DEMO_PASSES 次，然后停在 ④ 呼吸嵌套。
// 演示中短按跳到下一组，自动播放继续；停在 ④ 后短按会从 ① 重新开始，
// 并把已完成的轮数清零。
//
// 下面是各组在自动演示中的停留时长；BOOT、SWEEP 和 BUILD 与动画本身等长。
// ---------------------------------------------------------------------------

constexpr uint8_t DEMO_PASSES = 3;  // ①..⑦ 完整循环的轮数，播完后停在 ④

// 各灯效组在自动演示中的停留时长（毫秒）。
constexpr uint32_t DEMO_BOOT_MS = BOOT_TOTAL_MS;          // ①：与开机动画总时长一致
constexpr uint32_t DEMO_COLLISION_MS = COLLIDE_TOTAL_MS;  // ②：正反向两轮 + 快闪 3 下
constexpr uint32_t DEMO_FLOW_MS = 4000;                   // ③：流光固定播放 4 秒
constexpr uint32_t DEMO_BREATH_MS = BREATH_DEMO_CYCLES * BREATH_PERIOD_MS;  // ④：连续 4 个呼吸周期
constexpr uint32_t DEMO_HEARTBEAT_MS = 3 * HEART_SLOW_PERIOD_MS;  // ⑤：3 个完整心跳周期（HIGH 快档共用此时长）
constexpr uint32_t DEMO_SWEEP_MS = SWEEP_TOTAL_MS;        // ⑥：正向 + 反向各完成一次点亮 / 关闭
constexpr uint32_t DEMO_BUILD_MS = BUILD_TOTAL_MS;        // ⑦：与逐链点亮动画总时长一致

}  // namespace config
}  // namespace heart
