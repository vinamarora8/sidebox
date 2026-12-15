// Every feature view. Add new ones here and to `layout` in ui.c.
#pragma once

#include "view.h"

extern const ui_view_t backdrop_view;         // The album art, blurred, behind everything
extern const ui_view_t clock_view;            // Time and date
extern const ui_view_t now_playing_view;      // Spotify: art, track info, progress, controls
extern const ui_view_t claude_view;           // Claude plan usage: percent left of each limit
extern const ui_view_t volume_rail_view;      // The Mac's volume
extern const ui_view_t volume_mute_view;      // Mute button for it
extern const ui_view_t macro_mic_view;        // Macro button: mute the microphone
extern const ui_view_t macro_awake_view;      // Macro button: keep the Mac awake
extern const ui_view_t macro_screenshot_view; // Macro button: take a screenshot
extern const ui_view_t macro_lock_view;       // Macro button: lock the Mac
