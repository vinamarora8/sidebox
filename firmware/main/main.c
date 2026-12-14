// sidebox: Spotify "now playing" screen with touch controls. The Mac helper
// (host/sidebox_host.py) sends track info and album art over the USB OTG port, and touch
// controls go back to it as commands (see proto.h). The UI itself lives in ui/ (shared with
// the desktop simulator in sim/).

#include "bsp/esp-bsp.h"
#include "esp_log.h"
#include "link.h"
#include "perf.h"
#include "png_image.h"
#include "ui.h"
#include "usb.h"

static const char *TAG = "sidebox";

// assets/logo_240.png, embedded via EMBED_FILES in main/CMakeLists.txt
extern const uint8_t logo_png_start[] asm("_binary_logo_240_png_start");
extern const uint8_t logo_png_end[] asm("_binary_logo_240_png_end");

// Touch controls go to the Mac helper, which tells Spotify directly (not system-wide media
// keys, which macOS may route to another app). Spotify's new state then comes back as usual.
// The controls only show while the helper is connected, so there's no need for a fallback.
static void on_ui_action(ui_action_t action)
{
    static const char *cmds[] = {
        [UI_ACTION_PREV] = "prev",
        [UI_ACTION_PLAY_PAUSE] = "play_pause",
        [UI_ACTION_NEXT] = "next",
    };
    link_send_command(cmds[action]);
}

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
    ui_set_action_cb(on_ui_action);
    perf_init(disp);
    bsp_display_unlock();

    usb_start();
    ESP_LOGI(TAG, "ready");
}
