// Slack: how many mentions and direct messages are unread, as badges on a button that opens Slack
// on the Mac. Each corner can have one. Which workspaces it counts is up to the Mac.
//
// Topic: slack.unread. Action: slack.open. See docs/protocol.md.

#include <string.h>

#include "theme.h"
#include "widgets.h"

static const struct {
    const char *field; // in slack.unread
    lv_align_t align;
} corners[] = {
    { "top_left", LV_ALIGN_TOP_LEFT },
    { "top_right", LV_ALIGN_TOP_RIGHT },
    { "bottom_left", LV_ALIGN_BOTTOM_LEFT },
    { "bottom_right", LV_ALIGN_BOTTOM_RIGHT },
};
#define CORNER_COUNT (sizeof(corners) / sizeof(corners[0]))

static lv_subject_t *s_unread[CORNER_COUNT]; // 0 also without a badge there

static void on_message(const char *topic, const cJSON *msg)
{
    if (strcmp(topic, "slack.unread") != 0) {
        return;
    }
    for (size_t i = 0; i < CORNER_COUNT; i++) {
        lv_subject_set_int(s_unread[i], ui_json_int(msg, corners[i].field, 0));
    }
}

static void clicked_cb(lv_event_t *e)
{
    (void)e;
    ui_send_action("slack.open", NULL);
}

static void create(lv_obj_t *root)
{
    lv_obj_t *btn = theme_glass_button(root, 112, THEME_SYMBOL_SLACK);
    lv_obj_set_style_text_font(btn, THEME_FONT_ICONS_46, 0);
    lv_obj_add_event_cb(btn, clicked_cb, LV_EVENT_CLICKED, NULL);
    for (size_t i = 0; i < CORNER_COUNT; i++) {
        s_unread[i] = lv_subject_create(LV_SUBJECT_TYPE_INT);
        theme_badge(btn, corners[i].align, THEME_UNREAD, THEME_TEXT, s_unread[i]);
    }
}

const ui_widget_t slack_widget = {
    .name = "slack",
    .create = create,
    .on_message = on_message,
};
