// sidebox hello world: show an image and react to touch.
//  - Drag anywhere: the logo follows your finger and the coordinates update.
//  - Tap the button: a counter goes up.

#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "bsp/esp-bsp.h"
#include "esp_heap_caps.h"
#include "esp_lv_adapter.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "lvgl.h"
#include "png.h"

static const char *TAG = "sidebox";

// assets/logo_240.png, embedded via EMBED_FILES in main/CMakeLists.txt
extern const uint8_t logo_png_start[] asm("_binary_logo_240_png_start");
extern const uint8_t logo_png_end[] asm("_binary_logo_240_png_end");

static lv_obj_t *logo;
static lv_obj_t *coords_label;

// --- Perf diagnostics (all touched only from the LVGL task) ---
static uint32_t touch_moves;              // new touch points this second
static lv_point_t last_touch;
static int64_t render_start_us;
static uint32_t render_count, render_max_us;
static uint64_t render_total_us;

static void render_timing_cb(lv_event_t *e)
{
    if (lv_event_get_code(e) == LV_EVENT_RENDER_START) {
        render_start_us = esp_timer_get_time();
    } else {
        uint32_t dt = (uint32_t)(esp_timer_get_time() - render_start_us);
        render_total_us += dt;
        render_count++;
        if (dt > render_max_us) {
            render_max_us = dt;
        }
    }
}

static void screen_touch_cb(lv_event_t *e)
{
    lv_point_t p;
    lv_indev_get_point(lv_indev_active(), &p);
    if (p.x != last_touch.x || p.y != last_touch.y) {
        touch_moves++;
        last_touch = p;
    }

    // Center the logo on the finger
    lv_obj_set_pos(logo, p.x - lv_obj_get_width(logo) / 2, p.y - lv_obj_get_height(logo) / 2);
    lv_label_set_text_fmt(coords_label, "x: %d   y: %d", (int)p.x, (int)p.y);

    if (lv_event_get_code(e) == LV_EVENT_PRESSED) {
        ESP_LOGI(TAG, "touch at (%d, %d)", (int)p.x, (int)p.y);
    }
}

static void button_cb(lv_event_t *e)
{
    static int taps = 0;
    lv_obj_t *label = lv_event_get_user_data(e);
    lv_label_set_text_fmt(label, "Tapped %d", ++taps);
}

// Runs in the LVGL task, so no lock needed. FPS only counts frames that actually changed,
// so it reads ~0 when idle and climbs while you drag.
static void fps_timer_cb(lv_timer_t *t)
{
    uint32_t fps = 0;
    if (esp_lv_adapter_get_fps(NULL, &fps) == ESP_OK) {
        lv_label_set_text_fmt(lv_timer_get_user_data(t), "%" PRIu32 " fps", fps);
    }
    if (render_count > 0) {
        ESP_LOGI(TAG, "fps: %" PRIu32 " | frames: %" PRIu32 " | touch pts/s: %" PRIu32
                 " | render avg %.1f ms, max %.1f ms",
                 fps, render_count, touch_moves,
                 render_total_us / 1000.0 / render_count, render_max_us / 1000.0);
    }
    touch_moves = render_count = render_max_us = 0;
    render_total_us = 0;
}

// Boot-time benchmark: slide the logo back and forth for 6s with no touch involved,
// to measure how fast we can actually render.
static void logo_set_x(void *obj, int32_t x)
{
    lv_obj_set_x(obj, x);
}

static void bench_start(void)
{
    ESP_LOGI(TAG, "bench: animating logo for 6s");
    lv_anim_t a;
    lv_anim_init(&a);
    lv_anim_set_var(&a, logo);
    lv_anim_set_exec_cb(&a, logo_set_x);
    lv_anim_set_values(&a, 0, BSP_LCD_H_RES - 240);
    lv_anim_set_duration(&a, 1000);
    lv_anim_set_reverse_duration(&a, 1000);
    lv_anim_set_repeat_count(&a, 2);
    lv_anim_start(&a);
}

