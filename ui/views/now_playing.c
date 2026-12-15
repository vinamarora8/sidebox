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

#define ART_SIDE 360 // px; the helper sends art at this size
#define TICK_MS  200 // progress bar interpolation rate
// After a play/pause tap, keep showing our guess for this long: a spotify.state already on its
// way from before the tap would otherwise flip the icon back for a moment.
#define GUESS_MS 1000

/* --- Model ------------------------------------------------------------------------------- */

#define TEXT_LEN 256

static lv_subject_t *s_active;   // bool: Spotify has something loaded
static lv_subject_t *s_playing;  // bool
static lv_subject_t *s_progress; // 0..1000
static lv_subject_t *s_bg;       // background color, tinted by the album art
static lv_subject_t *s_art;      // const lv_image_dsc_t *
static lv_subject_t *s_title, *s_artist, *s_album, *s_pos_text, *s_dur_text;

// Playback position, interpolated between messages
static uint32_t pos_ms, dur_ms, pos_tick;
static uint32_t guess_tick; // when play/pause was last tapped
static bool guessed;        // play/pause was tapped at all (guess_tick is valid)
static uint32_t art_tint = THEME_BG;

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
    s_bg = lv_subject_create(LV_SUBJECT_TYPE_COLOR);
    s_art = lv_subject_create(LV_SUBJECT_TYPE_POINTER);
    s_title = string_subject();
    s_artist = string_subject();
    s_album = string_subject();
    s_pos_text = string_subject();
    s_dur_text = string_subject();
    lv_subject_set_color(s_bg, lv_color_hex(THEME_BG));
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
    lv_subject_set_color(s_bg, lv_color_hex(active ? art_tint : THEME_BG));
    if (!active) {
        return;
    }

    // Subjects only notify on change, so resending the same title doesn't restart its marquee
    lv_subject_set_string(s_title, ui_json_str(msg, "title", ""));
    lv_subject_set_string(s_artist, ui_json_str(msg, "artist", ""));
    lv_subject_set_string(s_album, ui_json_str(msg, "album", ""));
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

    art_tint = ui_json_int(header, "tint", THEME_BG);
    if (lv_subject_get_int(s_active)) {
        lv_subject_set_color(s_bg, lv_color_hex(art_tint));
    }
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

static lv_style_t st_title, st_artist, st_album, st_time;
static lv_style_t st_art_card, st_placeholder, st_dimmed;
static lv_style_t st_bar_track, st_bar_fill;
static lv_style_t st_ctrl, st_ctrl_pressed, st_ctrl_main, st_ctrl_main_pressed;

// A centered line of track info, `margin` below the previous one
static void track_line_style(lv_style_t *st, int32_t margin, bool one_line, const lv_font_t *font)
{
    lv_style_init(st);
    lv_style_set_width(st, 640);
    lv_style_set_text_align(st, LV_TEXT_ALIGN_CENTER);
    lv_style_set_margin_top(st, margin);
    if (one_line) { // needed for "..." truncation
        lv_style_set_height(st, lv_font_get_line_height(font));
    }
}

static void round_button_style(lv_style_t *st, int32_t size, uint32_t bg, lv_opa_t bg_opa,
                               uint32_t icon)
{
    lv_style_init(st);
    lv_style_set_size(st, size, size);
    lv_style_set_radius(st, LV_RADIUS_CIRCLE);
    lv_style_set_bg_color(st, lv_color_hex(bg));
    lv_style_set_bg_opa(st, bg_opa);
    lv_style_set_text_font(st, THEME_FONT_L);
    lv_style_set_text_color(st, lv_color_hex(icon));
}

