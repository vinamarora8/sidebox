// Claude plan usage: the percent used of each limit, one row per limit.
//
// Topic: claude.usage. See docs/protocol.md.

#include <string.h>

#include "theme.h"
#include "views.h"

#define UNKNOWN (-1) // the Mac has no number for this limit: empty bar, no text

/* --- Model ------------------------------------------------------------------------------- */

typedef struct {
    const char *key; // field in claude.usage
    const char *label;
    uint32_t color;
    lv_subject_t *percent; // 0..100, or UNKNOWN
} limit_t;

static limit_t limits[] = {
    { .key = "session", .label = "Session", .color = THEME_SESSION },
    { .key = "weekly", .label = "Weekly", .color = THEME_WEEKLY },
    { .key = "fable", .label = "Fable", .color = THEME_FABLE },
};
#define LIMIT_COUNT (sizeof(limits) / sizeof(limits[0]))

static void model_init(void)
{
    for (size_t i = 0; i < LIMIT_COUNT; i++) {
        limits[i].percent = lv_subject_create(LV_SUBJECT_TYPE_INT);
        lv_subject_set_int(limits[i].percent, UNKNOWN);
    }
}

static void on_message(const char *topic, const cJSON *msg)
{
    if (strcmp(topic, "claude.usage") != 0) {
        return;
    }
    for (size_t i = 0; i < LIMIT_COUNT; i++) {
        lv_subject_set_int(limits[i].percent, ui_json_int(msg, limits[i].key, UNKNOWN));
    }
}

/* --- Widgets ----------------------------------------------------------------------------- */

static lv_style_t st_tile, st_head, st_bar_track, st_bar_fill;

static void styles_init(void)
{
    lv_style_init(&st_tile);
    lv_style_set_pad_hor(&st_tile, THEME_TILE_PAD);
    lv_style_set_pad_top(&st_tile, THEME_TILE_PAD - 3); // text sits a few px inside its line
    lv_style_set_pad_bottom(&st_tile, THEME_TILE_PAD);

    lv_style_init(&st_head);
    lv_style_set_width(&st_head, LV_PCT(100));
    lv_style_set_height(&st_head, 22);
    lv_style_set_pad_top(&st_head, 2); // puts the text's baseline where the design has it

    lv_style_init(&st_bar_track);
    lv_style_set_width(&st_bar_track, LV_PCT(100));
    lv_style_set_height(&st_bar_track, 8);
    lv_style_set_margin_top(&st_bar_track, 6);
    lv_style_set_radius(&st_bar_track, 4);
    lv_style_set_bg_color(&st_bar_track, lv_color_white());
    lv_style_set_bg_opa(&st_bar_track, THEME_OPA_TRACK);

    lv_style_init(&st_bar_fill);
    lv_style_set_radius(&st_bar_fill, 4);
    lv_style_set_bg_opa(&st_bar_fill, LV_OPA_COVER);
}

static void show_percent(lv_observer_t *observer, lv_subject_t *subject)
{
    lv_obj_t *label = lv_observer_get_target_obj(observer);
    int32_t percent = lv_subject_get_int(subject);
    if (percent == UNKNOWN) {
        lv_label_set_text(label, "");
    } else {
        lv_label_set_text_fmt(label, "%d%%", (int)percent);
    }
}

// Label and value on one line, the bar under them
static lv_obj_t *build_row(lv_obj_t *parent, const limit_t *limit)
{
    lv_obj_t *row = theme_cont(parent);
    lv_obj_set_size(row, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_flex_flow(row, LV_FLEX_FLOW_COLUMN);

    lv_obj_t *head = theme_cont(row);
    lv_obj_add_style(head, &st_head, 0);
    theme_label(head, &theme_text_20_dim, limit->label);
    lv_obj_t *value = theme_label(head, &theme_text_20, "");
    lv_obj_align(value, LV_ALIGN_TOP_RIGHT, 0, 0);
    lv_subject_add_observer_obj(limit->percent, show_percent, value, NULL);

    lv_obj_t *bar = lv_bar_create(row); // its range is 0..100 and clamps, so UNKNOWN is empty
    lv_obj_remove_style_all(bar);
    lv_obj_add_style(bar, &st_bar_track, LV_PART_MAIN);
    lv_obj_add_style(bar, &st_bar_fill, LV_PART_INDICATOR);
    lv_obj_set_style_bg_color(bar, lv_color_hex(limit->color), LV_PART_INDICATOR);
    lv_bar_bind_value(bar, limit->percent);
    return row;
}

static void create(lv_obj_t *root)
{
    model_init();
    styles_init();

    lv_obj_t *tile = theme_tile(root);
    lv_obj_add_style(tile, &st_tile, 0);
    lv_obj_set_size(tile, LV_PCT(100), LV_PCT(100));
    for (size_t i = 0; i < LIMIT_COUNT; i++) {
        lv_obj_t *row = build_row(tile, &limits[i]);
        // 47.5px apart, rounded up like a browser does. Flex would round every gap down.
        lv_obj_set_y(row, (95 * (int32_t)i + 1) / 2);
    }
}

const ui_view_t claude_view = {
    .name = "claude",
    .create = create,
    .on_message = on_message,
};
