#pragma once

#include <stddef.h>
#include <stdint.h>

#include "lvgl.h"

// Decode a PNG (e.g. one embedded with EMBED_FILES) into a raw ARGB8888 LVGL image in PSRAM.
// Returns NULL on failure. The image is never freed.
const lv_image_dsc_t *png_image_decode(const uint8_t *png, size_t len);
