// Focus timer: a button that starts a countdown on the Mac. It shows the minutes that are left,
// with a ring that runs down. When the time is up, it's on until it's tapped.
//
// Topic: timer.state. Action: timer.toggle. See README.md.

#include <string.h>

#include "theme.h"
#include "widget.h"

#define ICON THEME_ICON(46, "\uF252")

// Numbers from design.css
#define RING_WIDTH 6

#define IDLE (-1)

/* --- Model ------------------------------------------------------------------------------- */

typedef struct {
    lv_subject_t *minutes; // that are left. 0: the time is up, or IDLE
    lv_subject_t *percent; // of the time that's left
} countdown_t;

static void on_message(void *state, const char *topic, const cJSON *msg)
{
    countdown_t *countdown = state;
    if (strcmp(topic, "timer.state") != 0) {
        return;
    }
    lv_subject_set_int(countdown->minutes, ui_json_int(msg, "minutes", IDLE));
    lv_subject_set_int(countdown->percent, ui_json_int(msg, "percent", 0));
}

/* --- Objects ----------------------------------------------------------------------------- */

static void clicked_cb(lv_event_t *e)
{
    ui_send_action(lv_event_get_target_obj(e), "timer.toggle", NULL);
}

static void show_if_running(lv_obj_t *obj, int32_t minutes)
{
    lv_obj_set_hidden(obj, minutes <= 0);
}

static void hide_if_running(lv_obj_t *obj, int32_t minutes)
{
    lv_obj_set_hidden(obj, minutes > 0);
}

static void turn_on_if_done(lv_obj_t *btn, int32_t minutes)
{
    lv_obj_set_checked(btn, minutes == 0);
}

static lv_obj_t *build_ring(lv_obj_t *btn)
{
    lv_obj_t *ring = lv_arc_create(btn);
    lv_obj_remove_style_all(ring); // also the knob's
    lv_obj_set_clickable(ring, false);
    lv_obj_set_size(ring, LV_PCT(100), LV_PCT(100));
    lv_arc_set_bg_angles(ring, 0, 360);
    lv_arc_set_rotation(ring, 270); // from the top
    lv_obj_set_style_arc_width(ring, RING_WIDTH, LV_PART_MAIN);
    lv_obj_set_style_arc_color(ring, lv_color_hex(THEME_GLASS), LV_PART_MAIN);
    lv_obj_set_style_arc_opa(ring, THEME_OPA_TRACK, LV_PART_MAIN);
    lv_obj_set_style_arc_width(ring, RING_WIDTH, LV_PART_INDICATOR);
    lv_obj_set_style_arc_color(ring, lv_color_hex(THEME_TEXT), LV_PART_INDICATOR);
    lv_obj_set_style_arc_rounded(ring, true, LV_PART_INDICATOR);
    return ring;
}

static void create(lv_obj_t *root, void *state)
{
    countdown_t *countdown = state;
    countdown->minutes = lv_subject_create(LV_SUBJECT_TYPE_INT);
    countdown->percent = lv_subject_create(LV_SUBJECT_TYPE_INT);
    lv_subject_set_int(countdown->minutes, IDLE);

    lv_obj_t *btn = theme_glass_button(root, 112, ICON);
    lv_obj_add_event_cb(btn, clicked_cb, LV_EVENT_CLICKED, NULL);
    lv_obj_bind_int(btn, countdown->minutes, turn_on_if_done);
    lv_obj_bind_int(lv_obj_get_child(btn, 0), countdown->minutes, hide_if_running);

    lv_obj_t *minutes = lv_label_create(btn);
    lv_obj_set_style_text_font(minutes, THEME_FONT_24, 0);
    lv_obj_align(minutes, LV_ALIGN_CENTER, 0, 1); // puts the digits in the middle, like the design
    lv_label_bind_text(minutes, countdown->minutes, "%d");
    lv_obj_bind_int(minutes, countdown->minutes, show_if_running);

    lv_obj_t *ring = build_ring(btn);
    lv_obj_bind_int(ring, countdown->percent, lv_arc_set_value);
    lv_obj_bind_int(ring, countdown->minutes, show_if_running);
}

static void destroy(void *state)
{
    countdown_t *countdown = state;
    lv_subject_delete(countdown->minutes);
    lv_subject_delete(countdown->percent);
}

const ui_widget_t timer_widget = {
    .type = "timer",
    .w = 112,
    .h = 112,
    .state_size = sizeof(countdown_t),
    .create = create,
    .destroy = destroy,
    .on_message = on_message,
};
