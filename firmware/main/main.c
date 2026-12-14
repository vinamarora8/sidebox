// sidebox: Spotify "now playing" screen. The Mac helper (host/sidebox_host.py) sends track
// info and album art over the USB OTG port; see proto.h for the wire format. The UI itself
// lives in ui/ (shared with the desktop simulator in sim/).

#include "bsp/esp-bsp.h"
#include "esp_log.h"
#include "link.h"
#include "perf.h"
#include "png_image.h"
#include "ui.h"

static const char *TAG = "sidebox";

// assets/logo_240.png, embedded via EMBED_FILES in main/CMakeLists.txt
extern const uint8_t logo_png_start[] asm("_binary_logo_240_png_start");
extern const uint8_t logo_png_end[] asm("_binary_logo_240_png_end");

void app_main(void)
{
    lv_display_t *disp = bsp_display_start();
    if (disp == NULL) {
        ESP_LOGE(TAG, "display init failed");
        return;
    }
    bsp_display_backlight_on();
    const lv_image_dsc_t *logo = png_image_decode(logo_png_start, logo_png_end - logo_png_start);

    bsp_display_lock(-1);
    ui_init(logo);
    perf_init(disp);
    bsp_display_unlock();

    link_start();
    ESP_LOGI(TAG, "ready");
}
