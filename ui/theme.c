#include "theme.h"

lv_style_t theme_text_20;
lv_style_t theme_text_20_dim;
lv_style_t theme_text_24_dim;
lv_style_t theme_text_40;
lv_style_t theme_text_clock;

lv_style_t theme_text_title;
lv_style_t theme_text_heading;
lv_style_t theme_text_subtitle;
lv_style_t theme_text_caption;
lv_style_t theme_text_hint;

static lv_style_t st_bare, st_tile;
// A style holds one transition, and scale and colors move differently: two styles per state
static lv_style_t st_btn, st_btn_colors, st_btn_pressed, st_btn_pressed_colors;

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

int32_t theme_path_spring(const lv_anim_t *a)
{
    return cubic_bezier(a, 0.3f, 1.7f, 0.5f, 1);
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
static int32_t path_ease(const lv_anim_t *a)
{
    return cubic_bezier(a, 0.25f, 0.1f, 0.25f, 1);
}

/* --- Styles ------------------------------------------------------------------------------ */

static void text_style(lv_style_t *st, const lv_font_t *font, uint32_t color)
{
    lv_style_init(st);
    lv_style_set_text_font(st, font);
    lv_style_set_text_color(st, lv_color_hex(color));
}

// LVGL animates a state change with the transitions of the state it goes *to*, so the pressed
// styles time the press and the others the release.
static void button_styles_init(void)
{
    static const lv_style_prop_t scale[] = { LV_STYLE_TRANSFORM_SCALE_X, LV_STYLE_TRANSFORM_SCALE_Y,
                                             0 };
    static const lv_style_prop_t colors[] = { LV_STYLE_BG_COLOR, LV_STYLE_BG_OPA,
                                              LV_STYLE_TEXT_COLOR, 0 };
    static lv_style_transition_dsc_t press, release, press_colors, release_colors;
    lv_style_transition_dsc_init(&press, scale, theme_path_spring, 60, 0, NULL);
    lv_style_transition_dsc_init(&release, scale, theme_path_spring, 280, 0, NULL);
    lv_style_transition_dsc_init(&press_colors, colors, path_ease, 60, 0, NULL);
    lv_style_transition_dsc_init(&release_colors, colors, path_ease, 200, 0, NULL);

    lv_style_init(&st_btn);
    lv_style_set_radius(&st_btn, LV_RADIUS_CIRCLE);
    lv_style_set_bg_color(&st_btn, lv_color_white());
    lv_style_set_bg_opa(&st_btn, LV_OPA_TRANSP);
    lv_style_set_text_font(&st_btn, THEME_FONT_L);
    lv_style_set_text_color(&st_btn, lv_color_hex(THEME_TEXT));
    lv_style_set_transform_pivot_x(&st_btn, LV_PCT(50));
    lv_style_set_transform_pivot_y(&st_btn, LV_PCT(50));
    lv_style_set_transition(&st_btn, &release);

    lv_style_init(&st_btn_colors);
    lv_style_set_transition(&st_btn_colors, &release_colors);

    lv_style_init(&st_btn_pressed);
    lv_style_set_transform_scale(&st_btn_pressed, LV_SCALE_NONE * 9 / 10);
    lv_style_set_transition(&st_btn_pressed, &press);

    lv_style_init(&st_btn_pressed_colors);
    lv_style_set_transition(&st_btn_pressed_colors, &press_colors);
}

void theme_init(void)
{
    text_style(&theme_text_20, THEME_FONT_20, THEME_TEXT);
    text_style(&theme_text_20_dim, THEME_FONT_20, THEME_TEXT);
    lv_style_set_text_opa(&theme_text_20_dim, THEME_OPA_TEXT_DIM);
    text_style(&theme_text_24_dim, THEME_FONT_24, THEME_TEXT);
    lv_style_set_text_opa(&theme_text_24_dim, THEME_OPA_TEXT_DIM);
    text_style(&theme_text_40, THEME_FONT_40, THEME_TEXT);
    lv_style_set_text_letter_space(&theme_text_40, -1); // -0.02em = -0.8px, but LVGL takes whole px
    text_style(&theme_text_clock, THEME_FONT_CLOCK, THEME_TEXT);

    text_style(&theme_text_title, THEME_FONT_L, THEME_TEXT);
    text_style(&theme_text_heading, THEME_FONT_M, THEME_TEXT);
    text_style(&theme_text_subtitle, THEME_FONT_M, THEME_TEXT_2);
    text_style(&theme_text_caption, THEME_FONT_S, THEME_TEXT_3);
    text_style(&theme_text_hint, THEME_FONT_S, THEME_TEXT_4);

    lv_style_init(&st_bare);
    lv_style_set_bg_opa(&st_bare, LV_OPA_TRANSP);
    lv_style_set_border_width(&st_bare, 0);
    lv_style_set_pad_all(&st_bare, 0);
    lv_style_set_pad_gap(&st_bare, 0);

    lv_style_init(&st_tile);
    lv_style_set_radius(&st_tile, 28);
    lv_style_set_bg_color(&st_tile, lv_color_white());
    lv_style_set_bg_opa(&st_tile, THEME_OPA_SURFACE);

    button_styles_init();
}

/* --- Widgets ----------------------------------------------------------------------------- */

lv_obj_t *theme_cont(lv_obj_t *parent)
{
    lv_obj_t *c = lv_obj_create(parent);
    lv_obj_remove_style_all(c);
    lv_obj_add_style(c, &st_bare, 0);
    lv_obj_set_scrollable(c, false);
    return c;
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

lv_obj_t *theme_tile(lv_obj_t *parent)
{
    lv_obj_t *t = theme_cont(parent);
    lv_obj_add_style(t, &st_tile, 0);
    return t;
}

lv_obj_t *theme_button(lv_obj_t *parent, int32_t size, const char *icon)
{
    lv_obj_t *btn = lv_button_create(parent);
    lv_obj_remove_style_all(btn); // drop LVGL's look, keep the button behavior
    lv_obj_set_size(btn, size, size);
    lv_obj_add_style(btn, &st_btn, 0);
    lv_obj_add_style(btn, &st_btn_colors, 0);
    lv_obj_add_style(btn, &st_btn_pressed, LV_STATE_PRESSED);
    lv_obj_add_style(btn, &st_btn_pressed_colors, LV_STATE_PRESSED);

    lv_obj_t *label = lv_label_create(btn);
    lv_label_set_text(label, icon);
    lv_obj_center(label);
    return btn;
}

void theme_set_background(lv_obj_t *obj, uint32_t top)
{
    lv_obj_set_style_bg_opa(obj, LV_OPA_COVER, 0);
    lv_obj_set_style_bg_color(obj, lv_color_hex(top), 0);
    lv_obj_set_style_bg_grad_color(obj, lv_color_hex(THEME_BG_BOTTOM), 0);
    lv_obj_set_style_bg_grad_dir(obj, LV_GRAD_DIR_VER, 0);
}
