// GitHub: how many notifications are in the inbox, as two badges on a button that opens it on the
// Mac. Red is unread. Yellow is read, but not done.
//
// Topic: github.notifications. Action: github.open. See docs/protocol.md.

#include <string.h>

#include "theme.h"
#include "widgets.h"

#define BADGE_SIDE 36
#define MOST       99 // what a badge has room for. Above that it says "99+"

/* --- Model ------------------------------------------------------------------------------- */

typedef struct {
    lv_subject_t *unread, *read; // 0 also when the Mac doesn't say
} inbox_t;

static void on_message(void *state, const char *topic, const cJSON *msg)
{
    inbox_t *inbox = state;
    if (strcmp(topic, "github.notifications") != 0) {
        return;
    }
    lv_subject_set_int(inbox->unread, ui_json_int(msg, "unread", 0));
    lv_subject_set_int(inbox->read, ui_json_int(msg, "read", 0));
}

/* --- Objects ----------------------------------------------------------------------------- */

static lv_style_t st_badge;

static void styles_init(void)
{
    static bool done;
    if (done) { // by another copy
        return;
    }
    done = true;

    lv_style_init(&st_badge);
    lv_style_set_min_width(&st_badge, BADGE_SIDE);
    lv_style_set_height(&st_badge, BADGE_SIDE);
    lv_style_set_pad_hor(&st_badge, 8);
    lv_style_set_pad_top(&st_badge, (BADGE_SIDE - lv_font_get_line_height(THEME_FONT_24)) / 2);
    lv_style_set_radius(&st_badge, LV_RADIUS_CIRCLE);
    lv_style_set_bg_opa(&st_badge, LV_OPA_COVER);
    lv_style_set_text_font(&st_badge, THEME_FONT_24);
    lv_style_set_text_align(&st_badge, LV_TEXT_ALIGN_CENTER);
}

static void show_count(lv_observer_t *observer, lv_subject_t *subject)
{
    lv_obj_t *badge = lv_observer_get_target_obj(observer);
    int32_t count = lv_subject_get_int(subject);
    lv_obj_set_hidden(badge, count == 0);
    if (count > MOST) {
        lv_label_set_text_fmt(badge, "%d+", MOST);
    } else {
        lv_label_set_text_fmt(badge, "%d", (int)count);
    }
}

// In a corner of the button's square, which puts it on the circle's edge
static void build_badge(lv_obj_t *btn, lv_align_t corner, uint32_t color, uint32_t text_color,
                        lv_subject_t *count)
{
    lv_obj_t *badge = theme_label(btn, &st_badge, "");
    lv_obj_set_style_bg_color(badge, lv_color_hex(color), 0);
    lv_obj_set_style_text_color(badge, lv_color_hex(text_color), 0);
    lv_obj_align(badge, corner, 0, 0);
    lv_subject_add_observer_obj(count, show_count, badge, NULL);
}

static void clicked_cb(lv_event_t *e)
{
    ui_send_action(lv_event_get_target_obj(e), "github.open", NULL);
}

static void create(lv_obj_t *root, void *state)
{
    inbox_t *inbox = state;
    inbox->unread = lv_subject_create(LV_SUBJECT_TYPE_INT);
    inbox->read = lv_subject_create(LV_SUBJECT_TYPE_INT);
    styles_init();

    lv_obj_t *btn = theme_glass_button(root, 112, THEME_SYMBOL_GITHUB);
    lv_obj_set_style_text_font(btn, THEME_FONT_ICONS_46, 0);
    lv_obj_add_event_cb(btn, clicked_cb, LV_EVENT_CLICKED, NULL);
    build_badge(btn, LV_ALIGN_TOP_RIGHT, THEME_UNREAD, THEME_TEXT, inbox->unread);
    build_badge(btn, LV_ALIGN_BOTTOM_RIGHT, THEME_READ, THEME_ON_WHITE, inbox->read);
}

static void destroy(void *state)
{
    inbox_t *inbox = state;
    lv_subject_delete(inbox->unread);
    lv_subject_delete(inbox->read);
}

const ui_widget_t github_widget = {
    .name = "github",
    .state_size = sizeof(inbox_t),
    .create = create,
    .destroy = destroy,
    .on_message = on_message,
};
