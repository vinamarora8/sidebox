// GitHub: how many notifications are in the inbox, as two badges on a button that opens it on the
// Mac. What each badge counts is up to the Mac, and so is its color.
//
// Topic: github.notifications. Action: github.open. See README.md.

#include <string.h>

#include "theme.h"
#include "widget.h"

#define LOGO THEME_ICON(46, "\uF09B")

/* --- Model ------------------------------------------------------------------------------- */

typedef struct {
    lv_subject_t *count; // 0 also when the Mac doesn't say
    lv_obj_t *obj;
} badge_t;

typedef struct {
    badge_t top, bottom;
} inbox_t;

static const struct {
    const char *name; // what the Mac calls it
    uint32_t color, text;
} colors[] = {
    { "red", THEME_RED, THEME_TEXT },           { "orange", THEME_ORANGE, THEME_ON_WHITE },
    { "yellow", THEME_YELLOW, THEME_ON_WHITE }, { "green", THEME_GREEN, THEME_ON_WHITE },
    { "teal", THEME_TEAL, THEME_ON_WHITE },     { "blue", THEME_BLUE, THEME_TEXT },
    { "purple", THEME_PURPLE, THEME_TEXT },     { "pink", THEME_PINK, THEME_ON_WHITE },
};

static void set_color(lv_obj_t *badge, const char *name)
{
    for (size_t i = 0; i < sizeof(colors) / sizeof(colors[0]); i++) {
        if (strcmp(colors[i].name, name) == 0) {
            lv_obj_set_style_bg_color(badge, lv_color_hex(colors[i].color), 0);
            lv_obj_set_style_text_color(badge, lv_color_hex(colors[i].text), 0);
        }
    }
}

static void on_message(void *state, const char *topic, const cJSON *msg)
{
    inbox_t *inbox = state;
    if (strcmp(topic, "github.notifications") != 0) {
        return;
    }
    set_color(inbox->top.obj, ui_json_str(msg, "top_color", ""));
    set_color(inbox->bottom.obj, ui_json_str(msg, "bottom_color", ""));
    lv_subject_set_int(inbox->top.count, ui_json_int(msg, "top", 0));
    lv_subject_set_int(inbox->bottom.count, ui_json_int(msg, "bottom", 0));
}

/* --- Objects ----------------------------------------------------------------------------- */

static void clicked_cb(lv_event_t *e)
{
    ui_send_action(lv_event_get_target_obj(e), "github.open", NULL);
}

// Hidden until the Mac says what's in it, and then it also says the color
static badge_t make_badge(lv_obj_t *btn, lv_align_t corner)
{
    lv_subject_t *count = lv_subject_create(LV_SUBJECT_TYPE_INT);
    lv_obj_t *obj = theme_badge(btn, corner, THEME_UNREAD, THEME_TEXT, count);
    return (badge_t){ .count = count, .obj = obj };
}

static void create(lv_obj_t *root, void *state)
{
    inbox_t *inbox = state;
    lv_obj_t *btn = theme_glass_button(root, 112, LOGO);
    lv_obj_add_event_cb(btn, clicked_cb, LV_EVENT_CLICKED, NULL);
    inbox->top = make_badge(btn, LV_ALIGN_TOP_RIGHT);
    inbox->bottom = make_badge(btn, LV_ALIGN_BOTTOM_RIGHT);
}

static void destroy(void *state)
{
    inbox_t *inbox = state;
    lv_subject_delete(inbox->top.count);
    lv_subject_delete(inbox->bottom.count);
}

const ui_widget_t github_widget = {
    .type = "github",
    .w = 112,
    .h = 112,
    .state_size = sizeof(inbox_t),
    .create = create,
    .destroy = destroy,
    .on_message = on_message,
};
