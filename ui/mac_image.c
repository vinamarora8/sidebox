#include "mac_image.h"

#include <string.h>

#include "json.h"

void mac_image_init(mac_image_t *image)
{
    image->subject = lv_subject_create(LV_SUBJECT_TYPE_POINTER);
}

void mac_image_free(mac_image_t *image)
{
    lv_subject_delete(image->subject);
    lv_free(image->buf);
}

void mac_image_clear(mac_image_t *image)
{
    if (image->dsc[image->idx].data) {
        image->dsc[image->idx].data = NULL;
        lv_subject_set_pointer(image->subject, NULL);
    }
}

bool mac_image_update(mac_image_t *image, int32_t side, lv_color_format_t format,
                      const cJSON *header, const uint8_t *data, size_t len)
{
    const bool has_alpha = format == LV_COLOR_FORMAT_RGB565A8; // a byte each, after all the pixels
    const char *want_format = has_alpha ? "rgb565a8" : "rgb565";
    int32_t w = ui_json_int(header, "w", 0);
    int32_t h = ui_json_int(header, "h", 0);
    const size_t want_len = (size_t)side * side * (has_alpha ? 3 : 2);
    if (strcmp(ui_json_str(header, "format", ""), want_format) != 0 || w != side || h != side ||
        len != want_len) {
        LV_LOG_WARN("ignoring bad %s (%dx%d, %u bytes)", ui_json_str(header, "topic", ""), (int)w,
                    (int)h, (unsigned)len);
        return false;
    }
    const uint8_t *shown = image->dsc[image->idx].data;
    if (shown && memcmp(shown, data, len) == 0) {
        return false; // the helper resends it when it reconnects
    }
    if (!image->buf) {
        image->buf = lv_malloc(len); // lands in PSRAM on the board
        if (!image->buf) {
            return false;
        }
    }
    memcpy(image->buf, data, len);

    image->idx ^= 1;
    lv_image_dsc_t *dsc = &image->dsc[image->idx];
    *dsc = (lv_image_dsc_t){ .data_size = (uint32_t)len, .data = image->buf };
    dsc->header.magic = LV_IMAGE_HEADER_MAGIC;
    dsc->header.cf = format;
    dsc->header.w = w;
    dsc->header.h = h;
    dsc->header.stride = w * 2; // of the pixels. LVGL takes half of it for the alpha
    lv_subject_set_pointer(image->subject, dsc);
    return true;
}
