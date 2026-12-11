
#ifndef __EFFECT_H
#define __EFFECT_H

#include "main.h"

/* 灯光模式 */
typedef enum
{
    EFFECT_SYNC_BREATHING = 0,
    EFFECT_ALTERNATE_BREATHING,
    EFFECT_HEARTBEAT,
    EFFECT_ALWAYS_ON,
    EFFECT_MODE_COUNT
} EffectMode;

/* 初始化灯光效果 */
void Effect_Init(void);

/* 切换到下一个效果 */
void Effect_Next(void);

/* 更新当前灯光效果 */
void Effect_Update(void);

/* 获取当前效果模式 */
EffectMode Effect_GetMode(void);

#endif /* __EFFECT_H */
