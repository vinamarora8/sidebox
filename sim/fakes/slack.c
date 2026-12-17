// The fake Mac's Slack. The `settings` of its buttons are applied, and two sample workspaces have
// an icon. They have the gap for the small Slack logo, but not the logo. Scenes: inbox_full (more
// is unread than a badge can show), inbox_empty

#include <string.h>

#include "fake.h"
#include "image.h"

#define ICON_SIDE 68 // what the real helper sends (ICON_SIDE in ui/widgets/slack.c)

// The workspaces that have an icon: WORKSPACE_ICONS in design/widgets/slack.js, with the ids from
// configurator/tests/screenshot.py
typedef struct {
    const char *workspace;
    uint32_t bg;
    circle_t circles[2];
} icon_t;

static const icon_t icons[] = {
    { "T0SAMPLE1", 0xf2c14e, { { 22, 34, 9, 0x27303f }, { 46, 34, 9, 0x27303f } } },
    { "T0SAMPLE2", 0x2b2f6b, { { 34, 34, 20, 0xf6e7c8 }, { 43, 28, 17, 0x2b2f6b } } },
};
#define ICON_COUNT (sizeof(icons) / sizeof(icons[0]))

static int in_all = 5, in_one = 2; // SLACK_UNREAD in design/widgets/slack.js

static void fill_inbox(void)
{
    in_all = in_one = 128;
}

static void empty_inbox(void)
{
    in_all = in_one = 0;
}

// Every workspace has the same number here
static void send_unread_to(const char *widget, const cJSON *settings)
{
    cJSON *msg = new_message("slack.unread", widget);
    bool has_workspace = cJSON_HasObjectItem(settings, "workspace");
    cJSON_AddNumberToObject(msg, "count", has_workspace ? in_one : in_all);
    deliver(msg);
}

// The icon of the workspace in these settings, or NULL
static const icon_t *find_icon(const cJSON *settings)
{
    for (size_t i = 0; i < ICON_COUNT; i++) {
        if (strcmp(text_of(settings, "workspace"), icons[i].workspace) == 0) {
            return &icons[i];
        }
    }
    return NULL;
}

static void draw_icon(const icon_t *icon, uint16_t *out)
{
    uint8_t *alpha = (uint8_t *)(out + ICON_SIDE * ICON_SIDE); // after all the pixels
    static const circle_t gap = { 14, 54, 16, 0 }; // .workspace-icon in design/widgets/slack.css
    for (int y = 0; y < ICON_SIDE; y++) {
        for (int x = 0; x < ICON_SIDE; x++) {
            lv_color_t c =
                over_circle(lv_color_hex(icon->bg), &icon->circles[0], x + 0.5f, y + 0.5f);
            c = over_circle(c, &icon->circles[1], x + 0.5f, y + 0.5f);
            out[y * ICON_SIDE + x] = rgb565(c.red, c.green, c.blue);
            alpha[y * ICON_SIDE + x] = 255 - circle_cover(&gap, x + 0.5f, y + 0.5f);
        }
    }
}

static void send_icon_to(const char *widget, const cJSON *settings)
{
    const icon_t *icon = find_icon(settings);
    if (icon) {
        static uint16_t pixels[ICON_SIDE * ICON_SIDE * 3 / 2]; // the last third is the alpha
        draw_icon(icon, pixels);
        send_image("slack.icon", widget, pixels, ICON_SIDE, true);
    } else {
        deliver(new_message("slack.icon", widget)); // without an image: there's none
    }
}

static void send_all(void)
{
    for_each_widget("slack", send_unread_to);
    for_each_widget("slack", send_icon_to);
}

const fake_t fake_slack = {
    .name = "slack",
    .widgets = (const char *const[]){ "slack", NULL },
    .settings = "{\"workspace\": \"T0SAMPLE1\"}", // for its icon
    .scenes =
        (const fake_scene_t[]){
            { "inbox_full", fill_inbox },
            { "inbox_empty", empty_inbox },
            { 0 },
        },
    .send = send_all,
};
