// Macros: buttons that each do one thing on the Mac. Every button is a widget of its own.
//
// Topic: macro.state. Action: macro.run. See docs/widgets/macro.md.
//
// The board only knows a macro's icon and whether it has an on and an off. What it does is up to
// the Mac: see host/sidebox_host/providers/macro.py.

#include <string.h>

#include "theme.h"
#include "widget.h"

#define SETTLE_MS 300 // after a tap, until the Mac has caught up with what we sent

/* --- Macros with an on and an off ---------------------------------------------------------- */

typedef struct {             // the state of one button
    const char *id;          // in macro.run, and the field in macro.state
    lv_subject_t *available; // bool: the Mac can turn it on and off
    lv_subject_t *on;        // bool
    uint32_t tap_tick;       // the last tap
    bool tapped;             // there was one (tap_tick is valid)
} toggle_t;

static void toggle_on_message(void *state, const char *topic, const cJSON *msg)
{
    toggle_t *toggle = state;
    if (strcmp(topic, "macro.state") != 0) {
        return;
    }
    if (toggle->tapped && lv_tick_elaps(toggle->tap_tick) < SETTLE_MS) {
        return; // may still be from before the tap. The helper resends it every second
    }
    const cJSON *on = cJSON_GetObjectItemCaseSensitive(msg, toggle->id);
    lv_subject_set_int(toggle->available, cJSON_IsBool(on));
    lv_subject_set_int(toggle->on, cJSON_IsTrue(on));
}

static void toggle_clicked_cb(lv_event_t *e)
{
    toggle_t *toggle = lv_event_get_user_data(e);
    bool on = !lv_subject_get_int(toggle->on);
    lv_subject_set_int(toggle->on, on); // at once, without waiting for the Mac
    toggle->tap_tick = lv_tick_get();
    toggle->tapped = true;

    cJSON *params = cJSON_CreateObject();
    cJSON_AddStringToObject(params, "id", toggle->id);
    cJSON_AddBoolToObject(params, "on", on);
    ui_send_action(lv_event_get_target_obj(e), "macro.run", params);
}

static void set_enabled(lv_obj_t *obj, bool enabled)
{
    lv_obj_set_disabled(obj, !enabled);
}

/* --- Objects ----------------------------------------------------------------------------- */

static lv_obj_t *build_button(lv_obj_t *root, const char *icon)
{
    lv_obj_t *btn = theme_glass_button(root, 112, icon);
    lv_obj_set_style_text_font(btn, THEME_FONT_ICONS_46, 0);
    return btn;
}

static void build_toggle(lv_obj_t *root, const char *icon, const char *id, toggle_t *toggle)
{
    toggle->id = id;
    toggle->available = lv_subject_create(LV_SUBJECT_TYPE_INT);
    toggle->on = lv_subject_create(LV_SUBJECT_TYPE_INT);
    lv_obj_t *btn = build_button(root, icon);
    lv_obj_add_event_cb(btn, toggle_clicked_cb, LV_EVENT_CLICKED, toggle);
    lv_obj_bind_checked(btn, toggle->on);
    lv_obj_bind_bool(btn, toggle->available, set_enabled);
}

static void toggle_destroy(void *state)
{
    toggle_t *toggle = state;
    lv_subject_delete(toggle->available);
    lv_subject_delete(toggle->on);
}

static void run_clicked_cb(lv_event_t *e)
{
    cJSON *params = cJSON_CreateObject();
    cJSON_AddStringToObject(params, "id", lv_event_get_user_data(e));
    ui_send_action(lv_event_get_target_obj(e), "macro.run", params);
}

static void build_run_button(lv_obj_t *root, const char *icon, const char *id)
{
    lv_obj_add_event_cb(build_button(root, icon), run_clicked_cb, LV_EVENT_CLICKED, (void *)id);
}

/* --- Widgets ------------------------------------------------------------------------------- */

static void mic_create(lv_obj_t *root, void *state)
{
    build_toggle(root, THEME_SYMBOL_MIC_SLASH, "mic", state);
}

static void awake_create(lv_obj_t *root, void *state)
{
    build_toggle(root, THEME_SYMBOL_COFFEE, "awake", state);
}

static void screenshot_create(lv_obj_t *root, void *state)
{
    (void)state;
    build_run_button(root, THEME_SYMBOL_CROP, "screenshot");
}

static void lock_create(lv_obj_t *root, void *state)
{
    (void)state;
    build_run_button(root, THEME_SYMBOL_LOCK, "lock");
}

const ui_widget_t macro_mic_widget = {
    .type = "macro",
    .id = "mic",
    .w = 112,
    .h = 112,
    .state_size = sizeof(toggle_t),
    .create = mic_create,
    .destroy = toggle_destroy,
    .on_message = toggle_on_message,
};

const ui_widget_t macro_awake_widget = {
    .type = "macro",
    .id = "awake",
    .w = 112,
    .h = 112,
    .state_size = sizeof(toggle_t),
    .create = awake_create,
    .destroy = toggle_destroy,
    .on_message = toggle_on_message,
};

const ui_widget_t macro_screenshot_widget = {
    .type = "macro",
    .id = "screenshot",
    .w = 112,
    .h = 112,
    .create = screenshot_create,
};

const ui_widget_t macro_lock_widget = {
    .type = "macro",
    .id = "lock",
    .w = 112,
    .h = 112,
    .create = lock_create,
};
