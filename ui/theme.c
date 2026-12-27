#include "theme.h"

// From design/theme.js
#define SLOP_PX   20 // a finger this far outside a button still counts as on it
#define BADGE_MAX 99 // what a badge has room for. Above that it says "99+"

#define BADGE_SIDE 36

lv_style_t theme_text_20;
lv_style_t theme_text_20_dim;
lv_style_t theme_text_24_dim;
lv_style_t theme_text_40;
lv_style_t theme_text_clock;

static lv_style_t st_bare, st_tile, st_panel;
// A style holds one transition, and scale and colors move differently: two styles per state
static lv_style_t st_btn, st_btn_colors, st_btn_pressed, st_btn_pressed_colors;
static lv_style_t st_glass_btn, st_glass_btn_on;
static lv_style_t st_badge;

/* --- Motion ------------------------------------------------------------------------------ */

// A CSS cubic-bezier(). y1 and y2 may be above 1: LVGL's evaluator handles the overshoot.
// A style transition can't carry the curve's parameters, hence one callback per curve.
static int32_t cubic_bezier(const lv_anim_t *a, float x1, float y1, float x2, float y2)
{
    lv_anim_t curve = *a;
    lv_anim_set_bezier3_param(&curve, LV_BEZIER_VAL_FLOAT(x1), LV_BEZIER_VAL_FLOAT(y1),
                              LV_BEZIER_VAL_FLOAT(x2), LV_BEZIER_VAL_FLOAT(y2));
    return lv_anim_path_custom_bezier3(&curve);
}

int32_t theme_path_spring_soft(const lv_anim_t *a)
{
    return cubic_bezier(a, 0.3f, 1.6f, 0.5f, 1);
}

int32_t theme_path_out(const lv_anim_t *a)
{
    return cubic_bezier(a, 0.2f, 0.9f, 0.3f, 1);
}

// CSS `ease`: what a CSS transition uses when it doesn't name a curve
int32_t theme_path_ease(const lv_anim_t *a)
{
    return cubic_bezier(a, 0.25f, 0.1f, 0.25f, 1);
}

void theme_animate(lv_obj_t *obj, lv_anim_exec_xcb_t exec_cb, int32_t from, int32_t to, uint32_t ms,
                   lv_anim_path_cb_t path)
{
    lv_anim_t a;
    lv_anim_init(&a);
    lv_anim_set_var(&a, obj);
    lv_anim_set_exec_cb(&a, exec_cb);
    lv_anim_set_values(&a, from, to);
    lv_anim_set_duration(&a, ms);
    lv_anim_set_path_cb(&a, path);
    lv_anim_start(&a);
}

static void opa_cb(void *obj, int32_t opa)
{
    lv_obj_set_style_opa(obj, (lv_opa_t)opa, 0);
}

void theme_fade(lv_obj_t *obj, lv_opa_t opa, uint32_t ms)
{
    theme_animate(obj, opa_cb, lv_obj_get_style_opa(obj, 0), opa, ms, theme_path_ease);
}

/* --- Styles ------------------------------------------------------------------------------ */

static void text_style(lv_style_t *st, const lv_font_t *font, lv_opa_t opa)
{
    lv_style_init(st);
    lv_style_set_text_font(st, font);
    lv_style_set_text_color(st, lv_color_hex(THEME_TEXT));
    lv_style_set_text_opa(st, opa);
}

// LVGL animates a state change with the transitions of the state it goes *to*, so the pressed
// colors time the press and the others the release. The scale moves the same both ways.
static void button_styles_init(void)
{
    static const lv_style_prop_t scale[] = { LV_STYLE_TRANSFORM_SCALE_X, LV_STYLE_TRANSFORM_SCALE_Y,
                                             0 };
    static const lv_style_prop_t colors[] = { LV_STYLE_BG_COLOR, LV_STYLE_BG_OPA,
                                              LV_STYLE_TEXT_COLOR, LV_STYLE_TEXT_OPA, 0 };
    static lv_style_transition_dsc_t grow, press_colors, release_colors;
    lv_style_transition_dsc_init(&grow, scale, theme_path_spring_soft, 260, 0, NULL);
    lv_style_transition_dsc_init(&press_colors, colors, theme_path_ease, 60, 0, NULL);
    lv_style_transition_dsc_init(&release_colors, colors, theme_path_ease, 200, 0, NULL);

    lv_style_init(&st_btn);
    lv_style_set_radius(&st_btn, LV_RADIUS_CIRCLE);
    lv_style_set_bg_color(&st_btn, lv_color_white());
    lv_style_set_bg_opa(&st_btn, LV_OPA_TRANSP);
    lv_style_set_text_color(&st_btn, lv_color_hex(THEME_TEXT));
    lv_style_set_transform_pivot_x(&st_btn, LV_PCT(50));
    lv_style_set_transform_pivot_y(&st_btn, LV_PCT(50));
    lv_style_set_transition(&st_btn, &grow);

    lv_style_init(&st_btn_colors);
    lv_style_set_transition(&st_btn_colors, &release_colors);

    lv_style_init(&st_btn_pressed);
    lv_style_set_transform_scale(&st_btn_pressed, LV_SCALE_NONE * 11 / 10);

    lv_style_init(&st_btn_pressed_colors);
    lv_style_set_transition(&st_btn_pressed_colors, &press_colors);

    lv_style_init(&st_glass_btn);
    lv_style_set_bg_color(&st_glass_btn, lv_color_hex(THEME_GLASS));
    lv_style_set_bg_opa(&st_glass_btn, THEME_OPA_RAIL);

    lv_style_init(&st_glass_btn_on);
    lv_style_set_bg_color(&st_glass_btn_on, lv_color_white());
    lv_style_set_bg_opa(&st_glass_btn_on, LV_OPA_COVER);
    lv_style_set_text_color(&st_glass_btn_on, lv_color_hex(THEME_ON_WHITE));
}

