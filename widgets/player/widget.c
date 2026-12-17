// Player (Spotify): album art, track info, progress and playback controls.
//
// Topics: spotify.state, spotify.art.
// Actions: spotify.play_pause / next / prev / seek.
// See README.md.
//
// Model: LVGL subjects (observable values) for everything on screen. Messages only update the
// model; objects are bound to it and follow along. The exception is a new track: the message that
// brings it also starts its animations (see "Motion").

#include <stdio.h>
#include <string.h>

#include "mac_image.h"
#include "theme.h"
#include "widget.h"

#define ICON_PREV  THEME_ICON(36, "\uF048")
#define ICON_PLAY  THEME_ICON(36, "\uF04B")
#define ICON_PAUSE THEME_ICON(36, "\uF04C")
#define ICON_NEXT  THEME_ICON(36, "\uF051")
#define ICON_NOTE  THEME_ICON(72, "\uF001") // where the art goes

// Numbers from design.css ("Layout" and "Look") and design.js
#define ART_SIDE    252 // px; the helper sends art at this size
#define PLAYER_W    532 // px
#define TRACK_X     280 // px; the column with the title and the artist
#define TRACK_W     252 // px
#define TRANSPORT_X 254 // px; centered between the art and the player's right edge
#define TRANSPORT_W 276 // px
#define TITLE_LINES 2   // at most; a longer title ends in "..."
#define TICK_MS     250 // how often the seek bar is refreshed
#define SWIPE_PX    30  // a sideways drag on the art longer than this is a skip, not a tap
#define SEEK_PX     6   // ignore taps and small wobbles on the bar
// After a play/pause tap, keep showing our guess for this long: a spotify.state already on its
// way from before the tap would otherwise flip the icon back for a moment.
#define GUESS_MS 1000
// A track change this soon after a skip on the board is that skip, so it slides in from that side.
// Spotify can take a moment to start the new track.
#define SKIP_MS 2000

#define STATE_SEEKING LV_STATE_USER_2 // on the bar and elapsed time during a drag

/* --- Motion ------------------------------------------------------------------------------ */

// Numbers from "Motion" in design.css. What changes with play/pause is animated by
// the styles further down instead.
#define SLIDE_PX 44

static void slide_cb(void *obj, int32_t x)
{
    lv_obj_set_style_translate_x(obj, x, 0);
    lv_obj_set_style_opa(obj, LV_OPA_COVER - LV_ABS(x) * LV_OPA_COVER / SLIDE_PX, 0);
}

// A new track comes in from the right (`direction` +1, next) or the left (-1, previous)
static void slide_track_in(lv_obj_t *track_text, int32_t direction)
{
    theme_animate(track_text, slide_cb, direction * SLIDE_PX, 0, 300, theme_path_out);
}

static void fade_cb(void *image, int32_t opa)
{
    lv_obj_set_style_image_opa(image, (lv_opa_t)opa, 0);
}

static void fade_art_in(lv_obj_t *art_image)
{
    theme_animate(art_image, fade_cb, LV_OPA_TRANSP, LV_OPA_COVER, 180, theme_path_ease);
}

/* --- Model ------------------------------------------------------------------------------- */

#define TEXT_LEN 256

typedef struct {
    lv_subject_t *subject;
    char now[TEXT_LEN], before[TEXT_LEN]; // where the subject keeps its text, and the last one
} text_t;

