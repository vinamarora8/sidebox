// Claude plan usage: the percent left of each limit, one row per limit. The pace bar across each
// usage bar marks what would be left if usage were spread evenly over the limit's window. The Mac
// can also send the percent used, for both: nothing is different here then.
//
// Topic: claude.usage. See docs/widgets/claude-usage.md.

#include <string.h>

#include "theme.h"
#include "widget.h"

#define PACE_OVERHANG 3 // how far the pace bar goes past the usage bar, above and below

#define UNKNOWN (-1) // the Mac has no number: empty bar and no text, or no pace bar

/* --- Model ------------------------------------------------------------------------------- */

typedef struct {
    const char *key; // field in claude.usage, and in its `pace`
    const char *label;
    uint32_t color;
} limit_t;

static const limit_t limits[] = {
    { .key = "session", .label = "Session", .color = THEME_SESSION },
    { .key = "weekly", .label = "Weekly", .color = THEME_WEEKLY },
    { .key = "fable", .label = "Fable", .color = THEME_FABLE },
};
#define LIMIT_COUNT (sizeof(limits) / sizeof(limits[0]))

typedef struct {                        // in the order of `limits`
    lv_subject_t *percent[LIMIT_COUNT]; // 0..100, or UNKNOWN
    lv_subject_t *pace[LIMIT_COUNT];    // the same
} usage_t;

static lv_subject_t *unknown_percent(void)
{
    lv_subject_t *subject = lv_subject_create(LV_SUBJECT_TYPE_INT);
    lv_subject_set_int(subject, UNKNOWN);
    return subject;
}

static void model_init(usage_t *usage)
{
    for (size_t i = 0; i < LIMIT_COUNT; i++) {
        usage->percent[i] = unknown_percent();
        usage->pace[i] = unknown_percent();
    }
}

static void destroy(void *state)
{
    usage_t *usage = state;
    for (size_t i = 0; i < LIMIT_COUNT; i++) {
        lv_subject_delete(usage->percent[i]);
        lv_subject_delete(usage->pace[i]);
    }
}

static void on_message(void *state, const char *topic, const cJSON *msg)
{
    usage_t *usage = state;
    if (strcmp(topic, "claude.usage") != 0) {
        return;
    }
    const cJSON *pace = cJSON_GetObjectItemCaseSensitive(msg, "pace");
    for (size_t i = 0; i < LIMIT_COUNT; i++) {
        lv_subject_set_int(usage->percent[i], ui_json_int(msg, limits[i].key, UNKNOWN));
        lv_subject_set_int(usage->pace[i], ui_json_int(pace, limits[i].key, UNKNOWN));
    }
}

/* --- Objects ----------------------------------------------------------------------------- */

static lv_style_t st_tile, st_row, st_head, st_bar_track, st_bar_fill, st_pace;

