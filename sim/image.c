#include "image.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>

#include "lvgl_private.h" // lv_image_decoder_dsc_t internals (decoded pixels)

unsigned char *read_file(const char *path, size_t *len)
{
    FILE *f = fopen(path, "rb");
    if (!f) {
        return NULL;
    }
    fseek(f, 0, SEEK_END);
    *len = (size_t)ftell(f);
    fseek(f, 0, SEEK_SET);
    unsigned char *buf = malloc(*len);
    if (buf && fread(buf, 1, *len, f) != *len) {
        free(buf);
        buf = NULL;
    }
    fclose(f);
    return buf;
}

const lv_image_dsc_t *png_image(const char *path)
{
    size_t len;
    unsigned char *png = read_file(path, &len);
    if (!png) {
        fprintf(stderr, "can't read %s\n", path);
        return NULL;
    }
    lv_image_dsc_t *dsc = calloc(1, sizeof(*dsc));
    dsc->header.magic = LV_IMAGE_HEADER_MAGIC;
    dsc->header.cf = LV_COLOR_FORMAT_RAW_ALPHA; // "encoded data, let a decoder handle it"
    dsc->data_size = (uint32_t)len;
    dsc->data = png;
    return dsc;
}

uint16_t rgb565(unsigned r, unsigned g, unsigned b)
{
    return (uint16_t)(((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3));
}

bool png_pixels(const char *path, int side, uint16_t *out)
{
    // Decode through LVGL: gives ARGB8888 pixels (B, G, R, A in memory)
    lv_image_decoder_dsc_t dec;
    const lv_image_dsc_t *png = png_image(path);
    if (!png || lv_image_decoder_open(&dec, png, NULL) != LV_RESULT_OK) {
        fprintf(stderr, "can't decode %s\n", path);
        return false;
    }
    const lv_draw_buf_t *src = dec.decoded;
    for (int y = 0; y < side; y++) {
        for (int x = 0; x < side; x++) { // nearest-neighbor resize
            const uint8_t *p = src->data + (y * src->header.h / side) * src->header.stride +
                               (x * src->header.w / side) * 4;
            out[y * side + x] = rgb565(p[2], p[1], p[0]);
        }
    }
    lv_image_decoder_close(&dec);
    return true;
}

uint8_t circle_cover(const circle_t *c, float x, float y)
{
    float cover = c->r - hypotf(x - c->x, y - c->y) + 0.5f;
    return (uint8_t)((cover < 0 ? 0 : cover > 1 ? 1 : cover) * 255);
}

lv_color_t over_circle(lv_color_t under, const circle_t *c, float x, float y)
{
    return lv_color_mix(lv_color_hex(c->color), under, circle_cover(c, x, y));
}
