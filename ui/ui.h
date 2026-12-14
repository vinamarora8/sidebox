// Now Playing UI. Pure LVGL with no platform code, so the same file builds for the board
// (firmware/) and for the desktop simulator (sim/).
//
// Not thread-safe: call everything with the LVGL lock held (the simulator is single-threaded).
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "lvgl.h"

// Album art size the UI expects (px, square). The Mac helper sends art at this size.
#define UI_ART_SIDE 360

typedef struct {
    bool active;  // false: Spotify not running / nothing loaded
    bool playing;
    char title[256];
    char artist[256];
    char album[256];
    uint32_t duration_ms;
    uint32_t position_ms;
} np_state_t;

// Build the screen. `logo_src` is any LVGL image source for the idle screen (or NULL).
void ui_init(const void *logo_src);

// New playback state. Send it at least every few seconds: the UI shows "Waiting for the
// Mac..." after 5s without one. The progress bar is interpolated in between.
void ui_set_state(const np_state_t *s);

// Playback controls the user can trigger by touch
typedef enum {
    UI_ACTION_PREV,
    UI_ACTION_PLAY_PAUSE,
    UI_ACTION_NEXT,
} ui_action_t;

// Called (in the LVGL task) when the user taps a control or swipes the album art.
typedef void (*ui_action_cb_t)(ui_action_t action);
void ui_set_action_cb(ui_action_cb_t cb);

// New album art: w*h RGB565 pixels, plus a background tint (0xRRGGBB).
// `rgb565` must stay valid until the next ui_set_art() call.
void ui_set_art(const uint8_t *rgb565, uint16_t w, uint16_t h, uint32_t bg_rgb);
