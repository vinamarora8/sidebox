// Now Playing (Spotify): album art, track info, progress and playback controls.
//
// Topics: spotify.state, spotify.art, spotify.backdrop.
// Actions: spotify.play_pause / next / prev.
// See docs/protocol.md.
//
// Model: LVGL subjects (observable values) for everything on screen. Messages only update the
// model; widgets are bound to it and follow along. The exception is a new track: the message that
// brings it also starts its animations (see "Motion").

#include <stdio.h>
#include <string.h>

#include "theme.h"
#include "views.h"

// Numbers from design/style.css ("Layout" and "Look") and design/app.js
#define ART_SIDE      280 // px; the helper sends art at this size
#define BACKDROP_SIDE 720 // px; the whole screen, also sent at this size
#define TRACK_W       260 // px; the title and artist column
#define TITLE_LINES   3   // at most; a longer title ends in "..."
#define TICK_MS       250 // how often the seek bar is refreshed
#define SWIPE_PX      30  // a sideways drag on the art longer than this is a skip, not a tap
// After a play/pause tap, keep showing our guess for this long: a spotify.state already on its
// way from before the tap would otherwise flip the icon back for a moment.
#define GUESS_MS 1000
// A track change this soon after a skip on the board is that skip, so it slides in from that side.
// Spotify can take a moment to start the new track.
#define SKIP_MS 2000

/* --- Motion ------------------------------------------------------------------------------ */

// Numbers from "Motion" in design/style.css. What changes with play/pause is animated by the
// styles further down instead.
#define SLIDE_PX 44
#define NUDGE_PX 9

static lv_obj_t *art_image;
static lv_obj_t *track_text; // title and artist
static lv_obj_t *prev_icon, *next_icon;

static void slide_cb(void *obj, int32_t x)
{
    lv_obj_set_style_translate_x(obj, x, 0);
    lv_obj_set_style_opa(obj, LV_OPA_COVER - LV_ABS(x) * LV_OPA_COVER / SLIDE_PX, 0);
}

// A new track comes in from the right (`direction` +1, next) or the left (-1, previous)
static void slide_track_in(int32_t direction)
{
    theme_animate(track_text, slide_cb, direction * SLIDE_PX, 0, 300, theme_path_out);
}

static void fade_cb(void *image, int32_t opa)
{
    lv_obj_set_style_image_opa(image, (lv_opa_t)opa, 0);
}

static void fade_art_in(void)
{
    theme_animate(art_image, fade_cb, LV_OPA_TRANSP, LV_OPA_COVER, 180, theme_path_ease);
}

static void nudge_cb(void *icon, int32_t x)
{
    lv_obj_set_style_translate_x(icon, x, 0);
}

// The icon jumps the way it points and comes back. In CSS a curve runs between two keyframes, so
// this one runs twice: 0 to 40% of 300ms, then the rest.
static void nudge(int32_t direction)
{
    lv_anim_t a;
    lv_anim_init(&a);
    lv_anim_set_var(&a, direction > 0 ? next_icon : prev_icon);
    lv_anim_set_exec_cb(&a, nudge_cb);
    lv_anim_set_values(&a, 0, direction * NUDGE_PX);
    lv_anim_set_duration(&a, 120);
    lv_anim_set_reverse_duration(&a, 180);
    lv_anim_set_bezier3_param(&a, LV_BEZIER_VAL_FLOAT(0.3f), LV_BEZIER_VAL_FLOAT(1.5f),
                              LV_BEZIER_VAL_FLOAT(0.5f), LV_BEZIER_VAL_FLOAT(1));
    lv_anim_set_path_cb(&a, lv_anim_path_custom_bezier3);
    lv_anim_start(&a);
}

/* --- Model ------------------------------------------------------------------------------- */

#define TEXT_LEN 256

static lv_subject_t *s_active;   // bool: Spotify has something loaded
static lv_subject_t *s_playing;  // bool
static lv_subject_t *s_progress; // 0..1000
static lv_subject_t *s_title, *s_artist, *s_pos_text, *s_dur_text;