typedef struct {
    lv_subject_t *active;   // bool: Spotify has something loaded
    lv_subject_t *denied;   // bool: macOS doesn't let the helper control Spotify
    lv_subject_t *playing;  // bool. With nothing loaded: the Mac is opening Spotify to play
    lv_subject_t *progress; // pixels across the bar
    text_t title, artist, pos_text, dur_text;
    mac_image_t art;

    // Playback position, interpolated between messages
    uint32_t pos_ms, dur_ms, pos_tick;
    lv_timer_t *progress_timer;

    lv_obj_t *seek_zone;
    enum { SEEK_IDLE, SEEK_PRESSED, SEEK_DRAGGING } seek;
    int32_t seek_x;
    bool seek_pending; // the Mac may still send a position from before the release

    uint32_t guess_tick; // when play/pause was last tapped
    bool guessed;        // play/pause was tapped at all (guess_tick is valid)

    int32_t skip_direction; // the last skip on this player: +1 next, -1 previous
    uint32_t skip_tick;     // when that was

    int32_t press_x; // where the finger landed on the art

    lv_obj_t *root;
    lv_obj_t *art_image;
    lv_obj_t *track_text; // title and artist
} player_t;

static void text_init(text_t *text)
{
    text->subject = lv_subject_create(LV_SUBJECT_TYPE_STRING);
    lv_subject_set_string_buffer_static(text->subject, text->now, text->before, TEXT_LEN);
}

static void model_init(player_t *player)
{
    player->active = lv_subject_create(LV_SUBJECT_TYPE_INT);
    player->denied = lv_subject_create(LV_SUBJECT_TYPE_INT);
    player->playing = lv_subject_create(LV_SUBJECT_TYPE_INT);
    player->progress = lv_subject_create(LV_SUBJECT_TYPE_INT);
    mac_image_init(&player->art);
    text_init(&player->title);
    text_init(&player->artist);
    text_init(&player->pos_text);
    text_init(&player->dur_text);
    player->skip_direction = 1;
}

static void destroy(void *state)
{
    player_t *player = state;
    lv_timer_delete(player->progress_timer);
    lv_subject_delete(player->active);
    lv_subject_delete(player->denied);
    lv_subject_delete(player->playing);
    lv_subject_delete(player->progress);
    mac_image_free(&player->art);
    lv_subject_delete(player->title.subject);
    lv_subject_delete(player->artist.subject);
    lv_subject_delete(player->pos_text.subject);
    lv_subject_delete(player->dur_text.subject);
}

static void set_time_text(text_t *text, uint32_t ms)
{
    char buf[16];
    uint32_t s = ms / 1000;
    snprintf(buf, sizeof(buf), "%u:%02u", (unsigned)(s / 60), (unsigned)(s % 60));
    lv_subject_set_string(text->subject, buf); // only notifies when the text changes
}

static void show_position(player_t *player, uint32_t pos)
{
    uint64_t scaled = (uint64_t)pos * PLAYER_W + player->dur_ms / 2;
    lv_subject_set_int(player->progress, player->dur_ms ? (int32_t)(scaled / player->dur_ms) : 0);
    set_time_text(&player->pos_text, pos);
}

static void refresh_progress(player_t *player)
{
    if (player->seek == SEEK_DRAGGING) {
        return; // keep the preview while the song keeps going underneath
    }
    uint32_t pos = player->pos_ms +
                   (lv_subject_get_int(player->playing) ? lv_tick_elaps(player->pos_tick) : 0);
    if (player->dur_ms > 0 && pos > player->dur_ms) {
        pos = player->dur_ms;
    }
    show_position(player, pos);
}

static void end_seek(player_t *player)
{
    player->seek = SEEK_IDLE;
    lv_obj_remove_state(player->seek_zone, STATE_SEEKING);
}

static void progress_tick_cb(lv_timer_t *t)
{
    player_t *player = lv_timer_get_user_data(t);
    if (lv_subject_get_int(player->active)) {
        refresh_progress(player);
    }
}

// Flip play/pause on tap instead of waiting ~300ms for the helper to report it. Its next
// spotify.state confirms the guess, or corrects it once GUESS_MS has passed.
static void guess_play_pause(player_t *player)
{
    if (lv_subject_get_int(player->playing)) {
        player->pos_ms += lv_tick_elaps(player->pos_tick); // freeze the bar where it is
    }
    player->pos_tick = lv_tick_get();
    lv_subject_set_int(player->playing, !lv_subject_get_int(player->playing));
    player->guess_tick = lv_tick_get();
    player->guessed = true;
}

