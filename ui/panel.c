#include "panel.h"

#include "theme.h"

#define SCREEN_SIDE 720
#define MARGIN      24    // px; as far from the edge of the screen as the widgets are
#define IDLE_MS     10000 // one that nobody touched for this long closes: it covers other widgets

// As big as the screen. While a panel is open, it gets the touches around it
static lv_obj_t *layer;
static lv_obj_t *root; // NULL without a panel
static const ui_panel_t *panel;
static lv_area_t widget; // where the widget that opened it is, from the panel's top left corner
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

static lv_obj_tree_walk_res_t make_unclickable(lv_obj_t *obj, void *user_data)
{
    (void)user_data;
    lv_obj_set_clickable(obj, false);
    return LV_OBJ_TREE_WALK_NEXT;
}

static void cover(int32_t x1, int32_t y1, int32_t x2, int32_t y2)
{
    lv_obj_t *obj = theme_cont(root);
    lv_obj_set_pos(obj, x1, y1);
    lv_obj_set_size(obj, LV_MAX(x2 - x1, 0), LV_MAX(y2 - y1, 0));
}

// While it's closing, the panel swallows the touches on it. Or a second tap on a button would send
// its action again, or press what's under the panel.
static void swallow_touches(void)
{
    lv_obj_tree_walk(root, make_unclickable, NULL);
    if (lv_indev_active()) { // closed by a tap. With a second one, the widget would open it again
        cover(0, 0, panel->w, panel->h);
        return;
    }
    // Leave a gap where the widget is: someone may want to use it again
    cover(0, 0, panel->w, widget.y1);
    cover(0, widget.y2 + 1, panel->w, panel->h);
    cover(0, widget.y1, widget.x1, widget.y2 + 1);
    cover(widget.x2 + 1, widget.y1, panel->w, widget.y2 + 1);
}

void panel_close(void)
{
    if (!root || closing) {
        return;
    }
    closing = true;
    swallow_touches();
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
    return root && !closing ? lv_obj_get_user_data(root) : NULL;
}

bool panel_area(lv_area_t *area)
{
    if (root) {
        lv_obj_get_coords(root, area);
    }
    return root != NULL;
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
