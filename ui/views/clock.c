// Clock: the time, and the date under it. Digits that change roll up into place.
//
// Topic: clock. See docs/protocol.md.

#include <stdio.h>
#include <string.h>
#include <time.h>

#include "theme.h"
#include "views.h"

// Numbers from design/style.css: "Tiles" and "Clock" in "Layout", `roll` in "Motion"
#define PAD_TOP       (THEME_TILE_PAD - 1) // the digits' box starts 1px above the tile's padding
#define TIME_H        100 // ends right under the digits, which hides the ones rolling in
#define TIME_INK_Y    1   // puts the digits' baseline where the browser has it, 99px down the box
#define COLON_RAISE   10  // 0.07em. The font's colon sits low next to digits
#define ROLL_FROM     41  // 0.3em
#define ROLL_MS       460
#define ROLL_DELAY_MS 45 // after the digit to its left

#define TIME_CHARS 5 // "12:34"

static lv_obj_t *char_labels[TIME_CHARS]; // one label per character, so each can roll on its own
static lv_obj_t *date_label;

/* --- Motion ------------------------------------------------------------------------------ */

// Fades in on the way up. The curve overshoots, so `y` ends with a moment below 0.
static void roll_exec_cb(void *label, int32_t y)
{
    lv_obj_set_style_translate_y(label, y, 0);
    lv_obj_set_style_opa(label, LV_OPA_COVER - LV_MAX(y, 0) * LV_OPA_COVER / ROLL_FROM, 0);
}

static void roll_in(lv_obj_t *label, uint32_t delay)
{
    lv_anim_t a;
    lv_anim_init(&a);
    lv_anim_set_var(&a, label);
    lv_anim_set_exec_cb(&a, roll_exec_cb); // also runs during the delay, so the digit waits hidden
    lv_anim_set_values(&a, ROLL_FROM, 0);
    lv_anim_set_duration(&a, ROLL_MS);
    lv_anim_set_delay(&a, delay);
    lv_anim_set_bezier3_param(&a, LV_BEZIER_VAL_FLOAT(0.2f), LV_BEZIER_VAL_FLOAT(0.9f),
                              LV_BEZIER_VAL_FLOAT(0.3f), LV_BEZIER_VAL_FLOAT(1.15f));
    lv_anim_set_path_cb(&a, lv_anim_path_custom_bezier3);
    lv_anim_start(&a);
}

/* --- Time and date ----------------------------------------------------------------------- */

// Characters are compared by position from the left, so 9:59 -> 10:00 rolls the whole row
static void show_time(const char *text)
{
    size_t len = strlen(text);
    for (size_t i = 0; i < TIME_CHARS; i++) {
        char c[2] = { i < len ? text[i] : '\0' }; // an empty label takes no room
        if (strcmp(lv_label_get_text(char_labels[i]), c) == 0) {
            continue;
        }
        lv_label_set_text(char_labels[i], c);
        lv_obj_set_style_margin_top(char_labels[i], c[0] == ':' ? -COLON_RAISE : 0, 0);
        roll_in(char_labels[i], i * ROLL_DELAY_MS);
    }
}

static void on_clock(const cJSON *msg)
{
    time_t local = (time_t)ui_json_int(msg, "unix", 0) + ui_json_int(msg, "utc_offset", 0);
    const struct tm *tm = gmtime(&local); // the offset is already in, so no time zone here

    char text[32];
    int hour = tm->tm_hour % 12;
    snprintf(text, sizeof(text), "%d:%02d", hour ? hour : 12, tm->tm_min);
    show_time(text);

    size_t len = strftime(text, sizeof(text), "%A, %b ", tm);
    snprintf(text + len, sizeof(text) - len, "%d", tm->tm_mday); // strftime would pad it
    if (strcmp(lv_label_get_text(date_label), text) != 0) {      // don't redraw it every second
        lv_label_set_text(date_label, text);
    }
}

static void on_message(const char *topic, const cJSON *msg)
{
    if (strcmp(topic, "clock") == 0) {
        on_clock(msg);
    }
}

/* --- Widgets ----------------------------------------------------------------------------- */

static void create(lv_obj_t *root)
{
    lv_obj_t *tile = theme_tile(root);
    lv_obj_set_size(tile, LV_PCT(100), LV_PCT(100));

    // As wide as its characters and centered, like the date
    lv_obj_t *time_row = theme_cont(tile);
    lv_obj_set_size(time_row, LV_SIZE_CONTENT, TIME_H);
    lv_obj_align(time_row, LV_ALIGN_TOP_MID, 0, PAD_TOP);
    lv_obj_set_style_pad_top(time_row, TIME_INK_Y, 0);
    lv_obj_set_flex_flow(time_row, LV_FLEX_FLOW_ROW);
    for (size_t i = 0; i < TIME_CHARS; i++) {
        char_labels[i] = theme_label(time_row, &theme_text_clock, "");
    }

    date_label = theme_label(tile, &theme_text_24_dim, "");
    // Its baseline goes on the tile's padding, not the bottom of its line
    lv_obj_align(date_label, LV_ALIGN_BOTTOM_MID, 0, THEME_FONT_24->base_line - THEME_TILE_PAD);
}

const ui_view_t clock_view = {
    .name = "clock",
    .create = create,
    .on_message = on_message,
};
