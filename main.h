
#ifndef __MAIN_H
#define __MAIN_H

#ifdef __cplusplus
extern "C" {
#endif

#include "stm32f1xx_hal.h"

/* 外圈 LED：PA8 / TIM1_CH1 */
#define OUTER_LED_GPIO_PORT GPIOA
#define OUTER_LED_GPIO_PIN  GPIO_PIN_8

/* 内圈 LED：PA7 / TIM3_CH2 */
#define INNER_LED_GPIO_PORT GPIOA
#define INNER_LED_GPIO_PIN  GPIO_PIN_7

/* 模式切换按键：PA0，按下接地 */
#define MODE_BUTTON_GPIO_PORT GPIOA
#define MODE_BUTTON_GPIO_PIN  GPIO_PIN_0

void SystemClock_Config(void);
void Error_Handler(void);

#ifdef __cplusplus
}
#endif

#endif /* __MAIN_H */
