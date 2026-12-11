
#include "effect.h"
#include "led.h"
#include <math.h>

/* 当前灯光模式 */
static EffectMode currentMode = EFFECT_SYNC_BREATHING;

/* 动画计时 */
static uint32_t effectStartTick = 0;

/* 呼吸周期：毫秒 */
#define BREATH_PERIOD       5000U

/* 心跳周期：毫秒 */
#define HEARTBEAT_PERIOD    1800U

/* 限制亮度范围 */
static uint16_t ClampBrightness(uint32_t value)
{
    if (value > 1000U)
    {
        return 1000U;
    }

    return (uint16_t)value;
}

/* 三角波呼吸效果 */
static uint16_t BreathingValue1(uint32_t elapsed,
                               uint32_t period)
{
    uint32_t position = elapsed % period;
    uint32_t halfPeriod = period / 2U;

    if (position < halfPeriod)
    {
        return ClampBrightness(position * 1000U / halfPeriod);
    }
    else
    {
        return ClampBrightness(
            (period - position) * 1000U / halfPeriod
        );
    }
}

/* 正弦曲线呼吸效果 */
static uint16_t BreathingValue(uint32_t elapsed,
                               uint32_t period)
{
    float pi = 3.14159265f;

    float phase = (float)(elapsed % period)
                / (float)period;

    float brightness =
        (1.0f - cosf(2.0f * pi * phase)) * 0.5f;

    return (uint16_t)(brightness * 1000.0f);
}

/* 心跳双闪亮度曲线 */
static uint16_t HeartbeatValue(uint32_t elapsed)
{
    uint32_t position = elapsed % HEARTBEAT_PERIOD;

    /* 第一次亮起 */
    if (position < 100U)
    {
        return 1000U;
    }

    /* 第一次快速衰减 */
    if (position < 220U)
    {
        return (uint16_t)(
            1000U - (position - 100U) * 1000U / 120U
        );
    }

    /* 第二次亮起 */
    if (position >= 260U && position < 340U)
    {
        return 850U;
    }

    /* 第二次快速衰减 */
    if (position >= 340U && position < 500U)
    {
        return (uint16_t)(
            850U - (position - 340U) * 850U / 160U
        );
    }

    return 0U;
}

/* 初始化 */
void Effect_Init(void)
{
    currentMode = EFFECT_SYNC_BREATHING;
    effectStartTick = HAL_GetTick();

    LED_SetBoth(0U, 0U);
}

/* 切换模式 */
void Effect_Next(void)
{
    currentMode++;

    if (currentMode >= EFFECT_MODE_COUNT)
    {
        currentMode = EFFECT_SYNC_BREATHING;
    }

    effectStartTick = HAL_GetTick();

    if (currentMode == EFFECT_ALWAYS_ON)
    {
        LED_SetBoth(1000U, 1000U);
    }
    else
    {
        LED_SetBoth(0U, 0U);
    }
}

/* 获取当前模式 */
EffectMode Effect_GetMode(void)
{
    return currentMode;
}

/* 更新灯光效果 */
void Effect_Update(void)
{
    uint32_t elapsed = HAL_GetTick() - effectStartTick;

    uint16_t outer = 0U;
    uint16_t inner = 0U;

    switch (currentMode)
    {
        /* 模式一：同步呼吸 */
        case EFFECT_SYNC_BREATHING:
        {
            uint16_t brightness =
                BreathingValue(elapsed, BREATH_PERIOD);

            outer = brightness;
            inner = brightness;
            break;
        }

        /* 模式二：交替呼吸 */
        case EFFECT_ALTERNATE_BREATHING:
        {
            outer = BreathingValue(elapsed, BREATH_PERIOD);

            inner = BreathingValue(
                elapsed + BREATH_PERIOD / 2U,
                BREATH_PERIOD
            );

            break;
        }

        /* 模式三：心跳双闪 */
        case EFFECT_HEARTBEAT:
        {
            uint16_t brightness = HeartbeatValue(elapsed);

            outer = brightness;
            inner = brightness;
            break;
        }

        /* 模式四：常亮 */
        case EFFECT_ALWAYS_ON:
        {
            outer = 1000U;
            inner = 1000U;
            break;
        }

        default:
        {
            outer = 0U;
            inner = 0U;
            break;
        }
    }

    LED_SetBoth(outer, inner);
}