static bool guessing(const player_t *player)
{
    return player->guessed && lv_tick_elaps(player->guess_tick) < GUESS_MS;
}

// Changes on the Mac and tracks ending on their own count as next
static int32_t track_change_direction(const player_t *player)
{
    return lv_tick_elaps(player->skip_tick) < SKIP_MS ? player->skip_direction : 1;
}

// Returns whether the text is a new one
static bool set_text(text_t *text, const char *value)
{
    lv_subject_set_string(text->subject, value);
    return strcmp(text->now, text->before) != 0;
}

// Nothing of the last track stays: an empty player, with at most a reason for it
static void show_no_track(player_t *player, bool denied)
{
    lv_subject_set_int(player->denied, denied);
    mac_image_clear(&player->art);
    lv_subject_set_int(player->progress, 0);
    lv_subject_set_string(player->title.subject, denied ? "No access to Spotify" : "");
    lv_subject_set_string(player->artist.subject, denied ? "Allow it on the Mac" : "");
    lv_subject_set_string(player->pos_text.subject, "");
    lv_subject_set_string(player->dur_text.subject, "");
}

static void on_state(player_t *player, const cJSON *msg)
{
    bool active = ui_json_bool(msg, "active", false);
    lv_subject_set_int(player->active, active);
    if (!guessing(player)) {
        lv_subject_set_int(player->playing,
                           ui_json_bool(msg, active ? "playing" : "opening", false));
    }
    if (!active) {
        end_seek(player);
        player->seek_pending = false;
        show_no_track(player, ui_json_bool(msg, "denied", false));
        return;
    }

    lv_subject_set_int(player->denied, false);
    bool new_title = set_text(&player->title, ui_json_str(msg, "title", ""));
    bool new_artist = set_text(&player->artist, ui_json_str(msg, "artist", ""));
    if (new_title || new_artist) {
        slide_track_in(player->track_text, track_change_direction(player));
    }

    uint32_t duration = LV_MAX(0, ui_json_int(msg, "duration_ms", 0));
    uint32_t position = LV_MAX(0, ui_json_int(msg, "position_ms", 0));
    if (new_title || new_artist || duration != player->dur_ms) {
        end_seek(player);
    } else if (player->seek_pending && lv_tick_elaps(player->pos_tick) < GUESS_MS &&
               LV_ABS((int32_t)position - (int32_t)player->pos_ms) > GUESS_MS) {
        return; // a poll already on its way when the finger lifted
    }
    player->seek_pending = false;
    player->pos_ms = position;
    player->dur_ms = duration;
    player->pos_tick = lv_tick_get();
    set_time_text(&player->dur_text, player->dur_ms);
    refresh_progress(player);
}

static void on_message(void *state, const char *topic, const cJSON *msg)
{
    if (strcmp(topic, "spotify.state") == 0) {
        on_state(state, msg);
    }
}

static void on_blob(void *state, const char *topic, const cJSON *header, const uint8_t *data,
                    size_t len)
{
    player_t *player = state;
    if (strcmp(topic, "spotify.art") == 0 &&
        mac_image_update(&player->art, ART_SIDE, LV_COLOR_FORMAT_RGB565, header, data, len)) {
        fade_art_in(player->art_image);
    }
}

/* --- Styles ------------------------------------------------------------------------------ */

#define STATE_PAUSED LV_STATE_USER_1 // on everything that looks different while paused

static lv_style_t st_art, st_art_image, st_art_paused, st_title, st_artist;
static lv_style_t st_seek, st_seek_fill, st_expanded, st_straight, st_time_fade;
static lv_style_t st_skip_pressed, st_play, st_button_off, st_play_off;
// A style holds one transition, and the icons pop and fade at different speeds
static lv_style_t st_icon_pop, st_icon_fade, st_icon_shown, st_icon_hidden;
static lv_style_t st_note;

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

