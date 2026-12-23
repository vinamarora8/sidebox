// The fake Mac's Spotify. A track is playing, also in scenes that are about something else.
// Scenes: paused, long (too long for every line), idle (nothing is loaded), no_access (macOS keeps
// the helper out of Spotify), ending (the next track starts on its own, 300ms in), liked (the third
// track, which is in Liked Songs), no_account (no Spotify account to ask, so no heart). A player
// only has a heart with `show_like` in its settings.
//
// --art replaces every track's cover, and --backdrop what's behind everything while a track is
// loaded. The tracks' own backdrops are rendered by the real helper's code during the build. For
// another cover: uv run --project host tools/make-backdrops.py cover.png backdrop.png

#include <stdio.h>
#include <string.h>

#include "fake.h"
#include "image.h"

#define ART_SIDE         252   // what the real helper sends (ART_SIDE in widget.c)
#define OPEN_MS          1000  // about how long Spotify takes to open and start playing
#define RESTART_AFTER_MS 3000  // "previous" restarts the track once it is this far in
#define POSITION_MS      84000 // as in samplePlayer()

// The tracks are the design's sample data (TRACKS and samplePlayer() in design.js),
// so a screenshot can be held against design/index.html, or the whole screen against one from
// configurator/tests/screenshot.py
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

// Not in the design: too long for every line, with the first track's cover
static const track_t long_track = {
    "This Song Title Is Far Too Long To Fit On A Four Inch Screen",
    "An Artist With An Unreasonably Long Name, Featuring Several Friends",
    3725000,
    { 0x27477a, { 152, 136, 74, 0xf4a259 }, { 196, 0x132a4d }, { 245, 49, 9, 0xf6e7c8 } }
};

static const char *art_path;              // --art: shown for every track
static const char *backdrop_path;         // --backdrop: the same
static const track_t *track = &tracks[0]; // NULL: nothing loaded
static bool playing = true;
// position = pos_base + time since pos_start (if playing)
static uint32_t pos_base = POSITION_MS, pos_start;
static bool changed; // something besides the position, so it's sent again
static bool no_access;
static bool opening; // Spotify is being opened, and will play
static uint32_t opening_start;
static const track_t *sent_art; // the track whose art was sent last
static bool liked[TRACK_COUNT]; // which tracks are in Liked Songs. The long one is the first one
static bool no_account;

static void start_paused(void)
{
    playing = false;
}

static void start_long(void)
{
    track = &long_track;
    pos_base = 1999000;
}

static void start_idle(void)
{
    track = NULL;
}

static void start_without_access(void)
{
    track = NULL;
    no_access = true;
}

static void start_liked(void)
{
    track = &tracks[2];
    liked[2] = true;
}

static void start_without_account(void)
{
    no_account = true;
}

static void start_ending(void)
{
    pos_base = track->duration_ms - SETTLE_MS - 300;
}

static bool set_option(const char *option, const char *value)
{
    if (strcmp(option, "--art") == 0) {
        art_path = value;
    } else if (strcmp(option, "--backdrop") == 0) {
        backdrop_path = value;
    } else {
        return false;
    }
    return true;
}

static uint32_t position(void)
{
    if (!track) {
        return 0;
    }
    uint32_t pos = pos_base + (playing ? now_ms() - pos_start : 0);
    return pos < track->duration_ms ? pos : track->duration_ms;
}

static int track_index(void)
{
    return track == &long_track ? 0 : (int)(track - tracks);
}

// The stand-in for album art: coverUrl() in design.js
static lv_color_t cover_pixel(const track_t *track, int px, int py)
{
    float x = (px + 0.5f) * 304 / ART_SIDE, y = (py + 0.5f) * 304 / ART_SIDE;
    lv_color_t c = over_circle(lv_color_hex(track->cover.bg), &track->cover.sun, x, y);
    if (y > track->cover.band.y) {
        c = lv_color_hex(track->cover.band.color);
    }
    return over_circle(c, &track->cover.dot, x, y);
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

static void send_art(void)
{
    static uint16_t pixels[ART_SIDE * ART_SIDE];
    if (!art_path || !png_pixels(art_path, ART_SIDE, pixels)) {
        draw_cover(track, pixels);
    }
    send_image("spotify.art", NULL, pixels, ART_SIDE, false);
}

// The cover, as the helper's backdrop would show it
static const char *artwork(void)
{
    static char of_track[512];
    if (!track) {
        return NULL;
    }
    snprintf(of_track, sizeof(of_track), BACKDROPS_DIR "/%d.png", track_index());
    return backdrop_path ? backdrop_path : of_track;
}

// Whether the track is in Liked Songs, if this player has a heart
static void send_liked_to(const char *widget, const cJSON *settings)
{
    cJSON *msg = new_message("spotify.liked", widget);
    bool show = cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(settings, "show_like"));
    if (track && !no_account && show) {
        cJSON_AddBoolToObject(msg, "liked", liked[track_index()]);
    }
    deliver(msg);
}

