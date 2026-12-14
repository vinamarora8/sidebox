// Now Playing UI (720x720): album art, title / artist / album, and a progress bar.
// Shows an idle screen while the Mac helper isn't connected or Spotify has nothing loaded.

#include "ui.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "bsp/esp-bsp.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "link.h"
#include "png.h"

static const char *TAG = "ui";

#define ART_SIDE        400
#define CONN_TIMEOUT_MS 5000  // helper sends state every second; idle after this much silence
#define BG_DEFAULT      0x0b1220
#define BG_BOTTOM       0x05070d

// assets/logo_240.png, embedded via EMBED_FILES in main/CMakeLists.txt
extern const uint8_t logo_png_start[] asm("_binary_logo_240_png_start");
extern const uint8_t logo_png_end[] asm("_binary_logo_240_png_end");

static lv_obj_t *idle_cont, *idle_msg, *idle_hint;
static lv_obj_t *player_cont, *art_img, *pause_icon;
static lv_obj_t *title_lbl, *artist_lbl, *album_lbl, *bar, *pos_lbl, *dur_lbl;
static lv_image_dsc_t art_dsc[2];
static int art_dsc_idx;

// Current playback state; only touched with the display lock held (or from the LVGL task).
static np_state_t cur;
static int64_t cur_rx_us;  // when cur.position_ms was received
static int shown_pos_s = -1;
static uint32_t art_bg = BG_DEFAULT;  // background tint from the current album art

// Decode a PNG embedded in the firmware into a raw ARGB8888 image in PSRAM.
// Raw pixels drawn straight from flash (DIO @ 40MHz on this board) took ~25ms/frame; PSRAM is
// much faster, and embedding the PNG keeps the repo free of giant C arrays.
static const lv_image_dsc_t *decode_png(const uint8_t *png, size_t len)
{
    png_image img = {.version = PNG_IMAGE_VERSION};
    if (!png_image_begin_read_from_memory(&img, png, len)) {
        ESP_LOGE(TAG, "png: %s", img.message);
        return NULL;
    }
    img.format = PNG_FORMAT_BGRA;  // LVGL's ARGB8888 byte order in memory

    size_t size = PNG_IMAGE_SIZE(img);
    void *pixels = heap_caps_malloc(size, MALLOC_CAP_SPIRAM);
    lv_image_dsc_t *dsc = calloc(1, sizeof(*dsc));
    if (pixels == NULL || dsc == NULL || !png_image_finish_read(&img, NULL, pixels, 0, NULL)) {
        ESP_LOGE(TAG, "png: decode failed (%s)", img.message);
        png_image_free(&img);
        free(pixels);
        free(dsc);
        return NULL;
    }

    dsc->header.magic = LV_IMAGE_HEADER_MAGIC;
    dsc->header.cf = LV_COLOR_FORMAT_ARGB8888;
    dsc->header.w = img.width;
    dsc->header.h = img.height;
    dsc->header.stride = img.width * 4;
    dsc->data_size = size;
    dsc->data = pixels;
    return dsc;
}

static lv_obj_t *make_label(lv_obj_t *parent, const lv_font_t *font, uint32_t color)
{
    lv_obj_t *l = lv_label_create(parent);
    lv_label_set_text(l, "");
    lv_obj_set_style_text_font(l, font, 0);
    lv_obj_set_style_text_color(l, lv_color_hex(color), 0);
    return l;
}

static lv_obj_t *make_fullscreen_cont(lv_obj_t *parent)
{
    lv_obj_t *c = lv_obj_create(parent);
    lv_obj_remove_style_all(c);
    lv_obj_set_size(c, LV_PCT(100), LV_PCT(100));
    lv_obj_set_scrollable(c, false);
    return c;
}

static void fmt_time(char *buf, size_t n, uint32_t ms)
{
    uint32_t s = ms / 1000;
    snprintf(buf, n, "%u:%02u", (unsigned)(s / 60), (unsigned)(s % 60));
}

static void update_progress(void)
{
    uint32_t pos = cur.position_ms;
    if (cur.playing) {
        pos += (uint32_t)((esp_timer_get_time() - cur_rx_us) / 1000);
    }
    if (cur.duration_ms > 0 && pos > cur.duration_ms) {
        pos = cur.duration_ms;
    }
    lv_bar_set_value(bar, (int32_t)pos, LV_ANIM_OFF);

    // Only touch the label when the displayed second changes, to avoid needless redraws
    if ((int)(pos / 1000) != shown_pos_s) {
        shown_pos_s = pos / 1000;
        char buf[16];
        fmt_time(buf, sizeof(buf), pos);
        lv_label_set_text(pos_lbl, buf);
    }
}