static void styles_init(void)
{
    static bool done;
    if (done) { // by another copy
        return;
    }
    done = true;

    lv_style_init(&st_tile);
    lv_style_set_pad_hor(&st_tile, THEME_TILE_PAD);
    lv_style_set_pad_top(&st_tile, THEME_TILE_PAD - 3); // text sits a few px inside its line
    lv_style_set_pad_bottom(&st_tile, THEME_TILE_PAD);

    lv_style_init(&st_row);
    lv_style_set_width(&st_row, LV_PCT(100));
    lv_style_set_height(&st_row, LV_SIZE_CONTENT);
    lv_style_set_pad_bottom(&st_row, PACE_OVERHANG); // a row clips what's outside of it

    lv_style_init(&st_head);
    lv_style_set_width(&st_head, LV_PCT(100));
    lv_style_set_height(&st_head, 22);
    lv_style_set_pad_top(&st_head, 2); // puts the text's baseline where the design has it

    lv_style_init(&st_bar_track);
    lv_style_set_width(&st_bar_track, LV_PCT(100));
    lv_style_set_height(&st_bar_track, 8);
    lv_style_set_margin_top(&st_bar_track, 6);
    lv_style_set_radius(&st_bar_track, 4);
    lv_style_set_bg_color(&st_bar_track, lv_color_hex(THEME_GLASS));
    lv_style_set_bg_opa(&st_bar_track, THEME_OPA_TRACK);

    lv_style_init(&st_bar_fill);
    lv_style_set_radius(&st_bar_fill, 4);
    lv_style_set_bg_opa(&st_bar_fill, LV_OPA_COVER);

    lv_style_init(&st_pace);
    lv_style_set_align(&st_pace, LV_ALIGN_BOTTOM_LEFT);
    lv_style_set_y(&st_pace, PACE_OVERHANG);
    lv_style_set_width(&st_pace, 3);
    lv_style_set_height(&st_pace, 8 + 2 * PACE_OVERHANG);
    lv_style_set_radius(&st_pace, LV_RADIUS_CIRCLE);
    lv_style_set_bg_color(&st_pace, lv_color_hex(THEME_TEXT));
    lv_style_set_bg_opa(&st_pace, LV_OPA_COVER);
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

static void show_pace(lv_observer_t *observer, lv_subject_t *subject)
{
    lv_obj_t *bar = lv_observer_get_target_obj(observer);
    int32_t pace = lv_subject_get_int(subject);
    lv_obj_set_hidden(bar, pace == UNKNOWN);
    if (pace != UNKNOWN) {
        lv_obj_set_x(bar, LV_PCT(pace));
        lv_obj_set_style_translate_x(bar, LV_PCT(-pace), 0); // stays on the usage bar at 0 and 100
    }
}

static void build_pace_bar(lv_obj_t *row, lv_subject_t *pace)
{
    lv_obj_t *bar = theme_cont(row);
    lv_obj_add_style(bar, &st_pace, 0);
    lv_obj_set_floating(bar, true); // lies over the row's column
    lv_subject_add_observer_obj(pace, show_pace, bar, NULL);
}

// Label and value on one line, the bar under them
static lv_obj_t *build_row(lv_obj_t *parent, const limit_t *limit, lv_subject_t *percent,
                           lv_subject_t *pace)
{
    lv_obj_t *row = theme_cont(parent);
    lv_obj_add_style(row, &st_row, 0);
    lv_obj_set_flex_flow(row, LV_FLEX_FLOW_COLUMN);

    lv_obj_t *head = theme_cont(row);
    lv_obj_add_style(head, &st_head, 0);
    theme_label(head, &theme_text_20_dim, limit->label);
    lv_obj_t *value = theme_label(head, &theme_text_20, "");
    lv_obj_align(value, LV_ALIGN_TOP_RIGHT, 0, 0);
    lv_subject_add_observer_obj(percent, show_percent, value, NULL);

    lv_obj_t *bar = lv_bar_create(row); // its range is 0..100 and clamps, so UNKNOWN is empty
    lv_obj_remove_style_all(bar);
    lv_obj_add_style(bar, &st_bar_track, LV_PART_MAIN);
    lv_obj_add_style(bar, &st_bar_fill, LV_PART_INDICATOR);
    lv_obj_set_style_bg_color(bar, lv_color_hex(limit->color), LV_PART_INDICATOR);
    lv_bar_bind_value(bar, percent);
    build_pace_bar(row, pace);
    return row;
}

static void create(lv_obj_t *root, void *state)
{
    usage_t *usage = state;
    model_init(usage);
    styles_init();

    lv_obj_t *tile = theme_tile(root);
    lv_obj_add_style(tile, &st_tile, 0);
    lv_obj_set_size(tile, LV_PCT(100), LV_PCT(100));
    for (size_t i = 0; i < LIMIT_COUNT; i++) {
        lv_obj_t *row = build_row(tile, &limits[i], usage->percent[i], usage->pace[i]);
        // 54.5px apart, rounded up like a browser does. Flex would round every gap down.
        lv_obj_set_y(row, (109 * (int32_t)i + 1) / 2);
    }
}

const ui_widget_t claude_widget = {
    .type = "claude",
    .w = 252,
    .h = 182,
    .state_size = sizeof(usage_t),
    .create = create,
    .destroy = destroy,
    .on_message = on_message,
};
