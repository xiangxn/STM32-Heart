/*
 * Heart LED layout: 52 LEDs in an 8x7 matrix, split into two chains.
 *
 * Cell index (row-major) = row * 7 + col.  D1..D52 follow the row-major
 * sequence of installed cells: rows 1..7 are full (D1..D49), row 8 has 3
 * LEDs at R8C3..R8C5 (D50..D52), leaving R8C1, R8C2, R8C6, R8C7 empty.
 * The numbering is also the physical order of the LEDs in diagram.json:
 *   - OUTER = outer ring D1..D32 (cells 0..31),
 *   - INNER = inner ring D33..D52 (cells 32..48 and 51..53),
 *   - position 0 of each ring is its top notch (the V at the top centre),
 *   - indices increase clockwise around each ring,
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
