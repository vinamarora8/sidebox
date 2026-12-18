// sidebox desktop simulator: runs the board's UI (ui/) in a 720x720 SDL window, or renders one
// frame to a PNG. A fake Mac helper feeds it the same messages the real one sends
// (docs/protocol.md) and reacts to its actions the way Spotify and the Mac would. Each feature has
// its part of that in widgets/<feature>/fake.c (see fake.h). This file has the rest: the display,
// the layout, the scripted touches and the main loop.
//
//   sim/build/sidebox-sim [--scene NAME] [--art cover.png] [--backdrop backdrop.png]
//                         [--screenshot out.png] [--time YYYY-MM-DDTHH:MM:SS] [--wait MS]
//                         [--tap X,Y] [--swipe X1,Y1,X2,Y2] [--touch X,Y,DOWN_MS,UP_MS]
//                         [--drag X1,Y1,X2,Y2,MS[,HOLD_MS[,UP_MS]]] [--layout layout.json] ...
//   sim/build/sidebox-sim --write-pairs DIR
//
// Scenes: playing (default), waiting (the helper isn't running), no_layout (the Mac sends
// everything but the layout), fonts (a specimen, not the UI), and the ones in widgets/*/fake.c,
// which say what theirs are. So do the ones with other options (--art, --backdrop).
// --tap / --swipe / --touch / --drag play scripted touches (in order) before the screenshot, and
// every action the UI sends is printed (`action: volume.set level=40`), so touch handling can be
// tested without a window. --touch is a tap with its own timing, to catch an animation midway:
// 200,0 is still held down in the screenshot, 200,60 was let go 60ms before it. --drag slides over
// MS and then holds still for HOLD_MS; its UP_MS is like the one of --touch.
// --time is the time the clock starts from (always the same one by default, so screenshots are
// too). --wait lets time pass, in order with the touches. Both start after SETTLE_MS: to catch
// the clock 250ms into a new minute, start it at :59 and wait 550.
// --layout rearranges the widgets like the real helper does when its layout file changes, also in
// order with the touches. A finger that's still down by then (UP_MS is 0) stays down. Until the
// first one, it's the helper's default layout. sim/layouts/ has a few, and so does
// widgets/*/layouts/. A `rotation` in it is only printed (`rotation: 90`): the picture stays
// upright. So is `show_fps` (`show_fps: true`), since the counter is the board's own. Unlike the
// real helper, names that are missing stay that way.
// The backdrop is chosen like the real helper does: the art of a fake that has a widget in the
// layout (`artwork` in fake.h), or else the color.
// --write-pairs only writes layouts: for every kind of widget that the board has, one with two of
// it (DIR/player.json, DIR/macro-mic.json), and one where those have traded places (DIR/swapped/).
// sim/tests/test_copies.py tests every widget with them.
// With --screenshot, time is simulated: nothing really waits, and the result is always the same.
// How much memory LVGL uses at the end is printed too (`memory: 123456`, in bytes).

#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include "cJSON.h"
#include "fake.h"
#include "image.h"
#include "lvgl.h"
#include "memory.h"
#include "src/libs/lodepng/lodepng.h"
#include "theme.h"
#include "ui.h"
#include "widget.h"

#define SAMPLE_MS LV_DEF_REFR_PERIOD // the touch input is read once per display refresh

#define DEFAULT_TIME   "2026-12-14T15:34:00"
#define DEFAULT_LAYOUT SIDEBOX_ROOT "/host/sidebox_host/default_layout.json"

static bool simulated_time;
static uint32_t simulated_ms;

static uint32_t start_ms; // the real time at the start

static uint32_t real_ms(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint32_t)(ts.tv_sec * 1000 + ts.tv_nsec / 1000000);
}

uint32_t now_ms(void)
{
    return simulated_time ? simulated_ms : real_ms() - start_ms;
}

static void sleep_ms(uint32_t ms)
{
    if (simulated_time) {
        simulated_ms += ms;
    } else {
        usleep(ms * 1000);
    }
}

