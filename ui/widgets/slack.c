// Slack: a button that opens it on the Mac, in the workspace that's in the button's settings. The
// badge is how many mentions and direct messages are unread there.
//
// Topic: slack.unread. Action: slack.open. See docs/protocol.md.
//
// The board doesn't know the workspace, only which button was tapped. The rest is up to the Mac:
// see host/sidebox_host/providers/slack.py.

#include <string.h>

#include "theme.h"
#include "widgets.h"

typedef struct {
    lv_subject_t *unread; // 0 also when the Mac doesn't know
} slack_t;

static void on_message(void *state, const char *topic, const cJSON *msg)
{
    slack_t *slack = state;
    if (strcmp(topic, "slack.unread") == 0) {
        lv_subject_set_int(slack->unread, ui_json_int(msg, "count", 0));
    }
}

static void clicked_cb(lv_event_t *e)
{
    ui_send_action(lv_event_get_target_obj(e), "slack.open", NULL);
}

static void create(lv_obj_t *root, void *state)
{
    slack_t *slack = state;
    slack->unread = lv_subject_create(LV_SUBJECT_TYPE_INT);

    lv_obj_t *btn = theme_glass_button(root, 112, THEME_SYMBOL_SLACK);
    lv_obj_set_style_text_font(btn, THEME_FONT_ICONS_46, 0);
    lv_obj_add_event_cb(btn, clicked_cb, LV_EVENT_CLICKED, NULL);
    theme_badge(btn, LV_ALIGN_TOP_RIGHT, THEME_UNREAD, THEME_TEXT, slack->unread);
}

static void destroy(void *state)
{
    slack_t *slack = state;
    lv_subject_delete(slack->unread);
}

const ui_widget_t slack_widget = {
    .name = "slack",
    .state_size = sizeof(slack_t),
    .create = create,
    .destroy = destroy,
    .on_message = on_message,
};
