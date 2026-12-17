// The fake Mac's timers. The `settings` of their buttons are applied. A tap turns one on and off,
// but the time stands still.
// Scenes: timer_running (every timer is on, with 40% of its time left), timer_done

#include <stdlib.h>

#include "fake.h"

static int percent = 100; // of its time, that's left on every timer that's on
static bool on_at_start;  // all of them
static cJSON *tapped;     // the names of the ones that a tap turned on since, or off
static bool changed;      // by an action

static void let_run(void)
{
    on_at_start = true;
    percent = 40;
}

static void let_finish(void)
{
    on_at_start = true;
    percent = 0;
}

static void send_to(const char *widget, const cJSON *settings)
{
    cJSON *msg = new_message("timer.state", widget);
    if (cJSON_HasObjectItem(tapped, widget) != on_at_start) {
        int length = atoi(text_of(settings, "minutes"));
        length = length ? length : 25; // the default in provider.py
        cJSON_AddNumberToObject(msg, "minutes", (length * percent + 99) / 100);
        cJSON_AddNumberToObject(msg, "percent", percent);
    } else {
        cJSON_AddNullToObject(msg, "minutes");
        cJSON_AddNullToObject(msg, "percent");
    }
    deliver(msg);
}

static void send_timers(void)
{
    for_each_widget("timer", send_to);
}

static void tick(bool beat)
{
    (void)beat;
    if (changed) {
        changed = false;
        send_timers();
    }
}

// timer.toggle
static void on_action(const char *action, const cJSON *msg)
{
    (void)action;
    const char *widget = text_of(msg, "widget");
    tapped = tapped ? tapped : cJSON_CreateObject();
    if (cJSON_HasObjectItem(tapped, widget)) {
        cJSON_DeleteItemFromObject(tapped, widget);
    } else {
        cJSON_AddTrueToObject(tapped, widget);
    }
    changed = true;
}

const fake_t fake_timer = {
    .name = "timer",
    .widgets = (const char *const[]){ "timer", NULL },
    .scenes =
        (const fake_scene_t[]){
            { "timer_running", let_run },
            { "timer_done", let_finish },
            { 0 },
        },
    .send = send_timers,
    .tick = tick,
    .on_action = on_action,
};