static time_t clock_base; // unix time at the start

static bool set_clock(const char *local_time)
{
    struct tm tm = { 0 };
    const char *end = strptime(local_time, "%Y-%m-%dT%H:%M:%S", &tm);
    clock_base = timegm(&tm) - UTC_OFFSET;
    return end && *end == '\0';
}

time_t unix_time(void)
{
    return clock_base + now_ms() / 1000;
}

/* --- Headless rendering ---------------------------------------------------------------- */

// LVGL refuses a buffer that isn't LV_DRAW_BUF_ALIGN-aligned (a uint16_t array only promises 2)
static _Alignas(LV_DRAW_BUF_ALIGN) uint16_t framebuf[SCREEN * SCREEN];

static void headless_flush_cb(lv_display_t *disp, const lv_area_t *area, uint8_t *px)
{
    lv_display_flush_ready(disp);
}

static lv_display_t *headless_display(void)
{
    lv_tick_set_cb(now_ms);
    lv_display_t *disp = lv_display_create(SCREEN, SCREEN);
    lv_display_set_color_format(disp, LV_COLOR_FORMAT_RGB565);
    lv_display_set_buffers(disp, framebuf, NULL, sizeof(framebuf), LV_DISPLAY_RENDER_MODE_FULL);
    lv_display_set_flush_cb(disp, headless_flush_cb);
    return disp;
}

static int save_screenshot(const char *path)
{
    static unsigned char rgba[SCREEN * SCREEN * 4];
    for (int i = 0; i < SCREEN * SCREEN; i++) {
        uint16_t c = framebuf[i];
        rgba[i * 4 + 0] = (uint8_t)(((c >> 11) & 0x1f) * 255 / 31);
        rgba[i * 4 + 1] = (uint8_t)(((c >> 5) & 0x3f) * 255 / 63);
        rgba[i * 4 + 2] = (uint8_t)((c & 0x1f) * 255 / 31);
        rgba[i * 4 + 3] = 255;
    }
    unsigned char *png = NULL;
    size_t len = 0;
    unsigned err = lodepng_encode32(&png, &len, rgba, SCREEN, SCREEN);
    FILE *f = err ? NULL : fopen(path, "wb");
    if (!f || fwrite(png, 1, len, f) != len) {
        fprintf(stderr, "can't write %s\n", path);
        return 1;
    }
    fclose(f);
    lv_free(png);
    printf("wrote %s\n", path);
    return 0;
}

/* --- Fake Mac helper ------------------------------------------------------------------- */

cJSON *new_message(const char *topic, const char *widget)
{
    cJSON *msg = cJSON_CreateObject();
    cJSON_AddStringToObject(msg, "topic", topic);
    if (widget) {
        cJSON_AddStringToObject(msg, "widget", widget);
    }
    return msg;
}

void deliver(cJSON *msg)
{
    ui_on_message(msg);
    cJSON_Delete(msg);
}

void send_image(const char *topic, const char *widget, const uint16_t *pixels, int side,
                bool has_alpha)
{
    cJSON *header = new_message(topic, widget);
    cJSON_AddNumberToObject(header, "w", side);
    cJSON_AddNumberToObject(header, "h", side);
    cJSON_AddStringToObject(header, "format", has_alpha ? "rgb565a8" : "rgb565");
    ui_on_blob(header, (const uint8_t *)pixels, (size_t)side * side * (has_alpha ? 3 : 2));
    cJSON_Delete(header);
}

const char *text_of(const cJSON *obj, const char *key)
{
    const char *text = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(obj, key));
    return text ? text : "";
}

static cJSON *layout; // the last one that was sent, NULL: none

static void send_layout(const char *path)
{
    size_t len;
    char *text = (char *)read_file(path, &len);
    cJSON *msg = text ? cJSON_ParseWithLength(text, len) : NULL;
    free(text);
    if (!msg) {
        fprintf(stderr, "can't read %s\n", path);
        exit(1);
    }
    cJSON_AddStringToObject(msg, "topic", "layout");
    ui_on_message(msg);
    cJSON_Delete(layout);
    layout = msg;
}