// Runs in the LVGL task every 200ms: connection status + progress bar interpolation
static void tick_cb(lv_timer_t *t)
{
    uint32_t last = link_last_frame_ms();
    uint32_t now = (uint32_t)(esp_timer_get_time() / 1000);
    bool connected = last != 0 && now - last < CONN_TIMEOUT_MS;
    bool show_player = connected && cur.active;

    if (lv_obj_is_hidden(player_cont) == show_player) {
        lv_obj_set_hidden(player_cont, !show_player);
        lv_obj_set_hidden(idle_cont, show_player);
        lv_obj_set_style_bg_color(lv_screen_active(),
                                  lv_color_hex(show_player ? art_bg : BG_DEFAULT), 0);
    }
    if (!show_player) {
        const char *msg = connected ? "Nothing playing in Spotify" : "Waiting for the Mac...";
        if (strcmp(lv_label_get_text(idle_msg), msg) != 0) {
            lv_label_set_text(idle_msg, msg);
            lv_obj_set_hidden(idle_hint, connected);
        }
        return;
    }
    update_progress();
}

void ui_init(void)
{
    lv_obj_t *scr = lv_screen_active();
    lv_obj_set_scrollable(scr, false);
    lv_obj_set_style_bg_color(scr, lv_color_hex(BG_DEFAULT), 0);
    lv_obj_set_style_bg_grad_color(scr, lv_color_hex(BG_BOTTOM), 0);
    lv_obj_set_style_bg_grad_dir(scr, LV_GRAD_DIR_VER, 0);

    // --- Idle screen ---
    idle_cont = make_fullscreen_cont(scr);
    lv_obj_t *logo = lv_image_create(idle_cont);
    const lv_image_dsc_t *logo_img = decode_png(logo_png_start, logo_png_end - logo_png_start);
    if (logo_img) {
        lv_image_set_src(logo, logo_img);
    }
    lv_obj_align(logo, LV_ALIGN_CENTER, 0, -70);

    idle_msg = make_label(idle_cont, &lv_font_montserrat_28, 0xffffff);
    lv_label_set_text(idle_msg, "Waiting for the Mac...");
    lv_obj_align(idle_msg, LV_ALIGN_CENTER, 0, 90);

    idle_hint = make_label(idle_cont, &lv_font_montserrat_20, 0x64748b);
    lv_label_set_text(idle_hint, "uv run host/sidebox_host.py");
    lv_obj_align(idle_hint, LV_ALIGN_CENTER, 0, 130);

    // --- Player screen ---
    player_cont = make_fullscreen_cont(scr);
    lv_obj_set_hidden(player_cont, true);

    lv_obj_t *art_box = lv_obj_create(player_cont);
    lv_obj_remove_style_all(art_box);
    lv_obj_set_size(art_box, ART_SIDE, ART_SIDE);
    lv_obj_align(art_box, LV_ALIGN_TOP_MID, 0, 48);
    lv_obj_set_style_radius(art_box, 16, 0);
    lv_obj_set_style_clip_corner(art_box, true, 0);
    lv_obj_set_style_bg_color(art_box, lv_color_hex(0x1e293b), 0);
    lv_obj_set_style_bg_opa(art_box, LV_OPA_COVER, 0);
    lv_obj_set_scrollable(art_box, false);

    lv_obj_t *placeholder = make_label(art_box, &lv_font_montserrat_48, 0x475569);
    lv_label_set_text(placeholder, LV_SYMBOL_AUDIO);
    lv_obj_center(placeholder);

    art_img = lv_image_create(art_box);
    lv_obj_center(art_img);
    lv_obj_set_hidden(art_img, true);

    pause_icon = make_label(art_box, &lv_font_montserrat_48, 0xffffff);
    lv_label_set_text(pause_icon, LV_SYMBOL_PAUSE);
    lv_obj_set_style_bg_color(pause_icon, lv_color_black(), 0);
    lv_obj_set_style_bg_opa(pause_icon, LV_OPA_50, 0);
    lv_obj_set_style_radius(pause_icon, LV_RADIUS_CIRCLE, 0);
    lv_obj_set_style_pad_all(pause_icon, 28, 0);
    lv_obj_center(pause_icon);
    lv_obj_set_hidden(pause_icon, true);

    title_lbl = make_label(player_cont, &lv_font_montserrat_36, 0xffffff);
    lv_obj_set_width(title_lbl, 640);
    lv_label_set_long_mode(title_lbl, LV_LABEL_LONG_MODE_SCROLL_CIRCULAR);
    lv_obj_set_style_text_align(title_lbl, LV_TEXT_ALIGN_CENTER, 0);
    lv_obj_align(title_lbl, LV_ALIGN_TOP_MID, 0, 472);

    artist_lbl = make_label(player_cont, &lv_font_montserrat_28, 0xcbd5e1);
    lv_obj_set_width(artist_lbl, 640);
    lv_label_set_long_mode(artist_lbl, LV_LABEL_LONG_MODE_DOTS);
    lv_obj_set_style_text_align(artist_lbl, LV_TEXT_ALIGN_CENTER, 0);
    lv_obj_align(artist_lbl, LV_ALIGN_TOP_MID, 0, 522);

    album_lbl = make_label(player_cont, &lv_font_montserrat_20, 0x94a3b8);
    lv_obj_set_width(album_lbl, 640);
    lv_label_set_long_mode(album_lbl, LV_LABEL_LONG_MODE_DOTS);
    lv_obj_set_style_text_align(album_lbl, LV_TEXT_ALIGN_CENTER, 0);
    lv_obj_align(album_lbl, LV_ALIGN_TOP_MID, 0, 562);

    bar = lv_bar_create(player_cont);
    lv_obj_set_size(bar, 600, 6);
    lv_obj_align(bar, LV_ALIGN_TOP_MID, 0, 616);
    lv_obj_set_style_bg_color(bar, lv_color_white(), LV_PART_MAIN);
    lv_obj_set_style_bg_opa(bar, LV_OPA_20, LV_PART_MAIN);
    lv_obj_set_style_bg_color(bar, lv_color_white(), LV_PART_INDICATOR);
    lv_obj_set_style_radius(bar, 3, LV_PART_MAIN);
    lv_obj_set_style_radius(bar, 3, LV_PART_INDICATOR);

    pos_lbl = make_label(player_cont, &lv_font_montserrat_20, 0x94a3b8);
    lv_obj_align_to(pos_lbl, bar, LV_ALIGN_OUT_BOTTOM_LEFT, 0, 10);
    dur_lbl = make_label(player_cont, &lv_font_montserrat_20, 0x94a3b8);
    lv_obj_align_to(dur_lbl, bar, LV_ALIGN_OUT_BOTTOM_RIGHT, 0, 10);

    lv_timer_create(tick_cb, 200, NULL);
}

