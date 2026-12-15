// Shared look: colors, fonts, text styles and layout helpers used across views.
// Reuse these before adding new ones. Styles specific to one view live in that view.
#pragma once

#include "lvgl.h"

// Colors (0xRRGGBB)
#define THEME_BG        0x0b1220 // screen background (top of the gradient)
#define THEME_BG_BOTTOM 0x05070d // bottom of the background gradient
#define THEME_SURFACE   0x1e293b // cards, placeholders
#define THEME_TEXT      0xffffff // primary text
#define THEME_TEXT_2    0xcbd5e1 // secondary text
#define THEME_TEXT_3    0x94a3b8 // captions
#define THEME_TEXT_4    0x64748b // hints
#define THEME_ICON_DIM  0x475569 // placeholder icons

// Fonts. Each one must be enabled in firmware/sdkconfig.defaults and sim/lv_conf.h.
#define THEME_FONT_XL (&lv_font_montserrat_48)
#define THEME_FONT_L  (&lv_font_montserrat_36)
#define THEME_FONT_M  (&lv_font_montserrat_28)
#define THEME_FONT_S  (&lv_font_montserrat_20)
#define THEME_FONT_XS (&lv_font_montserrat_14)

// Text styles (font + color only, so views can add their own layout styles on top)
extern lv_style_t theme_text_title;    // L, primary
extern lv_style_t theme_text_heading;  // M, primary
extern lv_style_t theme_text_subtitle; // M, secondary
extern lv_style_t theme_text_caption;  // S, tertiary
extern lv_style_t theme_text_hint;     // S, hint

// Round icon button (e.g. next track, mute): just the icon, highlighted while pressed
extern lv_style_t theme_icon_button;
extern lv_style_t theme_icon_button_pressed;

void theme_init(void);

// Invisible, non-scrollable container: no background, border or padding
lv_obj_t *theme_cont(lv_obj_t *parent);

// Full-size flex column; children are stacked along `main_place` and centered horizontally
lv_obj_t *theme_column(lv_obj_t *parent, lv_flex_align_t main_place);

lv_obj_t *theme_label(lv_obj_t *parent, const lv_style_t *style, const char *text);

// A button showing `icon` (an LV_SYMBOL_*), with `style` and `pressed` instead of LVGL's look.
// The icon label is the button's first child.
lv_obj_t *theme_button(lv_obj_t *parent, const char *icon, const lv_style_t *style,
                       const lv_style_t *pressed);

// The standard screen background: a vertical gradient from `top` (0xRRGGBB) to THEME_BG_BOTTOM
void theme_set_background(lv_obj_t *obj, uint32_t top);
