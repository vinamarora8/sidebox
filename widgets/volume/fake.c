// The fake Mac's volume.
// Scenes: muted, no_volume (the Mac's output device has no volume control), switch_output (muted,
// and for a while the Mac uses an output without one), volume_keys (the volume keeps changing, like
// when the Mac's volume keys are held)

#include <string.h>

#include "fake.h"

#define KEY_MS      100               // between two steps of the volume keys
#define SWITCH_MS   (SETTLE_MS + 300) // to the output without a volume control
#define SWITCHED_MS 1500              // until it's back to the other one

static int level = 62; // sampleVolume() in design.js
static bool muted;
static bool no_control;
static bool switches_output;
static bool keys_held;
static uint32_t next_key = SETTLE_MS + KEY_MS; // not before the first touch
static bool changed;                           // by an action or the keys

static void mute(void)
{
    muted = true;
}

static void remove_control(void)
{
    no_control = true;
}

static void switch_output(void)
{
    muted = true;
    switches_output = true;
}

static void hold_keys(void)
{
    keys_held = true;
}

static void send_state(void)
{
    cJSON *msg = new_message("volume.state", NULL);
    cJSON_AddBoolToObject(msg, "available", !no_control);
    if (!no_control) {
        cJSON_AddNumberToObject(msg, "level", level);
        cJSON_AddBoolToObject(msg, "muted", muted);
    }
    deliver(msg);
}

static void tick(bool beat)
{
    if (switches_output) {
        bool switched = now_ms() >= SWITCH_MS && now_ms() < SWITCH_MS + SWITCHED_MS;
        changed = changed || switched != no_control;
        no_control = switched;
    }
    if (keys_held && now_ms() >= next_key) {
        next_key += KEY_MS;
        level = (level + 6) % 100;
        changed = true;
    }
    if (changed || beat) {
        changed = false;
        send_state();
    }
}

static void on_action(const char *action, const cJSON *msg)
{
    if (strcmp(action, "volume.set") == 0) {
        level = (int)cJSON_GetNumberValue(cJSON_GetObjectItemCaseSensitive(msg, "level"));
        muted = false;
    } else if (strcmp(action, "volume.mute") == 0) {
        muted = cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(msg, "muted"));
    }
    changed = true;
}

const fake_t fake_volume = {
    .name = "volume",
    .widgets = (const char *const[]){ "rail", "mute", "volume", NULL },
    .scenes =
        (const fake_scene_t[]){
            { "muted", mute },
            { "no_volume", remove_control },
            { "switch_output", switch_output },
            { "volume_keys", hold_keys },
            { 0 },
        },
    .send = send_state,
    .tick = tick,
    .on_action = on_action,
};
