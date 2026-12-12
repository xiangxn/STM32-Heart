/*
 * STM32F103C8T6 Heart Light - Wokwi simulation V1.3
 *
 * 8 x 7 multiplexed matrix, 52 red LEDs arranged as a double heart
 * (32 LEDs on the outer ring, 20 on the inner ring; 4 unused positions).
 * 12 selectable effects (see 效果.md).
 *
 * Wokwi / real hardware:
 *   - Blue Pill STM32F103C8T6
 *   - Two cascaded 74HC595 shift registers
 *   - 7 x 1k column resistors
 *   - 52 red LEDs
 *   - Push button on PA0 for effect selection
 *
 * Low-current direct drive (no ULN2803A / BC327 / BC337):
 *   column register Q0..Q6 -> 1k -> LED column cathodes (sink, ACTIVE LOW)
 *   row register Q0..Q7    -> LED row anodes           (source, ACTIVE HIGH)
 *
 * Real board: 3xAAA 4.5V supplies the 595s and LEDs via +BAT; the Blue Pill
 * is powered from a 3.3V LDO (MCP1700). 74HC595 VIH at 4.5V is about 3.15V,
 * so the 3.3V MCU logic is just enough.
 *
 * Wokwi note: the Wokwi 74HC595 model may not accept 3.3V inputs with VCC at
 * 4.5V. In the Wokwi diagram the 595 VCC/MR are therefore tied to the board
 * 3.3V rail; the real board keeps them on +BAT 4.5V.
 *
 * Wokwi wiring:
 *   PA5 -> both SRCLK (SHCP)
 *   PA7 -> column register SER
 *   PB0 -> both RCLK (STCP, latch)
 *   column register Q7S -> row register SER
 *   column register Q0..Q6 -> 1k -> LED column cathodes
 *   row register Q0..Q7 -> LED row anodes
 *   PA0 -> push button -> GND (internal pull-up, falling-edge interrupt,
 *          200 ms lockout)
 *
 * Scan timing:
 *   8 rows x 16 PWM phases x 31/32 us = 4000 us/frame = 250 Hz.
 */

#include <Arduino.h>
#include <string.h>

static constexpr uint8_t PIN_DATA   = PA7;
static constexpr uint8_t PIN_CLOCK  = PA5;
static constexpr uint8_t PIN_LATCH  = PB0;
static constexpr uint8_t PIN_BUTTON = PA0;

static constexpr uint8_t ROWS = 8;
static constexpr uint8_t COLS = 7;
static constexpr uint8_t PWM_LEVELS = 16;

// 1 = direct 595 drive: column cathodes sink into the column 595 (active LOW).
// 0 = only for an inverting column driver; not used in this low-current design.
static constexpr uint8_t COL_ACTIVE_LOW = 1;

// 1 = LED exists, 0 = empty matrix position. Total = 52.
static const uint8_t heartMask[ROWS][COLS] = {
  {1, 1, 1, 0, 1, 1, 1},
  {1, 1, 1, 1, 1, 1, 1},
  {1, 1, 1, 1, 1, 1, 1},
  {1, 1, 1, 1, 1, 1, 1},
  {1, 1, 1, 1, 1, 1, 1},
  {1, 1, 1, 1, 1, 1, 1},
  {1, 1, 1, 1, 1, 1, 1},
  {0, 0, 1, 1, 1, 1, 0},
};

/*
 * Physical ring order, matching the heart-shaped LED layout in diagram.json.
 * Each entry is a linear cell index: row * COLS + column.
 *
 * The layout script assigns the 32 outer-heart LEDs (sorted by row/column)
 * to the outer curve in equal-arc order, starting at the top dimple and
 * running clockwise. The 20 inner-heart LEDs form the inner ring the same way.
 */
static const uint8_t RING_OUTER[32] = {
   0,  1,  2,  4,  5,  6,   // row 0
   7,  8,  9, 10, 11, 12, 13, // row 1
  14, 15, 19, 20,           // row 2
  21, 22, 26, 27,           // row 3
  28, 29, 34,               // row 4
  35, 41,                   // row 5
  42, 48,                   // row 6
  51, 52, 53, 54,           // row 7
};

