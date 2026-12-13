/*
 * STM32F103C8T6 Heart Light - IS31FL3731 V3
 *
 * 52 red LEDs in an 8x7 double-heart, driven by an IS31FL3731
 * 9-pin charlieplex matrix (Matrix A only). No series resistors.
 *
 * Hardware (see design_is31fl3731.md / schematic_is31fl3731.svg):
 *   - 3xAAA 4.5V -> U2 IS31FL3731 VCC (LED supply) and MCP1700.
 *   - MCP1700 -> 3.3V -> Blue Pill 3V3.
 *   - I2C1: PB6 = SCL, PB7 = SDA, address 0x74 (AD = GND).
 *   - PB5 = SHDN (high = enabled), PA0 = mode button to GND.
 *   - CA1..CA8 -> LED array; CA9 and CB1..CB9 unused.
 *
 * LED mapping (datasheet Figure 8):
 *   Cx-y: cathode on CAx, anode on the y-th other CA pin (ascending).
 *   Heart position (r=1..8, c=1..7) -> LED index (c-1) + 16*(r-1).
 *   PWM register address = 0x24 + LED index (frame 0).
 *
 * Wokwi: a custom-chip model in chips/is31fl3731.chip.c emulates the
 * IS31FL3731 register map and charlieplex scan; the real board uses the
 * actual chip. The firmware below is identical for both.
 */

#include <Arduino.h>
#include <Wire.h>
#include <string.h>

static constexpr uint8_t PIN_SHDN   = PB5;
static constexpr uint8_t PIN_SDA    = PB7;
static constexpr uint8_t PIN_SCL    = PB6;
static constexpr uint8_t PIN_BUTTON = PA0;

static constexpr uint8_t IS31_ADDR = 0x74;

static constexpr uint8_t REG_COMMAND     = 0xFD;
static constexpr uint8_t PAGE_FUNCTION   = 0x0B;
static constexpr uint8_t REG_CONFIG      = 0x00;
static constexpr uint8_t REG_PICTURE     = 0x01;
static constexpr uint8_t REG_SHUTDOWN    = 0x0A;
static constexpr uint8_t REG_PWM_START   = 0x24;
static constexpr uint8_t REG_LEDCTRL_END = 0x12;  // 0x00..0x11

static constexpr uint8_t ROWS = 8;
static constexpr uint8_t COLS = 7;

static constexpr uint16_t FRAME_MS = 10;  // 100 Hz effect update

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

// Physical ring order, matching the heart-shaped LED layout in diagram.json.
static const uint8_t RING_OUTER[32] = {
   0,  1,  2,  4,  5,  6,
   7,  8,  9, 10, 11, 12, 13,
  14, 15, 19, 20,
  21, 22, 26, 27,
  28, 29, 34,
  35, 41,
  42, 48,
  51, 52, 53, 54,
};

static const uint8_t RING_INNER[20] = {
  16, 17, 18,
  23, 24, 25,
  30, 31, 32, 33,
  36, 37, 38, 39, 40,
  43, 44, 45, 46, 47,
};

