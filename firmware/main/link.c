// The board's end of the protocol with the Mac helper (docs/protocol.md), over the CDC serial
// interface on the OTG port (set up in usb.c). Received frames are parsed here. `firmware.*`
// messages are for the board itself and go to update.c; everything else is handed to the UI with
// the display lock held. Receiving runs in the TinyUSB task.

#include "link.h"

#include <inttypes.h>
#include <string.h>
#include <sys/param.h>

#include "bsp/esp-bsp.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "proto.h"
#include "tinyusb.h"
#include "tinyusb_cdc_acm.h"
#include "tusb.h"
#include "ui.h"
#include "update.h"

static const char *TAG = "link";

#define FRAME_TIMEOUT_MS 1000 // drop a half-received frame after this much silence

typedef enum { RX_MAGIC0, RX_MAGIC1, RX_HEADER, RX_PAYLOAD, RX_SKIP } rx_phase_t;

static struct {
    rx_phase_t phase;
    uint8_t hdr[5]; // type:u8 len:u32le
    size_t hdr_got;
    uint8_t type;
    uint32_t len, got;
    uint8_t *dst;
    uint32_t last_byte_ms;
} rx;

static char json_buf[PROTO_JSON_MAX_LEN];
static uint8_t *blob_buf; // PSRAM, PROTO_BLOB_MAX_LEN; the UI copies what it keeps
static uint8_t usb_buf[CONFIG_TINYUSB_CDC_RX_BUFSIZE];

static uint32_t now_ms(void)
{
    return (uint32_t)(esp_timer_get_time() / 1000);
}

static uint32_t get_u32le(const uint8_t *p)
{
    return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24;
}

static void put_u32le(uint8_t *p, uint32_t v)
{
    p[0] = v, p[1] = v >> 8, p[2] = v >> 16, p[3] = v >> 24;
}

/* --- Handing out messages ---------------------------------------------------------------- */

static void handle_json(const char *json, size_t len)
{
    cJSON *msg = cJSON_ParseWithLength(json, len);
    if (!cJSON_IsObject(msg)) {
        ESP_LOGW(TAG, "dropping malformed JSON message");
        cJSON_Delete(msg);
        return;
    }
    if (!update_on_message(msg)) {
        bsp_display_lock(-1);
        ui_on_message(msg);
        bsp_display_unlock();
        update_ui_got_message();
    }
    cJSON_Delete(msg);
}

static void handle_blob(const uint8_t *payload, uint32_t len)
{
    // payload: hdr_len:u32le, JSON header, binary data
    uint32_t hdr_len = len >= 4 ? get_u32le(payload) : 0;
    cJSON *header = NULL;
    if (len >= 4 && hdr_len <= len - 4) {
        header = cJSON_ParseWithLength((const char *)payload + 4, hdr_len);
    }
    if (!cJSON_IsObject(header)) {
        ESP_LOGW(TAG, "dropping BLOB with a malformed header");
        cJSON_Delete(header);
        return;
    }
    const uint8_t *data = payload + 4 + hdr_len;
    size_t data_len = len - 4 - hdr_len;
    if (!update_on_blob(header, data, data_len)) {
        bsp_display_lock(-1);
        ui_on_blob(header, data, data_len);
        bsp_display_unlock();
        update_ui_got_message();
    }
    cJSON_Delete(header);
}

/* --- Frame parsing ----------------------------------------------------------------------- */

static void frame_done(void)
{
    if (rx.phase == RX_PAYLOAD) {
        if (rx.type == PROTO_JSON) {
            handle_json(json_buf, rx.len);
        } else {
            handle_blob(blob_buf, rx.len);
        }
    }
    rx.phase = RX_MAGIC0;
}

static void begin_payload(void)
{
    rx.type = rx.hdr[0];
    rx.len = get_u32le(&rx.hdr[1]);
    rx.got = 0;
    rx.dst = NULL;
    if (rx.type == PROTO_JSON && rx.len <= PROTO_JSON_MAX_LEN) {
        rx.dst = (uint8_t *)json_buf;
    } else if (rx.type == PROTO_BLOB && rx.len <= PROTO_BLOB_MAX_LEN) {
        rx.dst = blob_buf;
    } else {
        ESP_LOGW(TAG, "skipping frame type 0x%02x (%" PRIu32 " bytes)", rx.type, rx.len);
    }
    rx.phase = rx.dst ? RX_PAYLOAD : RX_SKIP;
    if (rx.len == 0) {
        frame_done();
    }
}

