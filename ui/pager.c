// See pager.h. The numbers are from design/pages.js.
//
// Drawing a page takes the board ~100ms, which is too slow to do it for every frame of a swipe. So
// a swipe moves pictures of the pages, each with the backdrop: the board's pixel engine only has to
// copy those. Nothing in them changes until the swipe is over.

#include "pager.h"

#include "theme.h"
#include "widget.h"

#define CLAIM_PX  16  // a finger that moved this far sideways is swiping, not pressing something
#define FAR_PX    200 // letting go after this much goes to the next page...
#define FLICK_PX  250 // ...and so does less, if the finger was still this fast (px per second)
#define EDGE_DRAG 3   // past the first or last page, it only moves a third as far as the finger
#define SETTLE_MS 280

#define PAGE_SIDE 720 // px, as big as the screen. Also from one page to the next

#define DOT_SIDE  8
#define DOT_PITCH 20
#define DOT_Y     704

static lv_obj_t *stage, *strip, *dots;
static int32_t count, page;
static int32_t shift; // how far the pages are to the left, in px. `page * PAGE_SIDE` at rest

/* --- Pictures ---------------------------------------------------------------------------- */

// Of the two pages that can be on the screen at the same time
static struct {
    lv_draw_buf_t *pixels; // 1 MiB each. Made once there's more than one page, and kept
    lv_obj_t *image;
    int32_t page; // -1: none
} pictures[2];

static void make_pictures(void)
{
    for (int i = 0; i < 2; i++) {
        if (!pictures[i].pixels) {
            pictures[i].pixels =
                lv_draw_buf_create(PAGE_SIDE, PAGE_SIDE, LV_COLOR_FORMAT_RGB565, 0);
        }
    }
}

static bool have_pictures(void)
{
    return pictures[0].pixels && pictures[1].pixels;
}

static bool is_picture(const lv_obj_t *obj)
{
    return obj == pictures[0].image || obj == pictures[1].image;
}

static void take_picture(int32_t of_page)
{
    const int i = of_page % 2; // two pages next to each other never share one
    if (pictures[i].page == of_page) {
        return;
    }
    theme_box_set_pos(strip, -of_page * PAGE_SIDE, 0);
    lv_obj_set_hidden(stage, false);
    if (lv_snapshot_take_to_draw_buf(stage, LV_COLOR_FORMAT_RGB565, pictures[i].pixels) !=
        LV_RESULT_OK) {
        LV_LOG_WARN("no picture of page %d", (int)of_page); // the next frame tries again
        return;
    }
    pictures[i].page = of_page;
    lv_image_set_src(pictures[i].image, NULL); // or it would keep showing what it knows
    lv_image_set_src(pictures[i].image, pictures[i].pixels);
    lv_obj_set_hidden(pictures[i].image, false);
}

static void show_pictures(void)
{
    const int32_t left = LV_CLAMP(0, shift / PAGE_SIDE, count - 1);
    take_picture(left);
    if (shift > left * PAGE_SIDE &&
        left + 1 < count) { // not if none of it can be seen: it takes long
        take_picture(left + 1);
    }
    lv_obj_set_hidden(stage, true);
    for (int i = 0; i < 2; i++) {
        lv_obj_set_x(pictures[i].image, pictures[i].page * PAGE_SIDE - shift);
    }
}

static void put_pictures_away(void)
{
    for (int i = 0; i < 2; i++) {
        pictures[i].page = -1;
        lv_obj_set_hidden(pictures[i].image, true);
    }
    lv_obj_set_hidden(stage, false);
}

/* --- Moving ------------------------------------------------------------------------------ */

static void show_dots(int32_t on)
{
    for (int32_t i = 0; i < count; i++) {
        lv_obj_set_style_bg_opa(lv_obj_get_child(dots, i),
                                i == on ? LV_OPA_COVER : THEME_OPA_TEXT_OFF, 0);
    }
}

static void move_to(int32_t new_shift)
{
    shift = new_shift;
    if (have_pictures()) { // or the page only changes at the end
        show_pictures();
    }
}

// Show the page itself
static void rest(void)
{
    shift = page * PAGE_SIDE;
    put_pictures_away();
    theme_box_set_pos(strip, -shift, 0);
    show_dots(page);
}