void for_each_widget(const char *type, void (*do_it)(const char *name, const cJSON *settings))
{
    const cJSON *widget;
    cJSON_ArrayForEach(widget, cJSON_GetObjectItemCaseSensitive(layout, "widgets"))
    {
        if (strcmp(text_of(widget, "type"), type) == 0) {
            do_it(text_of(widget, "name"), cJSON_GetObjectItemCaseSensitive(widget, "settings"));
        }
    }
}

static bool is_for(const fake_t *fake, const char *type)
{
    for (const char *const *widget = fake->widgets; *widget; widget++) {
        if (strcmp(*widget, type) == 0) {
            return true;
        }
    }
    return false;
}

static bool same_text(const cJSON *a, const cJSON *b, const char *key)
{
    return strcmp(text_of(a, key), text_of(b, key)) == 0;
}

static bool same_settings(const cJSON *a, const cJSON *b)
{
    const cJSON *of_a = cJSON_GetObjectItemCaseSensitive(a, "settings");
    const cJSON *of_b = cJSON_GetObjectItemCaseSensitive(b, "settings");
    return (!of_a && !of_b) || cJSON_Compare(of_a, of_b, true);
}

static bool has_widget(const cJSON *of_layout, const cJSON *widget)
{
    const cJSON *other;
    cJSON_ArrayForEach(other, cJSON_GetObjectItemCaseSensitive(of_layout, "widgets"))
    {
        if (same_text(widget, other, "type") && same_text(widget, other, "id") &&
            same_text(widget, other, "name") && same_settings(widget, other)) {
            return true;
        }
    }
    return false;
}

// Whether `layout` has a widget for this fake that the one before didn't, or with other settings
static bool has_changed(const cJSON *before, const fake_t *fake)
{
    const cJSON *widget;
    cJSON_ArrayForEach(widget, cJSON_GetObjectItemCaseSensitive(layout, "widgets"))
    {
        if (is_for(fake, text_of(widget, "type")) && !has_widget(before, widget)) {
            return true;
        }
    }
    return false;
}

// The layout file changed. Like in the helper, a feature that got a new widget, or other
// settings for one, is sent again
static void change_layout(const char *path)
{
    cJSON *before = layout;
    layout = NULL; // or send_layout() would delete it
    send_layout(path);
    for (const fake_t *const *fake = fakes; *fake; fake++) {
        if (has_changed(before, *fake)) {
            (*fake)->send();
        }
    }
    cJSON_Delete(before);
}

/* --- Backdrop --------------------------------------------------------------------------- */

#define BACKDROP_COLOR "#07080b" // COLOR in host/sidebox_host/backdrop.py

static bool in_layout(const fake_t *fake)
{
    const cJSON *widget;
    cJSON_ArrayForEach(widget, cJSON_GetObjectItemCaseSensitive(layout, "widgets"))
    {
        if (is_for(fake, text_of(widget, "type"))) {
            return true;
        }
    }
    return false;
}

// The art of the first fake that has some, and a widget on the screen. NULL: none
static const char *backdrop_art(void)
{
    for (const fake_t *const *fake = fakes; *fake; fake++) {
        const char *art = (*fake)->artwork && in_layout(*fake) ? (*fake)->artwork() : NULL;
        if (art) {
            return art;
        }
    }
    return NULL;
}

static char backdrop_shown[512]; // the art's path or the color, "": the board doesn't know yet

