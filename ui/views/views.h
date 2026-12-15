// Every feature view. Add new ones here and to `layout` in ui.c.
#pragma once

#include "view.h"

extern const ui_view_t clock_view;       // Time and date
extern const ui_view_t now_playing_view; // Spotify: art, track info, progress, controls
extern const ui_view_t claude_view;      // Claude plan usage: percent used of each limit
extern const ui_view_t volume_view;      // The Mac's volume: rail and mute
