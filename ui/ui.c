// Now Playing UI, in three parts:
//  1. Model: LVGL "subjects" (observable values) holding what the screen should show.
//  2. Styles: reusable lv_style_t's, LVGL's equivalent of CSS classes.
//  3. View: widgets laid out with flexbox, each bound to the subjects it displays.
// Incoming data only ever updates the model; bindings keep the widgets in sync.

#include "ui.h"

#include <stdio.h>
#include <string.h>

#define ART_SIDE   400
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
static lv_style_t st_art_card, st_placeholder, st_pause_badge, st_badge_icon, st_dimmed;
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
    lv_style_set_margin_top(&st_title, 24);

    text_style(&st_artist, &lv_font_montserrat_28, 0xcbd5e1);
    lv_style_set_width(&st_artist, 640);
    lv_style_set_text_align(&st_artist, LV_TEXT_ALIGN_CENTER);
    lv_style_set_height(&st_artist, lv_font_get_line_height(&lv_font_montserrat_28));  // one line
    lv_style_set_margin_top(&st_artist, 6);

    text_style(&st_album, &lv_font_montserrat_20, 0x94a3b8);
    lv_style_set_width(&st_album, 640);
    lv_style_set_text_align(&st_album, LV_TEXT_ALIGN_CENTER);
    lv_style_set_height(&st_album, lv_font_get_line_height(&lv_font_montserrat_20));  // one line
    lv_style_set_margin_top(&st_album, 4);

    text_style(&st_time, &lv_font_montserrat_20, 0x94a3b8);

    text_style(&st_idle_msg, &lv_font_montserrat_28, 0xffffff);
    lv_style_set_margin_top(&st_idle_msg, 32);
    text_style(&st_idle_hint, &lv_font_montserrat_20, 0x64748b);
    lv_style_set_margin_top(&st_idle_hint, 12);

    lv_style_init(&st_art_card);
    lv_style_set_size(&st_art_card, ART_SIDE, ART_SIDE);
    lv_style_set_radius(&st_art_card, 16);
    lv_style_set_clip_corner(&st_art_card, true);
    lv_style_set_bg_color(&st_art_card, lv_color_hex(0x1e293b));
    lv_style_set_bg_opa(&st_art_card, LV_OPA_COVER);
    lv_style_set_border_width(&st_art_card, 0);
    lv_style_set_pad_all(&st_art_card, 0);

    text_style(&st_placeholder, &lv_font_montserrat_48, 0x475569);

    lv_style_init(&st_pause_badge);
    lv_style_set_size(&st_pause_badge, 112, 112);
    lv_style_set_bg_color(&st_pause_badge, lv_color_black());
    lv_style_set_bg_opa(&st_pause_badge, LV_OPA_50);
    lv_style_set_radius(&st_pause_badge, LV_RADIUS_CIRCLE);
    text_style(&st_badge_icon, &lv_font_montserrat_48, 0xffffff);

    lv_style_init(&st_dimmed);  // album art while paused
    lv_style_set_image_opa(&st_dimmed, LV_OPA_60);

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

static void build_player_view(lv_obj_t *scr)
{
    lv_obj_t *player = screen_column(scr, LV_FLEX_ALIGN_START);
    lv_obj_set_style_pad_top(player, 48, 0);
    lv_obj_bind_bool(player, s_show_player, set_shown);

    // Album art card: placeholder note behind, art on top, pause badge while paused
    lv_obj_t *card = bare_cont(player);
    lv_obj_add_style(card, &st_art_card, 0);

    lv_obj_center(styled_label(card, &st_placeholder, LV_SYMBOL_AUDIO));

    lv_obj_t *art = lv_image_create(card);
    lv_obj_center(art);
    lv_image_bind_src(art, s_art);
    lv_obj_bind_style(art, &st_dimmed, 0, s_playing, 0);

    lv_obj_t *badge = bare_cont(card);
    lv_obj_add_style(badge, &st_pause_badge, 0);
    lv_obj_center(badge);
    lv_obj_center(styled_label(badge, &st_badge_icon, LV_SYMBOL_PAUSE));
    lv_obj_bind_bool(badge, s_playing, lv_obj_set_hidden);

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

    // Progress: bar with elapsed / total time underneath
    lv_obj_t *progress = bare_cont(player);
    lv_obj_set_size(progress, 600, LV_SIZE_CONTENT);
    lv_obj_set_style_margin_top(progress, 28, 0);
    lv_obj_set_flex_flow(progress, LV_FLEX_FLOW_ROW_WRAP);
    lv_obj_set_flex_align(progress, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_START,
                          LV_FLEX_ALIGN_START);
    lv_obj_set_style_pad_row(progress, 10, 0);

    lv_obj_t *bar = lv_bar_create(progress);
    lv_obj_add_style(bar, &st_bar_track, LV_PART_MAIN);
    lv_obj_add_style(bar, &st_bar_fill, LV_PART_INDICATOR);
    lv_obj_set_size(bar, LV_PCT(100), 6);
    lv_bar_set_range(bar, 0, 1000);
    lv_bar_bind_value(bar, s_progress);

    lv_label_bind_text(styled_label(progress, &st_time, ""), s_pos_text, NULL);
    lv_label_bind_text(styled_label(progress, &st_time, ""), s_dur_text, NULL);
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
