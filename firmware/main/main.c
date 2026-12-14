// sidebox: Spotify "now playing" screen. The Mac helper (host/sidebox_host.py) sends track
// info and album art over the USB OTG port; see proto.h for the wire format.

#include "bsp/esp-bsp.h"
#include "esp_log.h"
#include "link.h"
#include "perf.h"
#include "ui.h"

static const char *TAG = "sidebox";

void app_main(void)
{
    lv_display_t *disp = bsp_display_start();
    if (disp == NULL) {
        ESP_LOGE(TAG, "display init failed");
        return;
    }
    bsp_display_backlight_on();

    bsp_display_lock(-1);
    ui_init();
    perf_init(disp);
    bsp_display_unlock();

    link_start();
    ESP_LOGI(TAG, "ready");
}
