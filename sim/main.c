// sidebox desktop simulator: runs the board's UI (ui/) in a 720x720 SDL window, or renders one
// frame to a PNG. A fake Mac helper feeds it the same messages the real one sends
// (docs/protocol.md) and reacts to its actions the way Spotify and the Mac would.
//
//   sim/build/sidebox-sim [--scene NAME] [--art cover.png] [--backdrop backdrop.png]
//                         [--screenshot out.png] [--time YYYY-MM-DDTHH:MM:SS] [--wait MS]
//                         [--tap X,Y] [--swipe X1,Y1,X2,Y2] [--touch X,Y,DOWN_MS,UP_MS]
//                         [--drag X1,Y1,X2,Y2,MS[,HOLD_MS[,UP_MS]]] [--layout layout.json] ...
//   sim/build/sidebox-sim --write-pairs DIR
//
// Scenes: playing (default), paused, long, idle, waiting, fonts (a specimen, not the UI), muted,
// no_volume, volume_keys, ending (the next track starts on its own, 300ms in), macros_on, no_mic,
// no_access (macOS keeps the helper out of Spotify), no_layout (the Mac sends everything but the
// layout), inbox_full, inbox_empty (GitHub's and Slack's badges)
// --art replaces every track's cover, and --backdrop what's behind everything. The tracks' own
// backdrops are rendered by the real helper's code during the build. For another cover:
// uv run --project host tools/make-backdrops.py cover.png backdrop.png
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
// first one, it's the helper's default layout. sim/layouts/ has a few. A `rotation`
// in it is only printed (`rotation: 90`): the picture stays upright. The `settings` of its GitHub
// and Slack buttons are applied, and two sample workspaces have an icon. They have the
// gap for the small Slack logo, but not the logo. Unlike the real helper, names that are missing
// stay that way.
// --write-pairs only writes layouts: for every kind of widget that the board has, one with two of
// it (DIR/player.json, DIR/macro-mic.json), and one where those have traded places (DIR/swapped/).
// tools/check.sh tests every widget with them.
// With --screenshot, time is simulated: nothing really waits, and the result is always the same.
// How much memory LVGL uses at the end is printed too (`memory: 123456`, in bytes).

#include <math.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include "cJSON.h"
#include "lvgl.h"
#include "lvgl_private.h" // lv_image_decoder_dsc_t internals (decoded pixels)
#include "memory.h"
#include "src/libs/lodepng/lodepng.h"
#include "theme.h"
#include "ui.h"
#include "widget.h"

#define SCREEN    720
#define ART_SIDE  252                // what the real helper sends (ART_SIDE in ui/widgets/player.c)
#define ICON_SIDE 68                 // the same (ICON_SIDE in ui/widgets/slack.c)
#define VOLUME    62                 // the fake Mac's volume at first (design/widgets/volume.js)
#define KEY_MS    100                // between two steps of the fake volume keys
#define SAMPLE_MS LV_DEF_REFR_PERIOD // the touch input is read once per display refresh
#define OPEN_MS   1000               // about how long Spotify takes to open and start playing
#define SETTLE_MS 700 // for what moves when the UI first appears (the clock) to come to rest

#define DEFAULT_TIME   "2026-12-14T15:34:00"
#define UTC_OFFSET     (-5 * 3600)
#define DEFAULT_LAYOUT SIDEBOX_ROOT "/host/sidebox_host/default_layout.json"

// The fake Spotify's tracks are the design's sample data (TRACKS and samplePlayer() in
// design/widgets/player.js), so a screenshot can be held against design/index.html,
// or the whole screen against one from configurator/tests/screenshot.py
typedef struct {
    int x, y, r;
    uint32_t color; // 0xRRGGBB
} circle_t;

typedef struct {
    const char *title, *artist;
    uint32_t duration_ms;
    struct { // in a 304x304 box, drawn in this order
        uint32_t bg;
        circle_t sun;
        struct {
            int y; // from here down
            uint32_t color;
        } band;
        circle_t dot;
    } cover;
} track_t;

