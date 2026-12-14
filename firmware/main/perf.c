#include "perf.h"

#include <inttypes.h>

#include "esp_log.h"
#include "esp_lv_adapter.h"
#include "esp_timer.h"

#define PERF_LOG 0

static const char *TAG = "perf";

// All touched only from the LVGL task
static int64_t render_start_us;
static uint32_t render_count, render_max_us;
static uint64_t render_total_us;

static void render_timing_cb(lv_event_t *e)
{
    if (lv_event_get_code(e) == LV_EVENT_RENDER_START) {
        render_start_us = esp_timer_get_time();
        return;
    }
    uint32_t dt = (uint32_t)(esp_timer_get_time() - render_start_us);
    render_total_us += dt;
    render_count++;
    if (dt > render_max_us) {
        render_max_us = dt;
    }
}

// FPS only counts frames that actually changed, so it reads ~0 when nothing moves
static void perf_timer_cb(lv_timer_t *t)
{
    uint32_t fps = 0;
    if (esp_lv_adapter_get_fps(NULL, &fps) == ESP_OK) {
        lv_label_set_text_fmt(lv_timer_get_user_data(t), "%" PRIu32 " fps", fps);
    }
    if (PERF_LOG && render_count > 0) {
        ESP_LOGI(TAG, "fps: %" PRIu32 " | frames: %" PRIu32 " | render avg %.1f ms, max %.1f ms",
                 fps, render_count, render_total_us / 1000.0 / render_count, render_max_us / 1000.0);
    }
    render_count = render_max_us = 0;
    render_total_us = 0;
}

void perf_init(lv_display_t *disp)
{
    esp_lv_adapter_fps_stats_enable(disp, true);
    lv_display_add_event_cb(disp, render_timing_cb, LV_EVENT_RENDER_START, NULL);
    lv_display_add_event_cb(disp, render_timing_cb, LV_EVENT_RENDER_READY, NULL);

    lv_obj_t *label = lv_label_create(lv_layer_top());
    lv_label_set_text(label, "-- fps");
    lv_obj_set_style_text_font(label, &lv_font_montserrat_14, 0);
    lv_obj_set_style_text_color(label, lv_color_hex(0x475569), 0);
    lv_obj_align(label, LV_ALIGN_TOP_RIGHT, -16, 12);
    lv_timer_create(perf_timer_cb, 1000, label);
}
