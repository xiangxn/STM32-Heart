/*
 * STM32F103C8T6 Heart Light - V4 effects
 *
 * 52 red LEDs in an 8x7 double-heart, driven by an IS31FL3731
 * 9-pin charlieplex matrix (Matrix A only). No series resistors.
 *
 * Hardware (see design_is31fl3731.md / schematic_is31fl3731.svg):
 *   - 3xAAA 4.5V -> U2 IS31FL3731 VCC (LED supply) and MCP1700.
 *   - MCP1700 -> 3.3V -> Blue Pill 3V3.
 *   - I2C1: PB6 = SCL, PB7 = SDA, address 0x74 (AD = GND).
 *   - PB5 = SHDN (high = enabled), PA0 = button to GND.
 *
 * Controls:
 *   - Short press during the auto demo: skip to the next group (1..6).
 *   - Short press while resting at group 4 after the demo: restart the demo
 *     from group 1 and reset the completed-pass counter.
 *   - Long press (>= 600 ms): cycle brightness LOW -> MED -> HIGH.
 *     HIGH also selects the fast flow / heartbeat variant.
 *
 * With no button press, groups 1..6 play in order DEMO_PASSES (3) times,
 * then the heart rests in group 4 (nested breathing).  A press during the
 * demo only skips forward; auto-play then continues normally.
 *
 * Effect code lives in src/:
 *   heart_layout.*    LED mask, chain order, per-LED weights
 *   heart_display.*   IS31FL3731 driver
 *   heart_effects.*   all animations + mode table
 *   effects_config.h  timing / brightness tuning constants
 */

#include <Arduino.h>
#include <string.h>

#include "src/effects_config.h"
#include "src/heart_display.h"
#include "src/heart_effects.h"
#include "src/heart_layout.h"

static constexpr uint8_t PIN_BUTTON = PA0;

using namespace heart;