static const track_t tracks[] = {
    { "Low Tide",
      "Marlowe Park",
      221000,
      { 0x27477a, { 152, 136, 74, 0xf4a259 }, { 196, 0x132a4d }, { 245, 49, 9, 0xf6e7c8 } } },
    { "Paper Lanterns",
      "The Night Shift",
      187000,
      { 0x8c2433, { 104, 112, 68, 0xf7c650 }, { 304, 0x8c2433 }, { 210, 202, 52, 0xef7f45 } } },
    { "Slow Motion Summer",
      "Ines Calder",
      254000,
      { 0x2f7a59, { 250, 54, 100, 0xf6b9c6 }, { 228, 0x1d4d38 }, { 70, 172, 22, 0xffe27a } } },
};
#define TRACK_COUNT (int)(sizeof(tracks) / sizeof(tracks[0]))

// The fake Slack's workspaces that have an icon: WORKSPACE_ICONS in design/widgets/slack.js, with
// the ids from configurator/tests/screenshot.py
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

// Not in the design: too long for every line, with the first track's cover
static const track_t long_track = {
    "This Song Title Is Far Too Long To Fit On A Four Inch Screen",
    "An Artist With An Unreasonably Long Name, Featuring Several Friends",
    3725000,
    { 0x27477a, { 152, 136, 74, 0xf4a259 }, { 196, 0x132a4d }, { 245, 49, 9, 0xf6e7c8 } }
};

typedef struct {
    const char *name;
    bool helper_running;  // false: send nothing, like when the helper isn't running
    const track_t *track; // what's loaded at the start, NULL: nothing
    bool playing;
    uint32_t position_ms;
    bool fonts; // show the font specimen instead of the UI
    bool muted;
    bool no_volume;   // the Mac's output device has no volume control
    bool volume_keys; // the Mac's volume keeps changing, like when its volume keys are held
    bool macros_on;   // the microphone is muted and the Mac is kept awake
    bool no_mic;      // the Mac has no microphone that can be muted
    bool no_access;   // macOS doesn't let the helper control Spotify
    bool no_layout;
    bool inbox_full; // more is unread than a badge can show, in GitHub and in Slack
    bool inbox_empty;
} scene_t;

static const scene_t scenes[] = {
    { "playing", true, &tracks[0], .playing = true, .position_ms = 84000 },
    { "paused", true, &tracks[0], .playing = false, .position_ms = 84000 },
    { "long", true, &long_track, .playing = true, .position_ms = 1999000 },
    { "idle", true },
    { "waiting", false },
    { "fonts", false, .fonts = true },
    { "muted", true, &tracks[0], .playing = true, .position_ms = 84000, .muted = true },
    { "no_volume", true, &tracks[0], .playing = true, .position_ms = 84000, .no_volume = true },
    { "ending", true, &tracks[0], .playing = true, .position_ms = 221000 - SETTLE_MS - 300 },
    { "volume_keys", true, &tracks[0], .playing = true, .position_ms = 84000, .volume_keys = true },
    { "macros_on", true, &tracks[0], .playing = true, .position_ms = 84000, .macros_on = true },
    { "no_mic", true, &tracks[0], .playing = true, .position_ms = 84000, .no_mic = true },
    { "no_access", true, .no_access = true },
    { "no_layout", true, &tracks[0], .playing = true, .position_ms = 84000, .no_layout = true },
    { "inbox_full", true, &tracks[0], .playing = true, .position_ms = 84000, .inbox_full = true },
    { "inbox_empty", true, &tracks[0], .playing = true, .position_ms = 84000, .inbox_empty = true },
};

static bool simulated_time;
static uint32_t simulated_ms;

static uint32_t now_ms(void)
{
    if (simulated_time) {
        return simulated_ms;
    }
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint32_t)(ts.tv_sec * 1000 + ts.tv_nsec / 1000000);
}

static void sleep_ms(uint32_t ms)
{
    if (simulated_time) {
        simulated_ms += ms;
    } else {
        usleep(ms * 1000);
    }
}

/* --- Files and images ------------------------------------------------------------------ */

static unsigned char *read_file(const char *path, size_t *len)
{
    FILE *f = fopen(path, "rb");
    if (!f) {
        return NULL;
    }
    fseek(f, 0, SEEK_END);
    *len = (size_t)ftell(f);
    fseek(f, 0, SEEK_SET);
    unsigned char *buf = malloc(*len);
    if (buf && fread(buf, 1, *len, f) != *len) {
        free(buf);
        buf = NULL;
    }
    fclose(f);
    return buf;
}

