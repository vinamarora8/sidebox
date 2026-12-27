#include "swipe.h"

#include <string.h>

#define SIDE 720

static lv_draw_buf_t *pictures[2], *frame;
static lv_obj_t *image; // shows `frame`

static lv_draw_buf_t *new_picture(void)
{
    return lv_draw_buf_create(SIDE, SIDE, LV_COLOR_FORMAT_RGB565, 0);
}

static void *prepare(uint32_t size)
{
    pictures[0] = new_picture();
    pictures[1] = new_picture();
    frame = new_picture();
    image = lv_image_create(lv_layer_sys());
    lv_image_set_src(image, frame);
    lv_obj_set_hidden(image, true);
    return lv_malloc(size);
}

static uint16_t *pixels(const lv_draw_buf_t *of, int32_t x, int32_t y)
{
    return (uint16_t *)lv_draw_buf_goto_xy(of, (uint32_t)x, (uint32_t)y);
}

static void copy(const lv_draw_buf_t *from, int32_t from_x, int32_t from_y, lv_draw_buf_t *to,
                 int32_t to_x, int32_t to_y, int32_t w, int32_t h)
{
    for (int32_t row = 0; row < h; row++) {
        memcpy(pixels(to, to_x, to_y + row), pixels(from, from_x, from_y + row),
               (size_t)w * sizeof(uint16_t));
    }
}

static void begin(int i)
{
    lv_snapshot_take_to_draw_buf(lv_screen_active(), LV_COLOR_FORMAT_RGB565, pictures[i]);
}

static void store(int i, const lv_draw_buf_t *part, int32_t x, int32_t y)
{
    LV_ASSERT(x % PICTURE_BLOCK == 0 && y % PICTURE_BLOCK == 0);
    LV_ASSERT(part->header.w % PICTURE_BLOCK == 0 && part->header.h % PICTURE_BLOCK == 0);
    copy(part, 0, 0, pictures[i], x, y, part->header.w, part->header.h);
}

static void compose(int left, int32_t past)
{
    copy(pictures[left], past, 0, frame, 0, 0, SIDE - past, SIDE);
    copy(pictures[!left], 0, 0, frame, SIDE - past, 0, past, SIDE);
}

static void blend(const lv_draw_buf_t *part, int32_t x, int32_t y)
{
    for (int32_t row = 0; row < part->header.h; row++) {
        const lv_color32_t *from = lv_draw_buf_goto_xy(part, 0, (uint32_t)row);
        uint16_t *to = pixels(frame, x, y + row);
        for (int32_t i = 0; i < part->header.w; i++) {
            to[i] = lv_color_16_16_mix(
                lv_color_to_u16(lv_color_make(from[i].red, from[i].green, from[i].blue)), to[i],
                from[i].alpha);
        }
    }
}

static void show(void)
{
    lv_obj_set_hidden(image, false);
    lv_obj_invalidate(image);
}

static void end(void)
{
    lv_obj_set_hidden(image, true);
}

const ui_pictures_t sim_pictures = {
    .prepare = prepare,
    .begin = begin,
    .store = store,
    .compose = compose,
    .blend = blend,
    .show = show,
    .end = end,
};
