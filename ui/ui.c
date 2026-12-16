// The shell: puts the widgets where the Mac says (topic: layout), in front of the backdrop, and
// routes messages from the Mac to them. A "waiting for the Mac" screen covers everything until
// there is a layout, and while the helper isn't connected.
//
// Every widget is built at startup. One that's not in the layout is hidden, but still gets its
// messages, so it's up to date when it comes back. Widgets don't know where they are or what's next
// to them.

#include "ui.h"

#include <string.h>

#include "backdrop.h"
#include "theme.h"
#include "widgets/widgets.h"

#define STALE_MS 5000 // the helper sends `clock` every second; give up after this long

// Every widget: what the Mac calls it in `layout`, and the size it's built for, in board pixels
// (from its stylesheet in design/widgets/)
static const struct {
    const char *type;
    const char *id; // which one, for a type that has several
    const ui_widget_t *widget;
    int32_t w, h;
} widgets[] = {
    // clang-format off: it would put two on a line
    { "rail", "", &volume_rail_widget, 112, 532 },
    { "clock", "", &clock_widget, 252, 182 },
    { "claude", "", &claude_widget, 252, 182 },
    { "player", "", &player_widget, 532, 322 },
    { "mute", "", &volume_mute_widget, 112, 112 },
    { "volume", "", &volume_button_widget, 112, 112 },
    { "macro", "mic", &macro_mic_widget, 112, 112 },
    { "macro", "awake", &macro_awake_widget, 112, 112 },
    { "macro", "screenshot", &macro_screenshot_widget, 112, 112 },
    { "macro", "lock", &macro_lock_widget, 112, 112 },
    { "github", "", &github_widget, 112, 112 },
    // clang-format on
};
#define WIDGET_COUNT (sizeof(widgets) / sizeof(widgets[0]))

static const ui_platform_t *platform;
static lv_obj_t *roots[WIDGET_COUNT]; // the box of each widget
static cJSON *layout;                 // `widgets` in the last `layout`, NULL until there is one
static lv_subject_t *s_ready; // bool: there is a layout, and a message arrived in the last STALE_MS
static uint32_t last_msg_tick;
static lv_obj_t *elsewhere;          // the screen around a widget that covers others. Else hidden
static void (*close_covering)(void); // closes that widget, NULL if there is none

/* --- A widget over the others ------------------------------------------------------------ */

ui_side_t ui_make_room(lv_obj_t *root, int32_t px, void (*close)(void))
{
    bool fits_above = theme_box_get_y(root) - px >= THEME_MARGIN;
    theme_box_set_room(root, fits_above ? px : 0, fits_above ? 0 : px);

    // In front of the other widgets, but still behind the waiting screen, which is the last one
    int32_t front = (int32_t)lv_obj_get_child_count(lv_screen_active()) - 2;
    lv_obj_move_to_index(elsewhere, front);
    lv_obj_move_to_index(root, front);
    lv_obj_set_hidden(elsewhere, false);
    close_covering = close;
    return fits_above ? UI_ABOVE : UI_BELOW;
}

void ui_stop_covering(void)
{
    lv_obj_set_hidden(elsewhere, true);
    close_covering = NULL;
}

static void elsewhere_pressed_cb(lv_event_t *e)
{
    lv_indev_wait_release(lv_event_get_indev(e)); // or the rest of the touch goes to what's there
    close_covering();
}

/* --- Layout ------------------------------------------------------------------------------ */

// The index in `widgets` of the one that `place` (an entry in the layout) is for, or -1
static int find_widget(const cJSON *place)
{
    const char *type = ui_json_str(place, "type", "");
    const char *id = ui_json_str(place, "id", "");
    for (size_t i = 0; i < WIDGET_COUNT; i++) {
        if (strcmp(type, widgets[i].type) == 0 && strcmp(id, widgets[i].id) == 0) {
            return (int)i;
        }
    }
    return -1;
}

static void show_widget(const cJSON *place)
{
    int i = find_widget(place);
    if (i < 0) { // the Mac may be newer than this firmware
        LV_LOG_WARN("skipping unknown widget: %s %s", ui_json_str(place, "type", "(no type)"),
                    ui_json_str(place, "id", ""));
        return;
    }
    if (ui_json_int(place, "w", 0) != widgets[i].w || ui_json_int(place, "h", 0) != widgets[i].h) {
        LV_LOG_WARN("%s stays %dx%d, the only size it has", widgets[i].type, (int)widgets[i].w,
                    (int)widgets[i].h);
    }
    theme_box_set_pos(roots[i], ui_json_int(place, "x", 0), ui_json_int(place, "y", 0));
    lv_obj_set_hidden(roots[i], false);
}

