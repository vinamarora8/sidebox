#include "png_image.h"

#include <stdlib.h>

#include "esp_heap_caps.h"
#include "esp_log.h"
#include "png.h"

static const char *TAG = "png";

// Decoding once at boot is also what makes images fast to draw: raw pixels read straight from
// flash (DIO @ 40MHz on this board) took ~25ms/frame, while PSRAM is much faster.
const lv_image_dsc_t *png_image_decode(const uint8_t *png, size_t len)
{
    png_image img = { .version = PNG_IMAGE_VERSION };
    if (!png_image_begin_read_from_memory(&img, png, len)) {
        ESP_LOGE(TAG, "%s", img.message);
        return NULL;
    }
    img.format = PNG_FORMAT_BGRA; // LVGL's ARGB8888 byte order in memory

    size_t size = PNG_IMAGE_SIZE(img);
    void *pixels = heap_caps_malloc(size, MALLOC_CAP_SPIRAM);
    lv_image_dsc_t *dsc = calloc(1, sizeof(*dsc));
    if (pixels == NULL || dsc == NULL || !png_image_finish_read(&img, NULL, pixels, 0, NULL)) {
        ESP_LOGE(TAG, "decode failed (%s)", img.message);
        png_image_free(&img);
        free(pixels);
        free(dsc);
        return NULL;
    }

    dsc->header.magic = LV_IMAGE_HEADER_MAGIC;
    dsc->header.cf = LV_COLOR_FORMAT_ARGB8888;
    dsc->header.w = img.width;
    dsc->header.h = img.height;
    dsc->header.stride = img.width * 4;
    dsc->data_size = size;
    dsc->data = pixels;
    return dsc;
}
