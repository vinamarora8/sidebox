// The fake Mac's macros. Only the ones with an on and an off do something: the microphone, and
// keeping the Mac awake.
// Scenes: macros_on (both), no_mic (the Mac has no microphone that can be muted)

#include <string.h>

#include "fake.h"

static bool mic_muted, awake;
static bool no_mic;
static bool changed; // by an action

static void turn_on(void)
{
    mic_muted = awake = true;
}

static void remove_mic(void)
{
    no_mic = true;
}

static void send_state(void)
{
    cJSON *msg = new_message("macro.state", NULL);
    if (no_mic) {
        cJSON_AddNullToObject(msg, "mic");
    } else {
        cJSON_AddBoolToObject(msg, "mic", mic_muted);
    }
    cJSON_AddBoolToObject(msg, "awake", awake);
    deliver(msg);
}

static void tick(bool beat)
{
    if (changed || beat) {
        changed = false;
        send_state();
    }
}

// macro.run
static void on_action(const char *action, const cJSON *msg)
{
    const char *id = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(msg, "id"));
    bool on = cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(msg, "on"));
    if (strcmp(id, "mic") == 0) {
        mic_muted = on;
    } else if (strcmp(id, "awake") == 0) {
        awake = on;
    }
    changed = true;
}

const fake_t fake_macro = {
    .name = "macro",
    .widgets = (const char *const[]){ "macro", NULL },
    .scenes =
        (const fake_scene_t[]){
            { "macros_on", turn_on },
            { "no_mic", remove_mic },
            { 0 },
        },
    .send = send_state,
    .tick = tick,
    .on_action = on_action,
};
