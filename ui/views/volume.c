// Volume: the Mac's output volume as a vertical slider (filled from the bottom), with a mute
// button below it. Lives in the rail, so it's always on screen.
//
// Topics: volume.state. Actions: volume.set, volume.mute. See docs/protocol.md.
//
// The volume also changes on the Mac (keys, menu bar), and the board follows. But while a finger
// is on the slider, the slider only follows the finger: updates from the Mac are ignored until
// shortly after release, so the two never fight. Drags are throttled to one volume.set per
// SEND_MS, and on release the final value always goes out (unless the Mac already has it).

#include <string.h>

#include "theme.h"
#include "views.h"

#define SEND_MS   100 // at most ~10 volume.set a second while dragging
#define SETTLE_MS 300 // after release, until the Mac has caught up with our last volume.set
#define SLIDER_W  64  // px
#define TOUCH_PAD 16  // px of extra touch area around the slider, which is narrow for a finger

/* --- Model ------------------------------------------------------------------------------- */

static lv_subject_t *s_available; // bool: the Mac's output device has a volume control
static lv_subject_t *s_level;     // 0..100; bound both ways to the slider
static lv_subject_t *s_muted;     // bool

static void model_init(void)
{
    s_available = lv_subject_create(LV_SUBJECT_TYPE_INT);
    s_level = lv_subject_create(LV_SUBJECT_TYPE_INT);
    s_muted = lv_subject_create(LV_SUBJECT_TYPE_INT);
}

/* --- Dragging ---------------------------------------------------------------------------- */

static enum { IDLE, TOUCHED, SETTLING } drag;
static uint32_t release_tick;
static int32_t sent_level; // the level the Mac has: the last one sent, or its own at press
static uint32_t sent_tick;
static lv_timer_t *drag_timer; // runs while touched or settling

static void send_level(void)
{
    int32_t level = lv_subject_get_int(s_level);
    if (level == sent_level) {
        return;
    }
    cJSON *params = cJSON_CreateObject();
    cJSON_AddNumberToObject(params, "level", level);
    ui_send_action("volume.set", params);
    sent_level = level;
    sent_tick = lv_tick_get();
}

static void send_level_throttled(void)
{
    if (lv_tick_elaps(sent_tick) >= SEND_MS) {
        send_level();
    }
}

// Sends what the throttle held back while the finger rests, then ends the settling period
static void drag_timer_cb(lv_timer_t *t)
{
    if (drag == TOUCHED) {
        send_level_throttled();
    } else if (lv_tick_elaps(release_tick) >= SETTLE_MS) {
        drag = IDLE;
        lv_timer_pause(t);
    }
}

static void slider_event_cb(lv_event_t *e)
{
    switch (lv_event_get_code(e)) {
    case LV_EVENT_PRESSED:
        drag = TOUCHED;
        sent_level = lv_subject_get_int(s_level);
        sent_tick = lv_tick_get() - SEND_MS; // the first change goes out right away
        lv_timer_resume(drag_timer);
        break;
    case LV_EVENT_VALUE_CHANGED: // only from the finger; the binding to s_level doesn't send it
        send_level_throttled();
        break;
    case LV_EVENT_RELEASED:
    case LV_EVENT_PRESS_LOST:
        send_level(); // LVGL has already moved the slider to the release point
        drag = SETTLING;
        release_tick = lv_tick_get();
        break;
    default:
        break;
    }
}

/* --- Messages ---------------------------------------------------------------------------- */

static void on_state(const cJSON *msg)
{
    bool available = ui_json_bool(msg, "available", false);
    lv_subject_set_int(s_available, available);
    if (!available) {
        return;
    }
    lv_subject_set_int(s_muted, ui_json_bool(msg, "muted", false));
    if (drag == IDLE) { // see the note at the top
        lv_subject_set_int(s_level, ui_json_int(msg, "level", 0));
    }
}

static void on_message(const char *topic, const cJSON *msg)
{
    if (strcmp(topic, "volume.state") == 0) {
        on_state(msg);
    }
}

/* --- Styles ------------------------------------------------------------------------------ */

static lv_style_t st_track, st_fill, st_fill_muted, st_disabled, st_mute_checked;

