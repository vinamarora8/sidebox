// What the platform does for a swipe (see pager.c): it keeps pictures of two pages, and puts them
// on the screen side by side. Copying them is a lot quicker than drawing the pages, also since the
// platform can keep them in the order in which its display wants the pixels.
//
// There are two pictures, 0 and 1. Both are as big as the screen.
#pragma once

#include "lvgl.h"

#define PICTURE_BLOCK 16 // px. What's stored starts and ends at a whole number of these

typedef struct {
    // Get ready for the first swipe. Returns `size` bytes to draw a part of a page in, where
    // drawing is fast. Or NULL: there's no memory for the pictures.
    void *(*prepare)(uint32_t size);

    // A swipe starts. From now on, LVGL's objects don't get to the screen. What's on it right now
    // becomes picture `i`.
    void (*begin)(int i);

    // `part` (RGB565) is what picture `i` looks like at `x`, `y`
    void (*store)(int i, const lv_draw_buf_t *part, int32_t x, int32_t y);

    // Make the next frame: picture `left`, moved to the left by `past` px, and the other one next
    // to it. All of both that's on the screen then has to be stored.
    void (*compose)(int left, int32_t past);

    // Draw `part` (ARGB8888) in front of them, at `x`, `y` on the screen
    void (*blend)(const lv_draw_buf_t *part, int32_t x, int32_t y);

    // Put the frame on the screen, and wait until it's time for the next one
    void (*show)(void);

    // The swipe is over. The last frame stays on the screen until LVGL has drawn everything again.
    void (*end)(void);
} ui_pictures_t;
