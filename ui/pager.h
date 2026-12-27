// Pages of widgets: swiping sideways goes to the next or previous one, and dots under the widgets
// show which one it is.
//
// All pages are next to each other on one wide strip, which moves behind the screen. Neither the
// widgets nor the Mac know which page is on the screen: all of them stay built and up to date.
//
// When a swipe starts on a widget, its touch ends with LV_EVENT_INDEV_RESET, just like when the
// layout changes under the finger. One with drags of its own keeps them with UI_FLAG_OWN_DRAGS
// (see widget.h).
#pragma once

#include "pictures.h"

#define MAX_PAGES 10 // as in host/sidebox_host/layout_file.py

// Build the pages, with the backdrop behind them. Returns the strip with all of them: the parent
// for the widgets. `platform` must outlive the UI.
lv_obj_t *pager_create(lv_obj_t *screen, const ui_pictures_t *platform);

// Put a widget on a page. `x` and `y` are from that page's top left corner.
void pager_place(lv_obj_t *widget, int32_t page, int32_t x, int32_t y);

// How many pages there are now. If the one on the screen is gone, it shows the last one. Ends a
// swipe.
void pager_set_count(int32_t count);

// End a swipe at once: the page it came from is back, or the one it was already landing on.
void pager_drop(void);
