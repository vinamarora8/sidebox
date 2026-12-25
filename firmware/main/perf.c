#include "perf.h"

#include <inttypes.h>

#include "display.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_timer.h"

#define PERF_LOG 0

static const char *TAG = "perf";

// All touched only with the display lock held
static lv_obj_t *fps_label;
static int64_t render_start_us;
static uint32_t render_count, render_max_us;
static uint64_t render_total_us;
static uint32_t frames_before, tick_before;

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
    const uint32_t frames = display_frame_count(), ms = LV_MAX(1, lv_tick_elaps(tick_before));
    const uint32_t fps = ((frames - frames_before) * 1000 + ms / 2) / ms;
    frames_before = frames;
    tick_before = lv_tick_get();
    lv_label_set_text_fmt(fps_label, "%" PRIu32 " fps", fps);
    if (PERF_LOG && render_count > 0) {
        ESP_LOGI(TAG, "fps: %" PRIu32 " | frames: %" PRIu32 " | render avg %.1f ms, max %.1f ms",
                 fps, render_count, render_total_us / 1000.0 / render_count,
                 render_max_us / 1000.0);
    }
    render_count = render_max_us = 0;
    render_total_us = 0;
}

// One-time memory report, once things have settled (helper connected, album art received)
static void memory_report_cb(lv_timer_t *t)
{
    ESP_LOGI(TAG, "internal RAM: %u KiB free (min %u KiB, largest block %u KiB)",
             heap_caps_get_free_size(MALLOC_CAP_INTERNAL) / 1024,
             heap_caps_get_minimum_free_size(MALLOC_CAP_INTERNAL) / 1024,
             heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL) / 1024);
    ESP_LOGI(TAG, "PSRAM: %u KiB free of %u KiB (min %u KiB)",
             heap_caps_get_free_size(MALLOC_CAP_SPIRAM) / 1024,
             heap_caps_get_total_size(MALLOC_CAP_SPIRAM) / 1024,
             heap_caps_get_minimum_free_size(MALLOC_CAP_SPIRAM) / 1024);
#if LV_USE_STDLIB_MALLOC == LV_STDLIB_BUILTIN // LVGL's own pool; otherwise it's in the above
    lv_mem_monitor_t lv;
    lv_mem_monitor(&lv);
    ESP_LOGI(TAG, "LVGL heap: %u KiB used of %u KiB (peak %u KiB)",
             (unsigned)((lv.total_size - lv.free_size) / 1024), (unsigned)(lv.total_size / 1024),
             (unsigned)(lv.max_used / 1024));
#endif
}

void perf_init(lv_display_t *disp)
{
    lv_display_add_event_cb(disp, render_timing_cb, LV_EVENT_RENDER_START, NULL);
    lv_display_add_event_cb(disp, render_timing_cb, LV_EVENT_RENDER_READY, NULL);

    fps_label = lv_label_create(lv_layer_top());
    lv_label_set_text(fps_label, "-- fps");
    lv_obj_set_style_text_font(fps_label, &lv_font_montserrat_14, 0);
    lv_obj_set_style_text_color(fps_label, lv_color_hex(0x475569), 0);
    lv_obj_align(fps_label, LV_ALIGN_TOP_RIGHT, -16, 12);
    perf_show_fps(false); // until the Mac says otherwise
    lv_timer_create(perf_timer_cb, 1000, NULL);

    lv_timer_t *mem = lv_timer_create(memory_report_cb, 15000, NULL);
    lv_timer_set_repeat_count(mem, 1);
}

void perf_show_fps(bool show)
{
    lv_obj_set_hidden(fps_label, !show);
}
