// Now Playing UI, in three parts:
//  1. Model: LVGL "subjects" (observable values) holding what the screen should show.
//  2. Styles: reusable lv_style_t's, LVGL's equivalent of CSS classes.
//  3. View: widgets laid out with flexbox, each bound to the subjects it displays.
// Incoming data only ever updates the model; bindings keep the widgets in sync.

#include "ui.h"

#include <stdio.h>
#include <string.h>

#define STALE_MS   5000      // show "Waiting for the Mac..." after this long without state
#define TICK_MS    200       // progress bar interpolation rate
#define BG_DEFAULT 0x0b1220
#define BG_BOTTOM  0x05070d

typedef enum { VIEW_WAITING, VIEW_IDLE, VIEW_PLAYER } view_t;

/* ---------------------------------------------------------------------------------------
 * Model
 * ------------------------------------------------------------------------------------- */

#define TEXT_LEN 256

static lv_subject_t *s_show_waiting, *s_show_idle, *s_show_player;  // bool
static lv_subject_t *s_playing;   // bool
static lv_subject_t *s_progress;  // 0..1000
static lv_subject_t *s_bg;        // screen background color
static lv_subject_t *s_art;       // const lv_image_dsc_t *
static lv_subject_t *s_title, *s_artist, *s_album, *s_pos_text, *s_dur_text;

static np_state_t cur;         // last state received
static uint32_t cur_tick;      // lv_tick_get() when it arrived
static bool have_state;
static uint32_t art_bg = BG_DEFAULT;
static lv_image_dsc_t art_dsc[2];  // alternated, so the subject always sees a new pointer
static int art_idx;
static ui_action_cb_t action_cb;

static lv_subject_t *string_subject(void)
{
    lv_subject_t *s = lv_subject_create(LV_SUBJECT_TYPE_STRING);
    lv_subject_set_string_buffer_static(s, lv_malloc(TEXT_LEN), lv_malloc(TEXT_LEN), TEXT_LEN);
    return s;
}

static void model_init(void)
{
    s_show_waiting = lv_subject_create(LV_SUBJECT_TYPE_INT);
    s_show_idle = lv_subject_create(LV_SUBJECT_TYPE_INT);
    s_show_player = lv_subject_create(LV_SUBJECT_TYPE_INT);
    s_playing = lv_subject_create(LV_SUBJECT_TYPE_INT);
    s_progress = lv_subject_create(LV_SUBJECT_TYPE_INT);
    s_bg = lv_subject_create(LV_SUBJECT_TYPE_COLOR);
    s_art = lv_subject_create(LV_SUBJECT_TYPE_POINTER);
    s_title = string_subject();
    s_artist = string_subject();
    s_album = string_subject();
    s_pos_text = string_subject();
    s_dur_text = string_subject();

    lv_subject_set_int(s_show_waiting, 1);
    lv_subject_set_color(s_bg, lv_color_hex(BG_DEFAULT));
}

static void set_time_text(lv_subject_t *subject, uint32_t ms)
{
    char buf[16];
    uint32_t s = ms / 1000;
    snprintf(buf, sizeof(buf), "%u:%02u", (unsigned)(s / 60), (unsigned)(s % 60));
    lv_subject_set_string(subject, buf);  // only notifies when the text changes
}

// Recompute derived values (view, progress, background). Cheap: subjects only notify their
// widgets when a value actually changes.
static void model_refresh(void)
{
    bool connected = have_state && lv_tick_elaps(cur_tick) < STALE_MS;
    view_t view = !connected ? VIEW_WAITING : cur.active ? VIEW_PLAYER : VIEW_IDLE;
    lv_subject_set_int(s_show_waiting, view == VIEW_WAITING);
    lv_subject_set_int(s_show_idle, view == VIEW_IDLE);
    lv_subject_set_int(s_show_player, view == VIEW_PLAYER);
    lv_subject_set_color(s_bg, lv_color_hex(view == VIEW_PLAYER ? art_bg : BG_DEFAULT));
    if (view != VIEW_PLAYER) {
        return;
    }

    uint32_t pos = cur.position_ms + (cur.playing ? lv_tick_elaps(cur_tick) : 0);
    if (cur.duration_ms > 0 && pos > cur.duration_ms) {
        pos = cur.duration_ms;
    }
    lv_subject_set_int(s_progress,
                       cur.duration_ms ? (int32_t)((uint64_t)pos * 1000 / cur.duration_ms) : 0);
    set_time_text(s_pos_text, pos);
}

static void model_tick_cb(lv_timer_t *t)
{
    model_refresh();
}

