// Slack: a button that opens it on the Mac, in the workspace that's in the button's settings. The
// badge is how many mentions and direct messages are unread there. The workspace's own icon takes
// the place of Slack's logo, if the Mac has it.
//
// Topics: slack.unread, slack.icon. Action: slack.open. See docs/widgets/slack.md.
//
// The board doesn't know the workspace, only which button was tapped. The rest is up to the Mac:
// see host/sidebox_host/providers/slack.py.

#include <string.h>

#include "mac_image.h"
#include "theme.h"
#include "widget.h"

// Numbers from design/widgets/slack.css
#define ICON_SIDE   68 // px; the helper sends it at this size
#define ICON_RADIUS 15

typedef struct {
    lv_subject_t *unread; // 0 also when the Mac doesn't know
    mac_image_t icon;
} slack_t;

static void on_message(void *state, const char *topic, const cJSON *msg)
{
    slack_t *slack = state;
    if (strcmp(topic, "slack.unread") == 0) {
        lv_subject_set_int(slack->unread, ui_json_int(msg, "count", 0));
    } else if (strcmp(topic, "slack.icon") == 0) { // without an image: there's none
        mac_image_clear(&slack->icon);
    }
}

static void on_blob(void *state, const char *topic, const cJSON *header, const uint8_t *data,
                    size_t len)
{
    slack_t *slack = state;
    if (strcmp(topic, "slack.icon") == 0) {
        mac_image_update(&slack->icon, ICON_SIDE, LV_COLOR_FORMAT_RGB565A8, header, data, len);
    }
}

static void clicked_cb(lv_event_t *e)
{
    ui_send_action(lv_event_get_target_obj(e), "slack.open", NULL);
}

static void show_logo(lv_observer_t *observer, lv_subject_t *icon)
{
    lv_obj_set_hidden(lv_observer_get_target_obj(observer), lv_subject_get_pointer(icon) != NULL);
}

static void build_icon(lv_obj_t *btn, slack_t *slack)
{
    lv_obj_t *logo = lv_obj_get_child(btn, 0);
    lv_subject_add_observer_obj(slack->icon.subject, show_logo, logo, NULL);

    lv_obj_t *image = lv_image_create(btn);
    lv_obj_center(image);
    // LVGL rounds an image while it draws it, which is cheaper than the layers that clip_corner
    // needs
    lv_obj_set_style_radius(image, ICON_RADIUS, 0);
    lv_image_bind_src(image, slack->icon.subject);
}

static void create(lv_obj_t *root, void *state)
{
    slack_t *slack = state;
    slack->unread = lv_subject_create(LV_SUBJECT_TYPE_INT);
    mac_image_init(&slack->icon);

    lv_obj_t *btn = theme_glass_button(root, 112, THEME_SYMBOL_SLACK);
    lv_obj_set_style_text_font(btn, THEME_FONT_ICONS_46, 0);
    lv_obj_add_event_cb(btn, clicked_cb, LV_EVENT_CLICKED, NULL);
    build_icon(btn, slack);
    theme_badge(btn, LV_ALIGN_TOP_RIGHT, THEME_UNREAD, THEME_TEXT, slack->unread);
}

static void destroy(void *state)
{
    slack_t *slack = state;
    lv_subject_delete(slack->unread);
    mac_image_free(&slack->icon);
}

const ui_widget_t slack_widget = {
    .type = "slack",
    .w = 112,
    .h = 112,
    .state_size = sizeof(slack_t),
    .create = create,
    .destroy = destroy,
    .on_message = on_message,
    .on_blob = on_blob,
};