static void badge_style_init(void)
{
    lv_style_init(&st_badge);
    lv_style_set_min_width(&st_badge, BADGE_SIDE);
    lv_style_set_height(&st_badge, BADGE_SIDE);
    lv_style_set_pad_hor(&st_badge, 8);
    lv_style_set_pad_top(&st_badge, (BADGE_SIDE - lv_font_get_line_height(THEME_FONT_24)) / 2);
    lv_style_set_radius(&st_badge, LV_RADIUS_CIRCLE);
    lv_style_set_bg_opa(&st_badge, LV_OPA_COVER);
    lv_style_set_text_font(&st_badge, THEME_FONT_24);
    lv_style_set_text_align(&st_badge, LV_TEXT_ALIGN_CENTER);
}

void theme_init(void)
{
    text_style(&theme_text_20, THEME_FONT_20, LV_OPA_COVER);
    text_style(&theme_text_20_dim, THEME_FONT_20, THEME_OPA_TEXT_DIM);
    text_style(&theme_text_24_dim, THEME_FONT_24, THEME_OPA_TEXT_DIM);
    text_style(&theme_text_40, THEME_FONT_40, LV_OPA_COVER);
    lv_style_set_text_letter_space(&theme_text_40, -1);
    text_style(&theme_text_clock, THEME_FONT_CLOCK, LV_OPA_COVER);

    lv_style_init(&st_bare);
    lv_style_set_bg_opa(&st_bare, LV_OPA_TRANSP);
    lv_style_set_border_width(&st_bare, 0);
    lv_style_set_pad_all(&st_bare, 0);
    lv_style_set_pad_gap(&st_bare, 0);

    lv_style_init(&st_tile);
    lv_style_set_radius(&st_tile, 28);
    lv_style_set_bg_color(&st_tile, lv_color_hex(THEME_GLASS));
    lv_style_set_bg_opa(&st_tile, THEME_OPA_SURFACE);
    lv_style_init(&st_panel);
    lv_style_set_radius(&st_panel, 28);
    lv_style_set_bg_color(&st_panel, lv_color_hex(THEME_PANEL));
    lv_style_set_bg_opa(&st_panel, THEME_OPA_PANEL);

    button_styles_init();
    badge_style_init();
}

/* --- Objects ----------------------------------------------------------------------------- */

lv_obj_t *theme_cont(lv_obj_t *parent)
{
    lv_obj_t *c = lv_obj_create(parent);
    lv_obj_remove_style_all(c);
    lv_obj_add_style(c, &st_bare, 0);
    lv_obj_set_scrollable(c, false);
    return c;
}

lv_obj_t *theme_box(lv_obj_t *parent, int32_t x, int32_t y, int32_t w, int32_t h)
{
    lv_obj_t *box = theme_cont(parent);
    theme_box_set_pos(box, x, y);
    lv_obj_set_size(box, w + 2 * THEME_ROOM, h + 2 * THEME_ROOM);
    lv_obj_set_style_pad_all(box, THEME_ROOM, 0);
    lv_obj_set_clickable(box, false);
    return box;
}

void theme_box_set_pos(lv_obj_t *box, int32_t x, int32_t y)
{
    lv_obj_set_pos(box, x - THEME_ROOM, y - THEME_ROOM);
}

