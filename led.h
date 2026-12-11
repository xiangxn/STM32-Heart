
#ifndef __LED_H
#define __LED_H

#include "main.h"

/* LED 控制初始化 */
void LED_Init(void);

/* 设置外圈亮度：0～1000 */
void LED_SetOuter(uint16_t brightness);

/* 设置内圈亮度：0～1000 */
void LED_SetInner(uint16_t brightness);

/* 同时设置两组灯光亮度 */
void LED_SetBoth(uint16_t outer, uint16_t inner);

#endif /* __LED_H */
