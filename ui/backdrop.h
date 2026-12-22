// What's behind every widget: an image or a color, both from the Mac. Not a widget itself: it's
// always there, and always fills the screen. The shell (ui.c) calls it directly.
#pragma once

#include "ui.h"

// The same as their namesakes in ui_widget_t
void backdrop_create(lv_obj_t *root);
void backdrop_on_message(const char *topic, const cJSON *msg);
void backdrop_on_blob(const char *topic, const cJSON *header, const uint8_t *data, size_t len);
