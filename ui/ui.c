// The shell: puts the widgets where the Mac says (topic: layout), in front of the backdrop, and
// routes messages from the Mac to them. A "waiting for the Mac" screen covers everything until
// there is a layout, and while the helper isn't connected.
//
// A widget is built when it enters the layout, and deleted when it leaves. One that only moves is
// kept. There can be several of the same kind, and each of those copies has its own state. Widgets
// don't know where they are or what's next to them.

#include "ui.h"

#include <string.h>

#include "backdrop.h"
#include "theme.h"
#include "widgets/widgets.h"

#define STALE_MS 5000 // the helper sends `clock` every second; give up after this long

// Every kind of widget: what the Mac calls it in `layout`, and the size it's built for, in board
// pixels (from its stylesheet in design/widgets/)
typedef struct {
    const char *type;
    const char *id; // which one, for a type that has several
    const ui_widget_t *widget;
    int32_t w, h;
    // SHIM: its state is still in `static`s, so there can be only one. It's built at startup, and
    // hidden while it's not in the layout. Goes away once every widget keeps its state per copy.
    bool single;
} kind_t;

static const kind_t kinds[] = {
    // clang-format off: it would put two on a line
    { "rail", "", &volume_rail_widget, 112, 532, true },
    { "clock", "", &clock_widget, 252, 182, false },
    { "claude", "", &claude_widget, 252, 182, false },
    { "player", "", &player_widget, 532, 322, false },
    { "mute", "", &volume_mute_widget, 112, 112, true },
    { "macro", "mic", &macro_mic_widget, 112, 112, false },
    { "macro", "awake", &macro_awake_widget, 112, 112, false },
    { "macro", "screenshot", &macro_screenshot_widget, 112, 112, false },
    { "macro", "lock", &macro_lock_widget, 112, 112, false },
    { "github", "", &github_widget, 112, 112, false },
    // clang-format on
};
#define KIND_COUNT (sizeof(kinds) / sizeof(kinds[0]))

// A widget that's been built
typedef struct {
    const kind_t *kind;
    char *name; // `name` in the layout, "" without one. Tells copies of the same kind apart
    lv_obj_t *root;
    void *state; // the widget's own
} copy_t;

static const ui_platform_t *platform;
static lv_obj_t *dashboard;   // holds the `root` of every copy, and nothing else
static cJSON *layout;         // `widgets` in the last `layout`, NULL until there is one
static lv_subject_t *s_ready; // bool: there is a layout, and a message arrived in the last STALE_MS
static uint32_t last_msg_tick;

/* --- Copies ------------------------------------------------------------------------------ */

// The dashboard's children are the list of copies, so there's no other one to keep up to date
static uint32_t copy_count(void)
{
    return lv_obj_get_child_count(dashboard);
}

static copy_t *copy_at(uint32_t i)
{
    return lv_obj_get_user_data(lv_obj_get_child(dashboard, (int32_t)i));
}

static copy_t *build_copy(const kind_t *kind, const char *name)
{
    copy_t *copy = lv_malloc_zeroed(sizeof(*copy));
    copy->kind = kind;
    copy->name = lv_strdup(name);
    copy->root = theme_box(dashboard, 0, 0, kind->w, kind->h);
    copy->state = lv_malloc_zeroed(kind->widget->state_size);
    lv_obj_set_user_data(copy->root, copy);
    kind->widget->create(copy->root, copy->state);
    return copy;
}

static void delete_copy(copy_t *copy)
{
    lv_obj_delete(copy->root); // before the state, which its objects still use until they're gone
    if (copy->kind->widget->destroy) {
        copy->kind->widget->destroy(copy->state);
    }
    lv_free(copy->state);
    lv_free(copy->name);
    lv_free(copy);
}

/* --- Layout ------------------------------------------------------------------------------ */

// What `place` (an entry in the layout) is for, or NULL
static const kind_t *find_kind(const cJSON *place)
{
    const char *type = ui_json_str(place, "type", "");
    const char *id = ui_json_str(place, "id", "");
    for (size_t i = 0; i < KIND_COUNT; i++) {
        if (strcmp(type, kinds[i].type) == 0 && strcmp(id, kinds[i].id) == 0) {
            return &kinds[i];
        }
    }
    return NULL;
}

static bool is_for(const cJSON *place, const copy_t *copy)
{
    if (find_kind(place) != copy->kind) {
        return false;
    }
    return copy->kind->single // SHIM: it's the only one, whatever its name is
           || strcmp(ui_json_str(place, "name", ""), copy->name) == 0;
}

static copy_t *find_copy(const cJSON *place)
{
    for (uint32_t i = 0; i < copy_count(); i++) {
        if (is_for(place, copy_at(i))) {
            return copy_at(i);
        }
    }
    return NULL;
}

static bool in_layout(const copy_t *copy)
{
    const cJSON *place;
    cJSON_ArrayForEach(place, layout)
    {
        if (is_for(place, copy)) {
            return true;
        }
    }
    return false;
}

static void remove_unused(void)
{
    for (uint32_t i = copy_count(); i-- > 0;) { // from the end, since it gets shorter
        copy_t *copy = copy_at(i);
        if (copy->kind->single) {
            lv_obj_set_hidden(copy->root, true); // SHIM: until show_widget()
        } else if (!in_layout(copy)) {
            delete_copy(copy);
        }
    }
}

static void show_widget(const cJSON *place)
{
    const kind_t *kind = find_kind(place);
    if (!kind) { // the Mac may be newer than this firmware
        LV_LOG_WARN("skipping unknown widget: %s %s", ui_json_str(place, "type", "(no type)"),
                    ui_json_str(place, "id", ""));
        return;
    }
    if (ui_json_int(place, "w", 0) != kind->w || ui_json_int(place, "h", 0) != kind->h) {
        LV_LOG_WARN("%s stays %dx%d, the only size it has", kind->type, (int)kind->w, (int)kind->h);
    }
    copy_t *copy = find_copy(place);
    if (!copy) {
        copy = build_copy(kind, ui_json_str(place, "name", ""));
    }
    if (kind->single) { // SHIM
        if (!lv_obj_is_hidden(copy->root)) {
            LV_LOG_WARN("skipping %s %s: there can only be one for now", kind->type,
                        ui_json_str(place, "name", ""));
            return;
        }
        lv_obj_set_hidden(copy->root, false);
    }
    theme_box_set_pos(copy->root, ui_json_int(place, "x", 0), ui_json_int(place, "y", 0));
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
    remove_unused();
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
    for (uint32_t i = 0; i < copy_count(); i++) {
        const copy_t *copy = copy_at(i);
        if (copy->kind->widget->on_message) {
            copy->kind->widget->on_message(copy->state, topic, msg);
        }
    }
}

void ui_on_blob(const cJSON *header, const uint8_t *data, size_t len)
{
    mark_alive();
    const char *topic = ui_json_str(header, "topic", "");
    backdrop_on_blob(topic, header, data, len);
    for (uint32_t i = 0; i < copy_count(); i++) {
        const copy_t *copy = copy_at(i);
        if (copy->kind->widget->on_blob) {
            copy->kind->widget->on_blob(copy->state, topic, header, data, len);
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
    dashboard = theme_box(scr, 0, 0, 720, 720);
    for (size_t i = 0; i < KIND_COUNT; i++) { // SHIM
        if (kinds[i].single) {
            lv_obj_set_hidden(build_copy(&kinds[i], "")->root, true);
        }
    }

    build_waiting_screen(scr); // last, so it covers the widgets
    lv_timer_create(staleness_cb, 250, NULL);
}
