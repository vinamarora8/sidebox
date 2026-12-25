// Reading the fields of a message or a layout, with a fallback when the field is missing or has
// the wrong type. They don't use LVGL, so they don't need its lock
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "cJSON.h"

const char *ui_json_str(const cJSON *obj, const char *key, const char *fallback);
int32_t ui_json_int(const cJSON *obj, const char *key, int32_t fallback);
bool ui_json_bool(const cJSON *obj, const char *key, bool fallback);
