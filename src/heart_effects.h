/*
 * Effect engine.
 *
 * Every effect is a pure function of elapsed time: render(elapsedMs, levels).
 * The app clears the buffer, calls render, then sends it to the display.
 * Adding an effect is: write a render function, add a row to EFFECTS[].
 */
#pragma once

#include <stdint.h>

#include "heart_layout.h"

namespace heart {

enum Mode : uint8_t {
  MODE_BOOT = 0,        // ① boot animation
  MODE_COLLISION,       // ② two light waves meet, then one full-heart thump
  MODE_FLOW,            // ③ chain flow (slow, or fast at HIGH brightness)
  MODE_BREATH_NESTED,   // ④ resting effect
  MODE_HEARTBEAT,       // ⑤ heartbeat (slow, or fast at HIGH brightness)
  MODE_SWEEP,           // ⑥ four-group sweep, forward then reversed
  MODE_BUILD,           // ⑦ chain build-up
  MODE_COUNT
};

typedef void (*RenderFn)(uint32_t elapsedMs, uint8_t levels[ROWS][COLS]);

struct ModeInfo {
  const char *name;
  RenderFn render;      // normal variant
  RenderFn fastRender;  // HIGH-brightness variant, or nullptr if not applicable
  uint32_t demoMs;      // how long this group plays in the auto demo
};

const ModeInfo &modeInfo(uint8_t mode);

// Demo / button order: ① -> ② -> ③ -> ④ -> ⑤ -> ⑥ -> ⑦ -> ①.
inline uint8_t nextMode(uint8_t mode) {
  return (uint8_t)((mode + 1u) % MODE_COUNT);
}

}  // namespace heart
