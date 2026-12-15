// Backdrop: the album art again, blurred and darkened by the Mac, behind everything.
//
// Topics: spotify.backdrop, spotify.state. See docs/protocol.md.

#include <string.h>

#include "mac_image.h"
#include "views.h"

#define BACKDROP_SIDE 720 // px; the whole screen. The helper sends it at this size

static mac_image_t image;
static lv_subject_t *s_active; // bool: Spotify has something loaded

static void on_message(const char *topic, const cJSON *msg)
{
    if (strcmp(topic, "spotify.state") == 0) {
        lv_subject_set_int(s_active, ui_json_bool(msg, "active", false));
    }
}

static void on_blob(const char *topic, const cJSON *header, const uint8_t *data, size_t len)
{
    if (strcmp(topic, "spotify.backdrop") == 0) {
        mac_image_update(&image, BACKDROP_SIDE, header, data, len);
    }
}

static void set_shown(lv_obj_t *obj, bool shown)
{
    lv_obj_set_hidden(obj, !shown);
}

// It's a big image that every redraw starts from, so it never moves or fades: a new one just
// cuts in.
static void create(lv_obj_t *root)
{
    mac_image_init(&image);
    s_active = lv_subject_create(LV_SUBJECT_TYPE_INT);
    lv_obj_t *backdrop = lv_image_create(root);
    lv_image_bind_src(backdrop, image.subject);
    lv_obj_bind_bool(backdrop, s_active, set_shown);
}

const ui_view_t backdrop_view = {
    .name = "backdrop",
    .create = create,
    .on_message = on_message,
    .on_blob = on_blob,
};
