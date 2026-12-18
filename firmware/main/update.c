// Runs in the TinyUSB task (see link.c). Flash writes make the Mac wait, which is all the flow
// control an update needs.

#include "update.h"

#include <inttypes.h>
#include <stdio.h>
#include <string.h>

#include "esp_app_desc.h"
#include "esp_log.h"
#include "esp_ota_ops.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "link.h"

static const char *TAG = "update";

#define TRIAL_MS       60000 // new firmware has this long after boot to prove that it works, ...
#define PROOF_MS       10000 // ... by getting messages for this long, ...
#define PROOF_GAP_MS   3000  // ... with no more than this between them (`clock` comes every 1s)
#define REPLY_GRACE_MS 300   // before restarting, so the last reply still reaches the Mac

static esp_timer_handle_t restart_timer;
static bool on_trial;
static int64_t proof_start_ms, last_message_ms;

static struct {
    bool active;
    esp_ota_handle_t handle;
    const esp_partition_t *slot;
    uint32_t size, received;
} incoming;

/* --- Trial of new firmware --------------------------------------------------------------- */

static void restart_cb(void *arg)
{
    // On trial, this is also the rollback: the bootloader picks the other slot after any restart
    esp_restart();
}

static void restart_in(uint32_t ms)
{
    ESP_ERROR_CHECK(esp_timer_start_once(restart_timer, ms * 1000ULL));
}

void update_init(void)
{
    const esp_timer_create_args_t args = { .callback = restart_cb, .name = "restart" };
    ESP_ERROR_CHECK(esp_timer_create(&args, &restart_timer));

    esp_ota_img_states_t state;
    on_trial = esp_ota_get_state_partition(esp_ota_get_running_partition(), &state) == ESP_OK &&
               state == ESP_OTA_IMG_PENDING_VERIFY;
    if (on_trial) {
        ESP_LOGW(TAG, "new firmware, on trial");
        restart_in(TRIAL_MS);
    }
}

void update_ui_got_message(void)
{
    if (!on_trial) {
        return;
    }
    int64_t now = esp_timer_get_time() / 1000;
    if (last_message_ms == 0 || now - last_message_ms > PROOF_GAP_MS) {
        proof_start_ms = now;
    }
    last_message_ms = now;
    if (now - proof_start_ms < PROOF_MS) {
        return;
    }
    esp_err_t err = esp_ota_mark_app_valid_cancel_rollback();
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "couldn't keep the new firmware: %s", esp_err_to_name(err));
        return; // the countdown keeps running
    }
    esp_timer_stop(restart_timer);
    on_trial = false;
    ESP_LOGI(TAG, "the new firmware works, keeping it");
}

/* --- Receiving an update ----------------------------------------------------------------- */

static void begin(uint32_t size)
{
    if (incoming.active) {
        esp_ota_abort(incoming.handle); // the Mac gave up on the last one and started over
    }
    memset(&incoming, 0, sizeof(incoming));
    incoming.slot = esp_ota_get_next_update_partition(NULL);
    incoming.size = size;
    ESP_LOGI(TAG, "receiving %" PRIu32 " bytes into %s", size, incoming.slot->label);
}

static esp_err_t write_chunk(uint32_t offset, uint32_t size, const uint8_t *data, size_t len)
{
    if (offset == 0) {
        begin(size);
        // Erase as we go: erasing everything here would block for seconds
        esp_err_t err = esp_ota_begin(incoming.slot, OTA_WITH_SEQUENTIAL_WRITES, &incoming.handle);
        if (err != ESP_OK) {
            return err;
        }
        incoming.active = true;
    }
    if (!incoming.active || offset != incoming.received || size != incoming.size) {
        return ESP_ERR_INVALID_STATE;
    }
    if (len > incoming.size - incoming.received) {
        return ESP_ERR_INVALID_SIZE;
    }
    esp_err_t err = esp_ota_write(incoming.handle, data, len);
    if (err == ESP_OK) {
        incoming.received += len;
    }
    return err;
}

// Check the whole image, and make it the one to boot
static esp_err_t finish(void)
{
    incoming.active = false;
    esp_err_t err = esp_ota_end(incoming.handle);
    return err == ESP_OK ? esp_ota_set_boot_partition(incoming.slot) : err;
}

/* --- Messages ---------------------------------------------------------------------------- */

static void send_action(const char *action, cJSON *msg)
{
    cJSON_AddStringToObject(msg, "action", action);
    link_send(msg);
    cJSON_Delete(msg);
}

static void send_status(void)
{
    const esp_app_desc_t *app = esp_app_get_description();
    char hash[sizeof(app->app_elf_sha256) * 2 + 1];
    for (size_t i = 0; i < sizeof(app->app_elf_sha256); i++) {
        snprintf(hash + 2 * i, 3, "%02x", app->app_elf_sha256[i]);
    }
    cJSON *msg = cJSON_CreateObject();
    cJSON_AddStringToObject(msg, "hash", hash);
    cJSON_AddStringToObject(msg, "slot", esp_ota_get_running_partition()->label);
    cJSON_AddBoolToObject(msg, "trial", on_trial);
    send_action("firmware.status", msg);
}

static const char *topic_of(const cJSON *msg)
{
    const char *topic = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(msg, "topic"));
    return topic ? topic : "";
}

static uint32_t get_u32(const cJSON *msg, const char *key)
{
    const cJSON *it = cJSON_GetObjectItemCaseSensitive(msg, key);
    return cJSON_IsNumber(it) ? (uint32_t)it->valuedouble : 0;
}

bool update_on_message(const cJSON *msg)
{
    if (strcmp(topic_of(msg), "firmware.status") != 0) {
        return false;
    }
    send_status();
    return true;
}

bool update_on_blob(const cJSON *header, const uint8_t *data, size_t len)
{
    if (strcmp(topic_of(header), "firmware.chunk") != 0) {
        return false;
    }
    esp_err_t err = write_chunk(get_u32(header, "offset"), get_u32(header, "size"), data, len);
    bool complete = err == ESP_OK && incoming.received == incoming.size;
    if (complete) {
        err = finish();
    }
    cJSON *reply = cJSON_CreateObject();
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "update failed: %s", esp_err_to_name(err));
        cJSON_AddStringToObject(reply, "message", esp_err_to_name(err));
        send_action("firmware.error", reply);
        return true;
    }
    cJSON_AddNumberToObject(reply, "received", incoming.received);
    send_action("firmware.progress", reply);
    if (complete) {
        restart_in(REPLY_GRACE_MS);
    }
    return true;
}
