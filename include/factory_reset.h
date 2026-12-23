#pragma once

#include <stdbool.h>

// Call after eeconfig_init(). Returns true only when factory defaults were
// successfully restored on this boot. Storage failures stop startup.
#if defined(FACTORY_RESET_ON_FLASH) && FACTORY_RESET_ON_FLASH
bool factory_reset_once(void);
#else
static inline bool factory_reset_once(void) { return false; }
#endif
