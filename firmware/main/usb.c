#include "usb.h"

#include "esp_log.h"
#include "link.h"
#include "tinyusb.h"
#include "tinyusb_default_config.h"

static const char *TAG = "usb";

// It's in sdkconfig.defaults. If esp_tinyusb renames that option, the build only warns, and the
// board would have the default name
_Static_assert(__builtin_strcmp(CONFIG_TINYUSB_DESC_PRODUCT_STRING, "sidebox") == 0,
               "the Mac helper finds the board by this name");

void usb_start(void)
{
    // The high-speed OTG port, with esp_tinyusb's descriptors. Their strings are in
    // sdkconfig.defaults
    tinyusb_config_t cfg = TINYUSB_DEFAULT_CONFIG();
    cfg.task.size = 8192; // UI updates from link.c run in this task
    ESP_ERROR_CHECK(tinyusb_driver_install(&cfg));

    link_init();
    ESP_LOGI(TAG, "USB ready");
}
