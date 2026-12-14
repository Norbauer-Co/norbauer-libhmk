#include "factory_reset.h"

#include "eeconfig.h"
#include "hardware/hardware.h"

// Factory-build marker in unused virtual storage, outside the upstream config.
// Ordinary settings writes and configuration resets leave this marker intact.
static const uint32_t factory_reset_done[] = {0x4E425231, 0xB1BDADCE};
#define FACTORY_RESET_MARKER_ADDR (WL_VIRTUAL_SIZE - sizeof(factory_reset_done))

_Static_assert(sizeof(eeconfig_t) <= FACTORY_RESET_MARKER_ADDR,
               "Factory marker must not overlap keyboard configuration");

bool factory_reset_once(void) {
  uint32_t marker[2];
  if (!wear_leveling_read(FACTORY_RESET_MARKER_ADDR, marker, sizeof(marker)))
    board_error_handler();

  if (memcmp(marker, factory_reset_done, sizeof(marker)) == 0)
    return false;

  // Erase only persistent settings; the running firmware and ROM are untouched.
  // Write the completion marker last so an interrupted reset can be retried.
  if (!wear_leveling_erase() || !eeconfig_reset() ||
      !wear_leveling_write(FACTORY_RESET_MARKER_ADDR, factory_reset_done,
                           sizeof(factory_reset_done)))
    board_error_handler();

  return true;
}
