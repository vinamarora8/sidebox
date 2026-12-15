#include "theme.h"

lv_style_t theme_text_title;
lv_style_t theme_text_heading;
lv_style_t theme_text_subtitle;
lv_style_t theme_text_caption;
lv_style_t theme_text_hint;
lv_style_t theme_icon_button;
lv_style_t theme_icon_button_pressed;

static lv_style_t st_bare;

static void text_style(lv_style_t *st, const lv_font_t *font, uint32_t color)
{
    lv_style_init(st);
    lv_style_set_text_font(st, font);
    lv_style_set_text_color(st, lv_color_hex(color));
}

void theme_init(void)
{
    text_style(&theme_text_title, THEME_FONT_L, THEME_TEXT);
    text_style(&theme_text_heading, THEME_FONT_M, THEME_TEXT);
    text_style(&theme_text_subtitle, THEME_FONT_M, THEME_TEXT_2);
    text_style(&theme_text_caption, THEME_FONT_S, THEME_TEXT_3);
    text_style(&theme_text_hint, THEME_FONT_S, THEME_TEXT_4);

    lv_style_init(&theme_icon_button);
    lv_style_set_size(&theme_icon_button, 80, 80);
    lv_style_set_radius(&theme_icon_button, LV_RADIUS_CIRCLE);
    lv_style_set_bg_color(&theme_icon_button, lv_color_white());
    lv_style_set_bg_opa(&theme_icon_button, LV_OPA_TRANSP);
    lv_style_set_text_font(&theme_icon_button, THEME_FONT_L);
    lv_style_set_text_color(&theme_icon_button, lv_color_hex(THEME_TEXT));
    lv_style_init(&theme_icon_button_pressed);
    lv_style_set_bg_opa(&theme_icon_button_pressed, LV_OPA_20);

    lv_style_init(&st_bare);
    lv_style_set_bg_opa(&st_bare, LV_OPA_TRANSP);
    lv_style_set_border_width(&st_bare, 0);
    lv_style_set_pad_all(&st_bare, 0);
    lv_style_set_pad_gap(&st_bare, 0);
}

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

lv_obj_t *theme_button(lv_obj_t *parent, const char *icon, const lv_style_t *style,
                       const lv_style_t *pressed)
{
    lv_obj_t *btn = lv_button_create(parent);
    lv_obj_remove_style_all(btn); // drop the theme's look, keep the button behavior
    lv_obj_add_style(btn, style, 0);
    lv_obj_add_style(btn, pressed, LV_STATE_PRESSED);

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
