"""Run macro regressions against the firmware C code with host-side I/O stubs."""

from pathlib import Path
import subprocess
import tempfile


TEST_SOURCE = r"""
#include <assert.h>
#include <stdio.h>
#include "advanced_keys.h"
#include "deferred_actions.h"
#include "eeconfig.h"
#include "keycodes.h"
#include "matrix.h"

uint8_t wl_cache[WL_VIRTUAL_SIZE];
key_state_t key_matrix[NUM_KEYS];
static uint32_t now;
static bool pressed[256];
static unsigned releases[256];
static eeconfig_t *config = (eeconfig_t *)wl_cache;

uint32_t timer_read(void) { return now; }
void matrix_disable_rapid_trigger(uint8_t key, bool disable) {
  assert(false && "Macros must not change rapid-trigger settings");
}
void layout_register(uint8_t key, uint8_t keycode) { pressed[keycode] = true; }
void layout_unregister(uint8_t key, uint8_t keycode) {
  pressed[keycode] = false;
  releases[keycode]++;
}
bool deferred_action_push(const deferred_action_t *action) {
  assert(false && "Macros must not use the deferred-action queue");
  return false;
}
bool migration_try_migrate(void) {
  assert(false && "This test starts from a fresh configuration");
  return false;
}
bool wear_leveling_write(uint32_t addr, const void *buf, uint32_t len) {
  assert(addr + len <= sizeof(wl_cache));
  memcpy(wl_cache + addr, buf, len);
  return true;
}

static void event(uint8_t type) {
  const advanced_key_event_t event = {.type = type, .key = 0, .ak_index = 0};
  advanced_key_process(&event);
}
static void tick(void) {
  now++;
  advanced_key_tick(false);
}
static void setup(void) {
  memset(wl_cache, 0, sizeof(wl_cache));
  memset(pressed, 0, sizeof(pressed));
  memset(releases, 0, sizeof(releases));
  now = 0;
  eeconfig = config;
  assert(eeconfig_reset());
  for (unsigned p = 0; p < NUM_PROFILES; p++)
    for (unsigned i = 0; i < NUM_MACRO_NODES; i++) {
      assert(config->profiles[p].macros[i].action == MACRO_ACTION_NONE);
      assert(config->profiles[p].macros[i].next == MACRO_NODE_NONE);
    }
  config->profiles[0].tick_rate = 1;
  config->profiles[0].advanced_keys[0] =
      (advanced_key_t){.type = AK_TYPE_MACRO, .key = 0, .macro = {.head = 1}};
  config->profiles[0].macros[0] =
      (macro_node_t){.keycode = KC_B, .action = MACRO_ACTION_PRESS,
                     .next = MACRO_NODE_NONE};
  config->profiles[0].macros[1] =
      (macro_node_t){.keycode = KC_A, .action = MACRO_ACTION_TAP, .next = 2};
  config->profiles[0].macros[2] =
      (macro_node_t){.keycode = KC_A, .action = MACRO_ACTION_TAP,
                     .next = MACRO_NODE_NONE};
  advanced_key_init();
}

int main(void) {
  setup();
  tick();
  tick();
  assert(!pressed[KC_A] && !pressed[KC_B]);

  // Consecutive taps must expose a released state between matrix scans.
  event(AK_EVENT_TYPE_PRESS);
  assert(pressed[KC_A]);
  tick();
  assert(!pressed[KC_A]);
  tick();
  assert(pressed[KC_A]);
  tick();
  assert(!pressed[KC_A] && releases[KC_A] == 2);
  event(AK_EVENT_TYPE_RELEASE);
  tick();
  assert(!pressed[KC_B]);

  // Releasing the trigger during a tap must release its output immediately.
  setup();
  event(AK_EVENT_TYPE_PRESS);
  event(AK_EVENT_TYPE_RELEASE);
  assert(!pressed[KC_A] && releases[KC_A] == 1);
  tick();
  assert(!pressed[KC_A] && !pressed[KC_B]);

  // Configuration/profile changes stop taps and leave all macros idle.
  setup();
  event(AK_EVENT_TYPE_PRESS);
  advanced_key_clear();
  assert(!pressed[KC_A] && releases[KC_A] == 1);
  tick();
  tick();
  assert(!pressed[KC_A] && !pressed[KC_B]);

  // A repeated PRESS must not leave a duplicate entry after RELEASE.
  setup();
  config->profiles[0].macros[1].action = MACRO_ACTION_PRESS;
  config->profiles[0].macros[2].action = MACRO_ACTION_PRESS;
  config->profiles[0].macros[2].next = 3;
  config->profiles[0].macros[3] =
      (macro_node_t){.keycode = KC_A, .action = MACRO_ACTION_RELEASE,
                     .next = MACRO_NODE_NONE};
  event(AK_EVENT_TYPE_PRESS);
  tick();
  tick();
  event(AK_EVENT_TYPE_RELEASE);
  assert(!pressed[KC_A] && releases[KC_A] == 1);

  puts("Macro defaults, idle state, repeated taps, cancellation and cleanup passed");
  return 0;
}
"""


def main():
    root = Path(__file__).resolve().parents[1]
    defines = {
        "NUM_PROFILES": "2", "NUM_LAYERS": "1", "NUM_KEYS": "2",
        "NUM_ADVANCED_KEYS": "2", "NUM_DYNAMIC_KEYSTROKE_MAX_BINDINGS": "4",
        "NUM_MACRO_NODES": "4", "WL_VIRTUAL_SIZE": "8192",
        "WL_WRITE_LOG_SIZE": "4096", "FLASH_SIZE": "32768",
        "DEFAULT_CALIBRATION": "{0}", "DEFAULT_KEYMAPS": "{{{0}}}",
    }
    with tempfile.TemporaryDirectory(prefix="libhmk-macro-test-") as directory:
        work = Path(directory)
        (work / "config.h").write_text("\n".join(
            f"#define {key} {value}" for key, value in defines.items()
        ) + "\n")
        (work / "hardware").mkdir()
        (work / "hardware/hardware.h").write_text(
            "#include <stdint.h>\nuint32_t timer_read(void);\n"
            "static inline uint32_t timer_elapsed(uint32_t since) {\n"
            "  return timer_read() - since;\n}\n"
        )
        test = work / "test.c"
        test.write_text(TEST_SOURCE)
        binary = work / "test"
        subprocess.run([
            "cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
            "-Wno-unused-parameter", "-I", str(work), "-I", str(root / "include"),
            str(test), str(root / "src/advanced_keys.c"),
            str(root / "src/eeconfig.c"), "-o", str(binary),
        ], check=True)
        subprocess.run([str(binary)], check=True)


if __name__ == "__main__":
    main()