lv_obj_t *theme_column(lv_obj_t *parent, lv_flex_align_t main_place)
{
    lv_obj_t *c = theme_cont(parent);
    lv_obj_set_size(c, LV_PCT(100), LV_PCT(100));
    lv_obj_set_flex_flow(c, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(c, main_place, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    return c;
}

lv_obj_t *theme_label(lv_obj_t *parent, const lv_style_t *style, const char *text)
{
    lv_obj_t *l = lv_label_create(parent);
    lv_obj_add_style(l, style, 0);
    lv_label_set_text(l, text);
    return l;
}

lv_obj_t *theme_icon(lv_obj_t *parent, const theme_icon_t *icon)
{
    lv_obj_t *label = lv_label_create(parent);
    lv_obj_set_style_text_font(label, icon->font, 0);
    lv_label_set_text(label, icon->text);
    lv_obj_center(label);
    return label;
}

lv_obj_t *theme_tile(lv_obj_t *parent)
{
    lv_obj_t *t = theme_cont(parent);
    lv_obj_add_style(t, &st_tile, 0);
    return t;
}

lv_obj_t *theme_panel(lv_obj_t *root)
{
    lv_obj_t *box = theme_cont(root);
    lv_obj_add_style(box, &st_panel, 0);
    lv_obj_set_size(box, LV_PCT(100), LV_PCT(100));
    return box;
}

bool theme_finger_on(lv_event_t *e)
{
    lv_point_t finger;
    lv_indev_get_point(lv_event_get_indev(e), &finger);
    lv_area_t box; // as laid out: a pressed button is drawn bigger
    lv_obj_get_coords(lv_event_get_current_target_obj(e), &box);
    lv_area_increase(&box, SLOP_PX, SLOP_PX);
    return finger.x >= box.x1 && finger.x <= box.x2 && finger.y >= box.y1 && finger.y <= box.y2;
}

// LVGL keeps a button pressed wherever the finger goes, and clicks it on release. Turning that off
// (lv_obj_set_press_lock) isn't enough: there would be no slop around the button, and the object
// the finger was dragged onto would get the release.
static void button_pressing_cb(lv_event_t *e)
{
    lv_obj_set_state(lv_event_get_current_target_obj(e), LV_STATE_PRESSED, theme_finger_on(e));
}

// Added before the widget's own callbacks, so it runs first and can keep the click from them
static void button_clicked_cb(lv_event_t *e)
{
    if (!theme_finger_on(e)) {
        lv_event_stop_processing(e);
    }
}

lv_obj_t *theme_button(lv_obj_t *parent, int32_t size, const theme_icon_t *icon)
{
    lv_obj_t *btn = lv_button_create(parent);
    lv_obj_remove_style_all(btn); // drop LVGL's look, keep the button behavior
    lv_obj_set_size(btn, size, size);
    lv_obj_add_style(btn, &st_btn, 0);
    lv_obj_add_style(btn, &st_btn_colors, 0);
    lv_obj_add_style(btn, &st_btn_pressed, LV_STATE_PRESSED);
    lv_obj_add_style(btn, &st_btn_pressed_colors, LV_STATE_PRESSED);
    lv_obj_add_event_cb(btn, button_pressing_cb, LV_EVENT_PRESSING, NULL);
    lv_obj_add_event_cb(btn, button_clicked_cb, LV_EVENT_CLICKED, NULL);

    if (icon) {
        theme_icon(btn, icon);
    }
    return btn;
}

lv_obj_t *theme_glass_button(lv_obj_t *parent, int32_t size, const theme_icon_t *icon)
{
    lv_obj_t *btn = theme_button(parent, size, icon);
    lv_obj_add_style(btn, &st_glass_btn, 0);
    lv_obj_add_style(btn, &st_glass_btn_on, LV_STATE_CHECKED);
    return btn;
}

void theme_set_enabled(lv_obj_t *obj, bool enabled)
{
    lv_obj_set_disabled(obj, !enabled);
}

static void show_count(lv_observer_t *observer, lv_subject_t *subject)
{
    lv_obj_t *badge = lv_observer_get_target_obj(observer);
    int32_t count = lv_subject_get_int(subject);
    lv_obj_set_hidden(badge, count == 0);
    if (count > BADGE_MAX) {
        lv_label_set_text_fmt(badge, "%d+", BADGE_MAX);
    } else {
        lv_label_set_text_fmt(badge, "%d", (int)count);
    }
}

lv_obj_t *theme_badge(lv_obj_t *btn, lv_align_t corner, uint32_t color, uint32_t text_color,
                      lv_subject_t *count)
{
    lv_obj_t *badge = theme_label(btn, &st_badge, "");
    lv_obj_set_style_bg_color(badge, lv_color_hex(color), 0);
    lv_obj_set_style_text_color(badge, lv_color_hex(text_color), 0);
    lv_obj_align(badge, corner, 0, 0);
    lv_subject_add_observer_obj(count, show_count, badge, NULL);
    return badge;
}

void theme_set_background(lv_obj_t *obj, uint32_t top)
{
    lv_obj_set_style_bg_opa(obj, LV_OPA_COVER, 0);
    lv_obj_set_style_bg_color(obj, lv_color_hex(top), 0);
    lv_obj_set_style_bg_grad_color(obj, lv_color_hex(THEME_BG_BOTTOM), 0);
    lv_obj_set_style_bg_grad_dir(obj, LV_GRAD_DIR_VER, 0);
}
