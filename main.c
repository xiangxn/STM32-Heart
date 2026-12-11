
#include "main.h"
#include "led.h"
#include "effect.h"

/* 定时器句柄 */
TIM_HandleTypeDef htim1;
TIM_HandleTypeDef htim3;

/* 函数声明 */
static void MX_GPIO_Init(void);
static void MX_TIM1_Init(void);
static void MX_TIM3_Init(void);

/* 按键消抖 */
static uint32_t lastButtonTick = 0;
static GPIO_PinState lastButtonState = GPIO_PIN_SET;

int main(void)
{
    HAL_Init();

    SystemClock_Config();

    MX_GPIO_Init();
    MX_TIM1_Init();
    MX_TIM3_Init();

    /* 初始化灯光控制 */
    LED_Init();
    Effect_Init();

    /* 启动外圈 PWM */
    HAL_TIM_PWM_Start(&htim1, TIM_CHANNEL_1);

    /* 启动内圈 PWM */
    HAL_TIM_PWM_Start(&htim3, TIM_CHANNEL_2);

    while (1)
    {
        /* 检测模式切换按键 */
        GPIO_PinState buttonState =
            HAL_GPIO_ReadPin(MODE_BUTTON_GPIO_PORT,
                             MODE_BUTTON_GPIO_PIN);

        if (lastButtonState == GPIO_PIN_SET &&
            buttonState == GPIO_PIN_RESET)
        {
            uint32_t now = HAL_GetTick();

            if (now - lastButtonTick > 200)
            {
                lastButtonTick = now;
                Effect_Next();
            }
        }

        lastButtonState = buttonState;

        /* 更新灯光效果 */
        Effect_Update();

        HAL_Delay(10);
    }
}

/* 系统时钟：外部 8MHz，PLL x9，系统时钟 72MHz */
void SystemClock_Config(void)
{
    RCC_OscInitTypeDef RCC_OscInitStruct = {0};
    RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};

    RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSE;
    RCC_OscInitStruct.HSEState = RCC_HSE_ON;
    RCC_OscInitStruct.HSEPredivValue = RCC_HSE_PREDIV_DIV1;
    RCC_OscInitStruct.HSIState = RCC_HSI_ON;

    RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;
    RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_HSE;
    RCC_OscInitStruct.PLL.PLLMUL = RCC_PLL_MUL9;

    if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)
    {
        Error_Handler();
    }

    RCC_ClkInitStruct.ClockType =
        RCC_CLOCKTYPE_HCLK |
        RCC_CLOCKTYPE_SYSCLK |
        RCC_CLOCKTYPE_PCLK1 |
        RCC_CLOCKTYPE_PCLK2;

    RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
    RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
    RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV2;
    RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;

    if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct,
                            FLASH_LATENCY_2) != HAL_OK)
    {
        Error_Handler();
    }
}

/* GPIO 初始化 */
static void MX_GPIO_Init(void)
{
    GPIO_InitTypeDef GPIO_InitStruct = {0};

    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();

    /* PA0：按键输入，内部上拉 */
    GPIO_InitStruct.Pin = MODE_BUTTON_GPIO_PIN;
    GPIO_InitStruct.Mode = GPIO_MODE_INPUT;
    GPIO_InitStruct.Pull = GPIO_PULLUP;
    HAL_GPIO_Init(MODE_BUTTON_GPIO_PORT, &GPIO_InitStruct);

    /* PA8：TIM1_CH1 复用推挽输出 */
    GPIO_InitStruct.Pin = OUTER_LED_GPIO_PIN;
    GPIO_InitStruct.Mode = GPIO_MODE_AF_PP;
    GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(OUTER_LED_GPIO_PORT, &GPIO_InitStruct);

    /* PA7：TIM3_CH2 复用推挽输出 */
    GPIO_InitStruct.Pin = INNER_LED_GPIO_PIN;
    GPIO_InitStruct.Mode = GPIO_MODE_AF_PP;
    GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(INNER_LED_GPIO_PORT, &GPIO_InitStruct);
}

/* TIM1：外圈 LED PWM，1kHz */
static void MX_TIM1_Init(void)
{
    TIM_OC_InitTypeDef sConfigOC = {0};

    htim1.Instance = TIM1;
    htim1.Init.Prescaler = 71;
    htim1.Init.CounterMode = TIM_COUNTERMODE_UP;
    htim1.Init.Period = 999;
    htim1.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
    htim1.Init.RepetitionCounter = 0;
    htim1.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_DISABLE;

    if (HAL_TIM_PWM_Init(&htim1) != HAL_OK)
    {
        Error_Handler();
    }

    sConfigOC.OCMode = TIM_OCMODE_PWM1;
    sConfigOC.Pulse = 0;
    sConfigOC.OCPolarity = TIM_OCPOLARITY_HIGH;
    sConfigOC.OCFastMode = TIM_OCFAST_DISABLE;

    if (HAL_TIM_PWM_ConfigChannel(&htim1, &sConfigOC,
                                  TIM_CHANNEL_1) != HAL_OK)
    {
        Error_Handler();
    }
}

/* TIM3：内圈 LED PWM，1kHz */
static void MX_TIM3_Init(void)
{
    TIM_OC_InitTypeDef sConfigOC = {0};

    htim3.Instance = TIM3;
    htim3.Init.Prescaler = 71;
    htim3.Init.CounterMode = TIM_COUNTERMODE_UP;
    htim3.Init.Period = 999;
    htim3.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
    htim3.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_DISABLE;

    if (HAL_TIM_PWM_Init(&htim3) != HAL_OK)
    {
        Error_Handler();
    }

    sConfigOC.OCMode = TIM_OCMODE_PWM1;
    sConfigOC.Pulse = 0;
    sConfigOC.OCPolarity = TIM_OCPOLARITY_HIGH;
    sConfigOC.OCFastMode = TIM_OCFAST_DISABLE;

    if (HAL_TIM_PWM_ConfigChannel(&htim3, &sConfigOC,
                                  TIM_CHANNEL_2) != HAL_OK)
    {
        Error_Handler();
    }
}

/* 错误处理 */
void Error_Handler(void)
{
    __disable_irq();

    while (1)
    {
    }
}
