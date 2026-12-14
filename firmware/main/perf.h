#pragma once

#include "lvgl.h"

// Small fps counter in the top-right corner. Set PERF_LOG to 1 in perf.c to also log
// per-second render timings over the UART console. Call with the display lock held.
void perf_init(lv_display_t *disp);