// Like Backdrop.update() in the helper: tells the board when it changes
static void update_backdrop(void)
{
    const cJSON *background = cJSON_GetObjectItemCaseSensitive(layout, "background");
    const char *art = ui_json_bool(background, "artwork", true) ? backdrop_art() : NULL;
    const char *want = art ? art : ui_json_str(background, "color", BACKDROP_COLOR);
    if (strcmp(want, backdrop_shown) == 0) {
        return;
    }
    snprintf(backdrop_shown, sizeof(backdrop_shown), "%s", want);
    static uint16_t pixels[SCREEN * SCREEN];
    if (!art) {
        cJSON *msg = new_message("backdrop.color", NULL);
        cJSON_AddStringToObject(msg, "color", want);
        deliver(msg);
    } else if (png_pixels(art, SCREEN, pixels)) {
        send_image("backdrop.image", NULL, pixels, SCREEN, false);
    }
}

// Prints `action: NAME key=value ...`
static void print_action(const char *action, const cJSON *msg)
{
    printf("action: %s", action);
    const cJSON *param;
    cJSON_ArrayForEach(param, msg)
    {
        if (strcmp(param->string, "action") != 0) {
            char *value = cJSON_PrintUnformatted(param);
            printf(" %s=%s", param->string, value);
            cJSON_free(value);
        }
    }
    printf("\n");
    fflush(stdout);
}

// ui_platform_t.set_rotation. The board restarts to do this. Here it's only printed
static void on_rotation(int32_t degrees)
{
    printf("rotation: %d\n", (int)degrees);
}

// ui_platform_t.show_fps. The counter is in the firmware, so here it's only printed
static void on_show_fps(bool show)
{
    printf("show_fps: %s\n", show ? "true" : "false");
}

// ui_platform_t.send: an action from the UI, for the fake that its name starts with
static void on_action(const cJSON *msg)
{
    const char *action = text_of(msg, "action");
    print_action(action, msg);
    for (const fake_t *const *fake = fakes; *fake; fake++) {
        size_t len = strlen((*fake)->name);
        if (strncmp(action, (*fake)->name, len) == 0 && action[len] == '.' && (*fake)->on_action) {
            (*fake)->on_action(action, msg);
        }
    }
}

/* --- Scenes ------------------------------------------------------------------------------ */

static const char *const own_scenes[] = { "playing", "waiting", "no_layout", "fonts", NULL };

static bool is_own_scene(const char *name)
{
    for (const char *const *scene = own_scenes; *scene; scene++) {
        if (strcmp(*scene, name) == 0) {
            return true;
        }
    }
    return false;
}

// NULL: it starts like in "playing"
static const fake_scene_t *scene_of(const fake_t *fake, const char *name)
{
    for (const fake_scene_t *scene = fake->scenes; scene && scene->name; scene++) {
        if (strcmp(scene->name, name) == 0) {
            return scene;
        }
    }
    return NULL;
}

// The first fake that has this scene, NULL: none
static const fake_t *fake_with_scene(const char *name)
{
    for (const fake_t *const *fake = fakes; *fake; fake++) {
        if (scene_of(*fake, name)) {
            return *fake;
        }
    }
    return NULL;
}

static void set_up_scene(const char *name)
{
    for (const fake_t *const *fake = fakes; *fake; fake++) {
        const fake_scene_t *scene = scene_of(*fake, name);
        if (scene) {
            scene->set_up();
        }
    }
}

// Every name once
static void print_scenes(void)
{
    for (const char *const *scene = own_scenes; *scene; scene++) {
        fprintf(stderr, " %s", *scene);
    }
    for (const fake_t *const *fake = fakes; *fake; fake++) {
        for (const fake_scene_t *scene = (*fake)->scenes; scene && scene->name; scene++) {
            if (!is_own_scene(scene->name) && fake_with_scene(scene->name) == *fake) {
                fprintf(stderr, " %s", scene->name);
            }
        }
    }
}

/* --- Layouts with two of a kind ---------------------------------------------------------- */

#define MARGIN 24 // around the widgets, like in the default layout

static const fake_t *fake_for(const ui_widget_t *widget)
{
    for (const fake_t *const *fake = fakes; *fake; fake++) {
        if (is_for(*fake, widget->type)) {
            return *fake;
        }
    }
    if (widget->on_message || widget->on_blob) { // or the tests would be about an empty widget
        fprintf(stderr, "the fake Mac sends nothing to `%s`: it needs a fake.c in its folder\n",
                widget->type);
        exit(1);
    }
    return NULL;
}

