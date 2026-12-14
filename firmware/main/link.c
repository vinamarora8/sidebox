// USB CDC link to the Mac helper, on the board's USB OTG port (set up in usb.c). Parses frames (see proto.h)
// and hands them to the UI. Everything here runs in the TinyUSB task.

#include "link.h"

#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include <sys/param.h>

#include "cJSON.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "bsp/esp-bsp.h"
#include "esp_timer.h"
#include "proto.h"
#include "tinyusb.h"
#include "tinyusb_cdc_acm.h"
#include "tusb.h"
#include "ui.h"

static const char *TAG = "link";

#define FRAME_TIMEOUT_MS 1000  // drop a half-received frame after this much silence

typedef enum { RX_MAGIC0, RX_MAGIC1, RX_HEADER, RX_PAYLOAD, RX_SKIP } rx_phase_t;

static struct {
    rx_phase_t phase;
    uint8_t hdr[5];  // type:u8 len:u32le
    size_t hdr_got;
    uint8_t type;
    uint32_t len, got;
    uint8_t *dst;
    uint32_t last_byte_ms;
} rx;

static char state_json[PROTO_STATE_MAX_LEN + 1];
static np_state_t state;
// Album art is double-buffered in PSRAM: the UI shows art_buf[art_front] while the next
// one is received into the other buffer.
static uint8_t *art_buf[2];
static int art_front;
static uint8_t usb_buf[CONFIG_TINYUSB_CDC_RX_BUFSIZE];

static uint32_t now_ms(void)
{
    return (uint32_t)(esp_timer_get_time() / 1000);
}

static void copy_str(char *dst, size_t n, const cJSON *obj, const char *key)
{
    const cJSON *it = cJSON_GetObjectItemCaseSensitive(obj, key);
    strlcpy(dst, cJSON_IsString(it) ? it->valuestring : "", n);
}

static uint32_t get_u32(const cJSON *obj, const char *key)
{
    const cJSON *it = cJSON_GetObjectItemCaseSensitive(obj, key);
    return (cJSON_IsNumber(it) && it->valuedouble > 0) ? (uint32_t)it->valuedouble : 0;
}

static void handle_state(uint32_t len)
{
    state_json[len] = '\0';
    cJSON *root = cJSON_Parse(state_json);
    if (root == NULL) {
        ESP_LOGW(TAG, "bad state JSON");
        return;
    }
    memset(&state, 0, sizeof(state));
    state.active = cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(root, "active"));
    state.playing = cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(root, "playing"));
    copy_str(state.title, sizeof(state.title), root, "title");
    copy_str(state.artist, sizeof(state.artist), root, "artist");
    copy_str(state.album, sizeof(state.album), root, "album");
    state.duration_ms = get_u32(root, "duration_ms");
    state.position_ms = get_u32(root, "position_ms");
    cJSON_Delete(root);

    bsp_display_lock(-1);
    ui_set_state(&state);
    bsp_display_unlock();
}

static void handle_art(uint32_t len)
{
    const uint8_t *b = art_buf[!art_front];
    uint16_t w = b[0] | b[1] << 8;
    uint16_t h = b[2] | b[3] << 8;
    uint32_t bg = b[4] | b[5] << 8 | b[6] << 16;
    if (w == 0 || h == 0 || w > PROTO_ART_MAX_SIDE || h > PROTO_ART_MAX_SIDE ||
        len != PROTO_ART_HDR_LEN + (uint32_t)w * h * 2) {
        ESP_LOGW(TAG, "bad art frame (%ux%u, %" PRIu32 " bytes)", w, h, len);
        return;
    }
    art_front = !art_front;
    ESP_LOGI(TAG, "art %ux%u", w, h);

    bsp_display_lock(-1);
    ui_set_art(b + PROTO_ART_HDR_LEN, w, h, bg);
    bsp_display_unlock();
}

static void frame_done(void)
{
    if (rx.phase == RX_PAYLOAD) {
        if (rx.type == PROTO_STATE) {
            handle_state(rx.len);
        } else if (rx.type == PROTO_ART) {
            handle_art(rx.len);
        }
    }
    rx.phase = RX_MAGIC0;
}

static void begin_payload(void)
{
    rx.type = rx.hdr[0];
    rx.len = rx.hdr[1] | rx.hdr[2] << 8 | rx.hdr[3] << 16 | (uint32_t)rx.hdr[4] << 24;
    rx.got = 0;
    rx.dst = NULL;
    if (rx.type == PROTO_STATE && rx.len <= PROTO_STATE_MAX_LEN) {
        rx.dst = (uint8_t *)state_json;
    } else if (rx.type == PROTO_ART && rx.len >= PROTO_ART_HDR_LEN && rx.len <= PROTO_ART_MAX_LEN) {
        rx.dst = art_buf[!art_front];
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
    ESP_LOGI(TAG, "host %s the port", event->line_state_changed_data.dtr ? "opened" : "closed");
    rx.phase = RX_MAGIC0;
}

void link_send_command(const char *cmd)
{
    if (!tud_cdc_n_connected(TINYUSB_CDC_ACM_0)) {
        ESP_LOGW(TAG, "helper not connected, dropping \"%s\"", cmd);
        return;
    }
    char json[64];
    int n = snprintf(json, sizeof(json), "{\"cmd\":\"%s\"}", cmd);
    const uint8_t hdr[] = {PROTO_MAGIC0, PROTO_MAGIC1, PROTO_CMD, n & 0xff, 0, 0, 0};
    tinyusb_cdcacm_write_queue(TINYUSB_CDC_ACM_0, hdr, sizeof(hdr));
    tinyusb_cdcacm_write_queue(TINYUSB_CDC_ACM_0, (const uint8_t *)json, n);
    tinyusb_cdcacm_write_flush(TINYUSB_CDC_ACM_0, 0);  // non-blocking; TinyUSB sends the rest
    ESP_LOGI(TAG, "sent %s", cmd);
}

void link_init(void)
{
    for (int i = 0; i < 2; i++) {
        art_buf[i] = heap_caps_aligned_alloc(64, PROTO_ART_MAX_LEN, MALLOC_CAP_SPIRAM);
        ESP_ERROR_CHECK(art_buf[i] ? ESP_OK : ESP_ERR_NO_MEM);
    }

    const tinyusb_config_cdcacm_t acm = {
        .cdc_port = TINYUSB_CDC_ACM_0,
        .callback_rx = on_rx,
        .callback_line_state_changed = on_line_state,
    };
    ESP_ERROR_CHECK(tinyusb_cdcacm_init(&acm));
}
