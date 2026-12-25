#include "panel.h"

#include "theme.h"

#define SCREEN_SIDE 720
#define MARGIN      24    // px; as far from the edge of the screen as the widgets are
#define IDLE_MS     10000 // one that nobody touched for this long closes: it covers other widgets

static lv_obj_t
    *layer;            // as big as the screen. While a panel is open, it gets the touches around it
static lv_obj_t *root; // NULL without a panel
static const ui_panel_t *panel;
static void *panel_state;
static bool closing;
static lv_timer_t *idle_timer;    // only runs while it's open
static lv_timer_t *closing_timer; // only runs while it's closing

/* --- Closing ----------------------------------------------------------------------------- */

// Around the panel, a touch closes it already when the finger lands, like a menu. The layer keeps
// that touch until it's over. Or the rest would go to what's there, and could even turn the page.
static void catch_touches(void)
{
    const bool open = root && !closing;
    lv_obj_set_clickable(layer, open || lv_obj_has_state(layer, LV_STATE_PRESSED));
}

static void delete_panel(void)
{
    const ui_panel_t *gone = panel;
    lv_obj_delete(root);
    root = NULL;
    panel = NULL;
    closing = false;
    lv_timer_pause(idle_timer);
    lv_timer_pause(closing_timer);
    catch_touches();
    if (gone->closed) {
        gone->closed(panel_state);
    }
}

// While it's closing: a second tap on a button in it would send its action again
static void cover_panel(void)
{
    lv_obj_t *cover = theme_cont(root);
    lv_obj_set_size(cover, LV_PCT(100), LV_PCT(100));
}

void panel_close(void)
{
    if (!root || closing) {
        return;
    }
    closing = true;
    cover_panel();
    catch_touches();
    if (panel->closing) {
        panel->closing(panel_state);
    }
    // Even without an animation it's only deleted later: this may be called by a button in it
    lv_timer_pause(idle_timer);
    lv_timer_set_period(closing_timer, panel->closing_ms);
    lv_timer_reset(closing_timer);
    lv_timer_resume(closing_timer);
}

void panel_drop(void)
{
    if (root) {
        delete_panel();
    }
}

static void closing_cb(lv_timer_t *t)
{
    (void)t;
    delete_panel();
}

static void idle_cb(lv_timer_t *t)
{
    (void)t;
    if (lv_display_get_inactive_time(NULL) > IDLE_MS) {
        panel_close();
    }
}

static void around_touch_cb(lv_event_t *e)
{
    switch (lv_event_get_code(e)) {
    case LV_EVENT_PRESSED:
        panel_close();
        break;
    case LV_EVENT_RELEASED:
    case LV_EVENT_INDEV_RESET:
        catch_touches();
        break;
    default:
        break;
    }
}

/* --- Opening ----------------------------------------------------------------------------- */

// Centered on the widget, as far as the screen's margins allow. So at the bottom it opens upwards.
static int32_t place(int32_t widget_from, int32_t widget_to, int32_t size)
{
    const int32_t centered = (widget_from + widget_to + 1 - size) / 2;
    return LV_CLAMP(MARGIN, centered, SCREEN_SIDE - MARGIN - size);
}

void panel_open(const ui_panel_t *new_panel, lv_obj_t *box, void *state, void *owner)
{
    panel_drop();
    panel = new_panel;
    panel_state = state;

    lv_area_t widget;
    lv_obj_get_content_coords(box, &widget); // without THEME_ROOM
    const int32_t x = place(widget.x1, widget.x2, panel->w);
    const int32_t y = place(widget.y1, widget.y2, panel->h);
    root = theme_box(layer, x, y, panel->w, panel->h);
    lv_obj_set_user_data(root, owner);
    catch_touches();
    lv_timer_resume(idle_timer);

    lv_area_move(&widget, -x, -y);
    panel->create(root, state, &widget);
}

void *panel_owner(void)
{
    return root ? lv_obj_get_user_data(root) : NULL;
}

lv_obj_t *panel_create(lv_obj_t *screen)
{
    layer = theme_cont(screen);
    lv_obj_set_size(layer, SCREEN_SIDE, SCREEN_SIDE);
    lv_obj_add_event_cb(layer, around_touch_cb, LV_EVENT_ALL, NULL);
    idle_timer = lv_timer_create(idle_cb, 250, NULL);
    closing_timer = lv_timer_create(closing_cb, 0, NULL);
    lv_timer_pause(idle_timer);
    lv_timer_pause(closing_timer);
    catch_touches();
    return layer;
}