// For when what's under the finger is about to change. The widget it's on gets
// LV_EVENT_INDEV_RESET, and nothing else happens until the finger lifts.
static void drop_touches(void)
{
    for (lv_indev_t *indev = lv_indev_get_next(NULL); indev; indev = lv_indev_get_next(indev)) {
        if (lv_indev_get_state(indev) == LV_INDEV_STATE_PRESSED) {
            lv_indev_reset(indev, NULL);
            lv_indev_wait_release(indev); // or it would press what's there now
        }
    }
}

// How the screen is turned is up to the platform: everything here stays upright
static void set_rotation(const cJSON *msg)
{
    const cJSON *rotation = cJSON_GetObjectItemCaseSensitive(msg, "rotation");
    if (!rotation) {
        return; // it stays as it is
    }
    int32_t degrees = ui_json_int(msg, "rotation", -1);
    if (degrees != 0 && degrees != 90 && degrees != 180 && degrees != 270) {
        LV_LOG_WARN("ignoring a rotation that isn't 0, 90, 180 or 270");
        return;
    }
    platform->set_rotation(degrees);
}

static void on_layout(const cJSON *msg)
{
    set_rotation(msg);
    const cJSON *places = cJSON_GetObjectItemCaseSensitive(msg, "widgets");
    if (!cJSON_IsArray(places)) {
        LV_LOG_WARN("ignoring a layout without widgets");
        return;
    }
    if (cJSON_Compare(places, layout, true)) {
        return; // the helper resends it when it reconnects
    }
    cJSON_Delete(layout);
    layout = cJSON_Duplicate(places, true);

    drop_touches();
    if (close_covering) {
        close_covering();
    }
    for (size_t i = 0; i < WIDGET_COUNT; i++) {
        lv_obj_set_hidden(roots[i], true);
    }
    const cJSON *place;
    cJSON_ArrayForEach(place, layout)
    {
        show_widget(place);
    }
}

/* --- Messages in and out ----------------------------------------------------------------- */

static void mark_alive(void)
{
    last_msg_tick = lv_tick_get();
    lv_subject_set_int(s_ready, layout != NULL);
}

void ui_on_message(const cJSON *msg)
{
    const char *topic = ui_json_str(msg, "topic", "");
    if (strcmp(topic, "layout") == 0) {
        on_layout(msg);
    }
    mark_alive();
    backdrop_on_message(topic, msg);
    for (size_t i = 0; i < WIDGET_COUNT; i++) {
        if (widgets[i].widget->on_message) {
            widgets[i].widget->on_message(topic, msg);
        }
    }
}

void ui_on_blob(const cJSON *header, const uint8_t *data, size_t len)
{
    mark_alive();
    const char *topic = ui_json_str(header, "topic", "");
    backdrop_on_blob(topic, header, data, len);
    for (size_t i = 0; i < WIDGET_COUNT; i++) {
        if (widgets[i].widget->on_blob) {
            widgets[i].widget->on_blob(topic, header, data, len);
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
    if (lv_subject_get_int(s_ready) && lv_tick_elaps(last_msg_tick) > STALE_MS) {
        lv_subject_set_int(s_ready, 0);
    }
}

static void build_waiting_screen(lv_obj_t *scr)
{
    lv_obj_t *waiting = theme_column(scr, LV_FLEX_ALIGN_CENTER);
    theme_set_background(waiting, THEME_BG);
    lv_obj_bind_bool(waiting, s_ready, lv_obj_set_hidden);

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
    s_ready = lv_subject_create(LV_SUBJECT_TYPE_INT);

    lv_obj_t *scr = lv_screen_active();
    lv_obj_set_scrollable(scr, false);
    lv_obj_set_style_bg_color(scr, lv_color_hex(THEME_SCREEN), 0);

    backdrop_create(theme_box(scr, 0, 0, 720, 720)); // first, so it's behind the widgets
    for (size_t i = 0; i < WIDGET_COUNT; i++) {
        roots[i] = theme_box(scr, 0, 0, widgets[i].w, widgets[i].h);
        lv_obj_set_hidden(roots[i], true); // until it's in a layout
        widgets[i].widget->create(roots[i]);
    }

    elsewhere = theme_cont(scr);
    lv_obj_set_size(elsewhere, LV_PCT(100), LV_PCT(100));
    lv_obj_set_hidden(elsewhere, true);
    lv_obj_add_event_cb(elsewhere, elsewhere_pressed_cb, LV_EVENT_PRESSED, NULL);

    build_waiting_screen(scr); // last, so it covers the widgets
    lv_timer_create(staleness_cb, 250, NULL);
}
