// Now Playing (Spotify): album art, track info, progress and playback controls.
//
// Topics: spotify.state, spotify.art. Actions: spotify.play_pause / next / prev.
// See docs/protocol.md.
//
// Model: LVGL subjects (observable values) for everything on screen. Messages only update the
// model; widgets are bound to it and follow along.

#include <stdio.h>
#include <string.h>

#include "theme.h"
#include "views.h"

// Numbers from design/style.css ("Layout" and "Look") and design/app.js
#define ART_SIDE    280 // px; the helper sends art at this size
#define TRACK_W     260 // px; the title and artist column
#define TITLE_LINES 3   // at most; a longer title ends in "..."
#define TICK_MS     250 // how often the seek bar is refreshed
#define SWIPE_PX    30  // a sideways drag on the art longer than this is a skip, not a tap
// After a play/pause tap, keep showing our guess for this long: a spotify.state already on its
// way from before the tap would otherwise flip the icon back for a moment.
#define GUESS_MS 1000

/* --- Model ------------------------------------------------------------------------------- */

#define TEXT_LEN 256

static lv_subject_t *s_active;   // bool: Spotify has something loaded
static lv_subject_t *s_playing;  // bool
static lv_subject_t *s_progress; // 0..1000
static lv_subject_t *s_art;      // const lv_image_dsc_t *
static lv_subject_t *s_title, *s_artist, *s_pos_text, *s_dur_text;

// Playback position, interpolated between messages
static uint32_t pos_ms, dur_ms, pos_tick;
static uint32_t guess_tick; // when play/pause was last tapped
static bool guessed;        // play/pause was tapped at all (guess_tick is valid)

// Album art is copied out of the message. Two descriptors alternate, so the subject always gets
// a new pointer and the image widget reloads.
static uint8_t *art_buf;
static size_t art_buf_len;
static lv_image_dsc_t art_dsc[2];
static int art_idx;

static lv_subject_t *string_subject(void)
{
    lv_subject_t *s = lv_subject_create(LV_SUBJECT_TYPE_STRING);
    lv_subject_set_string_buffer_static(s, lv_malloc(TEXT_LEN), lv_malloc(TEXT_LEN), TEXT_LEN);
    return s;
}

static void model_init(void)
{
    s_active = lv_subject_create(LV_SUBJECT_TYPE_INT);
    s_playing = lv_subject_create(LV_SUBJECT_TYPE_INT);
    s_progress = lv_subject_create(LV_SUBJECT_TYPE_INT);
    s_art = lv_subject_create(LV_SUBJECT_TYPE_POINTER);
    s_title = string_subject();
    s_artist = string_subject();
    s_pos_text = string_subject();
    s_dur_text = string_subject();
}

static void set_time_text(lv_subject_t *subject, uint32_t ms)
{
    char buf[16];
    uint32_t s = ms / 1000;
    snprintf(buf, sizeof(buf), "%u:%02u", (unsigned)(s / 60), (unsigned)(s % 60));
    lv_subject_set_string(subject, buf); // only notifies when the text changes
}

static void refresh_progress(void)
{
    uint32_t pos = pos_ms + (lv_subject_get_int(s_playing) ? lv_tick_elaps(pos_tick) : 0);
    if (dur_ms > 0 && pos > dur_ms) {
        pos = dur_ms;
    }
    lv_subject_set_int(s_progress, dur_ms ? (int32_t)((uint64_t)pos * 1000 / dur_ms) : 0);
    set_time_text(s_pos_text, pos);
}

static void progress_tick_cb(lv_timer_t *t)
{
    if (lv_subject_get_int(s_active)) {
        refresh_progress();
    }
}

// Flip play/pause on tap instead of waiting ~300ms for the helper to report it. Its next
// spotify.state confirms the guess, or corrects it once GUESS_MS has passed.
static void guess_play_pause(void)
{
    if (lv_subject_get_int(s_playing)) {
        pos_ms += lv_tick_elaps(pos_tick); // freeze the bar where it is
    }
    pos_tick = lv_tick_get();
    lv_subject_set_int(s_playing, !lv_subject_get_int(s_playing));
    guess_tick = lv_tick_get();
    guessed = true;
}

static bool guessing(void)
{
    return guessed && lv_tick_elaps(guess_tick) < GUESS_MS;
}

