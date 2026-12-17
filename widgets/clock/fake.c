// The fake Mac's clock

#include "fake.h"

static void send_clock(void)
{
    cJSON *msg = new_message("clock", NULL);
    cJSON_AddNumberToObject(msg, "unix", (double)unix_time());
    cJSON_AddNumberToObject(msg, "utc_offset", UTC_OFFSET);
    deliver(msg);
}

static void tick(bool beat)
{
    if (beat) {
        send_clock();
    }
}

const fake_t fake_clock = {
    .name = "clock",
    .widgets = (const char *const[]){ "clock", NULL },
    .send = send_clock,
    .tick = tick,
};
