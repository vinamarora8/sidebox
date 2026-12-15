// The driver can only turn the picture from the start. So a new rotation is stored, and the board
// restarts with it.
//
// EXCEPTION: the board stores nothing, except for this one number. It needs the rotation before it
// hears from the Mac: without storing it, every start would be the wrong way round at first, and
// then take a restart.

#include "display.h"

#include <inttypes.h>

#include "bsp/esp-bsp.h"
#include "esp_log.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "nvs_flash.h"

static const char *TAG = "display";

#define RESTART_MS 1000 // after the last change, so that a few clicks in a row are one restart
#define BLOCK      16   // px; see round_area()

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

lv_display_t *display_start(void)
{
    const esp_timer_create_args_t args = { .callback = restart_cb, .name = "rotate" };
    ESP_ERROR_CHECK(esp_timer_create(&args, &restart_timer));

    esp_err_t err = init_storage();
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "no storage, so the display can't be turned: %s", esp_err_to_name(err));
    }
    shown = stored = load_rotation();

    // Like bsp_display_start(), but turned. Touches come in as the panel is built in, so they have
    // to be turned back: mirrored first, then swapped.
    bsp_display_cfg_t cfg = {
        .lv_adapter_cfg = ESP_LV_ADAPTER_DEFAULT_CONFIG(),
        .rotation = (esp_lv_adapter_rotation_t)shown,
        .tear_avoid_mode = ESP_LV_ADAPTER_TEAR_AVOID_MODE_TRIPLE_PARTIAL,
        .touch_flags = {
            .swap_xy = shown == 90 || shown == 270,
            .mirror_x = shown == 90 || shown == 180,
            .mirror_y = shown == 180 || shown == 270,
        },
    };
    lv_display_t *disp = bsp_display_start_with_config(&cfg);
    if (disp && cfg.touch_flags.swap_xy) {
        // LVGL is running already, but all there is to draw before this is the whole empty screen
        bsp_display_lock(-1);
        ESP_ERROR_CHECK(esp_lv_adapter_set_area_rounder_cb(disp, round_area, NULL));
        bsp_display_unlock();
    }
    return disp;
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
