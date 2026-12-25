// sidebox firmware: board glue only. Brings up the display (display.c) and USB, and connects the UI
// (ui/, shared with the desktop simulator) to the Mac helper's protocol (link.c,
// docs/protocol.md), and updates its own firmware (update.c). Features live in widgets/,
// not here.

#include "bsp/esp-bsp.h"
#include "display.h"
#include "esp_log.h"
#include "link.h"
#include "perf.h"
#include "png_image.h"
#include "swipe.h"
#include "ui.h"
#include "update.h"
#include "usb.h"

static const char *TAG = "sidebox";

// assets/logo_240.png, embedded via EMBED_FILES in main/CMakeLists.txt
extern const uint8_t logo_png_start[] asm("_binary_logo_240_png_start");
extern const uint8_t logo_png_end[] asm("_binary_logo_240_png_end");

static ui_platform_t platform = {
    .send = link_send, // called from the LVGL task
    .set_rotation = display_set_rotation,
    .show_fps = perf_show_fps,
    .pictures = &swipe_pictures,
};

void app_main(void)
{
    update_init(); // first, so that firmware that hangs further down is rolled back

    lv_display_t *disp = display_start();
    if (disp == NULL) {
        ESP_LOGE(TAG, "display init failed");
        return;
    }
    bsp_display_backlight_on();
    platform.logo = png_image_decode(logo_png_start, logo_png_end - logo_png_start);

    bsp_display_lock(-1);
    ui_init(&platform);
    perf_init(disp);
    bsp_display_unlock();

    usb_start();
    ESP_LOGI(TAG, "ready");
}
