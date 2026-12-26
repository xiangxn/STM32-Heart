/*
 * All animation effects.
 *
 * Every render function fills a 0..255 brightness buffer for the whole
 * heart.  Only the red LEDs exist, so effects are purely luminance-based.
 */
#include "heart_effects.h"

#include "effects_config.h"

namespace heart {
namespace {

namespace cfg = config;

// ---------------------------------------------------------------------------
// Drawing / math helpers
// ---------------------------------------------------------------------------

inline uint8_t scale255(uint16_t value, uint8_t scale) {
  return (uint8_t)(value * scale / 255u);
}

inline void plot(uint8_t levels[ROWS][COLS], uint8_t cell, uint8_t level) {
  if (level == 0) {
    return;
  }
  uint8_t &dst = levels[rowOf(cell)][colOf(cell)];
  if (level > dst) {
    dst = level;
  }
}

void fillRing(const uint8_t *ring, uint8_t count, uint8_t level,
              uint8_t levels[ROWS][COLS]) {
  for (uint8_t i = 0; i < count; ++i) {
    plot(levels, ring[i], level);
  }
}

void fillAll(uint8_t level, uint8_t levels[ROWS][COLS]) {
  fillRing(OUTER, OUTER_COUNT, level, levels);
  fillRing(INNER, INNER_COUNT, level, levels);
}

// Linear 0..255 progress of t through duration.
inline uint8_t progress8(uint32_t t, uint32_t duration) {
  if (t >= duration) {
    return 255;
  }
  return (uint8_t)(t * 255u / duration);
}

// Smoothstep on a 0..255 input: gentle start and end.
inline uint8_t smooth8(uint8_t x) {
  return (uint8_t)(((uint32_t)x * x * (765u - 2u * x)) / 65025u);
}

// Light every `spacing`-th LED on one chain and shift the pattern one LED
// per step.  Clearly visible on the simulator, unlike a long dim comet tail.
//   clockwise: true = pattern moves toward increasing ring index
void drawFlowDots(const uint8_t *ring, uint8_t count, uint32_t t,
                  uint32_t msPerLed, bool clockwise, uint8_t spacing,
                  uint8_t level, uint8_t levels[ROWS][COLS]) {
  const uint8_t phase = (uint8_t)((t / msPerLed) % spacing);
  for (uint8_t i = 0; i < count; ++i) {
    const uint8_t pos =
        clockwise ? (uint8_t)((i + spacing - phase) % spacing)
                  : (uint8_t)((i + phase) % spacing);
    if (pos == 0) {
      plot(levels, ring[i], level);
    }
  }
}

// Light the whole arc between a chain start point and a moving head.
// LEDs already passed stay lit (dim at the start, brighter near the head),
// so two heads visibly fill the chain and converge.
//   startIndex: chain position where the wave begins
//   progressX256: distance travelled from startIndex, 1/256 LED units
//   dir: +1 / -1 = direction around the ring
void drawFillWave(const uint8_t *ring, uint8_t count, uint8_t startIndex,
                  uint32_t progressX256, int8_t dir, uint8_t fillFar,
                  uint8_t fillNear, uint16_t headWidthX256, uint8_t headPeak,
                  uint8_t levels[ROWS][COLS]) {
  const uint32_t halfSpan = (uint32_t)(count / 2) * 256u;
  uint32_t head = progressX256;
  if (head > halfSpan) {
    head = halfSpan;
  }

  for (uint8_t i = 0; i < count; ++i) {
    const uint32_t offset =
        (dir > 0) ? (uint32_t)((i + count - startIndex) % count)
                  : (uint32_t)((startIndex + count - i) % count);
    const uint32_t dist = offset * 256u;

    uint8_t level = 0;
    if (dist <= head) {
      // Passed by the wave.  Fades from fillFar at the chain start to
      // fillNear just behind the head.
      const uint32_t d = head - dist;
      const uint32_t denom = head ? head : 1;
      level = (uint8_t)(fillNear - (uint32_t)(fillNear - fillFar) * d / denom);
      if (d < headWidthX256) {
        const uint8_t glow = (uint8_t)((uint32_t)headPeak *
                                       (headWidthX256 - d) / headWidthX256);
        if (glow > level) {
          level = glow;
        }
      }
    } else {
      // Just ahead of the wave head: short leading glow.
      const uint32_t ahead = dist - head;
      if (ahead < headWidthX256) {
        level = (uint8_t)((uint32_t)headPeak * (headWidthX256 - ahead) /
                          headWidthX256);
      }
    }
    plot(levels, ring[i], level);
  }
}

// Light a fraction of a chain, in chain order.
void lightChainPrefix(const uint8_t *ring, uint8_t count, uint8_t lit,
                      uint8_t level, uint8_t levels[ROWS][COLS]) {
  if (lit > count) {
    lit = count;
  }
  for (uint8_t i = 0; i < lit; ++i) {
    plot(levels, ring[i], level);
  }
}

// ---------------------------------------------------------------------------
// 1. Boot: bottom-up charging, then heartbeat spreads outwards
// ---------------------------------------------------------------------------

// Start time of charging layer k (0..BOOT_CHARGE_STEPS-1).
// The gap between consecutive layers shrinks linearly from FIRST to LAST:
//   t_k = sum_{i<k} (FIRST - (FIRST-LAST)*i/(gaps-1))
//       = k*FIRST - (FIRST-LAST)*k*(k-1)/(2*(gaps-1))
// so the last layer starts exactly at BOOT_CHARGE_TOTAL_MS.
uint32_t bootChargeStepStartMs(uint8_t k) {
  const uint32_t gaps = (uint32_t)cfg::BOOT_CHARGE_STEPS - 1u;
  const uint32_t span =
      cfg::BOOT_CHARGE_FIRST_GAP_MS - cfg::BOOT_CHARGE_LAST_GAP_MS;
  const uint32_t kk = k;
  const uint32_t prev = (kk > 0u) ? (kk - 1u) : 0u;
  return kk * cfg::BOOT_CHARGE_FIRST_GAP_MS -
         span * kk * prev / (2u * (gaps - 1u));
}

// Charging phase: layers light from the bottom tip up both sides of the
// outer ring; when the outer front reaches the D14/D20 row the inner tip
// D43 joins and the inner ring climbs along with it, until all 52 are on.
void renderBootCharge(uint32_t t, uint8_t levels[ROWS][COLS]) {
  uint8_t litLayer = 0;
  for (uint8_t k = 1; k < cfg::BOOT_CHARGE_STEPS; ++k) {
    if (t < bootChargeStepStartMs(k)) {
      break;
    }
    litLayer = k;
  }

  const uint8_t outerTip = OUTER_COUNT / 2;  // outer bottom tip = D17
  const uint8_t innerTip = INNER_COUNT / 2;  // inner bottom tip = D43
  const uint8_t innerStart = cfg::BOOT_CHARGE_INNER_START_LAYER;

  for (uint8_t k = 0; k <= litLayer; ++k) {
    // Outer ring: symmetric pair (16-k, 16+k) climbing from the bottom tip.
    plot(levels, OUTER[(uint8_t)((outerTip + OUTER_COUNT - k) % OUTER_COUNT)],
         255);
    plot(levels, OUTER[(uint8_t)((outerTip + k) % OUTER_COUNT)], 255);

    // Inner ring joins at outer layer innerStart (D43 together with D14/D20)
    // and then climbs one layer per outer layer.
    if (k >= innerStart) {
      const uint8_t j = (uint8_t)(k - innerStart);
      if (j <= INNER_COUNT / 2) {
        plot(levels,
             INNER[(uint8_t)((innerTip + INNER_COUNT - j) % INNER_COUNT)], 255);
        plot(levels, INNER[(uint8_t)((innerTip + j) % INNER_COUNT)], 255);
      }
    }
  }
}

void renderBoot(uint32_t t, uint8_t levels[ROWS][COLS]) {
  const uint32_t chargeEnd = cfg::BOOT_CHARGE_TOTAL_MS;
  const uint32_t fullHoldEnd = chargeEnd + cfg::BOOT_HOLD_MS;
  const uint32_t altEnd = fullHoldEnd + cfg::BOOT_ALTERNATE_TOTAL_MS;

  if (t < chargeEnd) {
    // Charging: layers light from the bottom tip upwards, accelerating,
    // until the whole heart is full.
    renderBootCharge(t, levels);
    return;
  }

  if (t < fullHoldEnd) {
    // Short full-bright hold, then a hard cut to black.
    fillAll(255, levels);
    return;
  }

  if (t < altEnd) {
    // Inner / outer alternate flashes.  Hard on/off to keep the pulse sharp.
    uint32_t phase =
        (t - fullHoldEnd) % cfg::BOOT_ALTERNATE_GROUP_MS;
    if (phase < cfg::BOOT_FLASH_GAP_MS) {
      return;
    }
    phase -= cfg::BOOT_FLASH_GAP_MS;
    if (phase < cfg::BOOT_INNER_FLASH_MS) {
      fillRing(INNER, INNER_COUNT, 255, levels);
      return;
    }
    phase -= cfg::BOOT_INNER_FLASH_MS;
    if (phase < cfg::BOOT_FLASH_GAP_MS) {
      return;
    }
    phase -= cfg::BOOT_FLASH_GAP_MS;
    if (phase < cfg::BOOT_OUTER_FLASH_MS) {
      fillRing(OUTER, OUTER_COUNT, 255, levels);
    }
    return;
  }

  // Outer finale: slow rise, hold, then a deliberately slow landing.
  const uint32_t fadeInEnd = cfg::BOOT_OUTER_FADE_IN_MS;
  const uint32_t holdEnd = fadeInEnd + cfg::BOOT_OUTER_HOLD_MS;
  const uint32_t fadeOutEnd = holdEnd + cfg::BOOT_OUTER_FADE_OUT_MS;
  const uint32_t f = t - altEnd;

  if (f < fadeInEnd) {
    uint8_t level = smooth8(progress8(f, cfg::BOOT_OUTER_FADE_IN_MS));
    fillRing(OUTER, OUTER_COUNT, level, levels);
  } else if (f < holdEnd) {
    fillRing(OUTER, OUTER_COUNT, 255, levels);
  } else if (f < fadeOutEnd) {
    uint8_t level =
        255 - smooth8(progress8(f - holdEnd, cfg::BOOT_OUTER_FADE_OUT_MS));
    fillRing(OUTER, OUTER_COUNT, level, levels);
  }
}

// ---------------------------------------------------------------------------
// 2. Bidirectional collision
// ---------------------------------------------------------------------------

void renderCollision(uint32_t t, uint8_t levels[ROWS][COLS]) {
  // One-shot group: forward fill + thump, reverse fill + thump, then three
  // quick full-heart flashes.  Afterwards it stays dark; the demo moves on.
  if (t >= cfg::COLLIDE_TOTAL_MS) {
    return;
  }

  const uint32_t phasesEnd = 2 * cfg::COLLIDE_CYCLE_MS;
  if (t >= phasesEnd) {
    const uint32_t step =
        cfg::COLLIDE_FINALE_ON_MS + cfg::COLLIDE_FINALE_GAP_MS;
    if ((t - phasesEnd) % step < cfg::COLLIDE_FINALE_ON_MS) {
      fillAll(cfg::COLLIDE_PEAK, levels);
    }
    return;
  }

  const bool reverse = t >= cfg::COLLIDE_CYCLE_MS;
  const uint32_t phase = reverse ? (t - cfg::COLLIDE_CYCLE_MS) : t;
  const uint32_t flashStart = cfg::COLLIDE_TRAVEL_MS;
  const uint32_t decayStart = flashStart + cfg::COLLIDE_FLASH_MS;
  const uint32_t darkStart = decayStart + cfg::COLLIDE_DECAY_MS;

  if (phase < flashStart) {
    // Inner and outer each fill from both sides of their start point.
    // The forward phase starts inner at the top notch and outer at the
    // bottom tip; the reverse phase swaps those starts.
    const uint32_t inProg = phase * (uint32_t)(INNER_COUNT / 2) * 256u /
                            cfg::COLLIDE_TRAVEL_MS;
    const uint32_t outProg = phase * (uint32_t)(OUTER_COUNT / 2) * 256u /
                             cfg::COLLIDE_TRAVEL_MS;

    const uint8_t innerStart =
        reverse ? (uint8_t)(INNER_COUNT / 2) : 0;
    const uint8_t outerStart =
        reverse ? 0 : (uint8_t)(OUTER_COUNT / 2);

    drawFillWave(INNER, INNER_COUNT, innerStart, inProg, +1,
                 cfg::COLLIDE_FILL_FAR, cfg::COLLIDE_FILL_NEAR,
                 cfg::COLLIDE_HEAD_X256, cfg::COLLIDE_PEAK, levels);
    drawFillWave(INNER, INNER_COUNT, innerStart, inProg, -1,
                 cfg::COLLIDE_FILL_FAR, cfg::COLLIDE_FILL_NEAR,
                 cfg::COLLIDE_HEAD_X256, cfg::COLLIDE_PEAK, levels);

    drawFillWave(OUTER, OUTER_COUNT, outerStart, outProg, +1,
                 cfg::COLLIDE_FILL_FAR, cfg::COLLIDE_FILL_NEAR,
                 cfg::COLLIDE_HEAD_X256, cfg::COLLIDE_PEAK, levels);
    drawFillWave(OUTER, OUTER_COUNT, outerStart, outProg, -1,
                 cfg::COLLIDE_FILL_FAR, cfg::COLLIDE_FILL_NEAR,
                 cfg::COLLIDE_HEAD_X256, cfg::COLLIDE_PEAK, levels);
    return;
  }

  if (phase < decayStart) {
    // Both layers meet at once: one full-heart "thump".
    fillAll(255, levels);
    return;
  }

  if (phase < darkStart) {
    // Fast afterglow, no slow fade.
    uint8_t level =
        255 - smooth8(progress8(phase - decayStart, cfg::COLLIDE_DECAY_MS));
    fillAll(level, levels);
  }
  // Remaining COLLIDE_DARK_MS: black.
}

// ---------------------------------------------------------------------------
// 3. Chain flow (outer clockwise, inner counter-clockwise)
// ---------------------------------------------------------------------------

void renderFlow(uint32_t t, uint32_t msPerLed,
                uint8_t levels[ROWS][COLS]) {
  fillRing(OUTER, OUTER_COUNT, cfg::FLOW_BASE_LEVEL, levels);
  fillRing(INNER, INNER_COUNT, cfg::FLOW_BASE_LEVEL, levels);

  // Outer ring: clockwise (increasing index).
  drawFlowDots(OUTER, OUTER_COUNT, t, msPerLed, true,
               cfg::FLOW_SPACING, cfg::FLOW_DOT_LEVEL, levels);

  // Inner ring: counter-clockwise (decreasing index).
  drawFlowDots(INNER, INNER_COUNT, t, msPerLed, false,
               cfg::FLOW_SPACING, cfg::FLOW_DOT_LEVEL, levels);
}

void renderFlowSlow(uint32_t t, uint8_t levels[ROWS][COLS]) {
  renderFlow(t, cfg::FLOW_SLOW_MS_PER_LED, levels);
}

void renderFlowFast(uint32_t t, uint8_t levels[ROWS][COLS]) {
  renderFlow(t, cfg::FLOW_FAST_MS_PER_LED, levels);
}

// ---------------------------------------------------------------------------
// 4. Nested breathing
// ---------------------------------------------------------------------------

// Outer: rise -> hold at full -> fall.
uint8_t breathOuterLevel(uint32_t phase) {
  phase %= cfg::BREATH_PERIOD_MS;
  if (phase < cfg::BREATH_OUTER_RISE_MS) {
    return smooth8(progress8(phase, cfg::BREATH_OUTER_RISE_MS));
  }
  phase -= cfg::BREATH_OUTER_RISE_MS;
  if (phase < cfg::BREATH_OUTER_HOLD_MS) {
    return 255;
  }
  phase -= cfg::BREATH_OUTER_HOLD_MS;
  if (phase < cfg::BREATH_OUTER_FALL_MS) {
    return (uint8_t)(255 -
                     smooth8(progress8(phase, cfg::BREATH_OUTER_FALL_MS)));
  }
  return 0;
}

// Inner: completely off until BREATH_INNER_START_MS, then rise -> hold -> fall.
uint8_t breathInnerLevel(uint32_t phase) {
  phase %= cfg::BREATH_PERIOD_MS;
  if (phase < cfg::BREATH_INNER_START_MS) {
    return 0;
  }
  phase -= cfg::BREATH_INNER_START_MS;
  if (phase < cfg::BREATH_INNER_RISE_MS) {
    return smooth8(progress8(phase, cfg::BREATH_INNER_RISE_MS));
  }
  phase -= cfg::BREATH_INNER_RISE_MS;
  if (phase < cfg::BREATH_INNER_HOLD_MS) {
    return 255;
  }
  phase -= cfg::BREATH_INNER_HOLD_MS;
  if (phase < cfg::BREATH_INNER_FALL_MS) {
    return (uint8_t)(255 -
                     smooth8(progress8(phase, cfg::BREATH_INNER_FALL_MS)));
  }
  return 0;
}

void renderBreathNested(uint32_t t, uint8_t levels[ROWS][COLS]) {
  const uint32_t phase = t % cfg::BREATH_PERIOD_MS;
  const uint8_t outer =
      scale255(breathOuterLevel(phase), cfg::BREATH_OUTER_PEAK);
  const uint8_t inner =
      scale255(breathInnerLevel(phase), cfg::BREATH_INNER_PEAK);

  fillRing(OUTER, OUTER_COUNT, outer, levels);
  fillRing(INNER, INNER_COUNT, inner, levels);
}

// ---------------------------------------------------------------------------
// 5. Heartbeat sound bars
// ---------------------------------------------------------------------------

uint8_t pulseEnvelope(uint32_t phase, uint32_t start, uint32_t rise,
                      uint32_t hold, uint32_t fall) {
  if (phase < start) {
    return 0;
  }
  uint32_t d = phase - start;
  if (d < rise) {
    return (uint8_t)(255u * d / rise);
  }
  d -= rise;
  if (d < hold) {
    return 255;
  }
  d -= hold;
  if (d < fall) {
    return (uint8_t)(255u * (fall - d) / fall);
  }
  return 0;
}

// Light `lit` LEDs along one side of a chain, starting at startIndex.
// segment brightness follows HEART_TOP_LEVEL..HEART_BOTTOM_LEVEL, so the
// bottom of the heart is brighter than the top.
void drawHeartBar(const uint8_t *ring, uint8_t count, uint8_t startIndex,
                  int8_t dir, uint8_t lit, bool startIsTop,
                  uint8_t levels[ROWS][COLS]) {
  const uint8_t steps = (uint8_t)(count / 2);
  const uint32_t span =
      (uint32_t)(cfg::HEART_BOTTOM_LEVEL - cfg::HEART_TOP_LEVEL);

  for (uint8_t k = 0; k < lit; ++k) {
    const uint8_t idx =
        (uint8_t)((startIndex + (int16_t)dir * k + count) % count);
    uint8_t level;
    if (startIsTop) {
      level = (uint8_t)(cfg::HEART_TOP_LEVEL + span * k / steps);
    } else {
      level = (uint8_t)(cfg::HEART_BOTTOM_LEVEL - span * k / steps);
    }
    plot(levels, ring[idx], level);
  }
}

void renderHeartbeat(uint32_t t, uint32_t period, uint32_t secondBeatMs,
                     uint32_t riseMs, uint32_t holdMs, uint32_t fallMs,
                     uint8_t levels[ROWS][COLS]) {
  const uint32_t phase = t % period;

  const uint8_t beat1 = pulseEnvelope(phase, 0, riseMs, holdMs, fallMs);
  const uint8_t beat2 =
      pulseEnvelope(phase, secondBeatMs, riseMs, holdMs, fallMs);
  const uint8_t intensity = (beat1 > beat2) ? beat1 : beat2;

  // Sound-bar height: whole LEDs only, so the rhythm shows up as discrete
  // on/off segments instead of a global brightness fade.
  const uint8_t innerLit = (uint8_t)((uint32_t)intensity *
                                     (uint32_t)(INNER_COUNT / 2 + 1) / 255u);
  const uint8_t outerLit = (uint8_t)((uint32_t)intensity *
                                     (uint32_t)(OUTER_COUNT / 2 + 1) / 255u);

  const uint8_t innerBottom = (uint8_t)(INNER_COUNT / 2);
  const uint8_t outerTop = 0;

  // Inner: two bars grow upward from the bottom tip.
  drawHeartBar(INNER, INNER_COUNT, innerBottom, -1, innerLit, false, levels);
  drawHeartBar(INNER, INNER_COUNT, innerBottom, +1, innerLit, false, levels);

  // Outer: two bars grow downward from the top notch.
  drawHeartBar(OUTER, OUTER_COUNT, outerTop, +1, outerLit, true, levels);
  drawHeartBar(OUTER, OUTER_COUNT, outerTop, -1, outerLit, true, levels);
}

void renderHeartbeatSlow(uint32_t t, uint8_t levels[ROWS][COLS]) {
  renderHeartbeat(t, cfg::HEART_SLOW_PERIOD_MS, cfg::HEART_SLOW_SECOND_MS,
                  cfg::HEART_SLOW_RISE_MS, cfg::HEART_SLOW_HOLD_MS,
                  cfg::HEART_SLOW_FALL_MS, levels);
}

void renderHeartbeatFast(uint32_t t, uint8_t levels[ROWS][COLS]) {
  renderHeartbeat(t, cfg::HEART_FAST_PERIOD_MS, cfg::HEART_FAST_SECOND_MS,
                  cfg::HEART_FAST_RISE_MS, cfg::HEART_FAST_HOLD_MS,
                  cfg::HEART_FAST_FALL_MS, levels);
}

// ---------------------------------------------------------------------------
// 6. Four-group sweep: both rings split into 4 arcs, forward then reversed
// ---------------------------------------------------------------------------

// Light LEDs k in [from, to) of every group on one ring.
// Group g starts at base = firstStart + groupStride * g, and its k-th LED
// is at (base + dir * k) mod count.  Groups are contiguous arcs of
// count / SWEEP_GROUPS LEDs and run in parallel.
void drawSweepGroups(const uint8_t *ring, uint8_t count, int16_t firstStart,
                     int16_t groupStride, int8_t dir, uint8_t from,
                     uint8_t to, uint8_t levels[ROWS][COLS]) {
  const int16_t size = (int16_t)(count / cfg::SWEEP_GROUPS);
  if (to > (uint8_t)size) {
    to = (uint8_t)size;
  }
  for (uint8_t g = 0; g < cfg::SWEEP_GROUPS; ++g) {
    const int16_t base = (int16_t)(firstStart + groupStride * (int16_t)g);
    for (uint8_t k = from; k < to; ++k) {
      int16_t pos = (int16_t)(base + (int16_t)dir * (int16_t)k);
      pos = (int16_t)(pos % (int16_t)count);
      if (pos < 0) {
        pos = (int16_t)(pos + (int16_t)count);
      }
      plot(levels, ring[(uint8_t)pos], 255);
    }
  }
}

void renderGroupSweep(uint32_t t, uint8_t levels[ROWS][COLS]) {
  const uint32_t total = t % cfg::SWEEP_TOTAL_MS;
  const uint8_t actIndex = (uint8_t)(total / cfg::SWEEP_PHASE_MS);
  const uint32_t local = total % cfg::SWEEP_PHASE_MS;

  // Complete set of direction / off-order combinations (see config header):
  //   dir: +1 = clockwise, -1 = counter-clockwise in chain index order.
  //   offFromLast: false = wipe off from each group's first LED (same
  //   direction as the fill); true = retract from each group's last LED.
  struct SweepAct {
    int8_t outerDir;
    int8_t innerDir;
    bool offFromLast;
  };
  static const SweepAct ACTS[] = {
      {+1, -1, false},  // 1: outer CW + inner CCW, wipe off from first
      {-1, +1, false},  // 2: outer CCW + inner CW, wipe off from first
      {+1, +1, true},   // 3: both CW, retract off from last
      {-1, -1, true},   // 4: both CCW, retract off from last
  };
  const SweepAct &act = ACTS[actIndex % (uint8_t)(sizeof(ACTS) / sizeof(ACTS[0]))];

  const int16_t outerSize = (int16_t)cfg::SWEEP_OUTER_PER_GROUP;
  const int16_t innerSize = (int16_t)cfg::SWEEP_INNER_PER_GROUP;

  // Group arcs are fixed; the sweep direction chooses which end of each arc
  // is lit first (the "first" LED of the act).
  //   Outer arcs CW: [0..7], [8..15], [16..23], [24..31].
  //   Inner arcs CCW from the top notch: {0,19,18,17,16}, {15..11}, ...
  int16_t outerFirst = (act.outerDir > 0) ? 0 : (int16_t)(outerSize - 1);
  int16_t outerStride = outerSize;
  int16_t innerFirst = (act.innerDir < 0)
                           ? 0
                           : (int16_t)(INNER_COUNT - innerSize + 1);
  int16_t innerStride = -innerSize;

  const uint32_t holdEnd = cfg::SWEEP_FILL_MS + cfg::SWEEP_HOLD_MS;
  const uint32_t offEnd = holdEnd + cfg::SWEEP_OFF_MS;

  if (local < holdEnd) {
    // Fill, then hold at full brightness.  Each ring has its own step
    // interval so both light their last LED at SWEEP_FILL_MS; the to-count
    // is clamped to the group size for the hold.
    const uint8_t outerTo = (uint8_t)(local / cfg::SWEEP_STEP_MS + 1u);
    const uint8_t innerTo = (uint8_t)(local / cfg::SWEEP_INNER_STEP_MS + 1u);
    drawSweepGroups(OUTER, OUTER_COUNT, outerFirst, outerStride, act.outerDir,
                    0, outerTo, levels);
    drawSweepGroups(INNER, INNER_COUNT, innerFirst, innerStride, act.innerDir,
                    0, innerTo, levels);
    return;
  }

  if (local < offEnd) {
    const uint32_t offT = local - holdEnd;
    const uint8_t outerOff = (uint8_t)(offT / cfg::SWEEP_STEP_MS + 1u);
    const uint8_t innerOff = (uint8_t)(offT / cfg::SWEEP_INNER_STEP_MS + 1u);
    if (!act.offFromLast) {
      // Wipe: turn off from each group's first LED, same direction as fill.
      drawSweepGroups(OUTER, OUTER_COUNT, outerFirst, outerStride,
                      act.outerDir, outerOff, (uint8_t)outerSize, levels);
      drawSweepGroups(INNER, INNER_COUNT, innerFirst, innerStride, act.innerDir,
                      innerOff, (uint8_t)innerSize, levels);
    } else {
      // Retract: turn off from each group's last LED back toward its first.
      const uint8_t outerKeep =
          (outerOff >= (uint8_t)outerSize) ? 0 : (uint8_t)(outerSize - outerOff);
      const uint8_t innerKeep =
          (innerOff >= (uint8_t)innerSize) ? 0 : (uint8_t)(innerSize - innerOff);
      drawSweepGroups(OUTER, OUTER_COUNT, outerFirst, outerStride,
                      act.outerDir, 0, outerKeep, levels);
      drawSweepGroups(INNER, INNER_COUNT, innerFirst, innerStride, act.innerDir,
                      0, innerKeep, levels);
    }
    return;
  }

  // Remaining SWEEP_DARK_MS: black pause before the next act / next effect.
}

// ---------------------------------------------------------------------------
// 7. Build-up: inner chain LED by LED, then outer, then all
// ---------------------------------------------------------------------------

void renderBuild(uint32_t t, uint8_t levels[ROWS][COLS]) {
  const uint32_t innerEnd = cfg::BUILD_INNER_MS;
  const uint32_t outerStart = innerEnd + cfg::BUILD_LAYER_GAP_MS;
  const uint32_t outerEnd = outerStart + cfg::BUILD_OUTER_MS;
  const uint32_t holdEnd = outerEnd + cfg::BUILD_HOLD_MS;

  if (t >= holdEnd) {
    // Full heart fades to black before handing over to breathing.
    uint8_t level =
        255 - smooth8(progress8(t - holdEnd, cfg::BUILD_FADE_OUT_MS));
    fillAll(level, levels);
    return;
  }

  uint8_t innerLit = INNER_COUNT;
  uint8_t outerLit = OUTER_COUNT;
  if (t < innerEnd) {
    innerLit = (uint8_t)(t / cfg::BUILD_STEP_MS + 1);
    outerLit = 0;
  } else if (t < outerStart) {
    outerLit = 0;
  } else if (t < outerEnd) {
    outerLit = (uint8_t)((t - outerStart) / cfg::BUILD_STEP_MS + 1);
  }

  lightChainPrefix(INNER, INNER_COUNT, innerLit, 255, levels);
  lightChainPrefix(OUTER, OUTER_COUNT, outerLit, 255, levels);
}

}  // namespace

// ---------------------------------------------------------------------------
// Mode table (short press order)
// ---------------------------------------------------------------------------

namespace {
const ModeInfo EFFECTS[MODE_COUNT] = {
    // name            normal                fast                 demo duration
    {"BOOT",           renderBoot,           nullptr,             cfg::DEMO_BOOT_MS},
    {"COLLISION",      renderCollision,       nullptr,             cfg::DEMO_COLLISION_MS},
    {"FLOW",           renderFlowSlow,        renderFlowFast,      cfg::DEMO_FLOW_MS},
    {"BREATH NESTED",  renderBreathNested,    nullptr,             cfg::DEMO_BREATH_MS},
    {"HEARTBEAT",      renderHeartbeatSlow,   renderHeartbeatFast, cfg::DEMO_HEARTBEAT_MS},
    {"GROUP SWEEP",    renderGroupSweep,      nullptr,             cfg::DEMO_SWEEP_MS},
    {"BUILD",          renderBuild,           nullptr,             cfg::DEMO_BUILD_MS},
};
}  // namespace

const ModeInfo &modeInfo(uint8_t mode) {
  if (mode >= MODE_COUNT) {
    mode = 0;
  }
  return EFFECTS[mode];
}

}  // namespace heart
