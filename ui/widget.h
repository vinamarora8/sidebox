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

// Reading message fields, with a fallback when the field is missing or has the wrong type
const char *ui_json_str(const cJSON *obj, const char *key, const char *fallback);
int32_t ui_json_int(const cJSON *obj, const char *key, int32_t fallback);
bool ui_json_bool(const cJSON *obj, const char *key, bool fallback);
