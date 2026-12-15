// Shared look: colors, fonts, text styles and layout helpers used across views.
// Reuse these before adding new ones. Styles specific to one view live in that view.
#pragma once

#include "lvgl.h"

// Design tokens, named after the ones in design/style.css.
// Colors (0xRRGGBB)
#define THEME_SCREEN   0x07080b // behind everything
#define THEME_TEXT     0xffffff
#define THEME_ON_WHITE 0x0b0c10 // icons and text on a white button
#define THEME_SESSION  0xe8956d
#define THEME_WEEKLY   0x7aa7f0
#define THEME_FABLE    0x6cc9a4
// The others are white at some opacity. Not pre-mixed, because what's behind them varies.
#define THEME_OPA(alpha)     ((lv_opa_t)((alpha) * 255 + 0.5f))
#define THEME_OPA_TEXT_DIM   THEME_OPA(0.68f) // labels, artist, date, times
#define THEME_OPA_SURFACE    THEME_OPA(0.10f) // tiles
#define THEME_OPA_TRACK      THEME_OPA(0.16f) // the unfilled part of a bar
#define THEME_OPA_RAIL       THEME_OPA(0.13f) // the unfilled part of the volume rail, mute button
#define THEME_OPA_MUTED_FILL THEME_OPA(0.30f) // volume fill while muted
// Grid
#define THEME_MARGIN   24 // screen edge to the nearest element
#define THEME_GUTTER   28 // between neighbouring blocks
#define THEME_TILE_PAD 20 // tile edge to the nearest ink inside it

// Colors of the look before design/. Each one goes away with its last user.
#define THEME_BG        0x0b1220 // screen background (top of the gradient)
#define THEME_BG_BOTTOM 0x05070d // bottom of the background gradient
#define THEME_SURFACE   0x1e293b // cards, placeholders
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

void theme_init(void);

// Invisible, non-scrollable container: no background, border or padding
lv_obj_t *theme_cont(lv_obj_t *parent);

// Full-size flex column; children are stacked along `main_place` and centered horizontally
lv_obj_t *theme_column(lv_obj_t *parent, lv_flex_align_t main_place);

lv_obj_t *theme_label(lv_obj_t *parent, const lv_style_t *style, const char *text);

// Rounded, see-through box for a widget (clock, usage). The padding is up to the view.
lv_obj_t *theme_tile(lv_obj_t *parent);

// Round button showing `icon` (an LV_SYMBOL_*, the button's first child). Shrinks while pressed
// and springs back. It's a white icon on nothing: add styles for a background or another icon
// color, also per state. Changes to those colors are animated too. On the way back it grows ~1px
// past `size`: leave that much room in the parent, which clips it.
lv_obj_t *theme_button(lv_obj_t *parent, int32_t size, const char *icon);

// Animation curves (lv_anim_path_cb_t)
int32_t theme_path_spring(const lv_anim_t *a);      // overshoots a little: presses, pops
int32_t theme_path_spring_soft(const lv_anim_t *a); // the same, a bit less
int32_t theme_path_out(const lv_anim_t *a);         // fast start, soft landing: things arriving

// The standard screen background: a vertical gradient from `top` (0xRRGGBB) to THEME_BG_BOTTOM
void theme_set_background(lv_obj_t *obj, uint32_t top);