static void settle_cb(void *obj, int32_t value)
{
    (void)obj;
    move_to(value);
}

static void settled_cb(lv_anim_t *a)
{
    (void)a;
    rest();
}

static void settle(void)
{
    show_dots(page); // ahead of the pages
    lv_anim_t a;
    lv_anim_init(&a);
    lv_anim_set_var(&a, strip);
    lv_anim_set_exec_cb(&a, settle_cb);
    lv_anim_set_values(&a, shift, page * PAGE_SIDE);
    lv_anim_set_duration(&a, SETTLE_MS);
    lv_anim_set_path_cb(&a, theme_path_out);
    lv_anim_set_completed_cb(&a, settled_cb);
    lv_anim_start(&a);
}

/* --- The finger -------------------------------------------------------------------------- */

// LVGL tells nobody about a finger on something disabled, and otherwise only the object under it.
// So this looks where the finger is by itself.
static lv_timer_t *watcher; // only runs with more than one page
static enum {
    FINGER_UP,
    FINGER_LANDED, // it may be a tap or a swipe
    FINGER_SWIPING,
    FINGER_IGNORED, // until it lifts
} state;
static lv_point_t landed;
static lv_indev_t *finger;   // the one that's swiping
static int32_t caught;       // `shift` when the swipe started. The last one may not have landed
static int32_t grip;         // what the finger holds, in px from the first page's left edge
static int32_t finger_x;     // where it was last...
static uint32_t finger_tick; // ...and when
static int32_t speed;        // px per second

// Not on what covers the pages, and not on something that needs drags itself
static bool is_for_pages(lv_obj_t *obj)
{
    for (; obj; obj = lv_obj_get_parent(obj)) {
        if (obj == stage || is_picture(obj)) { // a picture: the last swipe is still landing
            return true;
        }
        if (lv_obj_get_user_flag(obj, UI_FLAG_OWN_DRAGS) &&
            !lv_obj_has_state(obj, LV_STATE_DISABLED)) {
            return false;
        }
    }
    return false;
}

static bool is_on_pages(lv_point_t at)
{
    return is_for_pages(lv_indev_search_obj(lv_screen_active(), &at));
}

static void land(lv_point_t at)
{
    landed = at;
    state = is_on_pages(at) ? FINGER_LANDED : FINGER_IGNORED;
}

// Past the first or last page, `shift` is only a part of how far the finger went
static int32_t with_drag(int32_t went)
{
    const int32_t inside = LV_CLAMP(0, went, (count - 1) * PAGE_SIDE);
    return inside + (went - inside) / EDGE_DRAG;
}

static int32_t without_drag(int32_t shifted)
{
    const int32_t inside = LV_CLAMP(0, shifted, (count - 1) * PAGE_SIDE);
    return inside + (shifted - inside) * EDGE_DRAG;
}

static void start_swipe(lv_indev_t *input, int32_t x)
{
    state = FINGER_SWIPING;
    finger = input;
    lv_anim_delete(strip, settle_cb);
    caught = shift;
    grip = without_drag(shift) + x;
    finger_x = x;
    finger_tick = lv_tick_get();
    speed = 0;
    lv_indev_reset(input, NULL);  // the widget under it gets LV_EVENT_INDEV_RESET...
    lv_indev_wait_release(input); // ...and nothing else from this finger
}

static void decide(lv_indev_t *input, lv_point_t now)
{
    const int32_t dx = LV_ABS(now.x - landed.x), dy = LV_ABS(now.y - landed.y);
    // Look at the page again: this finger may have opened a panel over it by now
    if (dx >= CLAIM_PX && dx > dy && is_on_pages(landed)) {
        start_swipe(input, now.x);
    } else if (dx >= CLAIM_PX || dy >= CLAIM_PX) {
        state = FINGER_IGNORED;
    }
}

// By time, since a frame takes longer on the board than in the design, above all the one with the
// pictures
static void measure_speed(int32_t x)
{
    const int32_t ms = LV_MAX(1, (int32_t)lv_tick_elaps(finger_tick));
    speed = (speed + (x - finger_x) * 1000 / ms) / 2;
    finger_x = x;
    finger_tick = lv_tick_get();
}