static const uint8_t RING_INNER[20] = {
  16, 17, 18,               // row 2
  23, 24, 25,               // row 3
  30, 31, 32, 33,           // row 4
  36, 37, 38, 39, 40,       // row 5
  43, 44, 45, 46, 47,       // row 6
};

enum EffectMode : uint8_t {
  EFFECT_SOLID = 0,       // 1. all LEDs on
  EFFECT_BREATH_SYNC,     // 2. both rings breathe together
  EFFECT_BREATH_ALT,      // 3. outer / inner breathe in opposite phase
  EFFECT_HEARTBEAT,       // 4. double-flash heartbeat
  EFFECT_OUTER_CHASE,     // 5. outer ring chase
  EFFECT_INNER_CHASE,     // 6. inner ring chase
  EFFECT_BOTH_SAME,       // 7. both rings chase in the same direction
  EFFECT_BOTH_OPPOSITE,   // 8. both rings chase in opposite directions
  EFFECT_CHASE_BAND,      // 9. wide chasing light bands on both rings
  EFFECT_CHASE_FADE,      // 10. chase with smooth fade-in / fade-out
  EFFECT_OUTER_LIT_INNER_CHASE,  // 11. outer ring lit, inner ring chases
  EFFECT_RANDOM_BREATH,   // 12. random flicker + breathing
  EFFECT_MODE_COUNT
};

static const char *const MODE_NAMES[EFFECT_MODE_COUNT] = {
  "SOLID",
  "BREATH SYNC",
  "BREATH ALTERNATE",
  "HEARTBEAT",
  "OUTER CHASE",
  "INNER CHASE",
  "BOTH CHASE SAME",
  "BOTH CHASE OPPOSITE",
  "CHASE BAND",
  "CHASE FADE",
  "OUTER LIT + INNER CHASE",
  "RANDOM BREATH",
};

static uint8_t levels[ROWS][COLS];
static uint8_t randLevels[ROWS][COLS];
static uint32_t rngState = 0x1D872B41u;
static uint8_t currentMode = EFFECT_SOLID;
static uint32_t frameCounter = 0;
static uint32_t modeStartFrame = 0;
static volatile uint8_t buttonFlag = 0;
static uint32_t lastButtonFrame = 0;

static constexpr uint8_t CHASE_TAIL = 5;
static constexpr uint16_t CHASE_STEP_FRAMES = 5;  // 20 ms per LED
static constexpr uint32_t BREATH_PERIOD_FRAMES = 500;  // 2 s
static constexpr uint8_t BAND_LEN_OUTER = 10;
static constexpr uint8_t BAND_PLATEAU_OUTER = 4;
static constexpr uint8_t BAND_LEN_INNER = 7;
static constexpr uint8_t BAND_PLATEAU_INNER = 3;
static constexpr uint8_t FADE_WINDOW_OUTER = 8;
static constexpr uint8_t FADE_WINDOW_INNER = 6;
static constexpr uint16_t RANDOM_REFRESH_FRAMES = 20;  // 80 ms

// Bit-banged 74HC595 write: MSB first, row byte then column byte.
// (No SPI library dependency, so the same sketch compiles on Wokwi and
// PlatformIO's STM32 core.)
static inline void write595(uint8_t rowBits, uint8_t colBits) {
  digitalWrite(PIN_LATCH, LOW);
  for (int8_t i = 7; i >= 0; --i) {
    digitalWrite(PIN_DATA, (rowBits >> i) & 1u);
    digitalWrite(PIN_CLOCK, HIGH);
    digitalWrite(PIN_CLOCK, LOW);
  }
  for (int8_t i = 7; i >= 0; --i) {
    digitalWrite(PIN_DATA, (colBits >> i) & 1u);
    digitalWrite(PIN_CLOCK, HIGH);
    digitalWrite(PIN_CLOCK, LOW);
  }
  digitalWrite(PIN_LATCH, HIGH);
}

