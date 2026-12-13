/*
 * Wokwi custom-chip model of the IS31FL3731 (simulation only).
 *
 * It implements the subset used by this project:
 *   - I2C address 0x74
 *   - command register 0xFD (frame page 0..7, function page 0x0B)
 *   - frame registers 0x00..0x11 (LED control), 0x24..0xB3 (8-bit PWM)
 *   - function registers 0x01 (picture frame) and 0x0A (software shutdown)
 *   - 9-pin charlieplex scan on CA1..CA9, 1/9 duty, 32-step PWM
 *
 * The real chip scans at 106us with 8-bit PWM. This model uses a 5ms frame
 * (200Hz) and 32 PWM steps so that the Wokwi LED model (which averages over
 * ~100ms) renders stable brightness without excessive simulator load.
 *
 * The LED wiring in diagram.json must follow the datasheet Figure 8:
 *   Cx-y: cathode on CAx, anode on the y-th other CA pin (ascending).
 */

#include <stdint.h>
#include <stdbool.h>
#include "wokwi-api.h"

#define NUM_CA 9
#define NUM_ANODES 8
#define PWM_STEPS 32
#define SCAN_US 5000
#define TICK_US (SCAN_US / (NUM_CA * PWM_STEPS)) /* 17us */

typedef struct {
  pin_t ca[NUM_CA];
  pin_t sdb;
  uint8_t page;
  uint8_t reg;
  bool first_byte;
  uint8_t function[16];
  uint8_t frame;
  uint8_t control[8][18];
  uint8_t pwm[8][144];
  uint8_t slot;
  uint8_t sub;
  uint8_t anode_pin[NUM_ANODES];
  uint8_t threshold[NUM_ANODES];
  bool anode_on[NUM_ANODES];
  i2c_dev_t i2c;
  timer_t timer;
} chip_state_t;

/* One chip instance in this project; static state keeps the model libc-free. */
static chip_state_t g_state;

static bool led_control_on(const chip_state_t *s, uint8_t led) {
  uint8_t f = s->frame & 7;
  uint8_t x = (uint8_t)(led >> 4);       /* 0..8 */
  uint8_t col = (uint8_t)(led & 0x0F);   /* 0..15 */
  uint8_t reg = (uint8_t)(x * 2 + (col >= 8 ? 1 : 0));
  uint8_t bit = (uint8_t)(col & 7);
  if (reg >= 18) return false;
  return ((s->control[f][reg] >> bit) & 1) != 0;
}

static void write_reg(chip_state_t *s, uint8_t reg, uint8_t data) {
  if (reg == 0xFD) {          /* command/page register */
    s->page = data;
    return;
  }
  if (s->page <= 7) {
    uint8_t f = s->page;
    if (reg <= 0x11) {
      s->control[f][reg] = data;
    } else if (reg >= 0x24 && reg <= 0xB3) {
      s->pwm[f][reg - 0x24] = data;
    }
    /* 0x12..0x23 blink registers are not modelled */
  } else if (s->page == 0x0B) {
    if (reg < sizeof(s->function)) {
      s->function[reg] = data;
    }
    if (reg == 0x01) {
      s->frame = data & 0x07;
    }
  }
}

static uint8_t read_reg(chip_state_t *s, uint8_t reg) {
  if (reg == 0xFD) return s->page;
  if (s->page <= 7) {
    if (reg <= 0x11) return s->control[s->page][reg];
    if (reg >= 0x24 && reg <= 0xB3) return s->pwm[s->page][reg - 0x24];
  } else if (s->page == 0x0B) {
    if (reg < sizeof(s->function)) return s->function[reg];
  }
  return 0;
}

static bool on_connect(void *user_data, uint32_t address, bool read) {
  chip_state_t *s = (chip_state_t *)user_data;
  (void)address;
  if (!read) {
    s->first_byte = true;
  }
  return true;
}

static bool on_write(void *user_data, uint8_t data) {
  chip_state_t *s = (chip_state_t *)user_data;
  if (s->first_byte) {
    s->reg = data;
    s->first_byte = false;
  } else {
    write_reg(s, s->reg, data);
    s->reg++;
  }
  return true;
}

