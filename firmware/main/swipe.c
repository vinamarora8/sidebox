// The pictures are turned like the panel, so that a frame only takes copying: ~7ms for the whole
// screen. LVGL takes ~29ms to do the same, since it draws a strip at a time, which then has to be
// turned.
//
// Two engines do the work, and the CPU waits for them:
// - The pixel accelerator (PPA) turns what's stored in a picture.
// - The 2D-DMA copies from the pictures to the framebuffer. Nothing else on the chip is as fast.

#include "swipe.h"

#include "display.h"
#include "driver/ppa.h"
#include "esp_async_fbcpy.h"
#include "esp_cache.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"

static const char *TAG = "swipe";

#define SIDE       720 // px; the screen
#define SIZE       (SIDE * SIDE * sizeof(uint16_t))
#define CACHE_LINE 64

static uint16_t *pictures[2];
static uint16_t *frame; // the framebuffer that the next one is made in

static ppa_client_handle_t turner;
static esp_async_fbcpy_handle_t copier;
static SemaphoreHandle_t copied;

/* --- Turning ----------------------------------------------------------------------------- */

typedef struct {
    int32_t x, y;
} point_t;

// Where a pixel of the screen is on the panel
static point_t on_panel(int32_t x, int32_t y)
{
    switch (display_rotation()) {
    case 90:
        return (point_t){ SIDE - 1 - y, x };
    case 180:
        return (point_t){ SIDE - 1 - x, SIDE - 1 - y };
    case 270:
        return (point_t){ y, SIDE - 1 - x };
    default:
        return (point_t){ x, y };
    }
}

// The PPA counts the other way around
static ppa_srm_rotation_angle_t ppa_angle(void)
{
    switch (display_rotation()) {
    case 90:
        return PPA_SRM_ROTATION_ANGLE_270;
    case 180:
        return PPA_SRM_ROTATION_ANGLE_180;
    case 270:
        return PPA_SRM_ROTATION_ANGLE_90;
    default:
        return PPA_SRM_ROTATION_ANGLE_0;
    }
}

static void store(int i, const lv_draw_buf_t *part, int32_t x, int32_t y)
{
    const int32_t w = part->header.w, h = part->header.h;
    const point_t one = on_panel(x, y), other = on_panel(x + w - 1, y + h - 1);
    const ppa_srm_oper_config_t config = {
        .in = {
            .buffer = part->data,
            .pic_w = part->header.stride / sizeof(uint16_t),
            .pic_h = h,
            .block_w = w,
            .block_h = h,
            .srm_cm = PPA_SRM_COLOR_MODE_RGB565,
        },
        .out = {
            .buffer = pictures[i],
            .buffer_size = SIZE,
            .pic_w = SIDE,
            .pic_h = SIDE,
            .block_offset_x = LV_MIN(one.x, other.x),
            .block_offset_y = LV_MIN(one.y, other.y),
            .srm_cm = PPA_SRM_COLOR_MODE_RGB565,
        },
        .rotation_angle = ppa_angle(),
        .scale_x = 1,
        .scale_y = 1,
        .mode = PPA_TRANS_MODE_BLOCKING,
    };
    ESP_ERROR_CHECK(ppa_do_scale_rotate_mirror(turner, &config));
}

/* --- Copying ----------------------------------------------------------------------------- */

static bool IRAM_ATTR on_copied(esp_async_fbcpy_handle_t of, esp_async_fbcpy_event_data_t *event,
                                void *user_data)
{
    BaseType_t woken = pdFALSE;
    xSemaphoreGiveFromISR(copied, &woken);
    return woken;
}

