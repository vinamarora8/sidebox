// The shell: hosts the feature views, routes messages from the Mac to them, and covers
// everything with a "waiting for the Mac" screen while the helper isn't connected.
//
// Views live in one of two places:
// - the main area: the screen right of the rail. There's only one main view so far. How to move
//   between them (pages, tabs, one dashboard...) is decided when the second one arrives; views
//   don't depend on it.
// - the rail: a strip down the left edge for controls that are always on screen (volume).

#include "ui.h"

#include "theme.h"
#include "views/views.h"

#define STALE_MS 5000 // the helper sends `clock` every second; give up after this long
#define RAIL_W   96   // px

typedef enum { IN_MAIN, IN_RAIL } place_t;

static const struct {
    const ui_view_t *view;
    place_t place;
} views[] = {
    { &now_playing_view, IN_MAIN },
    { &volume_view, IN_RAIL },
};
#define VIEW_COUNT (sizeof(views) / sizeof(views[0]))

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
    for (size_t i = 0; i < VIEW_COUNT; i++) {
        if (views[i].view->on_message) {
            views[i].view->on_message(topic, msg);
        }
    }
}

void ui_on_blob(const cJSON *header, const uint8_t *data, size_t len)
{
    mark_alive();
    const char *topic = ui_json_str(header, "topic", "");
    for (size_t i = 0; i < VIEW_COUNT; i++) {
        if (views[i].view->on_blob) {
            views[i].view->on_blob(topic, header, data, len);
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

// Main views get the whole screen, so their background also runs behind the rail, but padding
// keeps their content clear of it
static void build_main_views(lv_obj_t *scr)
{
    bool shown = false;
    for (size_t i = 0; i < VIEW_COUNT; i++) {
        if (views[i].place == IN_MAIN) {
            lv_obj_t *root = theme_cont(scr);
            lv_obj_set_size(root, LV_PCT(100), LV_PCT(100));
            lv_obj_set_style_pad_left(root, RAIL_W, 0);
            lv_obj_set_hidden(root, shown); // only the first one; see the note at the top
            shown = true;
            views[i].view->create(root);
        }
    }
}

// Rail views are stacked top to bottom and share its height. Transparent, on top of the main
// view's background.
static void build_rail(lv_obj_t *scr)
{
    lv_obj_t *rail = theme_column(scr, LV_FLEX_ALIGN_START);
    lv_obj_set_width(rail, RAIL_W);
    for (size_t i = 0; i < VIEW_COUNT; i++) {
        if (views[i].place == IN_RAIL) {
            lv_obj_t *root = theme_cont(rail);
            lv_obj_set_width(root, LV_PCT(100));
            lv_obj_set_flex_grow(root, 1);
            views[i].view->create(root);
        }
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
    lv_obj_t *msg = theme_label(waiting, &theme_text_heading, "Waiting for the Mac...");
    lv_obj_set_style_margin_top(msg, 32, 0);
    lv_obj_t *hint = theme_label(waiting, &theme_text_hint, "Start the sidebox helper");
    lv_obj_set_style_margin_top(hint, 12, 0);
}

void ui_init(const ui_platform_t *p)
{
    platform = p;
    theme_init();
    s_connected = lv_subject_create(LV_SUBJECT_TYPE_INT);

    lv_obj_t *scr = lv_screen_active();
    lv_obj_set_scrollable(scr, false);
    theme_set_background(scr, THEME_BG);

    build_main_views(scr);
    build_rail(scr);           // after the main views, so it's drawn on top of them
    build_waiting_screen(scr); // last, so it covers everything
    lv_timer_create(staleness_cb, 250, NULL);
}