// Playback position, interpolated between messages
static uint32_t pos_ms, dur_ms, pos_tick;
static uint32_t guess_tick; // when play/pause was last tapped
static bool guessed;        // play/pause was tapped at all (guess_tick is valid)

static int32_t skip_direction = 1; // the last skip on the board: +1 next, -1 previous
static uint32_t skip_tick;         // when that was

// An image from the Mac, copied out of its message. Two descriptors alternate, so the subject
// always gets a new pointer and the image widget reloads.
typedef struct {
    lv_subject_t *subject; // const lv_image_dsc_t *, NULL until the first one arrives
    uint8_t *buf;
    lv_image_dsc_t dsc[2];
    int idx;
} mac_image_t;

static mac_image_t art, backdrop;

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
    art.subject = lv_subject_create(LV_SUBJECT_TYPE_POINTER);
    backdrop.subject = lv_subject_create(LV_SUBJECT_TYPE_POINTER);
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

// Changes on the Mac and tracks ending on their own count as next
static int32_t track_change_direction(void)
{
    return lv_tick_elaps(skip_tick) < SKIP_MS ? skip_direction : 1;
}

// Returns whether the text is a new one
static bool set_text(lv_subject_t *subject, const char *text)
{
    lv_subject_set_string(subject, text);
    return strcmp(lv_subject_get_string(subject), lv_subject_get_previous_string(subject)) != 0;
}

static void on_state(const cJSON *msg)
{
    bool was_active = lv_subject_get_int(s_active);
    bool active = ui_json_bool(msg, "active", false);
    lv_subject_set_int(s_active, active);
    if (!active) {
        return;
    }

    bool new_title = set_text(s_title, ui_json_str(msg, "title", ""));
    bool new_artist = set_text(s_artist, ui_json_str(msg, "artist", ""));
    if (was_active && (new_title || new_artist)) {
        slide_track_in(track_change_direction());
    }
    if (!guessing()) {
        lv_subject_set_int(s_playing, ui_json_bool(msg, "playing", false));
    }

    pos_ms = ui_json_int(msg, "position_ms", 0);
    dur_ms = ui_json_int(msg, "duration_ms", 0);
    pos_tick = lv_tick_get();
    set_time_text(s_dur_text, dur_ms);
    refresh_progress();
}

// Returns whether it's a new image
static bool on_image(mac_image_t *image, int32_t side, const cJSON *header, const uint8_t *data,
                     size_t len)
{
    int32_t w = ui_json_int(header, "w", 0);
    int32_t h = ui_json_int(header, "h", 0);
    const size_t want_len = (size_t)side * side * 2;
    if (strcmp(ui_json_str(header, "format", ""), "rgb565") != 0 || w != side || h != side ||
        len != want_len) {
        LV_LOG_WARN("ignoring bad %s (%dx%d, %u bytes)", ui_json_str(header, "topic", ""), (int)w,
                    (int)h, (unsigned)len);
        return false;
    }
    const uint8_t *shown = image->dsc[image->idx].data;
    if (shown && memcmp(shown, data, len) == 0) {
        return false; // the helper resends it when it reconnects
    }
    if (!image->buf) {
        image->buf = lv_malloc(len); // lands in PSRAM on the board
        if (!image->buf) {
            return false;
        }
    }
    memcpy(image->buf, data, len);

    image->idx ^= 1;
    lv_image_dsc_t *dsc = &image->dsc[image->idx];
    *dsc = (lv_image_dsc_t){ .data_size = (uint32_t)len, .data = image->buf };
    dsc->header.magic = LV_IMAGE_HEADER_MAGIC;
    dsc->header.cf = LV_COLOR_FORMAT_RGB565;
    dsc->header.w = w;
    dsc->header.h = h;
    dsc->header.stride = w * 2;
    lv_subject_set_pointer(image->subject, dsc);
    return true;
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
        if (on_image(&art, ART_SIDE, header, data, len)) {
            fade_art_in();
        }
    } else if (strcmp(topic, "spotify.backdrop") == 0) {
        on_image(&backdrop, BACKDROP_SIDE, header, data, len);
    }
}