static void on_state(const cJSON *msg)
{
    bool active = ui_json_bool(msg, "active", false);
    lv_subject_set_int(s_active, active);
    if (!active) {
        return;
    }

    lv_subject_set_string(s_title, ui_json_str(msg, "title", ""));
    lv_subject_set_string(s_artist, ui_json_str(msg, "artist", ""));
    if (!guessing()) {
        lv_subject_set_int(s_playing, ui_json_bool(msg, "playing", false));
    }

    pos_ms = ui_json_int(msg, "position_ms", 0);
    dur_ms = ui_json_int(msg, "duration_ms", 0);
    pos_tick = lv_tick_get();
    set_time_text(s_dur_text, dur_ms);
    refresh_progress();
}

static void on_art(const cJSON *header, const uint8_t *data, size_t len)
{
    int32_t w = ui_json_int(header, "w", 0);
    int32_t h = ui_json_int(header, "h", 0);
    if (strcmp(ui_json_str(header, "format", ""), "rgb565") != 0 || w <= 0 || h <= 0 ||
        w > ART_SIDE || h > ART_SIDE || len != (size_t)w * h * 2) {
        LV_LOG_WARN("ignoring bad spotify.art (%dx%d, %u bytes)", (int)w, (int)h, (unsigned)len);
        return;
    }
    if (art_buf_len < len) {
        lv_free(art_buf);
        art_buf = lv_malloc(len); // lands in PSRAM on the board
        art_buf_len = art_buf ? len : 0;
        if (!art_buf) {
            return;
        }
    }
    memcpy(art_buf, data, len);

    art_idx ^= 1;
    lv_image_dsc_t *dsc = &art_dsc[art_idx];
    *dsc = (lv_image_dsc_t){ .data_size = (uint32_t)len, .data = art_buf };
    dsc->header.magic = LV_IMAGE_HEADER_MAGIC;
    dsc->header.cf = LV_COLOR_FORMAT_RGB565;
    dsc->header.w = w;
    dsc->header.h = h;
    dsc->header.stride = w * 2;
    lv_subject_set_pointer(s_art, dsc);
}

static void on_message(const char *topic, const cJSON *msg)
{
    if (strcmp(topic, "spotify.state") == 0) {
        on_state(msg);
    }
}

static void on_blob(const char *topic, const cJSON *header, const uint8_t *data, size_t len)
{
    if (strcmp(topic, "spotify.art") == 0) {
        on_art(header, data, len);
    }
}

/* --- Styles ------------------------------------------------------------------------------ */

static lv_style_t st_art, st_art_paused, st_title, st_artist;
static lv_style_t st_seek, st_seek_fill;
static lv_style_t st_skip_pressed, st_play;
static lv_style_t st_idle_icon;

static void styles_init(void)
{
    lv_style_init(&st_art);
    lv_style_set_radius(&st_art, 22);
    lv_style_set_clip_corner(&st_art, true);
    lv_style_set_bg_color(&st_art, lv_color_white()); // the empty box, until there is art
    lv_style_set_bg_opa(&st_art, THEME_OPA(0.08f));

    lv_style_init(&st_art_paused); // brightness(0.55)
    lv_style_set_image_recolor(&st_art_paused, lv_color_black());
    lv_style_set_image_recolor_opa(&st_art_paused, THEME_OPA(1 - 0.55f));

    // A line of text is as tall as its font in LVGL (40 and 24px), and as its line-height in the
    // design (43.2 and 31.2px). The spacing here makes up for that: the baselines match.
    lv_style_init(&st_title);
    lv_style_set_text_line_space(&st_title, 3);

    lv_style_init(&st_artist);
    lv_style_set_width(&st_artist, LV_PCT(100));
    lv_style_set_margin_top(&st_artist, 14);

    lv_style_init(&st_seek);
    lv_style_set_bg_color(&st_seek, lv_color_white());
    lv_style_set_bg_opa(&st_seek, THEME_OPA_TRACK);
    lv_style_set_radius(&st_seek, 3);

    lv_style_init(&st_seek_fill);
    lv_style_set_bg_color(&st_seek_fill, lv_color_hex(THEME_TEXT));
    lv_style_set_bg_opa(&st_seek_fill, LV_OPA_COVER);
    lv_style_set_radius(&st_seek_fill, 3);

    lv_style_init(&st_skip_pressed);
    lv_style_set_bg_opa(&st_skip_pressed, THEME_OPA(0.14f));

    lv_style_init(&st_play); // the big filled one
    lv_style_set_bg_opa(&st_play, LV_OPA_COVER);
    lv_style_set_text_color(&st_play, lv_color_hex(THEME_ON_WHITE));

    lv_style_init(&st_idle_icon);
    lv_style_set_text_font(&st_idle_icon, THEME_FONT_XL);
    lv_style_set_text_color(&st_idle_icon, lv_color_hex(THEME_ICON_DIM));
}

