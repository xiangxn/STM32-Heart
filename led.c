
#include "led.h"

/* main.c 中定义的定时器句柄 */
extern TIM_HandleTypeDef htim1;
extern TIM_HandleTypeDef htim3;

/* 初始化 LED */
void LED_Init(void)
{
    LED_SetBoth(0, 0);
}

/* 设置外圈亮度：0～1000 */
void LED_SetOuter(uint16_t brightness)
{
    if (brightness > 1000)
    {
        brightness = 1000;
    }

    __HAL_TIM_SET_COMPARE(&htim1,
                          TIM_CHANNEL_1,
                          brightness);
}

/* 设置内圈亮度：0～1000 */
void LED_SetInner(uint16_t brightness)
{
    if (brightness > 1000)
    {
        brightness = 1000;
    }

    __HAL_TIM_SET_COMPARE(&htim3,
                          TIM_CHANNEL_2,
                          brightness);
}

/* 同时设置两组灯光亮度 */
void LED_SetBoth(uint16_t outer, uint16_t inner)
{
    LED_SetOuter(outer);
    LED_SetInner(inner);
}
