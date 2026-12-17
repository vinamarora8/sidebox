#pragma once

#include <stdbool.h>

#include "lvgl.h"

// Small fps counter in the top-right corner, hidden at first. Set PERF_LOG to 1 in perf.c to also
// log per-second render timings over the UART console. Call both with the display lock held.
void perf_init(lv_display_t *disp);

// Show the counter or hide it (`show_fps` in docs/protocol.md)
void perf_show_fps(bool show);