/* --- Widgets ----------------------------------------------------------------------------- */

static void set_shown(lv_obj_t *obj, bool shown)
{
    lv_obj_set_hidden(obj, !shown);
}

static void set_play_icon(lv_obj_t *label, bool playing)
{
    lv_label_set_text(label, playing ? LV_SYMBOL_PAUSE : LV_SYMBOL_PLAY);
    // A triangle's weight is on its left, so it looks off when its box is centered
    lv_obj_set_style_translate_x(label, playing ? 0 : 4, 0);
}

static void play_pause(void)
{
    guess_play_pause();
    ui_send_action("spotify.play_pause", NULL);
}

static void play_pause_clicked_cb(lv_event_t *e)
{
    play_pause();
}

static void skip_clicked_cb(lv_event_t *e)
{
    ui_send_action(lv_event_get_user_data(e), NULL);
}

static void skip_button(lv_obj_t *parent, const char *icon, const char *action)
{
    lv_obj_t *btn = theme_button(parent, 80, icon);
    lv_obj_add_style(btn, &st_skip_pressed, LV_STATE_PRESSED);
    lv_obj_add_event_cb(btn, skip_clicked_cb, LV_EVENT_CLICKED, (void *)action);
}

static void play_button(lv_obj_t *parent)
{
    lv_obj_t *btn = theme_button(parent, 96, LV_SYMBOL_PLAY);
    lv_obj_add_style(btn, &st_play, 0);
    lv_obj_add_event_cb(btn, play_pause_clicked_cb, LV_EVENT_CLICKED, NULL);
    lv_obj_bind_bool(lv_obj_get_child(btn, 0), s_playing, set_play_icon);
}

// The art is one big button: tap to play or pause, swipe sideways to skip. LVGL's own gestures
// go by speed, so this compares where the finger landed and where it let go instead. A swipe may
// end off the art, a tap may not.
static void art_touch_cb(lv_event_t *e)
{
    static int32_t press_x;
    lv_point_t finger;
    lv_indev_get_point(lv_event_get_indev(e), &finger);
    if (lv_event_get_code(e) == LV_EVENT_PRESSED) {
        press_x = finger.x;
        return;
    }
    int32_t moved = finger.x - press_x;
    if (moved < -SWIPE_PX) {
        ui_send_action("spotify.next", NULL);
    } else if (moved > SWIPE_PX) {
        ui_send_action("spotify.prev", NULL);
    } else if (theme_finger_on(e)) {
        play_pause();
    }
}

static lv_obj_t *place(lv_obj_t *obj, int32_t x, int32_t y, int32_t w, int32_t h)
{
    lv_obj_set_pos(obj, x, y);
    lv_obj_set_size(obj, w, h);
    return obj;
}

static void build_art(lv_obj_t *parent)
{
    lv_obj_t *box = place(theme_cont(parent), 128, 220, ART_SIDE, ART_SIDE);
    lv_obj_add_style(box, &st_art, 0);
    lv_obj_add_event_cb(box, art_touch_cb, LV_EVENT_PRESSED, NULL);
    lv_obj_add_event_cb(box, art_touch_cb, LV_EVENT_RELEASED, NULL);

    lv_obj_t *art = lv_image_create(box);
    lv_image_bind_src(art, s_art);
    lv_obj_bind_style(art, &st_art_paused, 0, s_playing, 0);
}

static lv_point_t title_size(lv_obj_t *title, const char *text, int32_t max_width)
{
    lv_point_t size;
    lv_text_get_size(&size, text, lv_obj_get_style_text_font(title, 0),
                     lv_obj_get_style_text_letter_space(title, 0),
                     lv_obj_get_style_text_line_space(title, 0), max_width, LV_TEXT_FLAG_NONE);
    return size;
}

static int32_t widest_word(lv_obj_t *title, const char *text)
{
    char words[TEXT_LEN]; // one per line
    lv_strlcpy(words, text, sizeof(words));
    for (char *c = words; *c; c++) {
        if (*c == ' ') {
            *c = '\n';
        }
    }
    return title_size(title, words, LV_COORD_MAX).x;
}