// Whether this player's art can be tapped and swiped
static void send_art_controls_to(const char *widget, const cJSON *settings)
{
    cJSON *msg = new_message("spotify.art_controls", widget);
    cJSON *on = cJSON_GetObjectItemCaseSensitive(settings, "art_controls");
    cJSON_AddBoolToObject(msg, "on", cJSON_IsTrue(on));
    deliver(msg);
}

// The track and playback state, what's set for each player, then the images if the track changed
static void send_state(void)
{
    cJSON *msg = new_message("spotify.state", NULL);
    cJSON_AddBoolToObject(msg, "active", track != NULL);
    if (!track) {
        cJSON_AddBoolToObject(msg, "opening", opening);
        cJSON_AddBoolToObject(msg, "denied", no_access);
    } else {
        cJSON_AddBoolToObject(msg, "playing", playing);
        cJSON_AddStringToObject(msg, "title", track->title);
        cJSON_AddStringToObject(msg, "artist", track->artist);
        cJSON_AddNumberToObject(msg, "duration_ms", track->duration_ms);
        cJSON_AddNumberToObject(msg, "position_ms", position());
    }
    deliver(msg);
    for_each_widget("player", send_liked_to);
    for_each_widget("player", send_art_controls_to);
    if (track != sent_art) {
        sent_art = track;
        send_art();
    }
}

static void send_all(void)
{
    sent_art = NULL;
    send_state();
}

// Once Spotify is open, it goes on with the last song
static void finish_opening(void)
{
    if (opening && now_ms() - opening_start >= OPEN_MS) {
        opening = false;
        track = &tracks[0];
        playing = true;
        pos_base = POSITION_MS;
        pos_start = now_ms();
        changed = true;
    }
}

static void change_track(int direction)
{
    track = &tracks[(track_index() + direction + TRACK_COUNT) % TRACK_COUNT];
}

// A track that reaches its end is followed by the next one
static void end_track(void)
{
    if (track && playing && position() >= track->duration_ms) {
        change_track(+1);
        pos_base = 0;
        pos_start = now_ms();
        changed = true;
    }
}

static void tick(bool beat)
{
    end_track();
    finish_opening();
    if (changed || beat) {
        changed = false;
        send_state();
    }
}

static void on_action(const char *action, const cJSON *msg)
{
    if (strcmp(action, "spotify.like") == 0) {
        if (track && !no_account) {
            liked[track_index()] = cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(msg, "liked"));
            changed = true;
        }
        return;
    }
    if (!track) { // all the UI can do then is play_pause, and a second one calls it off
        opening = !opening;
        opening_start = now_ms();
        changed = true;
        return;
    }

    pos_base = position();
    pos_start = now_ms();
    if (strcmp(action, "spotify.play_pause") == 0) {
        playing = !playing;
    } else if (strcmp(action, "spotify.seek") == 0) {
        pos_base =
            (uint32_t)cJSON_GetNumberValue(cJSON_GetObjectItemCaseSensitive(msg, "position_ms"));
    } else if (strcmp(action, "spotify.next") == 0) {
        change_track(+1);
        pos_base = 0;
    } else if (strcmp(action, "spotify.prev") == 0) {
        if (pos_base <= RESTART_AFTER_MS) {
            change_track(-1);
        }
        pos_base = 0;
    }
    changed = true;
}

const fake_t fake_player = {
    .name = "spotify",
    .widgets = (const char *const[]){ "player", NULL },
    .settings = "{\"show_like\": true, \"art_controls\": true}", // everything that it has
    .scenes =
        (const fake_scene_t[]){
            { "paused", start_paused },
            { "long", start_long },
            { "idle", start_idle },
            { "no_access", start_without_access },
            { "ending", start_ending },
            { "liked", start_liked },
            { "no_account", start_without_account },
            // The helper isn't running in these, and a track that ends would send something
            { "waiting", start_idle },
            { "fonts", start_idle },
            { 0 },
        },
    .set_option = set_option,
    .send = send_all,
    .tick = tick,
    .on_action = on_action,
    .artwork = artwork,
};