// `count` columns of the screen, from top to bottom
static void copy_columns(const uint16_t *from, int32_t from_x, uint16_t *to, int32_t to_x,
                         int32_t count)
{
    if (count == 0) {
        return;
    }
    const point_t from_one = on_panel(from_x, 0),
                  from_other = on_panel(from_x + count - 1, SIDE - 1);
    const point_t to_one = on_panel(to_x, 0), to_other = on_panel(to_x + count - 1, SIDE - 1);
    esp_async_fbcpy_trans_desc_t copy = {
        .src_buffer = from,
        .dst_buffer = to,
        .src_buffer_size_x = SIDE,
        .src_buffer_size_y = SIDE,
        .dst_buffer_size_x = SIDE,
        .dst_buffer_size_y = SIDE,
        .src_offset_x = LV_MIN(from_one.x, from_other.x),
        .src_offset_y = LV_MIN(from_one.y, from_other.y),
        .dst_offset_x = LV_MIN(to_one.x, to_other.x),
        .dst_offset_y = LV_MIN(to_one.y, to_other.y),
        .copy_size_x = LV_ABS(from_one.x - from_other.x) + 1,
        .copy_size_y = LV_ABS(from_one.y - from_other.y) + 1,
        .pixel_format_unique_id = {
            .color_space = COLOR_SPACE_RGB,
            .pixel_format = COLOR_PIXEL_RGB565,
        },
    };
    ESP_ERROR_CHECK(esp_async_fbcpy(copier, &copy, on_copied, NULL));
    xSemaphoreTake(copied, portMAX_DELAY);
}

/* --- A swipe ----------------------------------------------------------------------------- */

static void *prepare(uint32_t size)
{
    for (int i = 0; i < 2; i++) {
        pictures[i] = heap_caps_aligned_calloc(CACHE_LINE, 1, SIZE, MALLOC_CAP_SPIRAM);
    }
    void *part = heap_caps_aligned_alloc(CACHE_LINE, size, MALLOC_CAP_INTERNAL | MALLOC_CAP_DMA);
    if (!pictures[0] || !pictures[1] || !part) {
        ESP_LOGE(TAG, "no memory for pictures of the pages");
        heap_caps_free(pictures[0]);
        heap_caps_free(pictures[1]);
        heap_caps_free(part);
        return NULL;
    }
    const esp_async_fbcpy_config_t copier_config = {};
    ESP_ERROR_CHECK(esp_async_fbcpy_install(&copier_config, &copier));
    copied = xSemaphoreCreateBinary();
    const ppa_client_config_t turner_config = { .oper_type = PPA_OPERATION_SRM };
    ESP_ERROR_CHECK(ppa_register_client(&turner_config, &turner));
    // They were cleared through the cache, and the engines go around it
    for (int i = 0; i < 2; i++) {
        ESP_ERROR_CHECK(esp_cache_msync(pictures[i], SIZE, ESP_CACHE_MSYNC_FLAG_DIR_C2M));
    }
    return part;
}

static void begin(int i)
{
    copy_columns(display_take(), 0, pictures[i], 0, SIDE);
}

static void compose(int left, int32_t past)
{
    frame = display_next_frame();
    copy_columns(pictures[left], past, frame, 0, SIDE - past);
    copy_columns(pictures[!left], 0, frame, SIDE - past, past);
    // blend() reads it with the CPU. What that still has in its cache is an older frame
    ESP_ERROR_CHECK(esp_cache_msync(frame, SIZE, ESP_CACHE_MSYNC_FLAG_DIR_M2C));
}

static void blend(const lv_draw_buf_t *part, int32_t x, int32_t y)
{
    for (int32_t row = 0; row < part->header.h; row++) {
        const lv_color32_t *pixels = lv_draw_buf_goto_xy(part, 0, row);
        for (int32_t column = 0; column < part->header.w; column++) {
            const lv_color32_t pixel = pixels[column];
            const point_t at = on_panel(x + column, y + row);
            uint16_t *below = &frame[at.y * SIDE + at.x];
            const lv_color_t color = lv_color_make(pixel.red, pixel.green, pixel.blue);
            *below = lv_color_16_16_mix(lv_color_to_u16(color), *below, pixel.alpha);
        }
    }
}

static void show(void)
{
    display_show(frame);
}

static void end(void)
{
    uint16_t *last = display_last_frame();
    if (last != frame) {
        copy_columns(frame, 0, last, 0, SIDE);
        display_show(last);
    }
    display_give_back();
}

const ui_pictures_t swipe_pictures = {
    .prepare = prepare,
    .begin = begin,
    .store = store,
    .compose = compose,
    .blend = blend,
    .show = show,
    .end = end,
};
