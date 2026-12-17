// The fake Mac's Claude usage

#include "fake.h"

static void send_usage(void)
{
    cJSON *msg = new_message("claude.usage", NULL);
    cJSON_AddNumberToObject(msg, "session", 58); // USAGE.left in design/widgets/claude.js
    cJSON_AddNumberToObject(msg, "weekly", 39);
    cJSON_AddNumberToObject(msg, "fable", 72);
    cJSON *pace = cJSON_AddObjectToObject(msg, "pace");
    cJSON_AddNumberToObject(pace, "session", 40);
    cJSON_AddNumberToObject(pace, "weekly", 52);
    cJSON_AddNumberToObject(pace, "fable", 52);
    deliver(msg);
}

const fake_t fake_claude = {
    .name = "claude",
    .widgets = (const char *const[]){ "claude", NULL },
    .send = send_usage,
};