static uint8_t on_read(void *user_data) {
  chip_state_t *s = (chip_state_t *)user_data;
  uint8_t v = read_reg(s, s->reg);
  s->reg++;
  return v;
}

static void on_disconnect(void *user_data) {
  (void)user_data;
}

static void all_high_z(chip_state_t *s) {
  for (uint8_t i = 0; i < NUM_CA; i++) {
    pin_mode(s->ca[i], INPUT);
  }
  for (uint8_t i = 0; i < NUM_ANODES; i++) {
    s->anode_on[i] = false;
  }
}

static void scan_tick(void *user_data) {
  chip_state_t *s = (chip_state_t *)user_data;

  /* Hardware/software shutdown: blank the matrix. */
  if (!(s->function[0x0A] & 1) || pin_read(s->sdb) == LOW) {
    all_high_z(s);
    return;
  }

  uint8_t x = s->slot;

  if (s->sub == 0) {
    /* Start a new cathode slot: all pins high-Z, then CAx low. */
    for (uint8_t i = 0; i < NUM_CA; i++) {
      pin_mode(s->ca[i], INPUT);
    }
    pin_mode(s->ca[x], OUTPUT_LOW);

    /* Build the list of the 8 other pins (anode candidates). */
    uint8_t k = 0;
    for (uint8_t p = 0; p < NUM_CA; p++) {
      if (p != x) {
        s->anode_pin[k++] = p;
      }
    }

    uint8_t f = s->frame & 7;
    for (uint8_t col = 0; col < NUM_ANODES; col++) {
      uint8_t led = (uint8_t)(col + 16 * x);
      uint8_t v = led_control_on(s, led) ? s->pwm[f][led] : 0;
      s->anode_on[col] = (v != 0);
      s->threshold[col] = (uint8_t)(((uint16_t)v * PWM_STEPS + 255) / 256);
      if (s->anode_on[col]) {
        pin_mode(s->ca[s->anode_pin[col]], OUTPUT_HIGH);
      }
    }
    s->sub = 1;
  } else {
    /* Expire anodes as their PWM duty is reached. */
    for (uint8_t col = 0; col < NUM_ANODES; col++) {
      if (s->anode_on[col] && s->sub >= s->threshold[col]) {
        pin_mode(s->ca[s->anode_pin[col]], INPUT);
        s->anode_on[col] = false;
      }
    }
    s->sub++;
    if (s->sub >= PWM_STEPS) {
      /* Blank between slots to avoid ghosting on the shared CA pins. */
      all_high_z(s);
      s->sub = 0;
      s->slot++;
      if (s->slot >= NUM_CA) {
        s->slot = 0;
      }
    }
  }
}

void chip_init(void) {
  chip_state_t *s = &g_state;

  s->sdb = pin_init("SDB", INPUT);
  s->ca[0] = pin_init("CA1", INPUT);
  s->ca[1] = pin_init("CA2", INPUT);
  s->ca[2] = pin_init("CA3", INPUT);
  s->ca[3] = pin_init("CA4", INPUT);
  s->ca[4] = pin_init("CA5", INPUT);
  s->ca[5] = pin_init("CA6", INPUT);
  s->ca[6] = pin_init("CA7", INPUT);
  s->ca[7] = pin_init("CA8", INPUT);
  s->ca[8] = pin_init("CA9", INPUT);

  i2c_config_t i2c_config = {
    .address = 0x74,
    .sda = pin_init("SDA", INPUT_PULLUP),
    .scl = pin_init("SCL", INPUT_PULLUP),
    .connect = on_connect,
    .read = on_read,
    .write = on_write,
    .disconnect = on_disconnect,
    .user_data = s,
  };
  s->i2c = i2c_init(&i2c_config);

  timer_config_t timer_config = {
    .callback = scan_tick,
    .user_data = s,
  };
  s->timer = timer_init(&timer_config);
  timer_start(s->timer, TICK_US, true);
}