// `text-wrap: balance`: make the title as narrow as it can be without needing another line or
// breaking a word, so its lines come out about equally long. Like in a browser, a title that gets
// cut off isn't balanced.
static void balance_title_cb(lv_observer_t *observer, lv_subject_t *subject)
{
    lv_obj_t *title = lv_observer_get_target_obj(observer);
    const char *text = lv_subject_get_string(subject);
    int32_t width = TRACK_W;
    const int32_t height = title_size(title, text, width).y;
    const int32_t line = lv_font_get_line_height(THEME_FONT_40);
    if (height < line * (TITLE_LINES + 1)) {
        int32_t low = widest_word(title, text);
        while (low < width) { // binary search
            int32_t mid = (low + width) / 2;
            if (title_size(title, text, mid).y > height) {
                low = mid + 1;
            } else {
                width = mid;
            }
        }
    }
    lv_obj_set_width(title, width);
}

// Title and artist, resting on the art's bottom edge
static void build_track(lv_obj_t *parent)
{
    lv_obj_t *track = place(theme_cont(parent), 436, 220, TRACK_W, ART_SIDE);
    lv_obj_set_flex_flow(track, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(track, LV_FLEX_ALIGN_END, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
    lv_obj_set_style_pad_bottom(track, 2, 0); // the rest of the artist's line-height

    lv_obj_t *title = theme_label(track, &theme_text_40, "");
    lv_obj_add_style(title, &st_title, 0);
    lv_label_set_max_lines(title, TITLE_LINES);
    lv_label_set_long_mode(title, LV_LABEL_LONG_MODE_DOTS);
    lv_label_bind_text(title, s_title, NULL);
    lv_subject_add_observer_obj(s_title, balance_title_cb, title, NULL);

    lv_obj_t *artist = theme_label(track, &theme_text_24_dim, "");
    lv_obj_add_style(artist, &st_artist, 0);
    lv_label_set_max_lines(artist, 1);
    lv_label_set_long_mode(artist, LV_LABEL_LONG_MODE_DOTS);
    lv_label_bind_text(artist, s_artist, NULL);
}

// The bar, with the elapsed and total time under its ends
static void build_seek(lv_obj_t *parent)
{
    lv_obj_t *bar = place(lv_bar_create(parent), 128, 528, 568, 6);
    lv_obj_add_style(bar, &st_seek, LV_PART_MAIN);
    lv_obj_add_style(bar, &st_seek_fill, LV_PART_INDICATOR);
    lv_bar_set_range(bar, 0, 1000);
    lv_bar_bind_value(bar, s_progress);

    const int32_t y = 550; // 544 in the design, where the line is taller than the font
    lv_obj_t *pos = theme_label(parent, &theme_text_20_dim, "");
    lv_obj_set_pos(pos, 128, y);
    lv_label_bind_text(pos, s_pos_text, NULL);

    lv_obj_t *dur = theme_label(parent, &theme_text_20_dim, "");
    lv_obj_align(dur, LV_ALIGN_TOP_RIGHT, -THEME_MARGIN, y);
    lv_label_bind_text(dur, s_dur_text, NULL);
}

// prev | play/pause | next
static void build_transport(lv_obj_t *parent)
{
    lv_obj_t *row = place(theme_cont(parent), 128, 576, 568, 144);
    lv_obj_set_flex_flow(row, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(row, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_column(row, 48, 0);

    skip_button(row, LV_SYMBOL_PREV, "spotify.prev");
    play_button(row);
    skip_button(row, LV_SYMBOL_NEXT, "spotify.next");
}

static void build_idle(lv_obj_t *root)
{
    lv_obj_t *idle = theme_column(root, LV_FLEX_ALIGN_CENTER);
    lv_obj_bind_bool(idle, s_active, lv_obj_set_hidden);
    theme_label(idle, &st_idle_icon, LV_SYMBOL_AUDIO);
    lv_obj_t *msg = theme_label(idle, &theme_text_24_dim, "Nothing playing in Spotify");
    lv_obj_set_style_margin_top(msg, 24, 0);
}

static void build_player(lv_obj_t *root)
{
    lv_obj_t *player = place(theme_cont(root), 0, 0, LV_PCT(100), LV_PCT(100));
    lv_obj_bind_bool(player, s_active, set_shown);
    build_art(player);
    build_track(player);
    build_seek(player);
    build_transport(player);
}

static void create(lv_obj_t *root)
{
    model_init();
    styles_init();
    build_idle(root);
    build_player(root);
    lv_timer_create(progress_tick_cb, TICK_MS, NULL);
}

const ui_view_t now_playing_view = {
    .name = "now_playing",
    .create = create,
    .on_message = on_message,
    .on_blob = on_blob,
};
