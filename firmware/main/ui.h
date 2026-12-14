#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "lvgl.h"

typedef struct {
    bool active;          // false: Spotify not running / nothing loaded
    bool playing;
    char title[256];
    char artist[256];
    char album[256];
    uint32_t duration_ms;
    uint32_t position_ms;
} np_state_t;

// All ui_* functions take the display lock themselves, except ui_init (call it with the lock held).
void ui_init(void);
void ui_set_state(const np_state_t *s);
// `pixels` is RGB565, w*h. It must stay valid until the next ui_set_art() call.
void ui_set_art(const uint8_t *pixels, uint16_t w, uint16_t h, uint32_t bg_rgb);
