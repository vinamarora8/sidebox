// The driver can only turn the picture from the start. So a new rotation is stored, and the board
// restarts with it.
//
// EXCEPTION: the board stores nothing, except for this one number. It needs the rotation before it
// hears from the Mac: without storing it, every start would be the wrong way round at first, and
// then take a restart.

#include "display.h"

#include <inttypes.h>

#include "bsp/esp-bsp.h"
#include "bsp/touch.h"
#include "esp_attr.h"
#include "esp_lcd_panel_interface.h"
#include "esp_log.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "lvgl_private.h"
#include "nvs_flash.h"

static const char *TAG = "display";

#define RESTART_MS 1000 // after the last change, so that a few clicks in a row are one restart
#define BLOCK      16   // px; see round_area()
#define STRIP 48 // px. LVGL draws this much of the screen at once: whole blocks and cache lines

#define NVS_NAMESPACE "display"
#define NVS_KEY       "rotation"

static int32_t shown, stored; // degrees
static esp_timer_handle_t restart_timer;

/* --- The stored rotation ----------------------------------------------------------------- */

static esp_err_t init_storage(void)
{
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        err = nvs_flash_erase();
        return err == ESP_OK ? nvs_flash_init() : err;
    }
    return err;
}

static int32_t load_rotation(void)
{
    int32_t degrees = 0;
    nvs_handle_t nvs;
    if (nvs_open(NVS_NAMESPACE, NVS_READONLY, &nvs) == ESP_OK) { // fails until there is one
        nvs_get_i32(nvs, NVS_KEY, &degrees);
        nvs_close(nvs);
    }
    return degrees;
}

static esp_err_t store_rotation(int32_t degrees)
{
    nvs_handle_t nvs;
    esp_err_t err = nvs_open(NVS_NAMESPACE, NVS_READWRITE, &nvs);
    if (err != ESP_OK) {
        return err;
    }
    err = nvs_set_i32(nvs, NVS_KEY, degrees);
    if (err == ESP_OK) {
        err = nvs_commit(nvs);
    }
    nvs_close(nvs);
    return err;
}

/* --- Framebuffers ------------------------------------------------------------------------ */

// The panel's driver has three: one that's on the screen, one that may be waiting for its turn, and
// one to draw the next frame in. LVGL's adapter (esp_lvgl_adapter) draws in them, and thinks that
// nobody else does. That's fine as long as LVGL doesn't draw meanwhile, and as long as the screen
// is back at the adapter's own last frame when it does again.

#define FRAMEBUFFERS 3
#define REFRESH_MS   17

static lv_display_t *display;
static esp_lcd_panel_t *panel;
static void *framebuffers[FRAMEBUFFERS];
static void *volatile sent;      // the last one that was sent to the panel...
static void *volatile on_screen; // ...which takes until the next refresh to get there
static SemaphoreHandle_t refreshed;
static uint32_t frames;

static void *adapters;     // its last frame, for the end of a swipe
static int64_t started_us; // when the work on the next frame started

// The panel is done with one refresh, and has just started on the next one
static bool IRAM_ATTR on_refresh(esp_lcd_panel_handle_t of, esp_lcd_dpi_panel_event_data_t *event,
                                 void *user_data)
{
    BaseType_t woken = pdFALSE;
    on_screen = sent;
    xSemaphoreGiveFromISR(refreshed, &woken);
    return esp_lv_adapter_display_notify_frame_buf_complete_from_isr(display) || woken;
}

// All frames go through this, LVGL's too
static esp_err_t (*send_to_panel)(esp_lcd_panel_t *, int, int, int, int, const void *);

static esp_err_t send_frame(esp_lcd_panel_t *to, int x1, int y1, int x2, int y2, const void *pixels)
{
    esp_err_t err = send_to_panel(to, x1, y1, x2, y2, pixels);
    if (err == ESP_OK) {
        sent = (void *)pixels;
        frames++;
    }
    return err;
}

static void wait_until_shown(void)
{
    while (on_screen != sent) {
        xSemaphoreTake(refreshed, portMAX_DELAY);
    }
}

const void *display_take(void)
{
    lv_inv_area(display, NULL);                     // forget what still has to be drawn...
    lv_display_enable_invalidation(display, false); // ...and what changes from now on
    wait_until_shown();
    adapters = sent;
    started_us = esp_timer_get_time();
    return sent;
}

void *display_next_frame(void)
{
    for (int i = 0; i < FRAMEBUFFERS; i++) {
        if (framebuffers[i] != sent && framebuffers[i] != on_screen) {
            return framebuffers[i];
        }
    }
    return NULL; // never
}

void display_show(void *framebuffer)
{
    wait_until_shown(); // the last one, or that would be skipped
    ESP_ERROR_CHECK(
        esp_lcd_panel_draw_bitmap(panel, 0, 0, BSP_LCD_H_RES, BSP_LCD_V_RES, framebuffer));
    // What comes next is newer this way. But if this one took too long, catch up
    if (esp_timer_get_time() - started_us < REFRESH_MS * 1000) {
        wait_until_shown();
    }
    started_us = esp_timer_get_time();
}

void *display_last_frame(void)
{
    wait_until_shown();
    return adapters;
}

void display_give_back(void)
{
    wait_until_shown();
    lv_display_enable_invalidation(display, true);
    lv_obj_invalidate(lv_display_get_screen_active(display));
}