// `name`: NULL for none. `at_end`: in the bottom right corner, instead of the top left one
static void add_place(cJSON *places, const ui_widget_t *widget, const char *name, bool at_end)
{
    cJSON *place = cJSON_CreateObject();
    cJSON_AddStringToObject(place, "type", widget->type);
    if (widget->id) {
        cJSON_AddStringToObject(place, "id", widget->id);
    }
    if (name) {
        cJSON_AddStringToObject(place, "name", name);
    }
    cJSON_AddNumberToObject(place, "x", at_end ? SCREEN - MARGIN - widget->w : MARGIN);
    cJSON_AddNumberToObject(place, "y", at_end ? SCREEN - MARGIN - widget->h : MARGIN);
    cJSON_AddNumberToObject(place, "w", widget->w);
    cJSON_AddNumberToObject(place, "h", widget->h);
    const fake_t *fake = fake_for(widget);
    if (fake && fake->settings) {
        cJSON_AddItemToObject(place, "settings", cJSON_Parse(fake->settings));
    }
    cJSON_AddItemToArray(places, place);
}

static void write_pair(const char *path, const ui_widget_t *widget, bool swapped)
{
    char second[64];
    snprintf(second, sizeof(second), "%s-2", widget->id ? widget->id : widget->type);
    cJSON *pair = cJSON_CreateObject();
    cJSON *places = cJSON_AddArrayToObject(pair, "widgets");
    add_place(places, widget, NULL, swapped);
    add_place(places, widget, second, !swapped);

    char *text = cJSON_Print(pair);
    FILE *f = fopen(path, "w");
    if (!f || fprintf(f, "%s\n", text) < 0 || fclose(f) != 0) {
        fprintf(stderr, "can't write %s\n", path);
        exit(1);
    }
    cJSON_free(text);
    cJSON_Delete(pair);
}

static void write_pairs(const char *dir)
{
    for (const ui_widget_t *const *it = ui_widgets; *it; it++) {
        const char *id = (*it)->id;
        char kind[64], path[512];
        snprintf(kind, sizeof(kind), "%s%s%s", (*it)->type, id ? "-" : "", id ? id : "");
        snprintf(path, sizeof(path), "%s/%s.json", dir, kind);
        write_pair(path, *it, false);
        snprintf(path, sizeof(path), "%s/swapped/%s.json", dir, kind);
        write_pair(path, *it, true);
    }
}

/* --- Font specimen ----------------------------------------------------------------------- */

// Every font of the design, to hold against the same text in a browser
static void build_specimen(void)
{
#define ASCII                                                                                      \
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ abcdefghijklmnopqrstuvwxyz 0123456789 "                            \
    "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"
    static const struct {
        int32_t y;
        const lv_style_t *style;
        const char *text;
    } lines[] = {
        { 24, &theme_text_clock, "0123456789:" },
        { 144, &theme_text_40, "Slow Motion Summer 42%" },
        { 192, &theme_text_40, ASCII },
        { 400, &theme_text_24_dim, "Monday, Dec 14 The Night Shift" },
        { 432, &theme_text_24_dim, ASCII },
        { 556, &theme_text_20, "Session 42% 1:24 3:41" },
        { 584, &theme_text_20_dim, ASCII },
    };
    theme_init();
    lv_obj_set_style_bg_color(lv_screen_active(), lv_color_black(), 0);
    for (size_t i = 0; i < sizeof(lines) / sizeof(lines[0]); i++) {
        lv_obj_t *label = theme_label(lv_screen_active(), lines[i].style, lines[i].text);
        lv_obj_set_pos(label, 24, lines[i].y);
        lv_obj_set_width(label, SCREEN - 2 * 24);
    }
}

/* --- Scripted touch input ---------------------------------------------------------------- */

typedef struct {
    int16_t x, y;
    bool pressed;
    const char *layout; // rearrange the widgets at this point, NULL: don't
} touch_sample_t;

