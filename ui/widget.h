// Interface between the shell (ui.c) and the widgets (widgets/*/widget.c).
//
// A widget is one self-contained thing on the dashboard: it builds its own objects (LVGL's labels,
// buttons, ...), keeps its own state (LVGL subjects), handles the topics it cares about and sends
// actions. Widgets never reach into each other; everything goes through messages.
//
// A ui_widget_t is one kind of widget. It can be on the screen any number of times, and each copy
// has its own objects and its own `state`: nothing about a copy may be in a `static`. What's the
// same for all of them may, like styles. LVGL wants those initialized only once, not per copy.
//
// To add one, define a `const ui_widget_t <name> = {...}` in widgets/<feature>/widget.c. The
// build finds it there.
#pragma once

#include <stdbool.h>

#include "json.h" // for on_message
#include "ui.h"

typedef struct {
    // What the Mac calls it in `layout`. `id` says which one, for a `type` that has several. NULL
    // for one that doesn't.
    const char *type;
    const char *id;

    // The size it's built for, in board pixels (from its design.css)
    int32_t w, h;

    // The size of a copy's state, which is whatever struct the widget wants. The shell allocates
    // it, zeroed, and frees it. It stays at the same address, so it can be the user data of events.
    size_t state_size;

    // Build a copy inside `root`: a theme_box() owned by the shell (and so is its user data), with
    // the size `w` x `h`. The widget's top left corner is (0, 0), wherever on the screen that is.
    // The Mac sends all its topics right after this.
    //
    // The shell moves `root` when the Mac says so, and deletes it when the copy leaves the layout,
    // also in the middle of a touch. That touch then ends with LV_EVENT_INDEV_RESET: no
    // LV_EVENT_RELEASED, no LV_EVENT_CLICKED.
    void (*create)(lv_obj_t *root, void *state);

    // Delete what the copy has besides its objects: subjects, timers, buffers, and animations of
    // something else than an object. The objects are already gone by now, with their observers and
    // animations. Optional.
    void (*destroy)(void *state);

    // A message from the Mac. A copy sees every topic, except for the ones that are for another
    // widget, and ignores what it doesn't use. Optional.
    void (*on_message)(void *state, const char *topic, const cJSON *msg);

    // A BLOB from the Mac. `data` is only valid during the call: copy what you keep. Optional.
    void (*on_blob)(void *state, const char *topic, const cJSON *header, const uint8_t *data,
                    size_t len);
} ui_widget_t;

// A panel: more of a widget, over the others, for as long as someone uses it. For example a list,
// or controls that need more room. The shell decides where it goes and when it closes. What it
// looks like is up to the widget: by itself it's see-through, and nothing else on the screen
// changes.
//
// It's centered on the widget, as far as the screen's margins (24px) allow. So it covers the widget
// too, and at the bottom of the screen it goes upwards. The widget's own objects are still there.
typedef struct {
    int32_t w, h; // board pixels. 672 is as wide and as tall as the screen's margins allow

    // Build it inside `root`: a theme_box() with the size `w` x `h`, like the one of a widget.
    // theme_panel() has the usual look. `state` is the one of the copy that opened it, which also
    // still gets its messages. `widget` is where that copy is, from the panel's top left corner,
    // for an animation that starts there.
    void (*create)(lv_obj_t *root, void *state, const lv_area_t *widget);

    // It closes. Start an animation that takes at most `closing_ms`: after that, the shell deletes
    // the objects. Meanwhile, touches on the panel do nothing. The widgets around it can be used
    // again, and so can the one that opened it, unless it was a tap that closed the panel: a double
    // tap would open it again. Optional: without it, leave `closing_ms` at 0.
    void (*closing)(void *state);
    uint32_t closing_ms;

    // The objects are gone: forget the ones that you know, and delete what else belongs to the
    // panel. That's always called, also if there was no time for `closing`. Optional.
    void (*closed)(void *state);
} ui_panel_t;

// Open `panel` for the copy that `obj` is in. Only for a touch on it, but the finger can still be
// down: that touch goes on as before, so a button can turn into something to drag. The panel's
// `create` has run when this returns. If the last panel is still closing, its `closed` runs before
// that. So to go on from what that one looked like, read it before you call this.
//
// There's one panel at a time, so another one that's open is gone at once. This one closes by
// itself after a touch around it or on nothing in it (which does nothing else), and after 10s
// without any touch (a finger that stays down is one). It's gone at once, without `closing`, if the
// layout changes or the Mac doesn't answer.
//
// `panel` has to stay valid, so make it a `static const`.
void ui_open_panel(lv_obj_t *obj, const ui_panel_t *panel);

// Close the panel of the copy that `obj` is in: from an event, a timer or an observer. `obj` can
// also be in the panel, and stays valid until the event is over. A touch that's still going on ends
// with LV_EVENT_INDEV_RESET. Does nothing if the panel isn't open.
void ui_close_panel(lv_obj_t *obj);

// Every widget in widgets/, with a NULL at the end. The build makes this list (see widgets.cmake).
extern const ui_widget_t *const ui_widgets[];

// For lv_obj_set_user_flag(), on what's dragged itself, like a rail or a seek bar: a sideways swipe
// that starts there is its own, and doesn't go to another page (see pager.h). Everywhere else, a
// swipe ends the touch with LV_EVENT_INDEV_RESET.
#define UI_FLAG_OWN_DRAGS 0

// Send {"action": action, ...params} to the Mac helper, with the name of the copy it comes from.
// `obj` says which one that is: its `root`, or any object in it. `params` is an object or NULL; it
// is consumed (its items move into the message).
void ui_send_action(lv_obj_t *obj, const char *action, cJSON *params);
