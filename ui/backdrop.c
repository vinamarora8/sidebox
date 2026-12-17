// Backdrop: the album art again, blurred and darkened by the Mac, behind everything.
//
// Topics: spotify.backdrop, spotify.state. See widgets/player/README.md.

#include "backdrop.h"

#include <string.h>

#include "mac_image.h"
#include "widget.h"

#define BACKDROP_SIDE 720 // px; the whole screen. The helper sends it at this size

static mac_image_t image;

void backdrop_on_message(const char *topic, const cJSON *msg)
{
    if (strcmp(topic, "spotify.state") == 0 && !ui_json_bool(msg, "active", false)) {
        mac_image_clear(&image);
    }
}

void backdrop_on_blob(const char *topic, const cJSON *header, const uint8_t *data, size_t len)
{
    if (strcmp(topic, "spotify.backdrop") == 0) {
        mac_image_update(&image, BACKDROP_SIDE, LV_COLOR_FORMAT_RGB565, header, data, len);
    }
}

// It's a big image that every redraw starts from, so it never moves or fades: a new one just
// cuts in.
void backdrop_create(lv_obj_t *root)
{
    mac_image_init(&image);
    lv_obj_t *backdrop = lv_image_create(root);
    lv_image_bind_src(backdrop, image.subject);
}
