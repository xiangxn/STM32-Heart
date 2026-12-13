/*
 * IS31FL3731 display driver for the 8x7 (Matrix A only) charlieplex array.
 */
#pragma once

#include <stdint.h>

#include "heart_layout.h"

namespace heart {
namespace display {

// Configure SHDN, I2C and the IS31FL3731 register map.
void begin();

// Write one 8x7 frame.  master 0..255 scales every LED (brightness gear).
void write(const uint8_t levels[ROWS][COLS], uint8_t master);

}  // namespace display
}  // namespace heart
