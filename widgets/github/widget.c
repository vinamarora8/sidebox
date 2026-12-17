// GitHub: how many notifications are in the inbox, as two badges on a button that opens it on the
// Mac. Red is unread. Yellow is read, but not done.
//
// Topic: github.notifications. Action: github.open. See docs/widgets/github.md.

#include <string.h>

#include "theme.h"
#include "widget.h"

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

static void clicked_cb(lv_event_t *e)
{
    ui_send_action(lv_event_get_target_obj(e), "github.open", NULL);
}

static void create(lv_obj_t *root, void *state)
{
    inbox_t *inbox = state;
    inbox->unread = lv_subject_create(LV_SUBJECT_TYPE_INT);
    inbox->read = lv_subject_create(LV_SUBJECT_TYPE_INT);

    lv_obj_t *btn = theme_glass_button(root, 112, THEME_SYMBOL_GITHUB);
    lv_obj_set_style_text_font(btn, THEME_FONT_ICONS_46, 0);
    lv_obj_add_event_cb(btn, clicked_cb, LV_EVENT_CLICKED, NULL);
    theme_badge(btn, LV_ALIGN_TOP_RIGHT, THEME_UNREAD, THEME_TEXT, inbox->unread);
    theme_badge(btn, LV_ALIGN_BOTTOM_RIGHT, THEME_READ, THEME_ON_WHITE, inbox->read);
}

static void destroy(void *state)
{
    inbox_t *inbox = state;
    lv_subject_delete(inbox->unread);
    lv_subject_delete(inbox->read);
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
