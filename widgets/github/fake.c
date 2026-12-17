// The fake Mac's GitHub inbox. The `settings` of its buttons are applied.
// Scenes: inbox_full (more than a badge can show), inbox_empty

#include "fake.h"

static int unread_count = 2, read_count = 6; // NOTIFICATIONS in design/widgets/github.js

static void fill_inbox(void)
{
    unread_count = 128;
    read_count = 42;
}

static void empty_inbox(void)
{
    unread_count = read_count = 0;
}

// null if the badge is turned off in the settings
static void add_badge(cJSON *msg, const char *key, int count, const cJSON *settings,
                      const char *setting)
{
    if (cJSON_IsFalse(cJSON_GetObjectItemCaseSensitive(settings, setting))) {
        cJSON_AddNullToObject(msg, key);
    } else {
        cJSON_AddNumberToObject(msg, key, count);
    }
}

static void send_to(const char *widget, const cJSON *settings)
{
    cJSON *msg = new_message("github.notifications", widget);
    add_badge(msg, "unread", unread_count, settings, "show_unread");
    add_badge(msg, "read", read_count, settings, "show_read");
    deliver(msg);
}

static void send_notifications(void)
{
    for_each_widget("github", send_to);
}

const fake_t fake_github = {
    .name = "github",
    .widgets = (const char *const[]){ "github", NULL },
    .scenes =
        (const fake_scene_t[]){
            { "inbox_full", fill_inbox },
            { "inbox_empty", empty_inbox },
            { 0 },
        },
    .send = send_notifications,
};
