// Interface between the shell (ui.c) and feature views (views/*.c).
//
// A view is one self-contained feature: it builds its own widgets, keeps its own state (LVGL
// subjects), handles the topics it cares about and sends actions. Views never reach into each
// other; everything goes through messages.
#pragma once

#include <stdbool.h>

#include "ui.h"

typedef struct {
    const char *name;

    // Build the view inside `root`: a container owned by the shell, placed and sized by `layout`
    // in ui.c. It isn't clickable, so touches that miss the view's own widgets reach the views
    // under it. To draw outside it, set LV_OBJ_FLAG_OVERFLOW_VISIBLE on it and say how far with
    // lv_obj_set_ext_draw_size(): LVGL still clips at the edge with only the flag.
    void (*create)(lv_obj_t *root);

    // A message from the Mac. Every view sees every topic and ignores the ones it doesn't use.
    // Optional.
    void (*on_message)(const char *topic, const cJSON *msg);

    // A BLOB from the Mac. `data` is only valid during the call: copy what you keep. Optional.
    void (*on_blob)(const char *topic, const cJSON *header, const uint8_t *data, size_t len);
} ui_view_t;

// Send {"action": action, ...params} to the Mac helper. `params` is an object or NULL; it is
// consumed (its items move into the message).
void ui_send_action(const char *action, cJSON *params);

// Reading message fields, with a fallback when the field is missing or has the wrong type
const char *ui_json_str(const cJSON *obj, const char *key, const char *fallback);
int32_t ui_json_int(const cJSON *obj, const char *key, int32_t fallback);
bool ui_json_bool(const cJSON *obj, const char *key, bool fallback);
