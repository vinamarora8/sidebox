// The fake Mac's GitHub inbox. The `settings` of its buttons are applied.
// Scenes: inbox_full (more than a badge can show), inbox_empty

#include <string.h>

#include "fake.h"
#include "json.h"

static int unread_count = 2, read_count = 6; // NOTIFICATIONS in design.js

static void fill_inbox(void)
{
    unread_count = 128;
    read_count = 42;
}

static void empty_inbox(void)
{
    unread_count = read_count = 0;
}

static int count_of(const char *shows)
{
    if (strcmp(shows, "all") == 0) {
        return unread_count + read_count;
    }
    if (strcmp(shows, "off") == 0) {
        return 0; // the helper says null, which is the same for the board
    }
    return strcmp(shows, "read") == 0 ? read_count : unread_count;
}

// What's set, or else `by_default`
static const char *setting(const cJSON *settings, const char *name, const char *by_default)
{
    const char *value = ui_json_str(settings, name, "");
    return value[0] != '\0' ? value : by_default;
}

static void send_to(const char *widget, const cJSON *settings)
{
    cJSON *msg = new_message("github.notifications", widget);
    cJSON_AddNumberToObject(msg, "top", count_of(setting(settings, "top_shows", "unread")));
    cJSON_AddStringToObject(msg, "top_color", setting(settings, "top_color", "red"));
    cJSON_AddNumberToObject(msg, "bottom", count_of(setting(settings, "bottom_shows", "read")));
    cJSON_AddStringToObject(msg, "bottom_color", setting(settings, "bottom_color", "yellow"));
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
