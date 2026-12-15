// The display: starts it, turned the way the Mac wants (`rotation` in docs/protocol.md).
#pragma once

#include <stdint.h>

#include "lvgl.h"

// Start the display and touch. NULL if that failed.
lv_display_t *display_start(void);

// Turn the picture clockwise: 0, 90, 180 or 270 degrees, counted from how the panel is built in.
// Restarts the board if that's not how it is now. Call with the LVGL lock held.
void display_set_rotation(int32_t degrees);