// Decode a PNG embedded in the firmware into a raw ARGB8888 image in PSRAM.
// Decoding once at boot keeps the repo small (no giant C arrays) and is also fast to draw:
// raw pixels read straight from flash (DIO @ 40MHz on this board) took ~25ms/frame, while
// PSRAM is much faster.
static const lv_image_dsc_t *decode_png(const uint8_t *png, size_t len)
{
    png_image img = {.version = PNG_IMAGE_VERSION};
    if (!png_image_begin_read_from_memory(&img, png, len)) {
        ESP_LOGE(TAG, "png: %s", img.message);
        return NULL;
    }
    img.format = PNG_FORMAT_BGRA;  // LVGL's ARGB8888 byte order in memory

    size_t size = PNG_IMAGE_SIZE(img);
    void *pixels = heap_caps_malloc(size, MALLOC_CAP_SPIRAM);
    lv_image_dsc_t *dsc = calloc(1, sizeof(*dsc));
    if (pixels == NULL || dsc == NULL || !png_image_finish_read(&img, NULL, pixels, 0, NULL)) {
        ESP_LOGE(TAG, "png: decode failed (%s)", img.message);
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

static void build_ui(void)
{
    lv_obj_t *scr = lv_screen_active();
    lv_obj_set_style_bg_color(scr, lv_color_hex(0x0b1220), 0);
    lv_obj_set_scrollable(scr, false);

    lv_obj_t *title = lv_label_create(scr);
    lv_label_set_text(title, "Hello, sidebox!");
    lv_obj_set_style_text_font(title, &lv_font_montserrat_48, 0);
    lv_obj_set_style_text_color(title, lv_color_white(), 0);
    lv_obj_align(title, LV_ALIGN_TOP_MID, 0, 48);

    const lv_image_dsc_t *logo_img = decode_png(logo_png_start, logo_png_end - logo_png_start);
    logo = lv_image_create(scr);
    if (logo_img) {
        lv_image_set_src(logo, logo_img);
    }
    // Keep the default TOP_LEFT alignment (not lv_obj_center()), so lv_obj_set_pos() takes
    // absolute screen coordinates in the touch handler.
    lv_obj_update_layout(logo);
    lv_obj_set_pos(logo, (BSP_LCD_H_RES - lv_obj_get_width(logo)) / 2,
                   (BSP_LCD_V_RES - lv_obj_get_height(logo)) / 2);

    coords_label = lv_label_create(scr);
    lv_label_set_text(coords_label, "Touch & drag anywhere");
    lv_obj_set_style_text_font(coords_label, &lv_font_montserrat_28, 0);
    lv_obj_set_style_text_color(coords_label, lv_color_hex(0x94a3b8), 0);
    lv_obj_align(coords_label, LV_ALIGN_BOTTOM_MID, 0, -150);

    lv_obj_t *btn = lv_button_create(scr);
    lv_obj_set_size(btn, 240, 72);
    lv_obj_align(btn, LV_ALIGN_BOTTOM_MID, 0, -48);
    lv_obj_set_style_bg_color(btn, lv_color_hex(0x0891b2), 0);
    lv_obj_t *btn_label = lv_label_create(btn);
    lv_label_set_text(btn_label, "Tap me");
    lv_obj_set_style_text_font(btn_label, &lv_font_montserrat_28, 0);
    lv_obj_center(btn_label);
    lv_obj_add_event_cb(btn, button_cb, LV_EVENT_CLICKED, btn_label);

    lv_obj_t *fps_label = lv_label_create(scr);
    lv_label_set_text(fps_label, "-- fps");
    lv_obj_set_style_text_font(fps_label, &lv_font_montserrat_20, 0);
    lv_obj_set_style_text_color(fps_label, lv_color_hex(0x64748b), 0);
    lv_obj_align(fps_label, LV_ALIGN_TOP_RIGHT, -24, 16);
    lv_timer_create(fps_timer_cb, 1000, fps_label);

    // Image and labels aren't clickable, so touches on them fall through to the screen
    lv_obj_add_event_cb(scr, screen_touch_cb, LV_EVENT_PRESSED, NULL);
    lv_obj_add_event_cb(scr, screen_touch_cb, LV_EVENT_PRESSING, NULL);
}

void app_main(void)
{
    lv_display_t *disp = bsp_display_start();
    if (disp == NULL) {
        ESP_LOGE(TAG, "display init failed");
        return;
    }
    bsp_display_backlight_on();
    esp_lv_adapter_fps_stats_enable(disp, true);

    bsp_display_lock(-1);
    build_ui();
    lv_display_add_event_cb(disp, render_timing_cb, LV_EVENT_RENDER_START, NULL);
    lv_display_add_event_cb(disp, render_timing_cb, LV_EVENT_RENDER_READY, NULL);
    bench_start();
    bsp_display_unlock();

    ESP_LOGI(TAG, "UI ready");
}