static void seek_styles_init(void)
{
    static const lv_style_prop_t height[] = { LV_STYLE_HEIGHT, 0 };
    static const lv_style_prop_t radius[] = { LV_STYLE_RADIUS, 0 };
    static const lv_style_prop_t opacity[] = { LV_STYLE_TEXT_OPA, 0 };
    static lv_style_transition_dsc_t grow, shrink, straighten, round, fade;
    lv_style_transition_dsc_init(&grow, height, theme_path_out, 180, 0, NULL);
    lv_style_transition_dsc_init(&shrink, height, theme_path_out, 200, 0, NULL);
    lv_style_transition_dsc_init(&straighten, radius, theme_path_out, 140, 0, NULL);
    lv_style_transition_dsc_init(&round, radius, theme_path_out, 160, 0, NULL);
    lv_style_transition_dsc_init(&fade, opacity, theme_path_ease, 160, 0, NULL);

    lv_style_init(&st_seek);
    lv_style_set_bg_color(&st_seek, lv_color_hex(THEME_GLASS));
    lv_style_set_bg_opa(&st_seek, THEME_OPA_TRACK);
    lv_style_set_radius(&st_seek, 13);
    lv_style_set_height(&st_seek, 6);
    lv_style_set_transition(&st_seek, &shrink);

    lv_style_init(&st_expanded);
    lv_style_set_height(&st_expanded, 26);
    lv_style_set_transition(&st_expanded, &grow);

    lv_style_init(&st_seek_fill);
    lv_style_set_bg_color(&st_seek_fill, lv_color_hex(THEME_TEXT));
    lv_style_set_bg_opa(&st_seek_fill, LV_OPA_COVER);
    lv_style_set_radius(&st_seek_fill, 3);
    lv_style_set_transition(&st_seek_fill, &round);

    lv_style_init(&st_straight);
    lv_style_set_radius(&st_straight, 0);
    lv_style_set_transition(&st_straight, &straighten);

    lv_style_init(&st_time_fade);
    lv_style_set_transition(&st_time_fade, &fade);
}

static void styles_init(void)
{
    static bool done;
    if (done) { // by another copy
        return;
    }
    done = true;
    play_icon_styles_init();
    seek_styles_init();

    lv_style_init(&st_art);
    lv_style_set_radius(&st_art, 22);
    lv_style_set_clip_corner(&st_art, true);
    lv_style_set_bg_color(&st_art, lv_color_hex(THEME_GLASS)); // the empty box, when there's no art
    lv_style_set_bg_opa(&st_art, THEME_OPA_GLASS(0.08f));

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
    lv_style_set_margin_top(&st_artist, 13);

    lv_style_init(&st_skip_pressed);
    lv_style_set_bg_opa(&st_skip_pressed, THEME_OPA(0.14f));

    lv_style_init(&st_play); // the big filled one
    lv_style_set_bg_opa(&st_play, LV_OPA_COVER);
    lv_style_set_text_color(&st_play, lv_color_hex(THEME_ON_WHITE));

    lv_style_init(&st_button_off);
    lv_style_set_text_color(&st_button_off, lv_color_hex(THEME_TEXT));
    lv_style_set_text_opa(&st_button_off, THEME_OPA_TEXT_OFF);

    lv_style_init(&st_play_off);
    lv_style_set_bg_color(&st_play_off, lv_color_hex(THEME_GLASS));
    lv_style_set_bg_opa(&st_play_off, THEME_OPA_SURFACE);

    lv_style_init(&st_note);
    lv_style_set_text_color(&st_note, lv_color_hex(THEME_TEXT));
    lv_style_set_text_opa(&st_note, THEME_OPA_TEXT_OFF);
}

/* --- Objects ----------------------------------------------------------------------------- */

static void set_enabled(lv_obj_t *obj, bool enabled)
{
    lv_obj_set_disabled(obj, !enabled);
}

