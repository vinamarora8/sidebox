// Interface between the shell (ui.c) and the widgets (widgets/*.c).
//
// A widget is one self-contained thing on the dashboard: it builds its own objects (LVGL's labels,
// buttons, ...), keeps its own state (LVGL subjects), handles the topics it cares about and sends
// actions. Widgets never reach into each other; everything goes through messages.
#pragma once

#include <stdbool.h>

#include "ui.h"

typedef struct {
    const char *name;

    // Build the widget inside `root`: a theme_box() owned by the shell, with the size it has in
    // ui.c. The widget's top left corner is (0, 0), wherever on the screen that is.
    //
    // The shell moves, hides and shows `root` when the Mac says so, also in the middle of a touch.
    // That touch then ends with LV_EVENT_INDEV_RESET: no LV_EVENT_RELEASED, no LV_EVENT_CLICKED.
    void (*create)(lv_obj_t *root);

    // A message from the Mac. Every widget sees every topic and ignores the ones it doesn't use.
    // Optional.
    void (*on_message)(const char *topic, const cJSON *msg);

    // A BLOB from the Mac. `data` is only valid during the call: copy what you keep. Optional.
    void (*on_blob)(const char *topic, const cJSON *header, const uint8_t *data, size_t len);
} ui_widget_t;

// Send {"action": action, ...params} to the Mac helper. `params` is an object or NULL; it is
// consumed (its items move into the message).
void ui_send_action(const char *action, cJSON *params);

typedef enum { UI_ABOVE, UI_BELOW } ui_side_t;

// For a widget that opens over the others: give it `px` of room above its box, or below if that
// doesn't fit on the screen, and put it on top. Returns the side, since a widget doesn't know where
// it is.
//
// Until ui_stop_covering(), a touch anywhere else on the screen does nothing but call `close`. So
// does a new layout. `close` has to call ui_stop_covering(). From then on the others get their
// touches again, but the room stays, so the widget can take its time to close.
ui_side_t ui_make_room(lv_obj_t *root, int32_t px, void (*close)(void));
void ui_stop_covering(void);

// Reading message fields, with a fallback when the field is missing or has the wrong type
const char *ui_json_str(const cJSON *obj, const char *key, const char *fallback);
int32_t ui_json_int(const cJSON *obj, const char *key, int32_t fallback);
bool ui_json_bool(const cJSON *obj, const char *key, bool fallback);