static void styles_init(void)
{
    lv_style_init(&st_track);
    lv_style_set_width(&st_track, SLIDER_W);
    lv_style_set_radius(&st_track, 20);
    lv_style_set_bg_color(&st_track, lv_color_white());
    lv_style_set_bg_opa(&st_track, LV_OPA_20);

    lv_style_init(&st_fill);
    lv_style_set_radius(&st_fill, 20);
    lv_style_set_bg_color(&st_fill, lv_color_white());
    lv_style_set_bg_opa(&st_fill, LV_OPA_COVER);

    lv_style_init(&st_fill_muted); // the level is kept, but nothing plays
    lv_style_set_bg_opa(&st_fill_muted, LV_OPA_40);

    lv_style_init(&st_disabled); // no volume control on the Mac's output device
    lv_style_set_opa(&st_disabled, LV_OPA_30);

    lv_style_init(&st_mute_checked);
    lv_style_set_bg_opa(&st_mute_checked, LV_OPA_20);
}

/* --- Widgets ----------------------------------------------------------------------------- */

static void set_enabled(lv_obj_t *obj, bool enabled)
{
    lv_obj_set_disabled(obj, !enabled);
}

static void mute_icon_cb(lv_observer_t *observer, lv_subject_t *subject)
{
    int32_t level = lv_subject_get_int(s_level);
    const char *icon = lv_subject_get_int(s_muted) || level == 0 ? LV_SYMBOL_MUTE
                       : level < 50                              ? LV_SYMBOL_VOLUME_MID
                                                                 : LV_SYMBOL_VOLUME_MAX;
    lv_label_set_text_static(lv_observer_get_target_obj(observer), icon);
}

static void mute_clicked_cb(lv_event_t *e)
{
    cJSON *params = cJSON_CreateObject();
    cJSON_AddBoolToObject(params, "muted", !lv_subject_get_int(s_muted));
    ui_send_action("volume.mute", params);
}

static void build_slider(lv_obj_t *parent)
{
    lv_obj_t *slider = lv_slider_create(parent);
    lv_obj_remove_style_all(slider); // no knob: the fill's edge is the handle
    lv_obj_add_style(slider, &st_track, LV_PART_MAIN);
    lv_obj_add_style(slider, &st_fill, LV_PART_INDICATOR);
    lv_obj_add_style(slider, &st_disabled, LV_STATE_DISABLED);
    lv_obj_set_flex_grow(slider, 1); // taller than wide, so LVGL makes it vertical
    lv_obj_set_ext_click_area(slider, TOUCH_PAD);
    lv_slider_set_range(slider, 0, 100);

    lv_slider_bind_value(slider, s_level); // first, so s_level is current in slider_event_cb
    lv_obj_bind_style(slider, &st_fill_muted, LV_PART_INDICATOR, s_muted, 1);
    lv_obj_bind_bool(slider, s_available, set_enabled);
    lv_obj_add_event_cb(slider, slider_event_cb, LV_EVENT_ALL, NULL);
}

static void build_mute_button(lv_obj_t *parent)
{
    lv_obj_t *btn =
        theme_button(parent, LV_SYMBOL_VOLUME_MAX, &theme_icon_button, &theme_icon_button_pressed);
    lv_obj_set_style_margin_top(btn, 20, 0);
    lv_obj_add_style(btn, &st_mute_checked, LV_STATE_CHECKED);
    lv_obj_add_style(btn, &st_disabled, LV_STATE_DISABLED);
    lv_obj_add_event_cb(btn, mute_clicked_cb, LV_EVENT_CLICKED, NULL);

    lv_obj_bind_bool(btn, s_muted, lv_obj_set_checked);
    lv_obj_bind_bool(btn, s_available, set_enabled);
    lv_obj_t *icon = lv_obj_get_child(btn, 0);
    lv_subject_add_observer_obj(s_level, mute_icon_cb, icon, NULL);
    lv_subject_add_observer_obj(s_muted, mute_icon_cb, icon, NULL);
}

static void create(lv_obj_t *root)
{
    model_init();
    styles_init();

    lv_obj_t *col = theme_column(root, LV_FLEX_ALIGN_START);
    lv_obj_set_style_pad_top(col, 36, 0);
    lv_obj_set_style_pad_bottom(col, 56, 0); // mute button level with the playback controls
    build_slider(col);
    build_mute_button(col);

    drag_timer = lv_timer_create(drag_timer_cb, 20, NULL);
    lv_timer_pause(drag_timer);
}

const ui_view_t volume_view = {
    .name = "volume",
    .create = create,
    .on_message = on_message,
};
