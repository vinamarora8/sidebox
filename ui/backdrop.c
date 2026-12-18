// Backdrop: what's behind the widgets. The Mac decides what that is (blurred album art, or a
// color) and sends it finished, so the board only shows the last one it got.
//
// Topics: backdrop.color, backdrop.image. See "Backdrop" in docs/protocol.md.

#include "backdrop.h"

#include <ctype.h>
#include <stdlib.h>
#include <string.h>

#include "mac_image.h"
#include "theme.h"
#include "widget.h"

#define BACKDROP_SIDE 720 // px; the whole screen. The helper sends it at this size

static mac_image_t image;
static lv_obj_t *box; // its background is the color, under the image

// "#rrggbb", or false. Only hex digits: strtoul() alone would also take "+", "0x" or spaces
static bool parse_color(const char *text, lv_color_t *color)
{
    if (text[0] != '#' || strlen(text) != 7) {
        return false;
    }
    for (const char *digit = text + 1; *digit; digit++) {
        if (!isxdigit((unsigned char)*digit)) {
            return false;
        }
    }
    *color = lv_color_hex((uint32_t)strtoul(text + 1, NULL, 16));
    return true;
}

// LVGL cuts off the bits that RGB565 has no room for, which can tint a dark color: #07080b has
// no red left at all, so it looks green. Rounding to the nearest keeps it gray.
static uint8_t nearest(uint8_t channel, int bits)
{
    const int max = (1 << bits) - 1;
    const int level = (channel * max + 127) / 255;
    return (uint8_t)(level << (8 - bits) | level >> (2 * bits - 8));
}

static lv_color_t nearest_on_panel(lv_color_t c)
{
    return lv_color_make(nearest(c.red, 5), nearest(c.green, 6), nearest(c.blue, 5));
}

void backdrop_on_message(const char *topic, const cJSON *msg)
{
    if (strcmp(topic, "backdrop.color") != 0) {
        return;
    }
    lv_color_t color;
    if (!parse_color(ui_json_str(msg, "color", ""), &color)) {
        LV_LOG_WARN("ignoring a backdrop.color that isn't #rrggbb");
        return;
    }
    mac_image_clear(&image);
    lv_obj_set_style_bg_color(box, nearest_on_panel(color), 0);
}

void backdrop_on_blob(const char *topic, const cJSON *header, const uint8_t *data, size_t len)
{
    if (strcmp(topic, "backdrop.image") == 0) {
        mac_image_update(&image, BACKDROP_SIDE, LV_COLOR_FORMAT_RGB565, header, data, len);
    }
}

// It's a big image that every redraw starts from, so it never moves or fades: a new one just
// cuts in. LVGL starts a redraw from the topmost object that covers it, so the color under the
// image costs nothing.
void backdrop_create(lv_obj_t *root)
{
    box = root;
    lv_obj_set_style_bg_opa(box, LV_OPA_COVER, 0);
    lv_obj_set_style_bg_color(box, lv_color_hex(THEME_SCREEN), 0); // until the Mac says
    mac_image_init(&image);
    lv_obj_t *backdrop = lv_image_create(box);
    lv_image_bind_src(backdrop, image.subject);
}
