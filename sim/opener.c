// A widget that only the simulator has, for the tests of panels (tests/test_panel.py): a button
// that opens one. With the id `fades` its panel fades in and out, with `cuts` it's there and gone
// at once.
//
// A tap opens it, and so does holding the button, with the finger still down. The button in the
// panel closes it the same two ways.

#include "theme.h"
#include "widget.h"

#define SIDE    112
#define PANEL_W 392
#define PANEL_H 322
#define FADE_MS 160

typedef struct {
    lv_obj_t *root;
    lv_obj_t *box; // in the panel, NULL while there's none
} opener_t;

/* --- The panel --------------------------------------------------------------------------- */

static void done_cb(lv_event_t *e)
{
    lv_obj_t *btn = lv_event_get_current_target_obj(e);
    ui_send_action(btn, "opener.done", NULL);
    ui_close_panel(btn);
}

static void done_held_cb(lv_event_t *e)
{
    ui_close_panel(lv_event_get_current_target_obj(e));
}

static void done_reset_cb(lv_event_t *e)
{
    ui_send_action(lv_event_get_current_target_obj(e), "opener.reset", NULL);
}

static void create_panel(lv_obj_t *root, void *state, const lv_area_t *widget)
{
    (void)widget;
    opener_t *o = state;
    o->box = theme_panel(root);
    lv_obj_t *btn = theme_glass_button(o->box, SIDE, NULL);
    lv_obj_center(btn);
    lv_obj_add_event_cb(btn, done_cb, LV_EVENT_CLICKED, NULL);
    lv_obj_add_event_cb(btn, done_held_cb, LV_EVENT_LONG_PRESSED, NULL);
    lv_obj_add_event_cb(btn, done_reset_cb, LV_EVENT_INDEV_RESET, NULL);
    lv_obj_center(theme_label(btn, &theme_text_24_dim, "Done"));
}

static void create_fading_panel(lv_obj_t *root, void *state, const lv_area_t *widget)
{
    create_panel(root, state, widget);
    opener_t *o = state;
    lv_obj_set_style_opa(o->box, LV_OPA_TRANSP, 0);
    theme_fade(o->box, LV_OPA_COVER, FADE_MS);
}

static void fade_out(void *state)
{
    opener_t *o = state;
    ui_send_action(o->root, "opener.closing", NULL);
    theme_fade(o->box, LV_OPA_TRANSP, FADE_MS);
}

static void panel_closed(void *state)
{
    opener_t *o = state;
    o->box = NULL;
    ui_send_action(o->root, "opener.closed", NULL);
}

static const ui_panel_t fading_panel = {
    .w = PANEL_W,
    .h = PANEL_H,
    .create = create_fading_panel,
    .closing = fade_out,
    .closing_ms = FADE_MS,
    .closed = panel_closed,
};

static const ui_panel_t cutting_panel = {
    .w = PANEL_W,
    .h = PANEL_H,
    .create = create_panel,
    .closed = panel_closed,
};

/* --- The widget -------------------------------------------------------------------------- */

static void open_cb(lv_event_t *e)
{
    ui_open_panel(lv_event_get_current_target_obj(e), lv_event_get_user_data(e));
}

static void released_cb(lv_event_t *e)
{
    opener_t *o = lv_event_get_user_data(e);
    if (o->box) { // the touch that opened it went on until here
        ui_send_action(o->root, "opener.released", NULL);
    }
}

static void create(lv_obj_t *root, opener_t *o, const ui_panel_t *panel, const char *text)
{
    o->root = root;
    lv_obj_t *btn = theme_glass_button(root, SIDE, NULL);
    lv_obj_center(theme_label(btn, &theme_text_24_dim, text));
    lv_obj_add_event_cb(btn, open_cb, LV_EVENT_SHORT_CLICKED, (void *)panel);
    lv_obj_add_event_cb(btn, open_cb, LV_EVENT_LONG_PRESSED, (void *)panel);
    lv_obj_add_event_cb(btn, released_cb, LV_EVENT_RELEASED, o);
}

static void create_fades(lv_obj_t *root, void *state)
{
    create(root, state, &fading_panel, "Fades");
}

static void create_cuts(lv_obj_t *root, void *state)
{
    create(root, state, &cutting_panel, "Cuts");
}

const ui_widget_t widget_opener_fades = {
    .type = "opener",
    .id = "fades",
    .w = SIDE,
    .h = SIDE,
    .state_size = sizeof(opener_t),
    .create = create_fades,
};

const ui_widget_t widget_opener_cuts = {
    .type = "opener",
    .id = "cuts",
    .w = SIDE,
    .h = SIDE,
    .state_size = sizeof(opener_t),
    .create = create_cuts,
};