void ui_set_state(const np_state_t *s)
{
    cur = *s;
    cur_tick = lv_tick_get();
    have_state = true;

    lv_subject_set_string(s_title, s->title);
    lv_subject_set_string(s_artist, s->artist);
    lv_subject_set_string(s_album, s->album);
    lv_subject_set_int(s_playing, s->playing);
    set_time_text(s_dur_text, s->duration_ms);
    model_refresh();
}

void ui_set_art(const uint8_t *rgb565, uint16_t w, uint16_t h, uint32_t bg_rgb)
{
    art_idx ^= 1;
    art_dsc[art_idx] = (lv_image_dsc_t){
        .header = {
            .magic = LV_IMAGE_HEADER_MAGIC,
            .cf = LV_COLOR_FORMAT_RGB565,
            .w = w,
            .h = h,
            .stride = w * 2,
        },
        .data_size = (uint32_t)w * h * 2,
        .data = rgb565,
    };
    art_bg = bg_rgb;
    lv_subject_set_pointer(s_art, &art_dsc[art_idx]);
    model_refresh();
}

/* ---------------------------------------------------------------------------------------
 * Styles
 * ------------------------------------------------------------------------------------- */

static lv_style_t st_bare;         // invisible container: no background, border or padding
static lv_style_t st_title, st_artist, st_album, st_time;
static lv_style_t st_idle_msg, st_idle_hint;
static lv_style_t st_art_card, st_placeholder, st_dimmed;
static lv_style_t st_ctrl, st_ctrl_pressed, st_ctrl_main, st_ctrl_main_pressed;
static lv_style_t st_bar_track, st_bar_fill;

static void text_style(lv_style_t *st, const lv_font_t *font, uint32_t color)
{
    lv_style_init(st);
    lv_style_set_text_font(st, font);
    lv_style_set_text_color(st, lv_color_hex(color));
}

static void styles_init(void)
{
    lv_style_init(&st_bare);
    lv_style_set_bg_opa(&st_bare, LV_OPA_TRANSP);
    lv_style_set_border_width(&st_bare, 0);
    lv_style_set_pad_all(&st_bare, 0);
    lv_style_set_pad_gap(&st_bare, 0);

    // Track info: centered, fixed width so long text scrolls / truncates
    text_style(&st_title, &lv_font_montserrat_36, 0xffffff);
    lv_style_set_width(&st_title, 640);
    lv_style_set_text_align(&st_title, LV_TEXT_ALIGN_CENTER);
    lv_style_set_margin_top(&st_title, 20);

    text_style(&st_artist, &lv_font_montserrat_28, 0xcbd5e1);
    lv_style_set_width(&st_artist, 640);
    lv_style_set_text_align(&st_artist, LV_TEXT_ALIGN_CENTER);
    lv_style_set_height(&st_artist, lv_font_get_line_height(&lv_font_montserrat_28));  // one line
    lv_style_set_margin_top(&st_artist, 4);

    text_style(&st_album, &lv_font_montserrat_20, 0x94a3b8);
    lv_style_set_width(&st_album, 640);
    lv_style_set_text_align(&st_album, LV_TEXT_ALIGN_CENTER);
    lv_style_set_height(&st_album, lv_font_get_line_height(&lv_font_montserrat_20));  // one line
    lv_style_set_margin_top(&st_album, 2);

    text_style(&st_time, &lv_font_montserrat_20, 0x94a3b8);
    lv_style_set_width(&st_time, 64);  // fixed, so the bar doesn't change length as time ticks

    text_style(&st_idle_msg, &lv_font_montserrat_28, 0xffffff);
    lv_style_set_margin_top(&st_idle_msg, 32);
    text_style(&st_idle_hint, &lv_font_montserrat_20, 0x64748b);
    lv_style_set_margin_top(&st_idle_hint, 12);

    lv_style_init(&st_art_card);
    lv_style_set_size(&st_art_card, UI_ART_SIDE, UI_ART_SIDE);
    lv_style_set_radius(&st_art_card, 16);
    lv_style_set_clip_corner(&st_art_card, true);
    lv_style_set_bg_color(&st_art_card, lv_color_hex(0x1e293b));
    lv_style_set_bg_opa(&st_art_card, LV_OPA_COVER);
    lv_style_set_border_width(&st_art_card, 0);
    lv_style_set_pad_all(&st_art_card, 0);

    text_style(&st_placeholder, &lv_font_montserrat_48, 0x475569);

    // Playback controls: round icon buttons; play/pause is the big filled one
    text_style(&st_ctrl, &lv_font_montserrat_36, 0xffffff);
    lv_style_set_size(&st_ctrl, 80, 80);
    lv_style_set_radius(&st_ctrl, LV_RADIUS_CIRCLE);
    lv_style_set_bg_color(&st_ctrl, lv_color_white());
    lv_style_set_bg_opa(&st_ctrl, LV_OPA_TRANSP);
    lv_style_init(&st_ctrl_pressed);
    lv_style_set_bg_opa(&st_ctrl_pressed, LV_OPA_20);

    text_style(&st_ctrl_main, &lv_font_montserrat_36, 0x0b1220);
    lv_style_set_size(&st_ctrl_main, 96, 96);
    lv_style_set_radius(&st_ctrl_main, LV_RADIUS_CIRCLE);
    lv_style_set_bg_color(&st_ctrl_main, lv_color_white());
    lv_style_set_bg_opa(&st_ctrl_main, LV_OPA_COVER);
    lv_style_init(&st_ctrl_main_pressed);
    lv_style_set_bg_color(&st_ctrl_main_pressed, lv_color_hex(0xcbd5e1));

    lv_style_init(&st_dimmed);  // album art while paused: tint, not transparency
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
}