void ui_set_state(const np_state_t *s)
{
    bsp_display_lock(-1);

    // Only touch labels whose text changed: setting the same text restarts the title marquee
    if (strcmp(cur.title, s->title) != 0) {
        lv_label_set_text(title_lbl, s->title);
    }
    if (strcmp(cur.artist, s->artist) != 0) {
        lv_label_set_text(artist_lbl, s->artist);
    }
    if (strcmp(cur.album, s->album) != 0) {
        lv_label_set_text(album_lbl, s->album);
    }
    if (cur.duration_ms != s->duration_ms) {
        char buf[16];
        fmt_time(buf, sizeof(buf), s->duration_ms);
        lv_label_set_text(dur_lbl, buf);
        lv_obj_align_to(dur_lbl, bar, LV_ALIGN_OUT_BOTTOM_RIGHT, 0, 10);
        lv_bar_set_range(bar, 0, s->duration_ms > 0 ? (int32_t)s->duration_ms : 1);
    }
    if (cur.playing != s->playing || !cur.active) {
        lv_obj_set_hidden(pause_icon, s->playing);
        lv_obj_set_style_image_opa(art_img, s->playing ? LV_OPA_COVER : LV_OPA_60, 0);
    }

    cur = *s;
    cur_rx_us = esp_timer_get_time();
    if (cur.active) {
        update_progress();
    }

    bsp_display_unlock();
}

void ui_set_art(const uint8_t *pixels, uint16_t w, uint16_t h, uint32_t bg_rgb)
{
    bsp_display_lock(-1);

    // Alternate between two descriptors (one per art buffer in link.c), so the one being
    // displayed is never modified in place. LVGL's image cache is off (LV_CACHE_DEF_SIZE=0).
    art_dsc_idx ^= 1;
    lv_image_dsc_t *d = &art_dsc[art_dsc_idx];
    *d = (lv_image_dsc_t){
        .header = {
            .magic = LV_IMAGE_HEADER_MAGIC,
            .cf = LV_COLOR_FORMAT_RGB565,
            .w = w,
            .h = h,
            .stride = w * 2,
        },
        .data_size = (uint32_t)w * h * 2,
        .data = pixels,
    };
    lv_image_set_src(art_img, d);
    lv_obj_center(art_img);
    lv_obj_set_hidden(art_img, false);
    art_bg = bg_rgb;
    if (!lv_obj_is_hidden(player_cont)) {
        lv_obj_set_style_bg_color(lv_screen_active(), lv_color_hex(art_bg), 0);
    }

    bsp_display_unlock();
}