static void styles_init(void)
{
    track_line_style(&st_title, 20, false, THEME_FONT_L);
    track_line_style(&st_artist, 4, true, THEME_FONT_M);
    track_line_style(&st_album, 2, true, THEME_FONT_S);

    lv_style_init(&st_time);
    lv_style_set_width(&st_time, 64); // fixed, so the bar doesn't change length as time ticks

    lv_style_init(&st_art_card);
    lv_style_set_size(&st_art_card, ART_SIDE, ART_SIDE);
    lv_style_set_radius(&st_art_card, 16);
    lv_style_set_clip_corner(&st_art_card, true);
    lv_style_set_bg_color(&st_art_card, lv_color_hex(THEME_SURFACE));
    lv_style_set_bg_opa(&st_art_card, LV_OPA_COVER);

    lv_style_init(&st_placeholder);
    lv_style_set_text_font(&st_placeholder, THEME_FONT_XL);
    lv_style_set_text_color(&st_placeholder, lv_color_hex(THEME_ICON_DIM));

    lv_style_init(&st_dimmed); // album art while paused: tint, not transparency
    lv_style_set_image_recolor(&st_dimmed, lv_color_black());
    lv_style_set_image_recolor_opa(&st_dimmed, LV_OPA_40);

    lv_style_init(&st_bar_track);
    lv_style_set_bg_color(&st_bar_track, lv_color_white());
    lv_style_set_bg_opa(&st_bar_track, LV_OPA_20);
    lv_style_set_radius(&st_bar_track, 3);

    lv_style_init(&st_bar_fill);
    lv_style_set_bg_color(&st_bar_fill, lv_color_white());
    lv_style_set_bg_opa(&st_bar_fill, LV_OPA_COVER);
    lv_style_set_radius(&st_bar_fill, 3);

    // Playback controls: round icon buttons; play/pause is the big filled one
    round_button_style(&st_ctrl, 80, 0xffffff, LV_OPA_TRANSP, THEME_TEXT);
    lv_style_init(&st_ctrl_pressed);
    lv_style_set_bg_opa(&st_ctrl_pressed, LV_OPA_20);
    round_button_style(&st_ctrl_main, 96, 0xffffff, LV_OPA_COVER, THEME_BG);
    lv_style_init(&st_ctrl_main_pressed);
    lv_style_set_bg_color(&st_ctrl_main_pressed, lv_color_hex(THEME_TEXT_2));
}

/* --- Widgets ----------------------------------------------------------------------------- */

static void set_shown(lv_obj_t *obj, bool shown)
{
    lv_obj_set_hidden(obj, !shown);
}