/* --- Styles ------------------------------------------------------------------------------ */

#define STATE_PAUSED LV_STATE_USER_1 // on everything that looks different while paused

static lv_style_t st_art, st_art_image, st_art_paused, st_title, st_artist;
static lv_style_t st_seek, st_seek_fill;
static lv_style_t st_skip_pressed, st_play;
// A style holds one transition, and the icons pop and fade at different speeds
static lv_style_t st_icon_pop, st_icon_fade, st_icon_shown, st_icon_hidden;
static lv_style_t st_idle_icon;

// The play/pause button shows one icon at a time, and the other waits small and invisible
static void play_icon_styles_init(void)
{
    static const lv_style_prop_t scale[] = { LV_STYLE_TRANSFORM_SCALE_X, LV_STYLE_TRANSFORM_SCALE_Y,
                                             0 };
    static const lv_style_prop_t opacity[] = { LV_STYLE_OPA, 0 };
    static lv_style_transition_dsc_t pop, fade;
    lv_style_transition_dsc_init(&pop, scale, theme_path_spring_soft, 280, 0, NULL);
    lv_style_transition_dsc_init(&fade, opacity, theme_path_ease, 140, 0, NULL);

    lv_style_init(&st_icon_pop);
    lv_style_set_transform_pivot_x(&st_icon_pop, LV_PCT(50));
    lv_style_set_transform_pivot_y(&st_icon_pop, LV_PCT(50));
    lv_style_set_transition(&st_icon_pop, &pop);

    lv_style_init(&st_icon_fade);
    lv_style_set_transition(&st_icon_fade, &fade);

    lv_style_init(&st_icon_shown);
    lv_style_set_opa(&st_icon_shown, LV_OPA_COVER);
    lv_style_set_transform_scale(&st_icon_shown, LV_SCALE_NONE);

    lv_style_init(&st_icon_hidden);
    lv_style_set_opa(&st_icon_hidden, LV_OPA_TRANSP);
    lv_style_set_transform_scale(&st_icon_hidden, LV_SCALE_NONE * 6 / 10);
}