static void follow(int32_t x)
{
    measure_speed(x);
    // At most one page per swipe
    move_to(LV_CLAMP((page - 1) * PAGE_SIDE, with_drag(grip - x), (page + 1) * PAGE_SIDE));
    show_dots(LV_CLAMP(0, (shift + PAGE_SIDE / 2) / PAGE_SIDE, count - 1));
}

static void let_go(void)
{
    lv_point_t last;
    lv_indev_get_point(finger, &last);
    if (last.x != finger_x) { // a quick flick can be over before the first follow()
        follow(last.x);
    }
    const int32_t moved = shift - caught;
    if (moved > FAR_PX || (moved > 0 && speed < -FLICK_PX)) {
        page = LV_MIN(page + 1, count - 1);
    } else if (moved < -FAR_PX || (moved < 0 && speed > FLICK_PX)) {
        page = LV_MAX(page - 1, 0);
    }
    settle();
}

// The one with a finger on it, or NULL
static lv_indev_t *pressed_input(void)
{
    for (lv_indev_t *indev = lv_indev_get_next(NULL); indev; indev = lv_indev_get_next(indev)) {
        if (lv_indev_get_state(indev) == LV_INDEV_STATE_PRESSED) {
            return indev;
        }
    }
    return NULL;
}

static void watch_cb(lv_timer_t *t)
{
    (void)t;
    lv_indev_t *input = pressed_input();
    if (!input) {
        if (state == FINGER_SWIPING) {
            let_go();
        }
        state = FINGER_UP;
        return;
    }
    lv_point_t now;
    lv_indev_get_point(input, &now);
    switch (state) {
    case FINGER_UP:
        land(now);
        break;
    case FINGER_LANDED:
        decide(input, now);
        break;
    case FINGER_SWIPING:
        follow(now.x);
        break;
    case FINGER_IGNORED:
        break;
    }
}

/* --- Setup ------------------------------------------------------------------------------- */

static void place_dots(void)
{
    const int32_t w = (count - 1) * DOT_PITCH + DOT_SIDE;
    for (int32_t i = 0; i < MAX_PAGES; i++) {
        lv_obj_t *dot = lv_obj_get_child(dots, i);
        lv_obj_set_hidden(dot, count < 2 || i >= count);
        lv_obj_set_x(dot, (PAGE_SIDE - w) / 2 + i * DOT_PITCH);
    }
}

void pager_place(lv_obj_t *widget, int32_t on_page, int32_t x, int32_t y)
{
    theme_box_set_pos(widget, on_page * PAGE_SIDE + x, y);
}

void pager_set_count(int32_t new_count)
{
    count = LV_CLAMP(1, new_count, MAX_PAGES);
    page = LV_MIN(page, count - 1);
    lv_anim_delete(strip, settle_cb);
    if (count > 1) {
        make_pictures();
        state = FINGER_IGNORED; // if it's down
        lv_timer_resume(watcher);
    } else {
        state = FINGER_UP;
        lv_timer_pause(watcher);
    }
    place_dots();
    rest();
}

static void build_dots(lv_obj_t *parent)
{
    dots = theme_box(parent, 0, 0, PAGE_SIDE, PAGE_SIDE);
    for (int i = 0; i < MAX_PAGES; i++) {
        lv_obj_t *dot = theme_cont(dots);
        lv_obj_set_size(dot, DOT_SIDE, DOT_SIDE);
        lv_obj_set_y(dot, DOT_Y);
        lv_obj_set_style_radius(dot, LV_RADIUS_CIRCLE, 0);
        lv_obj_set_style_bg_color(dot, lv_color_hex(THEME_TEXT), 0);
        lv_obj_set_clickable(dot, false);
    }
}

lv_obj_t *pager_create(lv_obj_t *the_stage)
{
    stage = the_stage;
    strip = theme_box(stage, 0, 0, MAX_PAGES * PAGE_SIDE, PAGE_SIDE);
    lv_obj_t *screen = lv_obj_get_parent(stage);
    for (int i = 0; i < 2; i++) {
        pictures[i].image = lv_image_create(screen);
        lv_obj_set_clickable(pictures[i].image, true); // for the next swipe
    }
    build_dots(screen);
    watcher = lv_timer_create(watch_cb, LV_DEF_REFR_PERIOD, NULL);
    pager_set_count(1);
    return strip;
}