static uint8_t triangleLevel(uint32_t t, uint32_t period) {
  uint32_t p = t % period;
  uint32_t half = period / 2;
  if (p < half) {
    return (uint8_t)((p * 15u) / half);
  }
  return (uint8_t)(((period - p) * 15u) / half);
}

// Perceptual breathing curve. A linear PWM triangle looks almost constantly
// bright to the eye; squaring the duty cycle keeps the dim phase longer and
// makes the pulse clearly visible (also on Wokwi's gamma-corrected LEDs).
static uint8_t breatheLevel(uint32_t t, uint32_t period) {
  uint8_t b = triangleLevel(t, period);
  return (uint8_t)((uint16_t)b * b / 15u);
}

static uint8_t heartbeatLevel(uint32_t t) {
  uint32_t p = t % 450;  // 450 frames = 1.8 s
  if (p < 25) {
    return 15;
  }
  if (p < 55) {
    return (uint8_t)(15u - (p - 25u) * 15u / 30u);
  }
  if (p >= 65 && p < 85) {
    return 13;
  }
  if (p >= 85 && p < 125) {
    return (uint8_t)(13u - (p - 85u) * 13u / 40u);
  }
  return 0;
}

static void chase(const uint8_t *ring, uint8_t count, uint16_t head,
                  uint8_t peak) {
  for (uint8_t i = 0; i < count; ++i) {
    uint16_t d = (head + count - i) % count;
    if (d >= CHASE_TAIL) {
      continue;
    }
    uint8_t level = (uint8_t)(peak * (CHASE_TAIL - d) / CHASE_TAIL);
    uint8_t cell = ring[i];
    uint8_t row = cell / COLS;
    uint8_t col = cell % COLS;
    if (level > levels[row][col]) {
      levels[row][col] = level;
    }
  }
}

// 9. Wide chasing band with a flat top: bandLen LEDs total, plateau of
// `plateau` LEDs at full brightness, the rest fading out.
static void chaseBand(const uint8_t *ring, uint8_t count, uint16_t head,
                      uint8_t bandLen, uint8_t plateau, uint8_t peak) {
  for (uint8_t i = 0; i < count; ++i) {
    uint16_t d = (head + count - i) % count;
    if (d >= bandLen) {
      continue;
    }
    uint8_t level =
        (d < plateau)
            ? peak
            : (uint8_t)((uint16_t)peak * (bandLen - d) / (bandLen - plateau));
    uint8_t cell = ring[i];
    uint8_t row = cell / COLS;
    uint8_t col = cell % COLS;
    if (level > levels[row][col]) {
      levels[row][col] = level;
    }
  }
}

// Sub-LED ring position in 1/256 LED units (avoids overflow on long runs).
static uint16_t ringPos(uint32_t t, uint8_t count) {
  uint32_t step = t / CHASE_STEP_FRAMES;
  uint16_t frac =
      (uint16_t)(((t % CHASE_STEP_FRAMES) * 256u) / CHASE_STEP_FRAMES);
  uint16_t span = (uint16_t)count * 256u;
  return (uint16_t)(((step % count) * 256u + frac) % span);
}

// 10. Symmetric travelling bump: each LED fades in, peaks, then fades out.
static void fadeBump(const uint8_t *ring, uint8_t count, uint16_t pos,
                     uint8_t window, uint8_t peak) {
  const uint16_t span = (uint16_t)count * 256u;
  const uint16_t half = span / 2;
  const uint16_t win = (uint16_t)window * 256u;
  for (uint8_t i = 0; i < count; ++i) {
    int32_t d = (int32_t)((uint16_t)i * 256u) - (int32_t)pos;
    if (d > (int32_t)half) {
      d -= (int32_t)span;
    } else if (d < -(int32_t)half) {
      d += (int32_t)span;
    }
    uint16_t ad = (uint16_t)(d < 0 ? -d : d);
    if (ad >= win) {
      continue;
    }
    uint8_t level = (uint8_t)((uint32_t)peak * (win - ad) / win);
    uint8_t cell = ring[i];
    uint8_t row = cell / COLS;
    uint8_t col = cell % COLS;
    if (level > levels[row][col]) {
      levels[row][col] = level;
    }
  }
}