/* ---------------------------------------------------------------------------------------
 * View
 * ------------------------------------------------------------------------------------- */

static lv_obj_t *bare_cont(lv_obj_t *parent)
{
    lv_obj_t *c = lv_obj_create(parent);
    lv_obj_remove_style_all(c);
    lv_obj_add_style(c, &st_bare, 0);
    lv_obj_set_scrollable(c, false);
    return c;
}

static lv_obj_t *styled_label(lv_obj_t *parent, lv_style_t *style, const char *text)
{
    lv_obj_t *l = lv_label_create(parent);
    lv_obj_add_style(l, style, 0);
    lv_label_set_text(l, text);
    return l;
}

// Column that fills the screen; children are stacked and horizontally centered
static lv_obj_t *screen_column(lv_obj_t *parent, lv_flex_align_t main_place)
{
    lv_obj_t *c = bare_cont(parent);
    lv_obj_set_size(c, LV_PCT(100), LV_PCT(100));
    lv_obj_set_flex_flow(c, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(c, main_place, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    return c;
}

// For lv_obj_bind_bool(): show the widget while the subject is true
static void set_shown(lv_obj_t *obj, bool shown)
{
    lv_obj_set_hidden(obj, !shown);
}

static void build_idle_view(lv_obj_t *scr, const void *logo_src)
{
    lv_obj_t *idle = screen_column(scr, LV_FLEX_ALIGN_CENTER);
    lv_obj_bind_bool(idle, s_show_player, lv_obj_set_hidden);

    if (logo_src) {
        lv_obj_t *logo = lv_image_create(idle);
        lv_image_set_src(logo, logo_src);
    }

    lv_obj_t *waiting = styled_label(idle, &st_idle_msg, "Waiting for the Mac...");
    lv_obj_bind_bool(waiting, s_show_waiting, set_shown);

    lv_obj_t *hint = styled_label(idle, &st_idle_hint, "uv run host/sidebox_host.py");
    lv_obj_bind_bool(hint, s_show_waiting, set_shown);

    lv_obj_t *nothing = styled_label(idle, &st_idle_msg, "Nothing playing in Spotify");
    lv_obj_bind_bool(nothing, s_show_idle, set_shown);
}

static void fire(ui_action_t action)
{
    if (action_cb) {
        action_cb(action);
    }
}

static void control_clicked_cb(lv_event_t *e)
{
    fire((ui_action_t)(uintptr_t)lv_event_get_user_data(e));
}

// Album art: tap toggles play/pause, swipe left/right skips. LVGL can still send CLICKED
// at the end of a swipe, so remember whether this press turned into a gesture.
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
            fire(dir == LV_DIR_LEFT ? UI_ACTION_NEXT : UI_ACTION_PREV);
        }
        break;
    }
    case LV_EVENT_CLICKED:
        if (!swiped) {
            fire(UI_ACTION_PLAY_PAUSE);
        }
        break;
    default:
        break;
    }
}

static void set_play_icon(lv_obj_t *label, bool playing)
{
    lv_label_set_text(label, playing ? LV_SYMBOL_PAUSE : LV_SYMBOL_PLAY);
}

static lv_obj_t *control_button(lv_obj_t *parent, ui_action_t action, const char *icon,
                                lv_style_t *style, lv_style_t *pressed)
{
    lv_obj_t *btn = lv_button_create(parent);
    lv_obj_remove_style_all(btn);  // drop the theme's look, keep the button behavior
    lv_obj_add_style(btn, style, 0);
    lv_obj_add_style(btn, pressed, LV_STATE_PRESSED);
    lv_obj_add_event_cb(btn, control_clicked_cb, LV_EVENT_CLICKED, (void *)(uintptr_t)action);

    lv_obj_t *label = lv_label_create(btn);
    lv_label_set_text(label, icon);
    lv_obj_center(label);
    return btn;
}