static void update_paused(lv_obj_t *obj, bool playing)
{
    lv_obj_set_state(obj, STATE_PAUSED, !playing);
}

static void play_pause(player_t *player)
{
    guess_play_pause(player);
    ui_send_action(player->root, "spotify.play_pause", NULL);
}

static void play_pause_clicked_cb(lv_event_t *e)
{
    play_pause(lv_event_get_user_data(e));
}

// `direction`: +1 next, -1 previous. "Previous" may only restart the track: then nothing slides,
// because the next spotify.state still has the same one.
static void skip(player_t *player, int32_t direction)
{
    if (!lv_subject_get_int(player->active)) {
        return; // a swipe on the empty art box
    }
    player->skip_direction = direction;
    player->skip_tick = lv_tick_get();
    ui_send_action(player->root, direction > 0 ? "spotify.next" : "spotify.prev", NULL);
}

static void prev_clicked_cb(lv_event_t *e)
{
    skip(lv_event_get_user_data(e), -1);
}

static void next_clicked_cb(lv_event_t *e)
{
    skip(lv_event_get_user_data(e), +1);
}

static void skip_button(lv_obj_t *parent, player_t *player, const theme_icon_t *icon,
                        lv_event_cb_t clicked_cb)
{
    lv_obj_t *btn = theme_button(parent, 76, icon);
    lv_obj_add_style(btn, &st_skip_pressed, LV_STATE_PRESSED);
    lv_obj_add_style(btn, &st_button_off, LV_STATE_DISABLED);
    lv_obj_add_event_cb(btn, clicked_cb, LV_EVENT_CLICKED, player);
    lv_obj_bind_bool(btn, player->active, set_enabled);
}

static lv_obj_t *play_button_icon(lv_obj_t *btn, player_t *player, const theme_icon_t *icon)
{
    lv_obj_t *label = theme_icon(btn, icon);
    lv_obj_add_style(label, &st_icon_pop, 0);
    lv_obj_add_style(label, &st_icon_fade, 0);
    lv_obj_bind_bool(label, player->playing, update_paused);
    return label;
}

static void play_button(lv_obj_t *parent, player_t *player)
{
    lv_obj_t *btn = theme_button(parent, 96, NULL);
    lv_obj_add_style(btn, &st_play, 0);
    lv_obj_add_style(btn, &st_button_off, LV_STATE_DISABLED);
    lv_obj_add_style(btn, &st_play_off, LV_STATE_DISABLED);
    lv_obj_add_event_cb(btn, play_pause_clicked_cb, LV_EVENT_CLICKED, player);
    lv_obj_bind_bool(btn, player->denied, lv_obj_set_disabled);

    lv_obj_t *pause = play_button_icon(btn, player, ICON_PAUSE);
    lv_obj_add_style(pause, &st_icon_shown, 0);
    lv_obj_add_style(pause, &st_icon_hidden, STATE_PAUSED);

    lv_obj_t *play = play_button_icon(btn, player, ICON_PLAY);
    lv_obj_set_x(play, 4); // a triangle's weight is on its left, so centered it looks off
    lv_obj_add_style(play, &st_icon_hidden, 0);
    lv_obj_add_style(play, &st_icon_shown, STATE_PAUSED);
}

// The art is one big button: tap to play or pause, swipe sideways to skip. LVGL's own gestures
// go by speed, so this compares where the finger landed and where it let go instead. A swipe may
// end off the art, a tap may not.
static void art_touch_cb(lv_event_t *e)
{
    player_t *player = lv_event_get_user_data(e);
    lv_point_t finger;
    lv_indev_get_point(lv_event_get_indev(e), &finger);
    if (lv_event_get_code(e) == LV_EVENT_PRESSED) {
        player->press_x = finger.x;
        return;
    }
    int32_t moved = finger.x - player->press_x;
    if (moved < -SWIPE_PX) {
        skip(player, +1);
    } else if (moved > SWIPE_PX) {
        skip(player, -1);
    } else if (theme_finger_on(e)) {
        play_pause(player);
    }
}