static uint8_t nextRandom(void) {
  rngState ^= rngState << 13;
  rngState ^= rngState >> 17;
  rngState ^= rngState << 5;
  return (uint8_t)(rngState >> 24);
}

static void refreshRandom(void) {
  for (uint8_t r = 0; r < ROWS; ++r) {
    for (uint8_t c = 0; c < COLS; ++c) {
      if (!heartMask[r][c]) {
        randLevels[r][c] = 0;
        continue;
      }
      uint8_t v = nextRandom() & 0x0F;
      randLevels[r][c] = (uint8_t)((uint16_t)v * v / 15u);
    }
  }
}

static void fillMask(uint8_t level) {
  for (uint8_t r = 0; r < ROWS; ++r) {
    for (uint8_t c = 0; c < COLS; ++c) {
      if (heartMask[r][c]) {
        levels[r][c] = level;
      }
    }
  }
}

static void updateLevels(void) {
  uint32_t t = frameCounter - modeStartFrame;
  memset(levels, 0, sizeof(levels));

  switch (currentMode) {
    case EFFECT_SOLID:
      fillMask(15);
      break;

    case EFFECT_BREATH_SYNC: {
      uint8_t b = breatheLevel(t, BREATH_PERIOD_FRAMES);
      fillMask(b);
      break;
    }

    case EFFECT_BREATH_ALT: {
      uint8_t outer = breatheLevel(t, BREATH_PERIOD_FRAMES);
      uint8_t inner = breatheLevel(t + BREATH_PERIOD_FRAMES / 2,
                                   BREATH_PERIOD_FRAMES);
      for (uint8_t i = 0; i < 32; ++i) {
        uint8_t cell = RING_OUTER[i];
        levels[cell / COLS][cell % COLS] = outer;
      }
      for (uint8_t i = 0; i < 20; ++i) {
        uint8_t cell = RING_INNER[i];
        levels[cell / COLS][cell % COLS] = inner;
      }
      break;
    }

    case EFFECT_HEARTBEAT: {
      uint8_t b = heartbeatLevel(t);
      fillMask(b);
      break;
    }

    case EFFECT_OUTER_CHASE: {
      uint16_t head = (t / CHASE_STEP_FRAMES) % 32;
      chase(RING_OUTER, 32, head, 15);
      break;
    }

    case EFFECT_INNER_CHASE: {
      uint16_t head = (t / CHASE_STEP_FRAMES) % 20;
      chase(RING_INNER, 20, head, 15);
      break;
    }

    case EFFECT_BOTH_SAME: {
      uint16_t phase = t / CHASE_STEP_FRAMES;
      chase(RING_OUTER, 32, phase % 32, 15);
      chase(RING_INNER, 20, phase % 20, 15);
      break;
    }

    case EFFECT_BOTH_OPPOSITE: {
      uint16_t phase = t / CHASE_STEP_FRAMES;
      chase(RING_OUTER, 32, phase % 32, 15);
      chase(RING_INNER, 20, (20 - 1) - (phase % 20), 15);
      break;
    }

    case EFFECT_CHASE_BAND: {
      uint16_t phase = t / CHASE_STEP_FRAMES;
      chaseBand(RING_OUTER, 32, phase % 32, BAND_LEN_OUTER,
                BAND_PLATEAU_OUTER, 15);
      chaseBand(RING_INNER, 20, phase % 20, BAND_LEN_INNER,
                BAND_PLATEAU_INNER, 15);
      break;
    }

    case EFFECT_CHASE_FADE: {
      uint16_t pOuter = ringPos(t, 32);
      uint16_t spanInner = (uint16_t)20u * 256u;
      uint16_t pInner = (uint16_t)((spanInner - ringPos(t, 20)) % spanInner);
      fadeBump(RING_OUTER, 32, pOuter, FADE_WINDOW_OUTER, 15);
      fadeBump(RING_INNER, 20, pInner, FADE_WINDOW_INNER, 15);
      break;
    }

    case EFFECT_OUTER_LIT_INNER_CHASE: {
      for (uint8_t i = 0; i < 32; ++i) {
        uint8_t cell = RING_OUTER[i];
        levels[cell / COLS][cell % COLS] = 10;
      }
      uint16_t head = (t / CHASE_STEP_FRAMES) % 20;
      chase(RING_INNER, 20, head, 15);
      break;
    }

    case EFFECT_RANDOM_BREATH: {
      uint8_t breath = breatheLevel(t, BREATH_PERIOD_FRAMES);
      if ((t % RANDOM_REFRESH_FRAMES) == 0) {
        refreshRandom();
      }
      for (uint8_t r = 0; r < ROWS; ++r) {
        for (uint8_t c = 0; c < COLS; ++c) {
          if (heartMask[r][c]) {
            levels[r][c] =
                (uint8_t)((uint16_t)randLevels[r][c] * breath / 15u);
          }
        }
      }
      break;
    }

    default:
      break;
  }
}

