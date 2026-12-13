/*
 * 灯效可调参数。
 *
 * 所有参数都是编译期常量，打样后改数值重新编译即可生效。
 * 时间单位均为毫秒（ms）。
 */
#pragma once

#include <stdint.h>

#include "heart_layout.h"

namespace heart {
namespace config {

// ---------------------------------------------------------------------------
// 全局
// ---------------------------------------------------------------------------

constexpr uint16_t FRAME_MS = 10;  // 渲染 / I2C 刷新帧率（100 Hz）

// 亮度档位（0..255）。长按在 LOW -> MED -> HIGH 之间循环。
constexpr uint8_t BRIGHTNESS_LOW = 48;    // 夜间氛围
constexpr uint8_t BRIGHTNESS_MED = 128;   // 日常使用
constexpr uint8_t BRIGHTNESS_HIGH = 255;  // 拍照 / 展示

// 按键时间。短于 BUTTON_LONG_PRESS_MS 视为短按（切换效果）；
// 按住超过该时间则切换亮度。
constexpr uint16_t BUTTON_DEBOUNCE_MS = 30;
constexpr uint16_t BUTTON_LONG_PRESS_MS = 600;

// ---------------------------------------------------------------------------
// 开机动画：心跳扩散变大（效果 ①）
// ---------------------------------------------------------------------------

constexpr uint32_t BOOT_INNER_FADE_IN_MS = 1500;   // 内心缓慢渐亮
constexpr uint32_t BOOT_INNER_HOLD_MS = 250;      // 内心最亮保持
constexpr uint8_t BOOT_FLASH_GROUPS = 4;          // 内外交替闪烁组数（3..5）

constexpr uint32_t BOOT_INNER_FLASH_MS = 200;     // 内层单次点亮（快速亮灭）
constexpr uint32_t BOOT_OUTER_FLASH_MS = 350;     // 外层单次点亮（快速亮灭）
constexpr uint32_t BOOT_FLASH_GAP_MS = 60;        // 闪烁之间的黑屏间隔

constexpr uint32_t BOOT_OUTER_FADE_IN_MS = 850;   // 收尾：外层渐亮
constexpr uint32_t BOOT_OUTER_HOLD_MS = 500;      // 收尾：最亮保持
constexpr uint32_t BOOT_OUTER_FADE_OUT_MS = 1500; // 收尾：缓慢变暗，“心跳落下”

// 根据上面的参数自动算出各阶段总时长。
constexpr uint32_t BOOT_ALTERNATE_GROUP_MS =
    BOOT_FLASH_GAP_MS + BOOT_INNER_FLASH_MS +
    BOOT_FLASH_GAP_MS + BOOT_OUTER_FLASH_MS;
constexpr uint32_t BOOT_ALTERNATE_TOTAL_MS =
    BOOT_ALTERNATE_GROUP_MS * (uint32_t)BOOT_FLASH_GROUPS;
constexpr uint32_t BOOT_TOTAL_MS =
    BOOT_INNER_FADE_IN_MS + BOOT_INNER_HOLD_MS + BOOT_ALTERNATE_TOTAL_MS +
    BOOT_OUTER_FADE_IN_MS + BOOT_OUTER_HOLD_MS + BOOT_OUTER_FADE_OUT_MS;

// ---------------------------------------------------------------------------
// 双向对撞心动（效果 ②）
//
// 本组只播放一次，包含：
//   正向：内层顶部→底部、外层底部→顶部，汇合后全亮闪一下；
//   反向：内层底部→顶部、外层顶部→底部，再次汇合、全亮、回落；
//   结尾：整颗心快速闪 3 下，然后本组结束，自动演示接着进入 ③ FLOW。
// ---------------------------------------------------------------------------

constexpr uint32_t COLLIDE_TRAVEL_MS = 800;  // 两层光流到达汇合点
constexpr uint32_t COLLIDE_FLASH_MS = 180;   // 整颗心高亮爆闪
constexpr uint32_t COLLIDE_DECAY_MS = 220;   // 快速回落
constexpr uint32_t COLLIDE_DARK_MS = 350;    // 下一轮前的短暂熄灭
constexpr uint8_t COLLIDE_FILL_FAR = 55;     // 光流后方远端（起点）亮度
constexpr uint8_t COLLIDE_FILL_NEAR = 145;   // 光流头部附近的已点亮亮度
constexpr uint16_t COLLIDE_HEAD_X256 = 300;  // 高亮头部宽度（约 1.2 颗 LED）
constexpr uint8_t COLLIDE_PEAK = 255;

// 正向 + 反向之后的结尾快闪。
constexpr uint8_t COLLIDE_FINALE_COUNT = 3;      // 快闪次数
constexpr uint32_t COLLIDE_FINALE_ON_MS = 150;   // 每次快闪点亮时长
constexpr uint32_t COLLIDE_FINALE_GAP_MS = 100;  // 快闪之间的熄灭时长

// 单轮（正向或反向）时长；整组 = 正向 + 反向 + 结尾快闪。
constexpr uint32_t COLLIDE_CYCLE_MS =
    COLLIDE_TRAVEL_MS + COLLIDE_FLASH_MS + COLLIDE_DECAY_MS + COLLIDE_DARK_MS;
constexpr uint32_t COLLIDE_FINALE_MS =
    COLLIDE_FINALE_COUNT * (COLLIDE_FINALE_ON_MS + COLLIDE_FINALE_GAP_MS);
constexpr uint32_t COLLIDE_TOTAL_MS =
    2 * COLLIDE_CYCLE_MS + COLLIDE_FINALE_MS;

// ---------------------------------------------------------------------------
// 链条流光：外圈顺时针、内圈逆时针（效果 ③）
// 每隔 FLOW_SPACING 颗点亮一颗，图案每次移动 1 颗，形成间隔点流动。
// LOW/MED 亮度使用慢速档，HIGH 使用快速档。
// ---------------------------------------------------------------------------

constexpr uint32_t FLOW_SLOW_MS_PER_LED = 140;
constexpr uint32_t FLOW_FAST_MS_PER_LED = 45;
constexpr uint8_t FLOW_SPACING = 3;        // 每 3 颗点亮 1 颗（间隔亮）
constexpr uint8_t FLOW_BASE_LEVEL = 0;     // 0 = 默认全关，只显示移动光点
constexpr uint8_t FLOW_DOT_LEVEL = 255;    // 流光点亮度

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
constexpr uint32_t BREATH_OUTER_RISE_MS = 2000;
constexpr uint32_t BREATH_OUTER_HOLD_MS = 2000;
constexpr uint32_t BREATH_OUTER_FALL_MS = 2400;

// 内层：在 3000ms 才开始，保证前面有一段“外亮内灭”。
constexpr uint32_t BREATH_INNER_START_MS = 3000;
constexpr uint32_t BREATH_INNER_RISE_MS = 1600;
constexpr uint32_t BREATH_INNER_HOLD_MS = 200;
constexpr uint32_t BREATH_INNER_FALL_MS = 2400;

constexpr uint32_t BREATH_DARK_MS = 1200;
constexpr uint32_t BREATH_OUTER_END_MS =
    BREATH_OUTER_RISE_MS + BREATH_OUTER_HOLD_MS + BREATH_OUTER_FALL_MS;
constexpr uint32_t BREATH_INNER_END_MS =
    BREATH_INNER_START_MS + BREATH_INNER_RISE_MS + BREATH_INNER_HOLD_MS +
    BREATH_INNER_FALL_MS;
constexpr uint32_t BREATH_PERIOD_MS =
    (BREATH_OUTER_END_MS > BREATH_INNER_END_MS ? BREATH_OUTER_END_MS
                                               : BREATH_INNER_END_MS) +
    BREATH_DARK_MS;
constexpr uint8_t BREATH_OUTER_PEAK = 255;
constexpr uint8_t BREATH_INNER_PEAK = 235;

// 自动演示中 ④ 连续播放的呼吸周期数（原有 1 次 + 追加 3 次）。
constexpr uint32_t BREATH_DEMO_CYCLES = 4;

// ---------------------------------------------------------------------------
// 心跳声音柱（效果 ⑤）
//
// 内心左右两路从底部向上填充，外心左右两路从顶部向下填充；
// 柱高由心跳双脉冲驱动，用整颗 LED 的亮灭分段表现，不靠常亮底光。
// 顶部灯珠略暗、底部略亮，形成垂直层次。
// LOW/MED 亮度使用慢心跳，HIGH 使用快心跳。
// ---------------------------------------------------------------------------

constexpr uint32_t HEART_SLOW_PERIOD_MS = 1750;
constexpr uint32_t HEART_SLOW_SECOND_MS = 340;  // 第二次搏动的偏移
constexpr uint32_t HEART_SLOW_RISE_MS = 45;
constexpr uint32_t HEART_SLOW_HOLD_MS = 75;
constexpr uint32_t HEART_SLOW_FALL_MS = 140;

constexpr uint32_t HEART_FAST_PERIOD_MS = 980;
constexpr uint32_t HEART_FAST_SECOND_MS = 200;
constexpr uint32_t HEART_FAST_RISE_MS = 28;
constexpr uint32_t HEART_FAST_HOLD_MS = 50;
constexpr uint32_t HEART_FAST_FALL_MS = 85;

// 声音柱的垂直亮度：顶部暗一点，底部亮一点。
constexpr uint8_t HEART_TOP_LEVEL = 175;
constexpr uint8_t HEART_BOTTOM_LEVEL = 255;

// ---------------------------------------------------------------------------
// 逐链点亮成型：沿链条逐颗点亮（效果 ⑥）
// ---------------------------------------------------------------------------

constexpr uint32_t BUILD_STEP_MS = 70;       // 每颗 LED 的间隔
constexpr uint32_t BUILD_LAYER_GAP_MS = 200; // 内外层之间的停顿
constexpr uint32_t BUILD_HOLD_MS = 600;      // 全亮保持
constexpr uint32_t BUILD_FADE_OUT_MS = 800;  // 最后淡出，交给呼吸

constexpr uint32_t BUILD_INNER_MS = BUILD_STEP_MS * (uint32_t)INNER_COUNT;
constexpr uint32_t BUILD_OUTER_MS = BUILD_STEP_MS * (uint32_t)OUTER_COUNT;
constexpr uint32_t BUILD_TOTAL_MS =
    BUILD_INNER_MS + BUILD_LAYER_GAP_MS + BUILD_OUTER_MS +
    BUILD_HOLD_MS + BUILD_FADE_OUT_MS;

// ---------------------------------------------------------------------------
// 自动演示
//
// 不按键时，①..⑥ 按顺序循环 DEMO_PASSES 次，然后停在 ④ 呼吸嵌套。
// 演示中短按跳到下一组，自动播放继续；停在 ④ 后短按会从 ① 重新开始，
// 并把已完成的轮数清零。
//
// 下面是各组在自动演示中的停留时长；BOOT 和 BUILD 与动画本身等长。
// ---------------------------------------------------------------------------

constexpr uint8_t DEMO_PASSES = 3;

constexpr uint32_t DEMO_BOOT_MS = BOOT_TOTAL_MS;
constexpr uint32_t DEMO_COLLISION_MS = COLLIDE_TOTAL_MS;  // 正反向 + 快闪 3 下，然后进入 ③
constexpr uint32_t DEMO_FLOW_MS = 4000;
constexpr uint32_t DEMO_BREATH_MS = BREATH_DEMO_CYCLES * BREATH_PERIOD_MS;  // 连续 4 个呼吸周期
constexpr uint32_t DEMO_HEARTBEAT_MS = 2 * HEART_SLOW_PERIOD_MS;
constexpr uint32_t DEMO_BUILD_MS = BUILD_TOTAL_MS;

}  // namespace config
}  // namespace heart