static touch_sample_t script[1024];
static int script_len, script_pos;

static void script_add(int x, int y, bool pressed, int count)
{
    while (count-- > 0 && script_len < (int)(sizeof(script) / sizeof(script[0]))) {
        script[script_len++] = (touch_sample_t){ (int16_t)x, (int16_t)y, pressed };
    }
}

static void script_touch(int x, int y, int down_ms, int up_ms)
{
    script_add(x, y, true, down_ms / SAMPLE_MS);
    script_add(x, y, false, up_ms / SAMPLE_MS);
}

static void script_wait(int ms)
{
    script_add(0, 0, false, ms / SAMPLE_MS);
}

// The finger stays as it was
static void script_layout(const char *path)
{
    const touch_sample_t last = script[script_len - 1]; // there is one: the script starts waiting
    script_add(last.x, last.y, last.pressed, 1);
    script[script_len - 1].layout = path;
}

static void script_tap(int x, int y)
{
    script_touch(x, y, 80, 240);
}

static void script_drag(int x1, int y1, int x2, int y2, int ms, int hold_ms, int up_ms)
{
    int steps = ms / SAMPLE_MS > 0 ? ms / SAMPLE_MS : 1;
    for (int i = 0; i <= steps; i++) {
        script_add(x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps, true, 1);
    }
    script_touch(x2, y2, hold_ms, up_ms);
}

static void script_swipe(int x1, int y1, int x2, int y2)
{
    script_drag(x1, y1, x2, y2, 200, 0, 240);
}

static const char *next_layout; // the script got to a `--layout`. The main loop sends it

static void script_read_cb(lv_indev_t *indev, lv_indev_data_t *data)
{
    static touch_sample_t last;
    if (script_pos < script_len) {
        last = script[script_pos++];
        next_layout = last.layout ? last.layout : next_layout;
    } else {
        last.pressed = false;
    }
    data->point.x = last.x;
    data->point.y = last.y;
    data->state = last.pressed ? LV_INDEV_STATE_PRESSED : LV_INDEV_STATE_RELEASED;
}

/* --- Main -------------------------------------------------------------------------------- */

static void usage(void)
{
    fprintf(stderr,
            "usage: sidebox-sim [--scene NAME] [--art cover.png] [--backdrop backdrop.png]\n"
            "                   [--screenshot out.png] [--time YYYY-MM-DDTHH:MM:SS] [--wait MS]\n"
            "                   [--tap X,Y] [--swipe X1,Y1,X2,Y2] [--touch X,Y,DOWN_MS,UP_MS]\n"
            "                   [--drag X1,Y1,X2,Y2,MS[,HOLD_MS[,UP_MS]]]\n"
            "                   [--layout layout.json] ...\n"
            "       sidebox-sim --write-pairs DIR\n"
            "scenes:");
    print_scenes();
    fprintf(stderr, "\n");
    exit(2);
}

// An option of one of the fakes
static bool set_fake_option(const char *option, const char *value)
{
    for (const fake_t *const *fake = fakes; *fake; fake++) {
        if ((*fake)->set_option && (*fake)->set_option(option, value)) {
            return true;
        }
    }
    return false;
}