static lv_obj_t *place(lv_obj_t *obj, int32_t x, int32_t y, int32_t w, int32_t h)
{
    lv_obj_set_pos(obj, x, y);
    lv_obj_set_size(obj, w, h);
    return obj;
}

static void build_art(lv_obj_t *parent, player_t *player)
{
    lv_obj_t *box = place(theme_cont(parent), 0, 0, ART_SIDE, ART_SIDE);
    lv_obj_add_style(box, &st_art, 0);
    lv_obj_add_event_cb(box, art_touch_cb, LV_EVENT_PRESSED, player);
    lv_obj_add_event_cb(box, art_touch_cb, LV_EVENT_RELEASED, player);
    lv_obj_bind_bool(box, player->denied, lv_obj_set_disabled);

    lv_obj_t *note = theme_icon(box, ICON_NOTE);
    lv_obj_add_style(note, &st_note, 0);
    lv_obj_bind_bool(note, player->active, lv_obj_set_hidden);

    lv_obj_t *image = lv_image_create(box);
    lv_obj_add_style(image, &st_art_image, 0);
    lv_obj_add_style(image, &st_art_paused, STATE_PAUSED);
    lv_image_bind_src(image, player->art.subject);
    lv_obj_bind_bool(image, player->playing, update_paused);
    player->art_image = image;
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

// Title and artist. The title starts at the same height with one line or two.
static void build_track(lv_obj_t *parent, player_t *player)
{
    lv_obj_t *text = place(theme_cont(parent), TRACK_X, 5, TRACK_W, 126);
    lv_obj_set_clickable(text, false); // from the left it slides in over the art's edge
    lv_obj_set_flex_flow(text, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_top(text, 4, 0); // puts the baselines where the browser has them

    lv_obj_t *title = theme_label(text, &theme_text_40, "");
    lv_obj_add_style(title, &st_title, 0);
    lv_label_set_max_lines(title, TITLE_LINES);
    lv_label_set_long_mode(title, LV_LABEL_LONG_MODE_DOTS);
    lv_label_bind_text(title, player->title.subject, NULL);
    lv_subject_add_observer_obj(player->title.subject, balance_title_cb, title, NULL);

    lv_obj_t *artist = theme_label(text, &theme_text_24_dim, "");
    lv_obj_add_style(artist, &st_artist, 0);
    lv_label_set_max_lines(artist, 1);
    lv_label_set_long_mode(artist, LV_LABEL_LONG_MODE_DOTS);
    lv_label_bind_text(artist, player->artist.subject, NULL);
    player->track_text = text;
}

static void drag_seek(player_t *player, int32_t x, bool release)
{
    if (player->seek == SEEK_IDLE) {
        return; // the track changed, or there was no duration
    }
    if (player->seek == SEEK_PRESSED) {
        if (LV_ABS(x - player->seek_x) < SEEK_PX) {
            return;
        }
        player->seek = SEEK_DRAGGING;
        lv_obj_add_state(player->seek_zone, STATE_SEEKING);
    }

    lv_area_t zone;
    lv_obj_get_coords(player->seek_zone, &zone);
    x = LV_CLAMP(0, x - zone.x1, PLAYER_W);
    uint32_t pos = ((uint64_t)x * player->dur_ms + PLAYER_W / 2) / PLAYER_W;
    show_position(player, pos);
    if (release) {
        player->pos_ms = pos;
        player->pos_tick = lv_tick_get();
        player->seek_pending = true;
        cJSON *params = cJSON_CreateObject();
        cJSON_AddNumberToObject(params, "position_ms", pos);
        ui_send_action(player->root, "spotify.seek", params);
    }
}

static void seek_touch_cb(lv_event_t *e)
{
    player_t *player = lv_event_get_user_data(e);
    lv_point_t finger;
    switch (lv_event_get_code(e)) {
    case LV_EVENT_PRESSED:
        if (player->dur_ms) {
            lv_indev_get_point(lv_event_get_indev(e), &finger);
            player->seek = SEEK_PRESSED;
            player->seek_x = finger.x;
        }
        break;
    case LV_EVENT_PRESSING:
    case LV_EVENT_RELEASED: {
        bool release = lv_event_get_code(e) == LV_EVENT_RELEASED;
        lv_indev_get_point(lv_event_get_indev(e), &finger);
        drag_seek(player, finger.x, release);
        if (release) {
            end_seek(player);
        }
        break;
    }
    case LV_EVENT_PRESS_LOST:
    case LV_EVENT_INDEV_RESET:
        if (player->seek != SEEK_IDLE) {
            end_seek(player);
            refresh_progress(player);
        }
        break;
    default:
        break;
    }
}

// The bar, with the elapsed and total time under its ends
static void build_seek(lv_obj_t *parent, player_t *player)
{
    lv_obj_t *zone = place(theme_cont(parent), 0, ART_SIDE, PLAYER_W, 76);
    player->seek_zone = zone;
    lv_obj_set_state_trickle(zone, true);
    lv_obj_bind_bool(zone, player->active, set_enabled);
    lv_obj_add_event_cb(zone, seek_touch_cb, LV_EVENT_ALL, player);

    lv_obj_t *bar = lv_bar_create(zone);
    lv_obj_set_clickable(bar, false);
    lv_obj_set_width(bar, PLAYER_W);
    lv_obj_align(bar, LV_ALIGN_BOTTOM_LEFT, 0, -38);
    lv_obj_add_style(bar, &st_seek, LV_PART_MAIN);
    lv_obj_add_style(bar, &st_expanded, STATE_SEEKING);
    lv_obj_add_style(bar, &st_seek_fill, LV_PART_INDICATOR);
    lv_obj_add_style(bar, &st_straight, LV_PART_INDICATOR | STATE_SEEKING);
    lv_bar_set_range(bar, 0, PLAYER_W);
    lv_bar_bind_value(bar, player->progress);

    const int32_t y = 299 - ART_SIDE; // 298 in the design, plus 1 for the browser's baseline
    lv_obj_t *pos = theme_label(zone, &theme_text_20_dim, "");
    lv_obj_add_style(pos, &theme_text_20, STATE_SEEKING);
    lv_obj_add_style(pos, &st_time_fade, 0);
    lv_obj_set_pos(pos, 0, y);
    lv_label_bind_text(pos, player->pos_text.subject, NULL);

    lv_obj_t *dur = theme_label(zone, &theme_text_20_dim, "");
    lv_obj_align(dur, LV_ALIGN_TOP_RIGHT, 0, y);
    lv_label_bind_text(dur, player->dur_text.subject, NULL);
}

// prev | play/pause | next, on the art's bottom edge
static void build_transport(lv_obj_t *parent, player_t *player)
{
    lv_obj_t *row = theme_box(parent, TRANSPORT_X, 156, TRANSPORT_W, 96);
    lv_obj_set_flex_flow(row, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(row, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER,
                          LV_FLEX_ALIGN_CENTER);

    skip_button(row, player, ICON_PREV, prev_clicked_cb);
    play_button(row, player);
    skip_button(row, player, ICON_NEXT, next_clicked_cb);
}

static void create(lv_obj_t *root, void *state)
{
    player_t *player = state;
    player->root = root;
    model_init(player);
    styles_init();
    build_art(root, player);
    build_track(root, player);
    build_seek(root, player);
    build_transport(root, player);
    player->progress_timer = lv_timer_create(progress_tick_cb, TICK_MS, player);
}

const ui_widget_t player_widget = {
    .type = "player",
    .w = PLAYER_W,
    .h = 322,
    .state_size = sizeof(player_t),
    .create = create,
    .destroy = destroy,
    .on_message = on_message,
    .on_blob = on_blob,
};
