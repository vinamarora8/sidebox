// sidebox UI: the shell (ui.c), the backdrop and every widget (widgets/). Plain LVGL with no
// platform code, so it builds for the board (firmware/) and the desktop simulator (sim/).
//
// The platform feeds in messages from the Mac helper and sends out the actions the UI produces;
// see docs/protocol.md. Not thread-safe: call everything with the LVGL lock held.
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "cJSON.h"
#include "lvgl.h"
#include "pictures.h"

typedef struct {
    const void *logo; // LVGL image source for the "waiting for the Mac" screen, or NULL
    void (*send)(const cJSON *msg);        // send a message ({"action": ...}) to the Mac helper
    void (*set_rotation)(int32_t degrees); // turn the screen clockwise: 0, 90, 180 or 270. Called
                                           // with every layout, so mostly nothing changes
    void (*show_fps)(bool show);           // show the fps counter or hide it. Also called with
                                           // every layout. It's hidden until then
    const ui_pictures_t *pictures;         // for swiping between pages
} ui_platform_t;

// Build the UI on the active screen. `platform` must outlive the UI.
void ui_init(const ui_platform_t *platform);

// A JSON message from the Mac: {"topic": ..., ...}
void ui_on_message(const cJSON *msg);

// A BLOB from the Mac: its JSON header ({"topic": ..., ...}) and binary data. `data` is only
// valid during the call.
void ui_on_blob(const cJSON *header, const uint8_t *data, size_t len);
