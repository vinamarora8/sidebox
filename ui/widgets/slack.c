// Slack: a button that opens it on the Mac, in the workspace that's in the button's settings.
//
// Action: slack.open. See docs/protocol.md.
//
// The board doesn't know the workspace, only which button was tapped. The rest is up to the Mac:
// see host/sidebox_host/providers/slack.py.

#include "theme.h"
#include "widgets.h"

static void clicked_cb(lv_event_t *e)
{
    ui_send_action(lv_event_get_target_obj(e), "slack.open", NULL);
}

static void create(lv_obj_t *root, void *state)
{
    (void)state;
    lv_obj_t *btn = theme_glass_button(root, 112, THEME_SYMBOL_SLACK);
    lv_obj_set_style_text_font(btn, THEME_FONT_ICONS_46, 0);
    lv_obj_add_event_cb(btn, clicked_cb, LV_EVENT_CLICKED, NULL);
}

const ui_widget_t slack_widget = {
    .name = "slack",
    .create = create,
};
