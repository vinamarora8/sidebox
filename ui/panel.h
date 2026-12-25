// The panel that a widget opened over the others, with ui_open_panel(). See ui_panel_t in widget.h
// for what it can do. There's at most one, and it's the shell that calls this.
//
// It's in a layer of its own, in front of all pages: nothing clips it, a swipe doesn't move it, and
// the widgets under it stay as they are. How it looks is up to the widget.
#pragma once

#include "widget.h"

// Returns the layer: the parent of the panel's root
lv_obj_t *panel_create(lv_obj_t *screen);

// Open `panel` for the widget in `box`, a theme_box(). `state` is what the panel's callbacks get,
// and `owner` becomes the user data of its root. A panel that's already open is gone at once.
void panel_open(const ui_panel_t *panel, lv_obj_t *box, void *state, void *owner);

// NULL without a panel, or if it's closing already
void *panel_owner(void);

// Where it is on the screen, also while it's closing. False without a panel
bool panel_area(lv_area_t *area);

// It can take its time to close, but the widgets around it can be touched right away
void panel_close(void);

// Gone at once: its widget is about to move or to be deleted, or nobody can see it
void panel_drop(void);