int main(int argc, char **argv)
{
    const char *scene = "playing", *screenshot = NULL;
    set_clock(DEFAULT_TIME);
    script_wait(SETTLE_MS);
    for (int i = 1; i < argc; i++) {
        int x1, y1, x2, y2, ms, down_ms, up_ms = 240, hold_ms = 0, wait_ms;
        if (i + 1 < argc && strcmp(argv[i], "--scene") == 0) {
            scene = argv[++i];
        } else if (i + 1 < argc && strcmp(argv[i], "--screenshot") == 0) {
            screenshot = argv[++i];
        } else if (i + 1 < argc && strcmp(argv[i], "--time") == 0 && set_clock(argv[++i])) {
            // set_clock() did it
        } else if (i + 1 < argc && strcmp(argv[i], "--wait") == 0 &&
                   sscanf(argv[++i], "%d", &wait_ms) == 1) {
            script_wait(wait_ms);
        } else if (i + 1 < argc && strcmp(argv[i], "--tap") == 0 &&
                   sscanf(argv[++i], "%d,%d", &x1, &y1) == 2) {
            script_tap(x1, y1);
        } else if (i + 1 < argc && strcmp(argv[i], "--swipe") == 0 &&
                   sscanf(argv[++i], "%d,%d,%d,%d", &x1, &y1, &x2, &y2) == 4) {
            script_swipe(x1, y1, x2, y2);
        } else if (i + 1 < argc && strcmp(argv[i], "--touch") == 0 &&
                   sscanf(argv[++i], "%d,%d,%d,%d", &x1, &y1, &down_ms, &up_ms) == 4) {
            script_touch(x1, y1, down_ms, up_ms);
        } else if (i + 1 < argc && strcmp(argv[i], "--drag") == 0 &&
                   sscanf(argv[++i], "%d,%d,%d,%d,%d,%d,%d", &x1, &y1, &x2, &y2, &ms, &hold_ms,
                          &up_ms) >= 5) {
            script_drag(x1, y1, x2, y2, ms, hold_ms, up_ms);
        } else if (i + 1 < argc && strcmp(argv[i], "--layout") == 0) {
            script_layout(argv[++i]);
        } else if (i + 1 < argc && strcmp(argv[i], "--write-pairs") == 0) {
            write_pairs(argv[++i]);
            return 0;
        } else if (i + 1 < argc && set_fake_option(argv[i], argv[i + 1])) {
            i++;
        } else {
            usage();
        }
    }
    if (!is_own_scene(scene) && !fake_with_scene(scene)) {
        usage();
    }
    const bool fonts = strcmp(scene, "fonts") == 0;
    const bool helper_running = !fonts && strcmp(scene, "waiting") != 0;

    lv_init();
    lv_display_t *disp;
    if (screenshot) {
        simulated_time = true;
        disp = headless_display();
    } else {
        disp = lv_sdl_window_create(SCREEN, SCREEN);
        lv_sdl_window_set_title(disp, "sidebox");
        lv_sdl_mouse_create();
    }
    lv_indev_t *touch = lv_indev_create();
    lv_indev_set_type(touch, LV_INDEV_TYPE_POINTER);
    lv_indev_set_read_cb(touch, script_read_cb);

    static ui_platform_t platform = {
        .send = on_action,
        .set_rotation = on_rotation,
        .show_fps = on_show_fps,
    };
    platform.logo = png_image(SIDEBOX_ROOT "/assets/logo_240.png");
    if (fonts) {
        build_specimen();
    } else {
        ui_init(&platform);
    }

    start_ms = real_ms();
    set_up_scene(scene);
    if (helper_running) {
        if (strcmp(scene, "no_layout") != 0) {
            send_layout(DEFAULT_LAYOUT);
        }
        for (const fake_t *const *fake = fakes; *fake; fake++) {
            (*fake)->send();
        }
        update_backdrop();
    }

    uint32_t last_beat = now_ms();
    while (!screenshot || script_pos < script_len) {
        uint32_t idle = lv_timer_handler();
        if (next_layout) {
            change_layout(next_layout);
            next_layout = NULL;
        }
        const bool beat = helper_running && now_ms() - last_beat >= 1000;
        if (beat) {
            last_beat = now_ms();
        }
        for (const fake_t *const *fake = fakes; *fake; fake++) {
            if ((*fake)->tick) {
                (*fake)->tick(beat);
            }
        }
        if (helper_running) {
            update_backdrop(); // after them, like in the helper
        }
        sleep_ms(LV_CLAMP(1, idle, 2)); // never 0, or simulated time would stand still
    }

    lv_refr_now(disp);
    printf("memory: %zu\n", memory_in_use());
    return save_screenshot(screenshot);
}