static void set_play_icon(lv_obj_t *label, bool playing)
{
    lv_label_set_text(label, playing ? LV_SYMBOL_PAUSE : LV_SYMBOL_PLAY);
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

static lv_obj_t *control_button(lv_obj_t *parent, const char *icon, lv_style_t *style,
                                lv_style_t *pressed, lv_event_cb_t clicked_cb, const char *action)
{
    lv_obj_t *btn = lv_button_create(parent);
    lv_obj_remove_style_all(btn); // drop the theme's look, keep the button behavior
    lv_obj_add_style(btn, style, 0);
    lv_obj_add_style(btn, pressed, LV_STATE_PRESSED);
    lv_obj_add_event_cb(btn, clicked_cb, LV_EVENT_CLICKED, (void *)action);

    lv_obj_t *label = lv_label_create(btn);
    lv_label_set_text(label, icon);
    lv_obj_center(label);
    return btn;
}

// Album art: tap toggles play/pause, swipe left/right skips. LVGL can still send CLICKED at
// the end of a swipe, so remember whether this press turned into a gesture.
static void art_event_cb(lv_event_t *e)
{
    static bool swiped;
    switch (lv_event_get_code(e)) {
    case LV_EVENT_PRESSED:
        swiped = false;
        break;
    case LV_EVENT_GESTURE: {
        lv_dir_t dir = lv_indev_get_gesture_dir(lv_indev_active());
        if (dir == LV_DIR_LEFT || dir == LV_DIR_RIGHT) {
            swiped = true;
            ui_send_action(dir == LV_DIR_LEFT ? "spotify.next" : "spotify.prev", NULL);
        }
        break;
    }
    case LV_EVENT_CLICKED:
        if (!swiped) {
            play_pause();
        }
        break;
    default:
        break;
    }
}

static void build_art_card(lv_obj_t *parent)
{
    lv_obj_t *card = theme_cont(parent);
    lv_obj_add_style(card, &st_art_card, 0);
    lv_obj_set_gesture_bubble(card, false); // receive swipes here instead of the parents
    lv_obj_add_event_cb(card, art_event_cb, LV_EVENT_ALL, NULL);

    lv_obj_center(theme_label(card, &st_placeholder, LV_SYMBOL_AUDIO));

    lv_obj_t *art = lv_image_create(card);
    lv_obj_center(art);
    lv_image_bind_src(art, s_art);
    lv_obj_bind_style(art, &st_dimmed, 0, s_playing, 0);
}

static void build_track_info(lv_obj_t *parent)
{
    lv_obj_t *title = theme_label(parent, &theme_text_title, "");
    lv_obj_add_style(title, &st_title, 0);
    lv_label_set_long_mode(title, LV_LABEL_LONG_MODE_SCROLL_CIRCULAR);
    lv_label_bind_text(title, s_title, NULL);

    lv_obj_t *artist = theme_label(parent, &theme_text_subtitle, "");
    lv_obj_add_style(artist, &st_artist, 0);
    lv_label_set_long_mode(artist, LV_LABEL_LONG_MODE_DOTS);
    lv_label_bind_text(artist, s_artist, NULL);

    lv_obj_t *album = theme_label(parent, &theme_text_caption, "");
    lv_obj_add_style(album, &st_album, 0);
    lv_label_set_long_mode(album, LV_LABEL_LONG_MODE_DOTS);
    lv_label_bind_text(album, s_album, NULL);
}

// elapsed | bar | total
static void build_progress(lv_obj_t *parent)
{
    lv_obj_t *row = theme_cont(parent);
    lv_obj_set_size(row, 620, LV_SIZE_CONTENT);
    lv_obj_set_style_margin_top(row, 22, 0);
    lv_obj_set_flex_flow(row, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(row, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_column(row, 14, 0);

    lv_obj_t *pos = theme_label(row, &theme_text_caption, "");
    lv_obj_add_style(pos, &st_time, 0);
    lv_obj_set_style_text_align(pos, LV_TEXT_ALIGN_RIGHT, 0);
    lv_label_bind_text(pos, s_pos_text, NULL);

    lv_obj_t *bar = lv_bar_create(row);
    lv_obj_add_style(bar, &st_bar_track, LV_PART_MAIN);
    lv_obj_add_style(bar, &st_bar_fill, LV_PART_INDICATOR);
    lv_obj_set_height(bar, 6);
    lv_obj_set_flex_grow(bar, 1);
    lv_bar_set_range(bar, 0, 1000);
    lv_bar_bind_value(bar, s_progress);

    lv_obj_t *dur = theme_label(row, &theme_text_caption, "");
    lv_obj_add_style(dur, &st_time, 0);
    lv_label_bind_text(dur, s_dur_text, NULL);
}

// prev | play/pause | next
static void build_controls(lv_obj_t *parent)
{
    lv_obj_t *row = theme_cont(parent);
    lv_obj_set_size(row, LV_SIZE_CONTENT, LV_SIZE_CONTENT);
    lv_obj_set_style_margin_top(row, 18, 0);
    lv_obj_set_flex_flow(row, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(row, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_column(row, 48, 0);

    control_button(row, LV_SYMBOL_PREV, &st_ctrl, &st_ctrl_pressed, skip_clicked_cb,
                   "spotify.prev");
    lv_obj_t *play = control_button(row, LV_SYMBOL_PLAY, &st_ctrl_main, &st_ctrl_main_pressed,
                                    play_pause_clicked_cb, NULL);
    lv_obj_bind_bool(lv_obj_get_child(play, 0), s_playing, set_play_icon);
    control_button(row, LV_SYMBOL_NEXT, &st_ctrl, &st_ctrl_pressed, skip_clicked_cb,
                   "spotify.next");
}

static void create(lv_obj_t *root)
{
    model_init();
    styles_init();

    theme_set_background(root, THEME_BG);
    lv_obj_bind_style_prop(root, LV_STYLE_BG_COLOR, 0, s_bg);

    lv_obj_t *empty = theme_column(root, LV_FLEX_ALIGN_CENTER);
    lv_obj_bind_bool(empty, s_active, lv_obj_set_hidden);
    theme_label(empty, &st_placeholder, LV_SYMBOL_AUDIO);
    lv_obj_t *msg = theme_label(empty, &theme_text_heading, "Nothing playing in Spotify");
    lv_obj_set_style_margin_top(msg, 24, 0);

    lv_obj_t *player = theme_column(root, LV_FLEX_ALIGN_START);
    lv_obj_set_style_pad_top(player, 36, 0);
    lv_obj_bind_bool(player, s_active, set_shown);
    build_art_card(player);
    build_track_info(player);
    build_progress(player);
    build_controls(player);

    lv_timer_create(progress_tick_cb, TICK_MS, NULL);
}

const ui_view_t now_playing_view = {
    .name = "now_playing",
    .create = create,
    .on_message = on_message,
    .on_blob = on_blob,
};