static void styles_init(void)
{
    lv_style_init(&st_art);
    lv_style_set_radius(&st_art, 22);
    lv_style_set_clip_corner(&st_art, true);
    lv_style_set_bg_color(&st_art, lv_color_white()); // the empty box, until there is art
    lv_style_set_bg_opa(&st_art, THEME_OPA(0.08f));

    static const lv_style_prop_t dimming[] = { LV_STYLE_IMAGE_RECOLOR_OPA, 0 };
    static lv_style_transition_dsc_t dim;
    lv_style_transition_dsc_init(&dim, dimming, theme_path_ease, 200, 0, NULL);
    lv_style_init(&st_art_image);
    lv_style_set_image_recolor(&st_art_image, lv_color_black());
    lv_style_set_transition(&st_art_image, &dim);

    lv_style_init(&st_art_paused); // brightness(0.55)
    lv_style_set_image_recolor_opa(&st_art_paused, THEME_OPA(1 - 0.55f));

    // A line of text is as tall as its font in LVGL (40 and 24px), and as its line-height in the
    // design (43.2 and 31.2px). The spacing here makes up for that: the baselines match.
    lv_style_init(&st_title);
    lv_style_set_text_line_space(&st_title, 3);

    lv_style_init(&st_artist);
    lv_style_set_width(&st_artist, LV_PCT(100));
    lv_style_set_margin_top(&st_artist, 14);

    lv_style_init(&st_seek);
    lv_style_set_bg_color(&st_seek, lv_color_hex(THEME_GLASS));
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

static void update_paused(lv_obj_t *obj, bool playing)
{
    lv_obj_set_state(obj, STATE_PAUSED, !playing);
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

// `direction`: +1 next, -1 previous. "Previous" may only restart the track: then nothing slides,
// because the next spotify.state still has the same one.
static void skip(int32_t direction)
{
    skip_direction = direction;
    skip_tick = lv_tick_get();
    nudge(direction);
    ui_send_action(direction > 0 ? "spotify.next" : "spotify.prev", NULL);
}

static void prev_clicked_cb(lv_event_t *e)
{
    skip(-1);
}

static void next_clicked_cb(lv_event_t *e)
{
    skip(+1);
}

// Returns the icon
static lv_obj_t *skip_button(lv_obj_t *parent, const char *icon, lv_event_cb_t clicked_cb)
{
    lv_obj_t *btn = theme_button(parent, 80, icon);
    lv_obj_add_style(btn, &st_skip_pressed, LV_STATE_PRESSED);
    lv_obj_add_event_cb(btn, clicked_cb, LV_EVENT_CLICKED, NULL);
    return lv_obj_get_child(btn, 0);
}

static lv_obj_t *play_button_icon(lv_obj_t *btn, const char *symbol)
{
    lv_obj_t *icon = theme_label(btn, &st_icon_pop, symbol);
    lv_obj_add_style(icon, &st_icon_fade, 0);
    lv_obj_center(icon);
    lv_obj_bind_bool(icon, s_playing, update_paused);
    return icon;
}

static void play_button(lv_obj_t *parent)
{
    lv_obj_t *btn = theme_button(parent, 96, NULL);
    lv_obj_add_style(btn, &st_play, 0);
    lv_obj_add_event_cb(btn, play_pause_clicked_cb, LV_EVENT_CLICKED, NULL);

    lv_obj_t *pause = play_button_icon(btn, LV_SYMBOL_PAUSE);
    lv_obj_add_style(pause, &st_icon_shown, 0);
    lv_obj_add_style(pause, &st_icon_hidden, STATE_PAUSED);

    lv_obj_t *play = play_button_icon(btn, LV_SYMBOL_PLAY);
    lv_obj_set_x(play, 4); // a triangle's weight is on its left, so centered it looks off
    lv_obj_add_style(play, &st_icon_hidden, 0);
    lv_obj_add_style(play, &st_icon_shown, STATE_PAUSED);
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
        skip(+1);
    } else if (moved > SWIPE_PX) {
        skip(-1);
    } else if (theme_finger_on(e)) {
        play_pause();
    }
}

// The art again, blurred and darkened by the Mac, behind everything. It's a big image that every
// redraw starts from, so it never moves or fades: a new one just cuts in.
static void build_backdrop(lv_obj_t *parent)
{
    lv_image_bind_src(lv_image_create(parent), backdrop.subject);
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

    art_image = lv_image_create(box);
    lv_obj_add_style(art_image, &st_art_image, 0);
    lv_obj_add_style(art_image, &st_art_paused, STATE_PAUSED);
    lv_image_bind_src(art_image, art.subject);
    lv_obj_bind_bool(art_image, s_playing, update_paused);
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
    track_text = place(theme_cont(parent), 436, 220, TRACK_W, ART_SIDE);
    lv_obj_set_clickable(track_text, false); // from the left it slides in over the art's edge
    lv_obj_set_flex_flow(track_text, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(track_text, LV_FLEX_ALIGN_END, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
    lv_obj_set_style_pad_bottom(track_text, 2, 0); // the rest of the artist's line-height

    lv_obj_t *title = theme_label(track_text, &theme_text_40, "");
    lv_obj_add_style(title, &st_title, 0);
    lv_label_set_max_lines(title, TITLE_LINES);
    lv_label_set_long_mode(title, LV_LABEL_LONG_MODE_DOTS);
    lv_label_bind_text(title, s_title, NULL);
    lv_subject_add_observer_obj(s_title, balance_title_cb, title, NULL);

    lv_obj_t *artist = theme_label(track_text, &theme_text_24_dim, "");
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

    prev_icon = skip_button(row, LV_SYMBOL_PREV, prev_clicked_cb);
    play_button(row);
    next_icon = skip_button(row, LV_SYMBOL_NEXT, next_clicked_cb);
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
    build_backdrop(player); // first, so it's under the rest
    build_art(player);
    build_track(player);
    build_seek(player);
    build_transport(player);
}

static void create(lv_obj_t *root)
{
    model_init();
    styles_init();
    play_icon_styles_init();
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
