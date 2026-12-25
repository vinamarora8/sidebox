// The display: starts it, turned the way the Mac wants (`rotation` in docs/protocol.md). LVGL draws
// on it, except during a swipe (swipe.c).
#pragma once

#include <stdint.h>

#include "lvgl.h"

// Start the display and touch. NULL if that failed.
lv_display_t *display_start(void);

// Turn the picture clockwise: 0, 90, 180 or 270 degrees, counted from how the panel is built in.
// Restarts the board if that's not how it is now. Call with the LVGL lock held.
void display_set_rotation(int32_t degrees);

// How far it is turned now
int32_t display_rotation(void);

// How many frames went to the display since the start
uint32_t display_frame_count(void);

// --- Drawing without LVGL: swipe.c does that, with the display lock held all the time. A
// framebuffer has the pixels (RGB565) in the panel's order, so they are turned.

// LVGL stops drawing. Returns what's on the screen now, which has to stay as it is for now.
const void *display_take(void);

// A framebuffer that isn't in use, to draw the next frame in
void *display_next_frame(void);

// Put it on the screen, and wait until it's time to make the next one: once it's there, or at once
// if it's late. Its cache is written back.
void display_show(void *framebuffer);

// The framebuffer that has to be on the screen before display_give_back(). It isn't in use now,
// unless it's the one that was shown last.
void *display_last_frame(void);

// LVGL goes on, and draws everything again
void display_give_back(void);
