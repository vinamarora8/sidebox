// Reading PNG files, and drawing the sample images (covers, icons) from circles
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "lvgl.h"

// The whole file, NULL if it can't be read. Free it with free().
unsigned char *read_file(const char *path, size_t *len);

// A PNG file as an LVGL image source. LVGL's PNG decoder (LV_USE_LODEPNG) decodes it when
// drawn. The file's bytes are kept for the lifetime of the program.
const lv_image_dsc_t *png_image(const char *path);

// A PNG as side^2 RGB565 pixels. False if it can't be read.
bool png_pixels(const char *path, int side, uint16_t *out);

uint16_t rgb565(unsigned r, unsigned g, unsigned b);

typedef struct {
    int x, y, r;
    uint32_t color; // 0xRRGGBB
} circle_t;

// How much of the pixel at (x, y) the circle covers, 0 to 255
uint8_t circle_cover(const circle_t *c, float x, float y);

// The circle's color over `under`, with a smooth edge
lv_color_t over_circle(lv_color_t under, const circle_t *c, float x, float y);
