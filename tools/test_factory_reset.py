"""Exercise the factory reset C code with persistent storage and failure stubs."""

import json
from pathlib import Path
import subprocess
import tempfile


TEST_SOURCE = r"""
#include <assert.h>
#include <setjmp.h>
#include <stdio.h>
#include "eeconfig.h"
#include "factory_reset.h"

uint8_t wl_cache[WL_VIRTUAL_SIZE];
static uint8_t storage[WL_VIRTUAL_SIZE];
static unsigned erases, writes, fail_write;
static bool fail_erase;
static jmp_buf fatal;

void board_error_handler(void) { longjmp(fatal, 1); }
bool migration_try_migrate(void) { return false; }

bool wear_leveling_read(uint32_t addr, void *buf, uint32_t len) {
  assert(addr + len <= sizeof(wl_cache));
  memcpy(buf, wl_cache + addr, len);
  return true;
}
bool wear_leveling_write(uint32_t addr, const void *buf, uint32_t len) {
  assert(addr + len <= sizeof(wl_cache));
  writes++;
  memcpy(wl_cache + addr, buf, len);
  if (writes == fail_write) {
    // Model an interrupted write, including a partially written marker.
    memcpy(storage + addr, buf, len / 2);
    return false;
  }
  memcpy(storage + addr, buf, len);
  return true;
}
bool wear_leveling_erase(void) {
  erases++;
  memset(wl_cache, 0xff, sizeof(wl_cache));
  if (fail_erase)
    return false;
  memset(storage, 0xff, sizeof(storage));
  return true;
}
static void reboot(void) {
  memcpy(wl_cache, storage, sizeof(wl_cache));
  eeconfig_init();
}
static void seed_old_settings(int fill) {
  memset(storage, fill, sizeof(storage));
  erases = writes = fail_write = 0;
  fail_erase = false;
  reboot();
  eeconfig_options_t options = eeconfig->options;
  options.profile_tones_disabled = true;
  assert(EECONFIG_WRITE(options, &options));
  const uint8_t profile = 1;
  assert(EECONFIG_WRITE(current_profile, &profile));
  const uint16_t threshold = 1234;
  assert(EECONFIG_WRITE(bottom_out_threshold[0], &threshold));
  const uint8_t keycode = 42;
  assert(EECONFIG_WRITE(profiles[0].keymap[0][0], &keycode));
  writes = 0;
}
static void assert_defaults(void) {
  assert(!eeconfig->options.profile_tones_disabled);
  assert(eeconfig->current_profile == 0);
  assert(eeconfig->bottom_out_threshold[0] == 0);
  assert(eeconfig->profiles[0].keymap[0][0] == 0);
  assert(eeconfig->profiles[0].actuation_map[0].actuation_point == DEFAULT_ACTUATION_POINT);
  for (unsigned p = 0; p < NUM_PROFILES; p++)
    for (unsigned n = 0; n < NUM_MACRO_NODES; n++)
      assert(eeconfig->profiles[p].macros[n].next == MACRO_NODE_NONE);
}
int main(void) {
  const int fills[] = {0xff, 0, 0xa5};
  unsigned reset_writes = 0;
  for (unsigned i = 0; i < sizeof(fills) / sizeof(fills[0]); i++) {
    seed_old_settings(fills[i]);
    assert(factory_reset_once());
    assert(erases == 1);
    assert_defaults();
    reset_writes = writes;

    eeconfig_options_t options = eeconfig->options;
    options.profile_tones_disabled = true;
    assert(EECONFIG_WRITE(options, &options));
    const uint8_t keycode = 99;
    assert(EECONFIG_WRITE(profiles[0].keymap[0][0], &keycode));
    unsigned saved_writes = writes;
    for (unsigned boot = 0; boot < 100; boot++) {
      reboot();
      assert(!factory_reset_once());
      assert(eeconfig->options.profile_tones_disabled);
      assert(eeconfig->profiles[0].keymap[0][0] == 99);
      assert(erases == 1 && writes == saved_writes);
    }
    // A user-requested configuration reset does not rearm the factory reset.
    assert(eeconfig_reset());
    reboot();
    assert(!factory_reset_once());
    assert(erases == 1);
  }

  seed_old_settings(0xff);
  fail_erase = true;
  if (setjmp(fatal) == 0) {
    factory_reset_once();
    assert(false && "Erase failure must stop startup");
  }
  assert(writes == 0);
  fail_erase = false;
  reboot();
  assert(factory_reset_once());
  assert_defaults();

  // Fail each write in turn, including the completion marker. After reboot,
  // initialization must retry rather than trust partially reset settings.
  for (unsigned failure = 1; failure <= reset_writes; failure++) {
    seed_old_settings(0xff);
    fail_write = failure;
    if (setjmp(fatal) == 0) {
      factory_reset_once();
      assert(false && "Write failure must stop startup");
    }
    fail_write = 0;
    reboot();
    assert(factory_reset_once());
    assert_defaults();
    reboot();
    assert(!factory_reset_once());
  }
  puts("First reset, 100 later boots, saved settings, manual reset and storage failure recovery passed");
  return 0;
}
"""


def main():
    root = Path(__file__).resolve().parents[1]
    for board in ("seneca", "cato"):
        kb = json.loads((root / "keyboards" / board / "keyboard.json").read_text())["keyboard"]
        defines = {
            "NUM_PROFILES": kb["num_profiles"], "NUM_LAYERS": kb["num_layers"],
            "NUM_KEYS": kb["num_keys"], "NUM_ADVANCED_KEYS": kb["num_advanced_keys"],
            "NUM_DYNAMIC_KEYSTROKE_MAX_BINDINGS": "4", "NUM_MACRO_NODES": "128",
            "WL_VIRTUAL_SIZE": "8192", "WL_WRITE_LOG_SIZE": "65536",
            "FLASH_SIZE": "524288", "DEFAULT_CALIBRATION": "{2400, 650}",
            "DEFAULT_KEYMAPS": "{{{0}}}",
        }
        with tempfile.TemporaryDirectory(prefix="libhmk-factory-reset-test-") as tmp:
            work = Path(tmp)
            (work / "config.h").write_text("\n".join(
                f"#define {key} {value}" for key, value in defines.items()
            ) + "\n")
            (work / "hardware").mkdir()
            (work / "hardware/hardware.h").write_text("void board_error_handler(void);\n")
            (work / "test.c").write_text(TEST_SOURCE)
            subprocess.run([
                "cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                "-I", str(work), "-I", str(root / "include"),
                str(work / "test.c"), str(root / "src/eeconfig.c"),
                str(root / "src/factory_reset.c"), "-o", str(work / "test"),
            ], check=True)
            print(board, flush=True)
            subprocess.run([str(work / "test")], check=True)


if __name__ == "__main__":
    main()
