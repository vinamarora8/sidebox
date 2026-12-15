// The shell: lays the widgets out as one dashboard in front of the backdrop, routes messages from
// the Mac to them, and covers everything with a "waiting for the Mac" screen while the helper isn't
// connected.
//
// Every widget is on screen at once, each in its own rectangle (see `layout`). Widgets don't know
// where they are or what's next to them.

#include "ui.h"

#include "backdrop.h"
#include "theme.h"
#include "widgets/widgets.h"

#define STALE_MS 5000 // the helper sends `clock` every second; give up after this long

// Where each widget goes, in board pixels. The numbers come from "Layout" in design/style.css.
// Later entries draw on top of earlier ones, and get touches first.
static const struct {
    const ui_widget_t *widget;
    int32_t x, y, w, h;
} layout[] = {
    // clang-format off: it would put two on a line
    { &volume_rail_widget, 24, 24, 112, 532 },
    { &clock_widget, 164, 24, 252, 182 },
    { &claude_widget, 444, 24, 252, 182 },
    { &player_widget, 164, 234, 532, 322 },
    { &volume_mute_widget, 24, 584, 112, 112 },
    { &macro_mic_widget, 164, 584, 112, 112 },
    { &macro_awake_widget, 304, 584, 112, 112 },
    { &macro_screenshot_widget, 444, 584, 112, 112 },
    { &macro_lock_widget, 584, 584, 112, 112 },
    // clang-format on
};
#define WIDGET_COUNT (sizeof(layout) / sizeof(layout[0]))

static const ui_platform_t *platform;
static lv_subject_t *s_connected; // bool: a message arrived in the last STALE_MS
static uint32_t last_msg_tick;

/* --- Messages in and out ----------------------------------------------------------------- */

static void mark_alive(void)
{
    last_msg_tick = lv_tick_get();
    lv_subject_set_int(s_connected, 1);
}

void ui_on_message(const cJSON *msg)
{
    mark_alive();
    const char *topic = ui_json_str(msg, "topic", "");
    backdrop_on_message(topic, msg);
    for (size_t i = 0; i < WIDGET_COUNT; i++) {
        if (layout[i].widget->on_message) {
            layout[i].widget->on_message(topic, msg);
        }
    }
}

void ui_on_blob(const cJSON *header, const uint8_t *data, size_t len)
{
    mark_alive();
    const char *topic = ui_json_str(header, "topic", "");
    backdrop_on_blob(topic, header, data, len);
    for (size_t i = 0; i < WIDGET_COUNT; i++) {
        if (layout[i].widget->on_blob) {
            layout[i].widget->on_blob(topic, header, data, len);
        }
    }
}

void ui_send_action(const char *action, cJSON *params)
{
    cJSON *msg = params ? params : cJSON_CreateObject();
    cJSON_AddStringToObject(msg, "action", action);
    platform->send(msg);
    cJSON_Delete(msg);
}

const char *ui_json_str(const cJSON *obj, const char *key, const char *fallback)
{
    const cJSON *it = cJSON_GetObjectItemCaseSensitive(obj, key);
    return cJSON_IsString(it) ? it->valuestring : fallback;
}

int32_t ui_json_int(const cJSON *obj, const char *key, int32_t fallback)
{
    const cJSON *it = cJSON_GetObjectItemCaseSensitive(obj, key);
    return cJSON_IsNumber(it) ? (int32_t)it->valuedouble : fallback;
}

bool ui_json_bool(const cJSON *obj, const char *key, bool fallback)
{
    const cJSON *it = cJSON_GetObjectItemCaseSensitive(obj, key);
    return cJSON_IsBool(it) ? cJSON_IsTrue(it) : fallback;
}

/* --- Shell ------------------------------------------------------------------------------- */

static void staleness_cb(lv_timer_t *t)
{
    if (lv_subject_get_int(s_connected) && lv_tick_elaps(last_msg_tick) > STALE_MS) {
        lv_subject_set_int(s_connected, 0);
    }
}

static void build_waiting_screen(lv_obj_t *scr)
{
    lv_obj_t *waiting = theme_column(scr, LV_FLEX_ALIGN_CENTER);
    theme_set_background(waiting, THEME_BG);
    lv_obj_bind_bool(waiting, s_connected, lv_obj_set_hidden);

    if (platform->logo) {
        lv_image_set_src(lv_image_create(waiting), platform->logo);
    }
    lv_obj_t *msg = theme_label(waiting, &theme_text_24_dim, "Waiting for the Mac...");
    lv_obj_set_style_margin_top(msg, 32, 0);
    lv_obj_t *hint = theme_label(waiting, &theme_text_20_dim, "Start the sidebox helper");
    lv_obj_set_style_margin_top(hint, 12, 0);
}

void ui_init(const ui_platform_t *p)
{
    platform = p;
    theme_init();
    s_connected = lv_subject_create(LV_SUBJECT_TYPE_INT);

    lv_obj_t *scr = lv_screen_active();
    lv_obj_set_scrollable(scr, false);
    lv_obj_set_style_bg_color(scr, lv_color_hex(THEME_SCREEN), 0);

    backdrop_create(theme_box(scr, 0, 0, 720, 720)); // first, so it's behind the widgets
    for (size_t i = 0; i < WIDGET_COUNT; i++) {
        layout[i].widget->create(
            theme_box(scr, layout[i].x, layout[i].y, layout[i].w, layout[i].h));
    }

    build_waiting_screen(scr); // last, so it covers the widgets
    lv_timer_create(staleness_cb, 250, NULL);
}
