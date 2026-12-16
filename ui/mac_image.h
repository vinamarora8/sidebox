// An image from the Mac that stays on screen: a BLOB of pixels, copied out of its message.
#pragma once

#include "widget.h"

typedef struct {
    lv_subject_t *subject; // const lv_image_dsc_t *, NULL while there is none
    uint8_t *buf;
    // Two that alternate, so the subject always gets a new pointer and the image object reloads
    lv_image_dsc_t dsc[2];
    int idx;
} mac_image_t;

void mac_image_init(mac_image_t *image);

// Give back its memory. The image objects that show it have to be gone already
void mac_image_free(mac_image_t *image);

// Show nothing, until the next mac_image_update()
void mac_image_clear(mac_image_t *image);

// Take the image in a BLOB, which must be `side` pixels wide and tall, and have this format:
// RGB565, or RGB565A8 if it can be see-through. Both have to be the same every time. Returns
// whether it's a new one.
bool mac_image_update(mac_image_t *image, int32_t side, lv_color_format_t format,
                      const cJSON *header, const uint8_t *data, size_t len);
