// Every widget. Add new ones here and to `widgets` in ui.c.
#pragma once

#include "widget.h"

extern const ui_widget_t clock_widget;            // Time and date
extern const ui_widget_t player_widget;           // Spotify: art, track info, progress, controls
extern const ui_widget_t claude_widget;           // Claude plan usage: percent left of each limit
extern const ui_widget_t volume_rail_widget;      // The Mac's volume
extern const ui_widget_t volume_mute_widget;      // Mute button for it
extern const ui_widget_t macro_mic_widget;        // Macro button: mute the microphone
extern const ui_widget_t macro_awake_widget;      // Macro button: keep the Mac awake
extern const ui_widget_t macro_screenshot_widget; // Macro button: take a screenshot
extern const ui_widget_t macro_lock_widget;       // Macro button: lock the Mac
extern const ui_widget_t github_widget;           // GitHub notifications: unread and read
extern const ui_widget_t slack_widget;            // Slack: unread mentions, per workspace
