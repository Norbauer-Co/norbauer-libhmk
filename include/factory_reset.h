#pragma once

#include <stdbool.h>

// Call after eeconfig_init(). Returns true only when factory defaults were
// successfully restored on this boot. Storage failures stop startup.
bool factory_reset_once(void);
