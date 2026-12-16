// GitHub: how many notifications are in the inbox, as two badges on a button that opens it on the
// Mac. Red is unread. Yellow is read, but not done.
//
// Topic: github.notifications. Action: github.open. See docs/protocol.md.

#include <string.h>

#include "theme.h"
#include "widgets.h"

/* --- Model ------------------------------------------------------------------------------- */

static lv_subject_t *s_unread, *s_read; // 0 also when the Mac doesn't say

static void on_message(const char *topic, const cJSON *msg)
{
    if (strcmp(topic, "github.notifications") != 0) {
        return;
    }
    lv_subject_set_int(s_unread, ui_json_int(msg, "unread", 0));
    lv_subject_set_int(s_read, ui_json_int(msg, "read", 0));
}

/* --- Objects ----------------------------------------------------------------------------- */

static void clicked_cb(lv_event_t *e)
{
    (void)e;
    ui_send_action("github.open", NULL);
}

static void create(lv_obj_t *root)
{
    s_unread = lv_subject_create(LV_SUBJECT_TYPE_INT);
    s_read = lv_subject_create(LV_SUBJECT_TYPE_INT);

    lv_obj_t *btn = theme_glass_button(root, 112, THEME_SYMBOL_GITHUB);
    lv_obj_set_style_text_font(btn, THEME_FONT_ICONS_46, 0);
    lv_obj_add_event_cb(btn, clicked_cb, LV_EVENT_CLICKED, NULL);
    theme_badge(btn, LV_ALIGN_TOP_RIGHT, THEME_UNREAD, THEME_TEXT, s_unread);
    theme_badge(btn, LV_ALIGN_BOTTOM_RIGHT, THEME_READ, THEME_ON_WHITE, s_read);
}

const ui_widget_t github_widget = {
    .name = "github",
    .create = create,
    .on_message = on_message,
};
