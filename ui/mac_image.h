// An image from the Mac that a view keeps on screen: a BLOB of RGB565 pixels, copied out of its
// message.
#pragma once

#include "view.h"

typedef struct {
    lv_subject_t *subject; // const lv_image_dsc_t *, NULL until the first one arrives
    uint8_t *buf;
    // Two that alternate, so the subject always gets a new pointer and the image widget reloads
    lv_image_dsc_t dsc[2];
    int idx;
} mac_image_t;

void mac_image_init(mac_image_t *image);

// Take the image in a BLOB, which must be `side` pixels wide and tall. Returns whether it's a new
// one.
bool mac_image_update(mac_image_t *image, int32_t side, const cJSON *header, const uint8_t *data,
                      size_t len);