static void nextMode(void) {
  currentMode = (uint8_t)((currentMode + 1u) % EFFECT_MODE_COUNT);
  modeStartFrame = frameCounter;
  Serial.print("Mode: ");
  Serial.println(MODE_NAMES[currentMode]);
}

static void onButtonFalling(void) {
  buttonFlag = 1;
}

static void pollButton(void) {
  if (!buttonFlag) {
    return;
  }
  buttonFlag = 0;
  // 50 frames = 200 ms lockout, also debounces the mechanical button.
  if ((uint32_t)(frameCounter - lastButtonFrame) < 50) {
    return;
  }
  lastButtonFrame = frameCounter;
  nextMode();
}

static void renderOneSlot(uint8_t row, uint8_t phase) {
  uint8_t rowBits = 0;
  uint8_t colBits = COL_ACTIVE_LOW ? 0xFF : 0x00;

  for (uint8_t c = 0; c < COLS; ++c) {
    if (!heartMask[row][c]) {
      continue;
    }
    if (levels[row][c] > phase) {
      rowBits |= (uint8_t)(1u << row);
      if (COL_ACTIVE_LOW) {
        colBits &= (uint8_t)~(1u << c);
      } else {
        colBits |= (uint8_t)(1u << c);
      }
    }
  }

  if (COL_ACTIVE_LOW) {
    colBits |= 0x80;  // Q7 of the column register is unused; keep it off.
  }

  write595(rowBits, colBits);
}

void setup(void) {
  pinMode(PIN_DATA, OUTPUT);
  pinMode(PIN_CLOCK, OUTPUT);
  pinMode(PIN_LATCH, OUTPUT);
  digitalWrite(PIN_DATA, LOW);
  digitalWrite(PIN_CLOCK, LOW);
  digitalWrite(PIN_LATCH, HIGH);

  pinMode(PIN_BUTTON, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(PIN_BUTTON), onButtonFalling,
                  FALLING);

  currentMode = EFFECT_SOLID;
  modeStartFrame = frameCounter;
  updateLevels();

  write595(0x00, COL_ACTIVE_LOW ? 0xFF : 0x00);

  Serial.begin(115200);
  Serial.println("STM32 Heart Light Wokwi V1.3");
  Serial.println("52 red LEDs: 32 outer + 20 inner, 8x7 matrix.");
  Serial.println("12 effects. PA0 button cycles; first mode: SOLID.");
}

void loop(void) {
  pollButton();
  updateLevels();

  // 8 rows x 16 PWM phases. Average frame time is exactly 4000 us.
  uint32_t deadline = micros();
  uint8_t frac = 0;

  for (uint8_t slot = 0; slot < ROWS * PWM_LEVELS; ++slot) {
    uint8_t row = slot / PWM_LEVELS;
    uint8_t phase = slot % PWM_LEVELS;

    renderOneSlot(row, phase);

    deadline += 31;
    frac += 25;  // Add 0.25 us per slot
    if (frac >= 100) {
      ++deadline;
      frac -= 100;
    }

    while ((int32_t)(micros() - deadline) < 0) {
      // Wait for the next 31/32 us sub-slot.
    }
  }

  ++frameCounter;
}