namespace {

const char *const BRIGHTNESS_NAMES[3] = {"LOW", "MED", "HIGH"};
constexpr uint8_t BRIGHTNESS_GEARS[3] = {
    config::BRIGHTNESS_LOW,
    config::BRIGHTNESS_MED,
    config::BRIGHTNESS_HIGH,
};

uint8_t levels[ROWS][COLS];
uint8_t currentMode = MODE_BOOT;
uint32_t modeStartMs = 0;
uint8_t brightnessIndex = 1;    // start at MED
bool demoActive = true;         // auto demo ①..⑥ is running
uint8_t demoPassesDone = 0;     // completed full ①..⑥ passes
constexpr uint8_t BRIGHTNESS_FAST_INDEX = 2;  // HIGH gear = fast variants

// Button state machine (polled; no interrupt needed).
bool buttonPressed = false;
bool longPressFired = false;
uint32_t pressStartMs = 0;

uint8_t currentBrightness() {
  return BRIGHTNESS_GEARS[brightnessIndex];
}

// The renderer actually used for the current mode/brightness combination.
RenderFn currentRenderer() {
  const ModeInfo &info = modeInfo(currentMode);
  if (brightnessIndex == BRIGHTNESS_FAST_INDEX && info.fastRender != nullptr) {
    return info.fastRender;
  }
  return info.render;
}

void enterMode(uint8_t mode, uint32_t now) {
  currentMode = (uint8_t)(mode % MODE_COUNT);
  modeStartMs = now;
  Serial.print("Effect: ");
  Serial.print(modeInfo(currentMode).name);
  if (modeInfo(currentMode).fastRender != nullptr) {
    Serial.print(brightnessIndex == BRIGHTNESS_FAST_INDEX ? " [FAST]"
                                                          : " [SLOW]");
  }
  Serial.println();
}

void cycleBrightness() {
  brightnessIndex = (uint8_t)((brightnessIndex + 1u) % 3u);
  Serial.print("Brightness: ");
  Serial.print(BRIGHTNESS_NAMES[brightnessIndex]);
  if (modeInfo(currentMode).fastRender != nullptr) {
    Serial.print(brightnessIndex == BRIGHTNESS_FAST_INDEX ? "  Speed: FAST"
                                                          : "  Speed: SLOW");
  }
  Serial.println();
}

void onShortPress(uint32_t now) {
  if (!demoActive) {
    // Resting at ④ after the demo: start a fresh 3-pass demo from ①.
    demoActive = true;
    demoPassesDone = 0;
    Serial.println("Demo: restart (3 passes)");
    enterMode(MODE_BOOT, now);
    return;
  }
  // During the demo, a short press only skips to the next group.
  // Auto-play continues from there; the pass counter is unchanged.
  enterMode(nextMode(currentMode), now);
}

void serviceButton(uint32_t now) {
  const bool pressed = (digitalRead(PIN_BUTTON) == LOW);

  if (pressed && !buttonPressed) {
    buttonPressed = true;
    longPressFired = false;
    pressStartMs = now;
    return;
  }

  if (!pressed && buttonPressed) {
    buttonPressed = false;
    const uint32_t heldMs = now - pressStartMs;
    if (!longPressFired && heldMs >= config::BUTTON_DEBOUNCE_MS &&
        heldMs < config::BUTTON_LONG_PRESS_MS) {
      onShortPress(now);
    }
    return;
  }

  if (buttonPressed && !longPressFired &&
      (uint32_t)(now - pressStartMs) >= config::BUTTON_LONG_PRESS_MS) {
    longPressFired = true;
    cycleBrightness();
  }
}

void render(uint32_t now) {
  memset(levels, 0, sizeof(levels));
  currentRenderer()(now - modeStartMs, levels);
  display::write(levels, currentBrightness());
}

// Called when the current group has used its demo time.
void advanceDemo(uint32_t now) {
  if (currentMode == MODE_BUILD) {
    // One full ①..⑥ pass is complete.
    ++demoPassesDone;
    if (demoPassesDone >= config::DEMO_PASSES) {
      demoActive = false;
      Serial.println("Demo complete -> resting in BREATH NESTED");
      enterMode(MODE_BREATH_NESTED, now);
      return;
    }
    Serial.print("Demo: pass ");
    Serial.print(demoPassesDone);
    Serial.print("/");
    Serial.print(config::DEMO_PASSES);
    Serial.println(" complete");
  }
  enterMode(nextMode(currentMode), now);
}

}  // namespace

void setup() {
  pinMode(PIN_BUTTON, INPUT_PULLUP);

  Serial.begin(115200);
  Serial.println("STM32 Heart Light V4 - IS31FL3731");
  Serial.println("52 red LEDs: 32 outer + 20 inner, 8x7 charlieplex.");
  Serial.println("Short press: next effect. Long press: brightness.");
  Serial.println("Auto demo: 1..6 x3, then rest in 4 (breath).");

  display::begin();

  demoActive = true;
  demoPassesDone = 0;
  enterMode(MODE_BOOT, millis());
  Serial.print("Brightness: ");
  Serial.println(BRIGHTNESS_NAMES[brightnessIndex]);
  render(millis());
}

void loop() {
  const uint32_t now = millis();

  serviceButton(now);

  // Auto demo: advance ① -> ② -> ... -> ⑥ every group's demo time.
  // After the third full pass, settle in ④ breathing nested.
  if (demoActive) {
    const ModeInfo &info = modeInfo(currentMode);
    if ((uint32_t)(now - modeStartMs) >= info.demoMs) {
      advanceDemo(now);
    }
  }

  static uint32_t nextFrameMs = 0;
  if ((int32_t)(now - nextFrameMs) >= 0) {
    nextFrameMs += config::FRAME_MS;
    if ((int32_t)(now - nextFrameMs) > 0) {
      nextFrameMs = now + config::FRAME_MS;
    }
    render(now);
  }
}
