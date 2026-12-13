/*
 * Heart LED layout: 52 LEDs in an 8x7 matrix, split into two chains.
 *
 * Cell index (row-major) = row * 7 + col.  Both rings use the physical
 * order of the LEDs in diagram.json:
 *   - position 0 is the top notch (the V at the top centre),
 *   - indices increase clockwise around the heart,
 *   - the bottom tip is at OUTER_COUNT/2 and INNER_COUNT/2.
 */
#pragma once

#include <stdint.h>

namespace heart {

constexpr uint8_t ROWS = 8;
constexpr uint8_t COLS = 7;

constexpr uint8_t OUTER_COUNT = 32;
constexpr uint8_t INNER_COUNT = 20;
constexpr uint8_t LED_COUNT = OUTER_COUNT + INNER_COUNT;

// 1 = LED exists, 0 = empty matrix position. Total = 52.
extern const uint8_t MASK[ROWS][COLS];

// Physical chain order, matching the heart layout in diagram.json.
extern const uint8_t OUTER[OUTER_COUNT];
extern const uint8_t INNER[INNER_COUNT];

inline uint8_t rowOf(uint8_t cell) { return (uint8_t)(cell / COLS); }
inline uint8_t colOf(uint8_t cell) { return (uint8_t)(cell % COLS); }

}  // namespace heart