uint32_t display_frame_count(void)
{
    return frames;
}

int32_t display_rotation(void)
{
    return shown;
}

/* --- Starting ---------------------------------------------------------------------------- */

static void restart_cb(void *arg)
{
    esp_restart();
}

// Redraw in whole blocks. The chip's pixel accelerator (PPA) does the turning, and up to ESP-IDF
// v6.1 it can hang at 90 and 270 degrees when the last bit of an area is tiny (under 96px, see
// "ESP32-P4 PPA Rotation" in the README of esp_lvgl_adapter). With blocks it's at least 256px. The
// screen is a whole number of blocks, so this never goes past its edge.
static void round_area(lv_area_t *area, void *user_data)
{
    area->x1 -= area->x1 % BLOCK;
    area->y1 -= area->y1 % BLOCK;
    area->x2 += BLOCK - 1 - area->x2 % BLOCK;
    area->y2 += BLOCK - 1 - area->y2 % BLOCK;
}

static bool start_panel(void)
{
    bsp_lcd_handles_t lcd;
    ESP_ERROR_CHECK(bsp_display_new_with_handles(NULL, &lcd));
    panel = lcd.panel;
    ESP_ERROR_CHECK(esp_lcd_dpi_panel_get_frame_buffer(panel, FRAMEBUFFERS, &framebuffers[0],
                                                       &framebuffers[1], &framebuffers[2]));
    send_to_panel = panel->draw_bitmap;
    panel->draw_bitmap = send_frame;
    sent = on_screen = framebuffers[0];
    refreshed = xSemaphoreCreateBinary();

    ESP_ERROR_CHECK(esp_lv_adapter_set_default_display_idf_callback_registration_enabled(false));
    const esp_lv_adapter_display_config_t config = {
        .panel = panel,
        .panel_io = lcd.io,
        .profile = {
            .interface = ESP_LV_ADAPTER_PANEL_IF_MIPI_DSI,
            .rotation = (esp_lv_adapter_rotation_t)shown,
            .hor_res = BSP_LCD_H_RES,
            .ver_res = BSP_LCD_V_RES,
            .buffer_height = STRIP,
        },
        .tear_avoid_mode = ESP_LV_ADAPTER_TEAR_AVOID_MODE_TRIPLE_PARTIAL,
    };
    display = esp_lv_adapter_register_display(&config);
    if (display) {
        const esp_lcd_dpi_panel_event_callbacks_t callbacks = { .on_frame_buf_complete =
                                                                    on_refresh };
        ESP_ERROR_CHECK(esp_lcd_dpi_panel_register_event_callbacks(panel, &callbacks, NULL));
    }
    return display != NULL;
}

// Touches come in as the panel is built in, so they have to be turned back: mirrored first, then
// swapped
static bool start_touch(void)
{
    const bsp_touch_config_t config = {
        .flags = {
            .swap_xy = shown == 90 || shown == 270,
            .mirror_x = shown == 90 || shown == 180,
            .mirror_y = shown == 180 || shown == 270,
        },
    };
    esp_lcd_touch_handle_t touch;
    ESP_ERROR_CHECK(bsp_touch_new(&config, &touch));
    const esp_lv_adapter_touch_config_t to_lvgl =
        ESP_LV_ADAPTER_TOUCH_DEFAULT_CONFIG(display, touch);
    return esp_lv_adapter_register_touch(&to_lvgl) != NULL;
}

// Like bsp_display_start(), but turned, and with the framebuffers
lv_display_t *display_start(void)
{
    const esp_timer_create_args_t args = { .callback = restart_cb, .name = "rotate" };
    ESP_ERROR_CHECK(esp_timer_create(&args, &restart_timer));

    esp_err_t err = init_storage();
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "no storage, so the display can't be turned: %s", esp_err_to_name(err));
    }
    shown = stored = load_rotation();

    esp_lv_adapter_config_t config = ESP_LV_ADAPTER_DEFAULT_CONFIG();
    // The core that gets the panel's interrupts. The driver first picks the next framebuffer and
    // only then calls on_refresh(). From the other core, LVGL could send a frame right between the
    // two, and on_screen would be wrong.
    config.task_core_id = xPortGetCoreID();
    ESP_ERROR_CHECK(esp_lv_adapter_init(&config));
    if (!start_panel() || !start_touch()) {
        return NULL;
    }
    if (shown == 90 || shown == 270) {
        ESP_ERROR_CHECK(esp_lv_adapter_set_area_rounder_cb(display, round_area, NULL));
    }
    ESP_ERROR_CHECK(esp_lv_adapter_start());
    return display;
}

/* --- Turning ----------------------------------------------------------------------------- */

void display_set_rotation(int32_t degrees)
{
    if (degrees == stored) {
        return; // it comes with every layout
    }
    esp_err_t err = store_rotation(degrees);
    if (err != ESP_OK) { // a restart would change nothing, and then come again and again
        ESP_LOGE(TAG, "couldn't store the rotation: %s", esp_err_to_name(err));
        return;
    }
    stored = degrees;
    esp_timer_stop(restart_timer); // an error if it isn't running, which is fine
    if (degrees != shown) {
        ESP_LOGI(TAG, "restarting to turn from %" PRId32 " to %" PRId32 " degrees", shown, degrees);
        ESP_ERROR_CHECK(esp_timer_start_once(restart_timer, RESTART_MS * 1000));
    }
}
