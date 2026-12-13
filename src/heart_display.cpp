/*
 * IS31FL3731 driver for the heart light.
 *
 * Hardware (see design_is31fl3731.md / schematic_is31fl3731.svg):
 *   - 3xAAA 4.5V -> U2 IS31FL3731 VCC (LED supply) and MCP1700.
 *   - MCP1700 -> 3.3V -> Blue Pill 3V3.
 *   - I2C1: PB6 = SCL, PB7 = SDA, address 0x74 (AD = GND).
 *   - PB5 = SHDN (high = enabled).
 *   - CA1..CA8 -> LED array; CA9 and CB1..CB9 unused.
 *
 * LED mapping (datasheet Figure 8):
 *   Cx-y: cathode on CAx, anode on the y-th other CA pin (ascending).
 *   Heart position (r=1..8, c=1..7) -> LED index (c-1) + 16*(r-1).
 *   PWM register address = 0x24 + LED index (frame 0).
 */
#include "heart_display.h"

#include <Arduino.h>
#include <Wire.h>

namespace heart {
namespace display {
namespace {

constexpr uint8_t PIN_SHDN = PB5;
constexpr uint8_t PIN_SDA = PB7;
constexpr uint8_t PIN_SCL = PB6;

constexpr uint8_t IS31_ADDR = 0x74;

constexpr uint8_t REG_COMMAND = 0xFD;
constexpr uint8_t PAGE_FUNCTION = 0x0B;
constexpr uint8_t REG_CONFIG = 0x00;
constexpr uint8_t REG_PICTURE = 0x01;
constexpr uint8_t REG_SHUTDOWN = 0x0A;
constexpr uint8_t REG_PWM_START = 0x24;
constexpr uint8_t REG_LEDCTRL_END = 0x12;  // 0x00..0x11

void selectPage(uint8_t page) {
  Wire.beginTransmission(IS31_ADDR);
  Wire.write(REG_COMMAND);
  Wire.write(page);
  Wire.endTransmission();
}

void writeReg(uint8_t reg, uint8_t value) {
  Wire.beginTransmission(IS31_ADDR);
  Wire.write(reg);
  Wire.write(value);
  Wire.endTransmission();
}

}  // namespace

void begin() {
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
  selectPage(PAGE_FUNCTION);
  writeReg(REG_SHUTDOWN, 0x00);
  writeReg(REG_CONFIG, 0x00);   // picture mode
  writeReg(REG_PICTURE, 0x00);  // display frame 0

  // Clear all 144 PWM registers in frame 0: 0x24..0xB3.
  selectPage(0x00);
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
  selectPage(PAGE_FUNCTION);
  writeReg(REG_SHUTDOWN, 0x01);
  selectPage(0x00);
}

void write(const uint8_t levels[ROWS][COLS], uint8_t master) {
  // Each row of the 8x7 array is 7 consecutive PWM registers starting at
  // 0x24 + 16*row; column 8 and Matrix B stay 0.
  for (uint8_t r = 0; r < ROWS; ++r) {
    Wire.beginTransmission(IS31_ADDR);
    Wire.write((uint8_t)(REG_PWM_START + 16 * r));
    for (uint8_t c = 0; c < COLS; ++c) {
      uint8_t v = levels[r][c];
      if (master != 255) {
        v = (uint8_t)((uint16_t)v * master / 255u);
      }
      Wire.write(v);
    }
    Wire.endTransmission();
  }
}

}  // namespace display
}  // namespace heart