// A PNG file as an LVGL image source. LVGL's PNG decoder (LV_USE_LODEPNG) decodes it when
// drawn. The file's bytes are kept for the lifetime of the program.
static const lv_image_dsc_t *png_image(const char *path)
{
    size_t len;
    unsigned char *png = read_file(path, &len);
    if (!png) {
        fprintf(stderr, "can't read %s\n", path);
        return NULL;
    }
    lv_image_dsc_t *dsc = calloc(1, sizeof(*dsc));
    dsc->header.magic = LV_IMAGE_HEADER_MAGIC;
    dsc->header.cf = LV_COLOR_FORMAT_RAW_ALPHA; // "encoded data, let a decoder handle it"
    dsc->data_size = (uint32_t)len;
    dsc->data = png;
    return dsc;
}

static uint16_t rgb565(unsigned r, unsigned g, unsigned b)
{
    return (uint16_t)(((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3));
}

// How much of the pixel at (x, y) the circle covers, 0 to 255
static uint8_t circle_cover(const circle_t *c, float x, float y)
{
    float cover = c->r - hypotf(x - c->x, y - c->y) + 0.5f;
    return (uint8_t)((cover < 0 ? 0 : cover > 1 ? 1 : cover) * 255);
}

// The circle's color over `under`, with a smooth edge
static lv_color_t over_circle(lv_color_t under, const circle_t *c, float x, float y)
{
    return lv_color_mix(lv_color_hex(c->color), under, circle_cover(c, x, y));
}

// The stand-in for album art: coverUrl() in design/widgets/player.js
static lv_color_t cover_pixel(const track_t *track, int px, int py)
{
    float x = (px + 0.5f) * 304 / ART_SIDE, y = (py + 0.5f) * 304 / ART_SIDE;
    lv_color_t c = over_circle(lv_color_hex(track->cover.bg), &track->cover.sun, x, y);
    if (y > track->cover.band.y) {
        c = lv_color_hex(track->cover.band.color);
    }
    return over_circle(c, &track->cover.dot, x, y);
}

// A PNG as side^2 RGB565 pixels. False if it can't be read.
static bool png_pixels(const char *path, int side, uint16_t *out)
{
    // Decode through LVGL: gives ARGB8888 pixels (B, G, R, A in memory)
    lv_image_decoder_dsc_t dec;
    const lv_image_dsc_t *png = png_image(path);
    if (!png || lv_image_decoder_open(&dec, png, NULL) != LV_RESULT_OK) {
        fprintf(stderr, "can't decode %s\n", path);
        return false;
    }
    const lv_draw_buf_t *src = dec.decoded;
    for (int y = 0; y < side; y++) {
        for (int x = 0; x < side; x++) { // nearest-neighbor resize
            const uint8_t *p = src->data + (y * src->header.h / side) * src->header.stride +
                               (x * src->header.w / side) * 4;
            out[y * side + x] = rgb565(p[2], p[1], p[0]);
        }
    }
    lv_image_decoder_close(&dec);
    return true;
}

static void draw_cover(const track_t *track, uint16_t *out)
{
    for (int y = 0; y < ART_SIDE; y++) {
        for (int x = 0; x < ART_SIDE; x++) {
            lv_color_t c = cover_pixel(track, x, y);
            out[y * ART_SIDE + x] = rgb565(c.red, c.green, c.blue);
        }
    }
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

#define RESTART_AFTER_MS 3000 // "previous" restarts the track once it is this far in

static const char *art_path;      // --art: shown for every track
static const char *backdrop_path; // --backdrop: the same
static const track_t *track;      // NULL: nothing loaded
static bool playing;
static uint32_t pos_base, pos_start; // position = pos_base + time since pos_start (if playing)
static bool state_changed;           // an action changed the fake Spotify state
static bool no_access;               // macOS doesn't let the helper control Spotify
static bool opening;                 // Spotify is being opened, and will play
static uint32_t opening_start;
static const track_t *sent_art; // the track whose art was sent last
static time_t clock_base;       // unix time at clock_start
static uint32_t clock_start;

static bool set_clock(const char *local_time)
{
    struct tm tm = { 0 };
    const char *end = strptime(local_time, "%Y-%m-%dT%H:%M:%S", &tm);
    clock_base = timegm(&tm) - UTC_OFFSET;
    return end && *end == '\0';
}

static int volume = VOLUME;
static bool volume_available; // the Mac's output device has a volume control
static bool muted;
static bool volume_changed; // an action (or the fake volume keys) changed the fake Mac's volume

static bool mic_muted, awake; // the macros that have an on and an off
static bool no_mic;           // the Mac has no microphone that can be muted
static bool macro_changed;    // an action changed one

static int inbox_unread = 2, inbox_read = 6; // NOTIFICATIONS in design/widgets/github.js
static int slack_all = 5, slack_one = 2;     // SLACK_UNREAD in design/widgets/slack.js

static uint32_t fake_position(void)
{
    if (!track) {
        return 0;
    }
    uint32_t pos = pos_base + (playing ? now_ms() - pos_start : 0);
    return pos < track->duration_ms ? pos : track->duration_ms;
}

static void deliver(cJSON *msg)
{
    ui_on_message(msg);
    cJSON_Delete(msg);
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

static void send_clock(void)
{
    cJSON *msg = cJSON_CreateObject();
    cJSON_AddStringToObject(msg, "topic", "clock");
    cJSON_AddNumberToObject(msg, "unix", (double)(clock_base + (now_ms() - clock_start) / 1000));
    cJSON_AddNumberToObject(msg, "utc_offset", UTC_OFFSET);
    deliver(msg);
}

static void send_claude_usage(void)
{
    cJSON *msg = cJSON_CreateObject();
    cJSON_AddStringToObject(msg, "topic", "claude.usage");
    cJSON_AddNumberToObject(msg, "session", 58); // USAGE.left in design/widgets/claude.js
    cJSON_AddNumberToObject(msg, "weekly", 39);
    cJSON_AddNumberToObject(msg, "fable", 72);
    cJSON *pace = cJSON_AddObjectToObject(msg, "pace");
    cJSON_AddNumberToObject(pace, "session", 40);
    cJSON_AddNumberToObject(pace, "weekly", 52);
    cJSON_AddNumberToObject(pace, "fable", 52);
    deliver(msg);
}

// `widget`: the name of the only one it's for, NULL: all of them
static void send_image(const char *topic, const char *widget, const uint16_t *pixels, int side,
                       bool has_alpha)
{
    cJSON *header = cJSON_CreateObject();
    cJSON_AddStringToObject(header, "topic", topic);
    if (widget) {
        cJSON_AddStringToObject(header, "widget", widget);
    }
    cJSON_AddNumberToObject(header, "w", side);
    cJSON_AddNumberToObject(header, "h", side);
    cJSON_AddStringToObject(header, "format", has_alpha ? "rgb565a8" : "rgb565");
    ui_on_blob(header, (const uint8_t *)pixels, (size_t)side * side * (has_alpha ? 3 : 2));
    cJSON_Delete(header);
}

static int track_index(void)
{
    return track == &long_track ? 0 : (int)(track - tracks);
}

static void send_art(void)
{
    static uint16_t pixels[ART_SIDE * ART_SIDE];
    if (!art_path || !png_pixels(art_path, ART_SIDE, pixels)) {
        draw_cover(track, pixels);
    }
    send_image("spotify.art", NULL, pixels, ART_SIDE, false);
}

static void send_backdrop(void)
{
    static uint16_t pixels[SCREEN * SCREEN];
    char of_track[512];
    snprintf(of_track, sizeof(of_track), BACKDROPS_DIR "/%d.png", track_index());
    if (png_pixels(backdrop_path ? backdrop_path : of_track, SCREEN, pixels)) {
        send_image("spotify.backdrop", NULL, pixels, SCREEN, false);
    }
}

// The track and playback state, then the images if the track changed
static void send_spotify(void)
{
    cJSON *msg = cJSON_CreateObject();
    cJSON_AddStringToObject(msg, "topic", "spotify.state");
    cJSON_AddBoolToObject(msg, "active", track != NULL);
    if (!track) {
        cJSON_AddBoolToObject(msg, "opening", opening);
        cJSON_AddBoolToObject(msg, "denied", no_access);
    } else {
        cJSON_AddBoolToObject(msg, "playing", playing);
        cJSON_AddStringToObject(msg, "title", track->title);
        cJSON_AddStringToObject(msg, "artist", track->artist);
        cJSON_AddNumberToObject(msg, "duration_ms", track->duration_ms);
        cJSON_AddNumberToObject(msg, "position_ms", fake_position());
    }
    deliver(msg);
    if (track != sent_art) {
        sent_art = track;
        send_art();
        send_backdrop();
    }
}

// Once Spotify is open, it goes on with the last song
static void finish_opening(void)
{
    if (opening && now_ms() - opening_start >= OPEN_MS) {
        opening = false;
        track = &tracks[0];
        playing = true;
        pos_base = 84000; // as in samplePlayer()
        pos_start = now_ms();
        state_changed = true;
    }
}

static void change_track(int direction)
{
    track = &tracks[(track_index() + direction + TRACK_COUNT) % TRACK_COUNT];
}

// A track that reaches its end is followed by the next one
static void end_track(void)
{
    if (track && playing && fake_position() >= track->duration_ms) {
        change_track(+1);
        pos_base = 0;
        pos_start = now_ms();
        state_changed = true;
    }
}

static void send_volume_state(void)
{
    cJSON *msg = cJSON_CreateObject();
    cJSON_AddStringToObject(msg, "topic", "volume.state");
    cJSON_AddBoolToObject(msg, "available", volume_available);
    if (volume_available) {
        cJSON_AddNumberToObject(msg, "level", volume);
        cJSON_AddBoolToObject(msg, "muted", muted);
    }
    deliver(msg);
}

static void send_macro_state(void)
{
    cJSON *msg = cJSON_CreateObject();
    cJSON_AddStringToObject(msg, "topic", "macro.state");
    if (no_mic) {
        cJSON_AddNullToObject(msg, "mic");
    } else {
        cJSON_AddBoolToObject(msg, "mic", mic_muted);
    }
    cJSON_AddBoolToObject(msg, "awake", awake);
    deliver(msg);
}

// "" without one
static const char *text_of(const cJSON *widget, const char *key)
{
    const char *text = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(widget, key));
    return text ? text : "";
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

// Each widget of this type gets its own message, with its settings applied by `fill`
static void send_to_each(const char *type, const char *topic,
                         void (*fill)(cJSON *msg, const cJSON *settings))
{
    const cJSON *widget;
    cJSON_ArrayForEach(widget, cJSON_GetObjectItemCaseSensitive(layout, "widgets"))
    {
        if (strcmp(text_of(widget, "type"), type) != 0) {
            continue;
        }
        cJSON *msg = cJSON_CreateObject();
        cJSON_AddStringToObject(msg, "topic", topic);
        cJSON_AddStringToObject(msg, "widget", text_of(widget, "name"));
        fill(msg, cJSON_GetObjectItemCaseSensitive(widget, "settings"));
        deliver(msg);
    }
}

static void fill_github_notifications(cJSON *msg, const cJSON *settings)
{
    add_badge(msg, "unread", inbox_unread, settings, "show_unread");
    add_badge(msg, "read", inbox_read, settings, "show_read");
}

static void send_github_notifications(void)
{
    send_to_each("github", "github.notifications", fill_github_notifications);
}

// Every workspace has the same number here
static void fill_slack_unread(cJSON *msg, const cJSON *settings)
{
    bool has_workspace = cJSON_HasObjectItem(settings, "workspace");
    cJSON_AddNumberToObject(msg, "count", has_workspace ? slack_one : slack_all);
}

static void send_slack_unread(void)
{
    send_to_each("slack", "slack.unread", fill_slack_unread);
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

static void send_slack_icon(const char *widget, const icon_t *icon)
{
    if (icon) {
        static uint16_t pixels[ICON_SIDE * ICON_SIDE * 3 / 2]; // the last third is the alpha
        draw_icon(icon, pixels);
        send_image("slack.icon", widget, pixels, ICON_SIDE, true);
        return;
    }
    cJSON *msg = cJSON_CreateObject(); // without an image: there's none
    cJSON_AddStringToObject(msg, "topic", "slack.icon");
    cJSON_AddStringToObject(msg, "widget", widget);
    deliver(msg);
}

static void send_slack_icons(void)
{
    const cJSON *widget;
    cJSON_ArrayForEach(widget, cJSON_GetObjectItemCaseSensitive(layout, "widgets"))
    {
        if (strcmp(text_of(widget, "type"), "slack") == 0) {
            const cJSON *settings = cJSON_GetObjectItemCaseSensitive(widget, "settings");
            send_slack_icon(text_of(widget, "name"), find_icon(settings));
        }
    }
}

static void send_slack(void)
{
    send_slack_unread();
    send_slack_icons();
}

static void send_spotify_with_images(void)
{
    sent_art = NULL;
    send_spotify();
}

// Like the helper's providers (`widgets` and on_connect() in providers/base.py)
typedef struct {
    const char *widgets[2]; // the ones that show its topics, by `type` in the layout
    void (*send)(void);     // all of its topics
    const char *settings; // JSON: what --write-pairs gives its widgets, so that they show all they
                          // can. NULL: they don't need any
} feature_t;

static const feature_t features[] = {
    { { "clock" }, send_clock },
    { { "claude" }, send_claude_usage },
    { { "player" }, send_spotify_with_images },
    { { "rail", "mute" }, send_volume_state },
    { { "macro" }, send_macro_state },
    { { "github" }, send_github_notifications },
    { { "slack" }, send_slack, "{\"workspace\": \"T0SAMPLE1\"}" }, // for its icon
};
#define FEATURE_COUNT (sizeof(features) / sizeof(features[0]))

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

// Whether `layout` has a widget of this type that the one before didn't, or with other settings
static bool has_changed(const cJSON *before, const char *type)
{
    const cJSON *widget;
    cJSON_ArrayForEach(widget, cJSON_GetObjectItemCaseSensitive(layout, "widgets"))
    {
        if (strcmp(text_of(widget, "type"), type) == 0 && !has_widget(before, widget)) {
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
    for (size_t i = 0; i < FEATURE_COUNT; i++) {
        const char *const *widgets = features[i].widgets;
        if (has_changed(before, widgets[0]) || (widgets[1] && has_changed(before, widgets[1]))) {
            features[i].send();
        }
    }
    cJSON_Delete(before);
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

// Volume actions: react like the Mac would
static void on_volume_action(const char *action, const cJSON *msg)
{
    if (strcmp(action, "volume.set") == 0) {
        volume = (int)cJSON_GetNumberValue(cJSON_GetObjectItemCaseSensitive(msg, "level"));
        muted = false;
    } else if (strcmp(action, "volume.mute") == 0) {
        muted = cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(msg, "muted"));
    }
    volume_changed = true;
}

// macro.run: only the ones with an on and an off leave a trace here
static void on_macro_action(const cJSON *msg)
{
    const char *id = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(msg, "id"));
    bool on = cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(msg, "on"));
    if (strcmp(id, "mic") == 0) {
        mic_muted = on;
    } else if (strcmp(id, "awake") == 0) {
        awake = on;
    }
    macro_changed = true;
}

// ui_platform_t.set_rotation. The board restarts to do this. Here it's only printed
static void on_rotation(int32_t degrees)
{
    printf("rotation: %d\n", (int)degrees);
}

// ui_platform_t.send: an action from the UI. React like Spotify or the Mac would; the new state
// goes out from the main loop, like the real helper's reply.
static void on_action(const cJSON *msg)
{
    const char *action = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(msg, "action"));
    action = action ? action : "?";
    print_action(action, msg);
    if (strncmp(action, "volume.", 7) == 0) {
        on_volume_action(action, msg);
        return;
    }
    if (strcmp(action, "macro.run") == 0) {
        on_macro_action(msg);
        return;
    }
    if (strcmp(action, "github.open") == 0 || strcmp(action, "slack.open") == 0) {
        return; // they only open something on the Mac
    }

    if (!track) { // all the UI can do then is play_pause, and a second one calls it off
        opening = !opening;
        opening_start = now_ms();
        state_changed = true;
        return;
    }

    pos_base = fake_position();
    pos_start = now_ms();
    if (strcmp(action, "spotify.play_pause") == 0) {
        playing = !playing;
    } else if (strcmp(action, "spotify.next") == 0) {
        change_track(+1);
        pos_base = 0;
    } else if (strcmp(action, "spotify.prev") == 0) {
        if (pos_base <= RESTART_AFTER_MS) {
            change_track(-1);
        }
        pos_base = 0;
    }
    state_changed = true;
}

/* --- Layouts with two of a kind ---------------------------------------------------------- */

#define MARGIN 24 // around the widgets, like in the default layout

static const feature_t *feature_of(const ui_widget_t *widget)
{
    for (size_t i = 0; i < FEATURE_COUNT; i++) {
        for (size_t j = 0; j < 2 && features[i].widgets[j]; j++) {
            if (strcmp(features[i].widgets[j], widget->type) == 0) {
                return &features[i];
            }
        }
    }
    if (widget->on_message || widget->on_blob) { // or the tests would be about an empty widget
        fprintf(stderr, "the fake Mac sends nothing to `%s`: add it to `features`\n", widget->type);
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
    const feature_t *feature = feature_of(widget);
    if (feature && feature->settings) {
        cJSON_AddItemToObject(place, "settings", cJSON_Parse(feature->settings));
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
    for (size_t i = 0; i < sizeof(scenes) / sizeof(scenes[0]); i++) {
        fprintf(stderr, " %s", scenes[i].name);
    }
    fprintf(stderr, "\n");
    exit(2);
}

int main(int argc, char **argv)
{
    const scene_t *scene = NULL;
    const char *scene_name = "playing", *screenshot = NULL;
    set_clock(DEFAULT_TIME);
    script_wait(SETTLE_MS);
    for (int i = 1; i < argc; i++) {
        int x1, y1, x2, y2, ms, down_ms, up_ms = 240, hold_ms = 0, wait_ms;
        if (i + 1 < argc && strcmp(argv[i], "--scene") == 0) {
            scene_name = argv[++i];
        } else if (i + 1 < argc && strcmp(argv[i], "--art") == 0) {
            art_path = argv[++i];
        } else if (i + 1 < argc && strcmp(argv[i], "--backdrop") == 0) {
            backdrop_path = argv[++i];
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
        } else {
            usage();
        }
    }
    for (size_t i = 0; i < sizeof(scenes) / sizeof(scenes[0]); i++) {
        if (strcmp(scenes[i].name, scene_name) == 0) {
            scene = &scenes[i];
        }
    }
    if (!scene) {
        usage();
    }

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

    static ui_platform_t platform = { .send = on_action, .set_rotation = on_rotation };
    platform.logo = png_image(SIDEBOX_ROOT "/assets/logo_240.png");
    if (scene->fonts) {
        build_specimen();
    } else {
        ui_init(&platform);
    }

    track = scene->track;
    playing = scene->playing;
    pos_base = scene->position_ms;
    pos_start = clock_start = now_ms();
    muted = scene->muted;
    volume_available = !scene->no_volume;
    mic_muted = awake = scene->macros_on;
    no_mic = scene->no_mic;
    no_access = scene->no_access;
    if (scene->inbox_full) {
        inbox_unread = 128;
        inbox_read = 42;
        slack_all = slack_one = 128;
    } else if (scene->inbox_empty) {
        inbox_unread = inbox_read = 0;
        slack_all = slack_one = 0;
    }
    if (scene->helper_running) {
        if (!scene->no_layout) {
            send_layout(DEFAULT_LAYOUT);
        }
        for (size_t i = 0; i < FEATURE_COUNT; i++) {
            features[i].send();
        }
    }

    uint32_t last_beat = now_ms();
    uint32_t next_key = now_ms() + SETTLE_MS + KEY_MS; // not before the first touch
    while (!screenshot || script_pos < script_len) {
        uint32_t idle = lv_timer_handler();
        if (next_layout) {
            change_layout(next_layout);
            next_layout = NULL;
        }
        if (scene->helper_running && now_ms() - last_beat >= 1000) {
            last_beat = now_ms();
            send_clock();
            state_changed = true;
            volume_changed = true;
            macro_changed = true;
        }
        if (scene->volume_keys && now_ms() >= next_key) {
            next_key += KEY_MS;
            volume = (volume + 6) % 100;
            volume_changed = true;
        }
        end_track();
        finish_opening();
        if (state_changed) {
            state_changed = false;
            send_spotify();
        }
        if (volume_changed) {
            volume_changed = false;
            send_volume_state();
        }
        if (macro_changed) {
            macro_changed = false;
            send_macro_state();
        }
        sleep_ms(LV_CLAMP(1, idle, 2)); // never 0, or simulated time would stand still
    }

    lv_refr_now(disp);
    printf("memory: %zu\n", memory_in_use());
    return save_screenshot(screenshot);
}