enum EffectMode : uint8_t {
  EFFECT_SOLID = 0,
  EFFECT_BREATH_SYNC,
  EFFECT_BREATH_ALT,
  EFFECT_HEARTBEAT,
  EFFECT_OUTER_CHASE,
  EFFECT_INNER_CHASE,
  EFFECT_BOTH_SAME,
  EFFECT_BOTH_OPPOSITE,
  EFFECT_CHASE_BAND,
  EFFECT_CHASE_FADE,
  EFFECT_OUTER_LIT_INNER_CHASE,
  EFFECT_RANDOM_BREATH,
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
static volatile bool buttonFlag = false;
static uint32_t lastButtonMs = 0;

static constexpr uint8_t CHASE_TAIL = 5;
static constexpr uint16_t CHASE_STEP_FRAMES = 1;   // 10 ms per LED
static constexpr uint32_t BREATH_PERIOD_FRAMES = 200;  // 2 s
static constexpr uint8_t BAND_LEN_OUTER = 10;
static constexpr uint8_t BAND_PLATEAU_OUTER = 4;
static constexpr uint8_t BAND_LEN_INNER = 7;
static constexpr uint8_t BAND_PLATEAU_INNER = 3;
static constexpr uint8_t FADE_WINDOW_OUTER = 8;
static constexpr uint8_t FADE_WINDOW_INNER = 6;
static constexpr uint16_t RANDOM_REFRESH_FRAMES = 8;  // 80 ms

// ---------------------------------------------------------------------------
// IS31FL3731 I2C
// ---------------------------------------------------------------------------

static void is31SelectPage(uint8_t page) {
  Wire.beginTransmission(IS31_ADDR);
  Wire.write(REG_COMMAND);
  Wire.write(page);
  Wire.endTransmission();
}

static void is31WriteReg(uint8_t reg, uint8_t value) {
  Wire.beginTransmission(IS31_ADDR);
  Wire.write(reg);
  Wire.write(value);
  Wire.endTransmission();
}

static void is31Init() {
  // SDB has a 100k pulldown on the board; drive it high and let the chip boot.
  pinMode(PIN_SHDN, OUTPUT);
  digitalWrite(PIN_SHDN, HIGH);
  delay(10);

  Wire.setSDA(PIN_SDA);
  Wire.setSCL(PIN_SCL);
  Wire.begin();
  Wire.setClock(400000);
  delay(5);

  // On Wokwi's STM32 model the first I2C transaction after Wire.begin()
  // can be lost; burn it with an address-only probe.
  Wire.beginTransmission(IS31_ADDR);
  Wire.endTransmission();
  delay(1);

  // Software shutdown while configuring.
  is31SelectPage(PAGE_FUNCTION);
  is31WriteReg(REG_SHUTDOWN, 0x00);
  is31WriteReg(REG_CONFIG, 0x00);   // picture mode
  is31WriteReg(REG_PICTURE, 0x00);  // display frame 0

  // Clear all 144 PWM registers in frame 0: 0x24..0xB3.
  is31SelectPage(0x00);
  for (uint8_t row = 0; row < 9; ++row) {
    Wire.beginTransmission(IS31_ADDR);
    Wire.write((uint8_t)(REG_PWM_START + 16 * row));
    for (uint8_t i = 0; i < 16; ++i) {
      Wire.write((uint8_t)0);
    }
    Wire.endTransmission();
  }

  // All LED control bits on. Unused positions stay dark because PWM = 0.
  Wire.beginTransmission(IS31_ADDR);
  Wire.write((uint8_t)0x00);
  for (uint8_t i = 0; i < REG_LEDCTRL_END; ++i) {
    Wire.write((uint8_t)0xFF);
  }
  Wire.endTransmission();

  // Leave software shutdown, then make sure frame 0 is displayed.
  is31SelectPage(PAGE_FUNCTION);
  is31WriteReg(REG_SHUTDOWN, 0x01);
  is31SelectPage(0x00);
}

// Write the 8x7 PWM values into frame 0. Each row is 7 consecutive bytes
// starting at 0x24 + 16*row; column 8 and Matrix B stay 0.
static void is31WriteFrame() {
  for (uint8_t r = 0; r < ROWS; ++r) {
    Wire.beginTransmission(IS31_ADDR);
    Wire.write((uint8_t)(REG_PWM_START + 16 * r));
    for (uint8_t c = 0; c < COLS; ++c) {
      Wire.write(levels[r][c]);
    }
    Wire.endTransmission();
  }
}

// ---------------------------------------------------------------------------
// Effects
// ---------------------------------------------------------------------------

static uint8_t triangleLevel(uint32_t t, uint32_t period) {
  uint32_t p = t % period;
  uint32_t half = period / 2;
  if (p < half) {
    return (uint8_t)((p * 255u) / half);
  }
  return (uint8_t)(((period - p) * 255u) / half);
}

// Perceptual breathing curve: squaring the duty keeps the dim phase visible.
static uint8_t breatheLevel(uint32_t t, uint32_t period) {
  uint8_t b = triangleLevel(t, period);
  return (uint8_t)((uint16_t)b * b / 255u);
}

static uint8_t heartbeatLevel(uint32_t t) {
  uint32_t p = t % 180;  // 180 frames = 1.8 s
  if (p < 10) {
    return 255;
  }
  if (p < 22) {
    return (uint8_t)(255u - (p - 10u) * 255u / 12u);
  }
  if (p >= 26 && p < 34) {
    return 221;
  }
  if (p >= 34 && p < 50) {
    return (uint8_t)(221u - (p - 34u) * 221u / 16u);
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
    uint8_t level = (uint8_t)((uint16_t)peak * (CHASE_TAIL - d) / CHASE_TAIL);
    uint8_t cell = ring[i];
    uint8_t row = cell / COLS;
    uint8_t col = cell % COLS;
    if (level > levels[row][col]) {
      levels[row][col] = level;
    }
  }
}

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

// Sub-LED ring position in 1/256 LED units.
static uint16_t ringPos(uint32_t t, uint8_t count) {
  uint32_t step = t / CHASE_STEP_FRAMES;
  uint16_t frac =
      (uint16_t)(((t % CHASE_STEP_FRAMES) * 256u) / CHASE_STEP_FRAMES);
  uint16_t span = (uint16_t)count * 256u;
  return (uint16_t)(((step % count) * 256u + frac) % span);
}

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

static uint8_t nextRandom() {
  rngState ^= rngState << 13;
  rngState ^= rngState >> 17;
  rngState ^= rngState << 5;
  return (uint8_t)(rngState >> 24);
}

static void refreshRandom() {
  for (uint8_t r = 0; r < ROWS; ++r) {
    for (uint8_t c = 0; c < COLS; ++c) {
      if (!heartMask[r][c]) {
        randLevels[r][c] = 0;
        continue;
      }
      uint8_t v = nextRandom();
      randLevels[r][c] = (uint8_t)((uint16_t)v * v / 255u);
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

static void updateLevels() {
  uint32_t t = frameCounter - modeStartFrame;
  memset(levels, 0, sizeof(levels));

  switch (currentMode) {
    case EFFECT_SOLID:
      fillMask(255);
      break;

    case EFFECT_BREATH_SYNC: {
      uint8_t b = breatheLevel(t, BREATH_PERIOD_FRAMES);
      fillMask(b);
      break;
    }

    case EFFECT_BREATH_ALT: {
      uint8_t outer = breatheLevel(t, BREATH_PERIOD_FRAMES);
      uint8_t inner =
          breatheLevel(t + BREATH_PERIOD_FRAMES / 2, BREATH_PERIOD_FRAMES);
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
      chase(RING_OUTER, 32, head, 255);
      break;
    }

    case EFFECT_INNER_CHASE: {
      uint16_t head = (t / CHASE_STEP_FRAMES) % 20;
      chase(RING_INNER, 20, head, 255);
      break;
    }

    case EFFECT_BOTH_SAME: {
      uint16_t phase = t / CHASE_STEP_FRAMES;
      chase(RING_OUTER, 32, phase % 32, 255);
      chase(RING_INNER, 20, phase % 20, 255);
      break;
    }

    case EFFECT_BOTH_OPPOSITE: {
      uint16_t phase = t / CHASE_STEP_FRAMES;
      chase(RING_OUTER, 32, phase % 32, 255);
      chase(RING_INNER, 20, (20 - 1) - (phase % 20), 255);
      break;
    }

    case EFFECT_CHASE_BAND: {
      uint16_t phase = t / CHASE_STEP_FRAMES;
      chaseBand(RING_OUTER, 32, phase % 32, BAND_LEN_OUTER,
                BAND_PLATEAU_OUTER, 255);
      chaseBand(RING_INNER, 20, phase % 20, BAND_LEN_INNER,
                BAND_PLATEAU_INNER, 255);
      break;
    }

    case EFFECT_CHASE_FADE: {
      uint16_t pOuter = ringPos(t, 32);
      uint16_t spanInner = (uint16_t)20u * 256u;
      uint16_t pInner = (uint16_t)((spanInner - ringPos(t, 20)) % spanInner);
      fadeBump(RING_OUTER, 32, pOuter, FADE_WINDOW_OUTER, 255);
      fadeBump(RING_INNER, 20, pInner, FADE_WINDOW_INNER, 255);
      break;
    }

    case EFFECT_OUTER_LIT_INNER_CHASE: {
      for (uint8_t i = 0; i < 32; ++i) {
        uint8_t cell = RING_OUTER[i];
        levels[cell / COLS][cell % COLS] = 170;
      }
      uint16_t head = (t / CHASE_STEP_FRAMES) % 20;
      chase(RING_INNER, 20, head, 255);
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
                (uint8_t)((uint16_t)randLevels[r][c] * breath / 255u);
          }
        }
      }
      break;
    }

    default:
      break;
  }
}

static void nextMode() {
  currentMode = (uint8_t)((currentMode + 1u) % EFFECT_MODE_COUNT);
  modeStartFrame = frameCounter;
  Serial.print("Mode: ");
  Serial.println(MODE_NAMES[currentMode]);
}

static void onButtonFalling() {
  buttonFlag = true;
}

static void pollButton() {
  if (!buttonFlag) {
    return;
  }
  buttonFlag = false;
  uint32_t now = millis();
  if ((uint32_t)(now - lastButtonMs) < 200) {
    return;
  }
  lastButtonMs = now;
  nextMode();
}

// ---------------------------------------------------------------------------
// Arduino entry points
// ---------------------------------------------------------------------------

void setup() {
  pinMode(PIN_BUTTON, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(PIN_BUTTON), onButtonFalling, FALLING);

  Serial.begin(115200);
  Serial.println("STM32 Heart Light V3 - IS31FL3731");
  Serial.println("52 red LEDs: 32 outer + 20 inner, 8x7 charlieplex.");
  Serial.println("12 effects. PA0 button cycles; first mode: SOLID.");

  is31Init();

  currentMode = EFFECT_SOLID;
  modeStartFrame = frameCounter;
  updateLevels();
  is31WriteFrame();
}

void loop() {
  pollButton();

  static uint32_t nextFrameMs = 0;
  uint32_t now = millis();
  if ((int32_t)(now - nextFrameMs) >= 0) {
    nextFrameMs += FRAME_MS;
    if ((int32_t)(now - nextFrameMs) > 0) {
      nextFrameMs = now + FRAME_MS;
    }

    updateLevels();
    is31WriteFrame();
    ++frameCounter;
  }
}
