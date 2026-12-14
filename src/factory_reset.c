#include "factory_reset.h"

#include "eeconfig.h"
#include "hardware/hardware.h"

// The linker reserves a word in the firmware's first flash sector and exports
// its flash-relative offset as an absolute symbol. Reprogramming the firmware
// restores the pending value even when the settings flash is preserved.
extern const uint8_t _factory_reset_marker_offset;

bool factory_reset_once(void) {
  const uint32_t marker_addr =
      (uint32_t)(uintptr_t)&_factory_reset_marker_offset;
  uint32_t marker;
  if (!flash_read(marker_addr, &marker, 1))
    board_error_handler();

  if (marker == 0)
    return false;

  // Erase settings only. Program the reserved marker to zero after all defaults
  // are saved; this needs no erase of the firmware sector while it is running.
  const uint32_t done = 0;
  if (!wear_leveling_erase() || !eeconfig_reset() ||
      !flash_write(marker_addr, &done, 1))
    board_error_handler();

  return true;
}