static void feed(const uint8_t *p, size_t n)
{
    while (n > 0) {
        switch (rx.phase) {
        case RX_MAGIC0:
            if (*p == PROTO_MAGIC0) {
                rx.phase = RX_MAGIC1;
            }
            p++, n--;
            break;
        case RX_MAGIC1:
            if (*p == PROTO_MAGIC1) {
                rx.phase = RX_HEADER;
                rx.hdr_got = 0;
            } else if (*p != PROTO_MAGIC0) {
                rx.phase = RX_MAGIC0;
            }
            p++, n--;
            break;
        case RX_HEADER:
            rx.hdr[rx.hdr_got++] = *p++;
            n--;
            if (rx.hdr_got == sizeof(rx.hdr)) {
                begin_payload();
            }
            break;
        case RX_PAYLOAD:
        case RX_SKIP: {
            size_t k = MIN(n, rx.len - rx.got);
            if (rx.dst) {
                memcpy(rx.dst + rx.got, p, k);
            }
            rx.got += k, p += k, n -= k;
            if (rx.got == rx.len) {
                frame_done();
            }
            break;
        }
        }
    }
}

static void on_rx(int itf, cdcacm_event_t *event)
{
    uint32_t t = now_ms();
    if (rx.phase != RX_MAGIC0 && t - rx.last_byte_ms > FRAME_TIMEOUT_MS) {
        ESP_LOGW(TAG, "frame timed out, resyncing");
        rx.phase = RX_MAGIC0;
    }
    rx.last_byte_ms = t;

    size_t n = 0;
    while (tinyusb_cdcacm_read(itf, usb_buf, sizeof(usb_buf), &n) == ESP_OK && n > 0) {
        feed(usb_buf, n);
    }
}

static void on_line_state(int itf, cdcacm_event_t *event)
{
    // The helper (re)opened or closed the port: start from a clean slate
    ESP_LOGI(TAG, "helper %s the port", event->line_state_changed_data.dtr ? "opened" : "closed");
    rx.phase = RX_MAGIC0;
}

/* --- Public ------------------------------------------------------------------------------ */

void link_send(const cJSON *msg)
{
    if (!tud_cdc_n_connected(TINYUSB_CDC_ACM_0)) {
        ESP_LOGW(TAG, "helper not connected, dropping message");
        return;
    }
    char *json = cJSON_PrintUnformatted(msg);
    if (json == NULL) {
        return;
    }
    uint32_t n = strlen(json);
    uint8_t hdr[PROTO_HDR_LEN] = { PROTO_MAGIC0, PROTO_MAGIC1, PROTO_JSON };
    put_u32le(&hdr[3], n);
    tinyusb_cdcacm_write_queue(TINYUSB_CDC_ACM_0, hdr, sizeof(hdr));
    tinyusb_cdcacm_write_queue(TINYUSB_CDC_ACM_0, (const uint8_t *)json, n);
    tinyusb_cdcacm_write_flush(TINYUSB_CDC_ACM_0, 0); // non-blocking; TinyUSB sends the rest
    ESP_LOGI(TAG, "sent %s", json);
    cJSON_free(json);
}

void link_init(void)
{
    blob_buf = heap_caps_malloc(PROTO_BLOB_MAX_LEN, MALLOC_CAP_SPIRAM);
    ESP_ERROR_CHECK(blob_buf ? ESP_OK : ESP_ERR_NO_MEM);

    const tinyusb_config_cdcacm_t acm = {
        .cdc_port = TINYUSB_CDC_ACM_0,
        .callback_rx = on_rx,
        .callback_line_state_changed = on_line_state,
    };
    ESP_ERROR_CHECK(tinyusb_cdcacm_init(&acm));
}
