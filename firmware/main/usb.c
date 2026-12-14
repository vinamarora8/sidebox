// USB device on the OTG port: CDC serial (data from the Mac helper) + HID consumer control
// (media keys to the Mac). esp_tinyusb's default descriptors only cover CDC, so the
// configuration descriptors for the composite device are defined here.

#include "usb.h"

#include "class/hid/hid_device.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "link.h"
#include "tinyusb.h"
#include "tinyusb_default_config.h"

static const char *TAG = "usb";

#define REPORT_ID_CONSUMER 1

static const uint8_t hid_report_desc[] = {
    TUD_HID_REPORT_DESC_CONSUMER(HID_REPORT_ID(REPORT_ID_CONSUMER)),
};

enum { ITF_CDC = 0, ITF_CDC_DATA, ITF_HID, ITF_COUNT };
enum { EP_CDC_NOTIF = 0x81, EP_CDC_OUT = 0x02, EP_CDC_IN = 0x82, EP_HID_IN = 0x83 };
enum { STR_LANG = 0, STR_MANUFACTURER, STR_PRODUCT, STR_SERIAL, STR_CDC, STR_HID };

#define CONFIG_LEN (TUD_CONFIG_DESC_LEN + TUD_CDC_DESC_LEN + TUD_HID_DESC_LEN)

// Full speed: 64-byte bulk packets, HID polled every 1ms
static const uint8_t fs_config[] = {
    TUD_CONFIG_DESCRIPTOR(1, ITF_COUNT, 0, CONFIG_LEN, 0, 100),
    TUD_CDC_DESCRIPTOR(ITF_CDC, STR_CDC, EP_CDC_NOTIF, 8, EP_CDC_OUT, EP_CDC_IN, 64),
    TUD_HID_DESCRIPTOR(ITF_HID, STR_HID, HID_ITF_PROTOCOL_NONE, sizeof(hid_report_desc),
                       EP_HID_IN, 16, 1),
};

// High speed (what the ESP32-P4's OTG port actually runs at): 512-byte bulk packets,
// HID bInterval 4 = 2^(4-1) * 125us = 1ms
static const uint8_t hs_config[] = {
    TUD_CONFIG_DESCRIPTOR(1, ITF_COUNT, 0, CONFIG_LEN, 0, 100),
    TUD_CDC_DESCRIPTOR(ITF_CDC, STR_CDC, EP_CDC_NOTIF, 8, EP_CDC_OUT, EP_CDC_IN, 512),
    TUD_HID_DESCRIPTOR(ITF_HID, STR_HID, HID_ITF_PROTOCOL_NONE, sizeof(hid_report_desc),
                       EP_HID_IN, 16, 4),
};

static const char *strings[] = {
    [STR_LANG] = (const char[]){0x09, 0x04},  // English (0x0409)
    [STR_MANUFACTURER] = "sidebox",
    [STR_PRODUCT] = "sidebox",  // the Mac helper finds the board by this name
    [STR_SERIAL] = "123456",    // keeps the port at /dev/cu.usbmodem1234561
    [STR_CDC] = "sidebox link",
    [STR_HID] = "sidebox controls",
};

/* --- TinyUSB HID callbacks ----------------------------------------------------------------- */

const uint8_t *tud_hid_descriptor_report_cb(uint8_t instance)
{
    return hid_report_desc;
}

uint16_t tud_hid_get_report_cb(uint8_t instance, uint8_t report_id, hid_report_type_t report_type,
                               uint8_t *buffer, uint16_t reqlen)
{
    return 0;  // nothing to report on request
}

void tud_hid_set_report_cb(uint8_t instance, uint8_t report_id, hid_report_type_t report_type,
                           const uint8_t *buffer, uint16_t bufsize)
{
}

/* --- Media keys ---------------------------------------------------------------------------- */

static QueueHandle_t key_queue;

static bool wait_hid_ready(void)
{
    for (int i = 0; i < 50; i++) {
        if (tud_hid_ready()) {
            return true;
        }
        vTaskDelay(pdMS_TO_TICKS(1));
    }
    return false;
}

// A key press is two reports: the key's usage, then 0 (released)
static void key_task(void *arg)
{
    uint16_t usage;
    while (xQueueReceive(key_queue, &usage, portMAX_DELAY)) {
        if (!tud_mounted() || !wait_hid_ready()) {
            ESP_LOGW(TAG, "not connected, dropping key 0x%02x", usage);
            continue;
        }
        tud_hid_report(REPORT_ID_CONSUMER, &usage, sizeof(usage));
        vTaskDelay(pdMS_TO_TICKS(20));
        uint16_t released = 0;
        if (wait_hid_ready()) {
            tud_hid_report(REPORT_ID_CONSUMER, &released, sizeof(released));
        }
        ESP_LOGI(TAG, "sent key 0x%02x", usage);
    }
}

void usb_send_media_key(uint16_t usage)
{
    if (key_queue == NULL || xQueueSend(key_queue, &usage, 0) != pdTRUE) {
        ESP_LOGW(TAG, "key queue full, dropping key 0x%02x", usage);
    }
}

void usb_start(void)
{
    key_queue = xQueueCreate(8, sizeof(uint16_t));
    xTaskCreate(key_task, "media_keys", 3072, NULL, 5, NULL);

    tinyusb_config_t cfg = TINYUSB_DEFAULT_CONFIG();  // high-speed OTG port on the ESP32-P4
    cfg.task.size = 8192;                             // UI updates from link.c run in this task
    cfg.descriptor.full_speed_config = fs_config;
    cfg.descriptor.high_speed_config = hs_config;
    cfg.descriptor.string = strings;
    cfg.descriptor.string_count = sizeof(strings) / sizeof(strings[0]);
    ESP_ERROR_CHECK(tinyusb_driver_install(&cfg));

    link_init();
    ESP_LOGI(TAG, "USB ready (serial link + media keys)");
}