static void build_player_view(lv_obj_t *scr)
{
    lv_obj_t *player = screen_column(scr, LV_FLEX_ALIGN_START);
    lv_obj_set_style_pad_top(player, 36, 0);
    lv_obj_bind_bool(player, s_show_player, set_shown);

    // Album art card: placeholder note behind, art on top (dimmed while paused)
    lv_obj_t *card = bare_cont(player);
    lv_obj_add_style(card, &st_art_card, 0);
    lv_obj_set_gesture_bubble(card, false);  // receive swipes here instead of the parents
    lv_obj_add_event_cb(card, art_event_cb, LV_EVENT_ALL, NULL);

    lv_obj_center(styled_label(card, &st_placeholder, LV_SYMBOL_AUDIO));

    lv_obj_t *art = lv_image_create(card);
    lv_obj_center(art);
    lv_image_bind_src(art, s_art);
    lv_obj_bind_style(art, &st_dimmed, 0, s_playing, 0);

    // Track info
    lv_obj_t *title = styled_label(player, &st_title, "");
    lv_label_set_long_mode(title, LV_LABEL_LONG_MODE_SCROLL_CIRCULAR);
    lv_label_bind_text(title, s_title, NULL);

    lv_obj_t *artist = styled_label(player, &st_artist, "");
    lv_label_set_long_mode(artist, LV_LABEL_LONG_MODE_DOTS);
    lv_label_bind_text(artist, s_artist, NULL);

    lv_obj_t *album = styled_label(player, &st_album, "");
    lv_label_set_long_mode(album, LV_LABEL_LONG_MODE_DOTS);
    lv_label_bind_text(album, s_album, NULL);

    // Progress: elapsed | bar | total
    lv_obj_t *progress = bare_cont(player);
    lv_obj_set_size(progress, 620, LV_SIZE_CONTENT);
    lv_obj_set_style_margin_top(progress, 22, 0);
    lv_obj_set_flex_flow(progress, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(progress, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_column(progress, 14, 0);

    lv_obj_t *pos = styled_label(progress, &st_time, "");
    lv_obj_set_style_text_align(pos, LV_TEXT_ALIGN_RIGHT, 0);
    lv_label_bind_text(pos, s_pos_text, NULL);

    lv_obj_t *bar = lv_bar_create(progress);
    lv_obj_add_style(bar, &st_bar_track, LV_PART_MAIN);
    lv_obj_add_style(bar, &st_bar_fill, LV_PART_INDICATOR);
    lv_obj_set_height(bar, 6);
    lv_obj_set_flex_grow(bar, 1);
    lv_bar_set_range(bar, 0, 1000);
    lv_bar_bind_value(bar, s_progress);

    lv_label_bind_text(styled_label(progress, &st_time, ""), s_dur_text, NULL);

    // Controls: prev / play-pause / next
    lv_obj_t *controls = bare_cont(player);
    lv_obj_set_size(controls, LV_SIZE_CONTENT, LV_SIZE_CONTENT);
    lv_obj_set_style_margin_top(controls, 18, 0);
    lv_obj_set_flex_flow(controls, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(controls, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_column(controls, 48, 0);

    control_button(controls, UI_ACTION_PREV, LV_SYMBOL_PREV, &st_ctrl, &st_ctrl_pressed);
    lv_obj_t *play = control_button(controls, UI_ACTION_PLAY_PAUSE, LV_SYMBOL_PLAY,
                                    &st_ctrl_main, &st_ctrl_main_pressed);
    lv_obj_bind_bool(lv_obj_get_child(play, 0), s_playing, set_play_icon);
    control_button(controls, UI_ACTION_NEXT, LV_SYMBOL_NEXT, &st_ctrl, &st_ctrl_pressed);
}

void ui_set_action_cb(ui_action_cb_t cb)
{
    action_cb = cb;
}

void ui_init(const void *logo_src)
{
    model_init();
    styles_init();

    lv_obj_t *scr = lv_screen_active();
    lv_obj_set_scrollable(scr, false);
    lv_obj_set_style_bg_grad_color(scr, lv_color_hex(BG_BOTTOM), 0);
    lv_obj_set_style_bg_grad_dir(scr, LV_GRAD_DIR_VER, 0);
    lv_obj_bind_style_prop(scr, LV_STYLE_BG_COLOR, 0, s_bg);

    build_idle_view(scr, logo_src);
    build_player_view(scr);

    lv_timer_create(model_tick_cb, TICK_MS, NULL);
}
