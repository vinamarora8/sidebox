// See pager.h. The numbers are from design/pages.js.
//
// Drawing a page takes the board up to 80ms, which is too slow to do it for every frame of a
// swipe. So a swipe moves pictures of the pages, each with the backdrop (see pictures.h). What's in
// them stays as it is until it's over. To start without a delay, it doesn't draw them first:
// - The page that's on the screen is already drawn, so that's its picture.
// - The next page is drawn a band at a time, just before it comes in. All of it is there after
//   ~0.25s. If the Mac sends something new just then, only the bands after that have it.

#include "pager.h"

#include "backdrop.h"
#include "panel.h"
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

#define BAND 48 // px. How much of a page is drawn at once
// px per frame. A faster finger is a few frames ahead of the pages: a short delay is harder to see
// than a frame that takes too long.
#define STEP (2 * BAND)

static const ui_pictures_t *platform;
static lv_obj_t *window; // what's drawn: the screen, or a part of a page while taking its picture
static lv_obj_t *stage, *strip, *dots;
static lv_obj_t *cover; // over the pages while they move, for the next swipe. Can't be seen
static int32_t count, page;
static int32_t shift; // how far the pages have to be to the left, in px. `page * PAGE_SIDE` at rest
static int32_t shown; // how far they are, on the screen

/* --- Pictures ---------------------------------------------------------------------------- */

#define NO_PAGE INT32_MIN

// Of the two pages that can be on the screen at the same time
static struct {
    int32_t page;
    int32_t from, to; // the columns that are there so far. It grows from where the page comes in
} pictures[2];
static lv_draw_buf_t part; // the last piece of a page that was drawn
static bool can_move;      // or there's no memory for the pictures, and a page just cuts in
static bool moving;        // the pictures are on the screen, not the pages themselves

// Two pages next to each other never share one
static int picture_of(int32_t of_page)
{
    return of_page & 1;
}

static void make_pictures(void)
{
    const uint32_t size = LV_DRAW_BUF_SIZE(BAND, PAGE_SIDE, LV_COLOR_FORMAT_RGB565);
    void *memory = can_move ? NULL : platform->prepare(size);
    if (memory) {
        lv_draw_buf_init(&part, BAND, PAGE_SIDE, LV_COLOR_FORMAT_RGB565, 0, memory, size);
        can_move = true;
    }
}

static void look_at(int32_t of_page, int32_t x, int32_t y, int32_t w, int32_t h)
{
    lv_obj_set_size(window, w, h);
    lv_obj_set_pos(stage, -x, -y);
    theme_box_set_pos(strip, -of_page * PAGE_SIDE, 0);
    // Before the first page and after the last one, there's only the window's color
    lv_obj_set_hidden(stage, of_page < 0 || of_page >= count);
}

static void draw_part(int32_t of_page, int32_t x, int32_t y, int32_t w, int32_t h)
{
    look_at(of_page, x, y, w, h);
    if (lv_snapshot_take_to_draw_buf(window, LV_COLOR_FORMAT_RGB565, &part) != LV_RESULT_OK) {
        LV_LOG_WARN("a part of page %d is missing", (int)of_page);
        return;
    }
    platform->store(picture_of(of_page), &part, x, y);
}

// Make sure that these columns of a page are in its picture. Returns if it had to draw something
static bool need(int32_t of_page, int32_t from, int32_t to)
{
    const int i = picture_of(of_page);
    if (pictures[i].page != of_page) {
        const int32_t side = from == 0 ? 0 : PAGE_SIDE;
        pictures[i].page = of_page;
        pictures[i].from = pictures[i].to = side;
    }
    const int32_t had = pictures[i].to - pictures[i].from;
    for (; pictures[i].to < to; pictures[i].to += BAND) {
        draw_part(of_page, pictures[i].to, 0, BAND, PAGE_SIDE);
    }
    for (; pictures[i].from > from; pictures[i].from -= BAND) {
        draw_part(of_page, pictures[i].from - BAND, 0, BAND, PAGE_SIDE);
    }
    return pictures[i].to - pictures[i].from > had;
}

// One more band than what can be seen, so that there's less to do when the pages move faster
static void draw_ahead(void)
{
    for (int i = 0; i < 2; i++) {
        if (pictures[i].page == NO_PAGE) {
            continue;
        }
        if (pictures[i].to < PAGE_SIDE) {
            need(pictures[i].page, pictures[i].from, pictures[i].to + 1);
            return;
        }
        if (pictures[i].from > 0) {
            need(pictures[i].page, pictures[i].from - 1, pictures[i].to);
            return;
        }
    }
}

// What doesn't move along with the pages: the dots, and what the platform has in front of the UI
static void for_each_in_front(void (*fn)(lv_obj_t *obj))
{
    fn(dots);
    for (uint32_t i = 0; i < lv_obj_get_child_count(lv_layer_top()); i++) {
        lv_obj_t *obj = lv_obj_get_child(lv_layer_top(), (int32_t)i);
        if (!lv_obj_is_hidden(obj)) {
            fn(obj);
        }
    }
}

// The picture of the page that was on the screen has something in front of it. Draw only the page
static void draw_without(const lv_area_t *area)
{
    const int32_t y = area->y1 - area->y1 % PICTURE_BLOCK;
    const int32_t x2 = LV_ROUND_UP(area->x2 + 1, PICTURE_BLOCK);
    const int32_t y2 = LV_ROUND_UP(area->y2 + 1, PICTURE_BLOCK);
    for (int32_t x = area->x1 - area->x1 % PICTURE_BLOCK; x < x2; x += BAND) {
        draw_part(page, x, y, LV_MIN(BAND, x2 - x), y2 - y);
    }
}

static void take_out(lv_obj_t *obj)
{
    lv_area_t area;
    lv_obj_get_coords(obj, &area);
    draw_without(&area);
}

static void draw_in_front(lv_obj_t *obj)
{
    lv_draw_buf_t *pixels = lv_snapshot_take(obj, LV_COLOR_FORMAT_ARGB8888);
    if (pixels) {
        lv_area_t area;
        lv_obj_get_coords(obj, &area);
        platform->blend(pixels, area.x1, area.y1);
        lv_draw_buf_destroy(pixels);
    }
}

static void start_moving(void)
{
    moving = true;
    lv_obj_set_hidden(cover, false);
    const int i = picture_of(page);
    platform->begin(i);
    pictures[i].page = page;
    pictures[i].from = 0;
    pictures[i].to = PAGE_SIDE;
    pictures[!i].page = NO_PAGE;
    for_each_in_front(take_out);
    lv_area_t panel;
    if (panel_area(&panel)) { // it's closing, or this would be no swipe
        panel_drop();
        draw_without(&panel);
    }
}

static void show_pictures(void)
{
    if (!moving) {
        start_moving();
    }
    shown += LV_CLAMP(-STEP, shift - shown, STEP);
    const int32_t left = shown < 0 ? -1 : shown / PAGE_SIDE;
    const int32_t past = shown - left * PAGE_SIDE;
    bool busy = need(left, past, PAGE_SIDE);
    if (past > 0) {
        busy |= need(left + 1, 0, past);
    }
    if (!busy) {
        draw_ahead();
    }
    platform->compose(picture_of(left), past);
    for_each_in_front(draw_in_front);
    platform->show();
}

static void put_pictures_away(void)
{
    if (moving) {
        moving = false;
        look_at(page, 0, 0, PAGE_SIDE, PAGE_SIDE);
        lv_obj_set_hidden(cover, true);
        platform->end();
    }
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
    if (can_move) {
        show_pictures();
    }
}

// Show the page itself
static void rest(void)
{
    shift = shown = page * PAGE_SIDE;
    put_pictures_away();
    theme_box_set_pos(strip, -shift, 0);
    show_dots(page);
}

static void settle_cb(void *obj, int32_t value)
{
    (void)obj;
    move_to(value);
}

static void settle(void);

static void settled_cb(lv_anim_t *a)
{
    (void)a;
    if (can_move && shown != page * PAGE_SIDE) { // STEP held them up
        settle();
    } else {
        rest();
    }
}

static void settle(void)
{
    show_dots(page); // ahead of the pages
    lv_anim_t a;
    lv_anim_init(&a);
    lv_anim_set_var(&a, strip);
    lv_anim_set_exec_cb(&a, settle_cb);
    lv_anim_set_values(&a, shown, page * PAGE_SIDE);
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
        if (obj == stage || obj == cover) { // the cover: the last swipe is still landing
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
    caught = shift = shown;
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

// By time, since not every frame takes the same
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
    const int32_t to =
        LV_CLAMP((page - 1) * PAGE_SIDE, with_drag(grip - x), (page + 1) * PAGE_SIDE);
    show_dots(LV_CLAMP(0, (to + PAGE_SIDE / 2) / PAGE_SIDE, count - 1));
    move_to(to);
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
    lv_obj_set_hidden(dots, count < 2);
    lv_obj_set_pos(dots, (PAGE_SIDE - w) / 2, DOT_Y);
    lv_obj_set_size(dots, w, DOT_SIDE); // the others are cut off
}

void pager_place(lv_obj_t *widget, int32_t on_page, int32_t x, int32_t y)
{
    theme_box_set_pos(widget, on_page * PAGE_SIDE + x, y);
}

void pager_drop(void)
{
    lv_anim_delete(strip, settle_cb);
    state = FINGER_IGNORED; // if it's down
    rest();
}

void pager_set_count(int32_t new_count)
{
    count = LV_CLAMP(1, new_count, MAX_PAGES);
    page = LV_MIN(page, count - 1);
    if (count > 1) {
        make_pictures();
        lv_timer_resume(watcher);
    } else {
        lv_timer_pause(watcher);
    }
    place_dots();
    pager_drop();
}

static void build_dots(lv_obj_t *parent)
{
    dots = theme_cont(parent);
    lv_obj_set_clickable(dots, false);
    for (int i = 0; i < MAX_PAGES; i++) {
        lv_obj_t *dot = theme_cont(dots);
        lv_obj_set_size(dot, DOT_SIDE, DOT_SIDE);
        lv_obj_set_x(dot, i * DOT_PITCH);
        lv_obj_set_style_radius(dot, LV_RADIUS_CIRCLE, 0);
        lv_obj_set_style_bg_color(dot, lv_color_hex(THEME_TEXT), 0);
        lv_obj_set_clickable(dot, false);
    }
}

lv_obj_t *pager_create(lv_obj_t *screen, const ui_pictures_t *the_platform)
{
    platform = the_platform;
    window = theme_cont(screen);
    lv_obj_set_size(window, PAGE_SIDE, PAGE_SIDE);
    lv_obj_set_style_bg_opa(window, LV_OPA_COVER, 0);
    lv_obj_set_style_bg_color(window, lv_color_hex(THEME_SCREEN), 0);
    stage = theme_cont(window);
    lv_obj_set_size(stage, PAGE_SIDE, PAGE_SIDE);
    backdrop_create(
        theme_box(stage, 0, 0, PAGE_SIDE, PAGE_SIDE)); // first, so it's behind the widgets
    strip = theme_box(stage, 0, 0, MAX_PAGES * PAGE_SIDE, PAGE_SIDE);
    cover = theme_cont(screen);
    lv_obj_set_size(cover, PAGE_SIDE, PAGE_SIDE);
    lv_obj_set_hidden(cover, true);
    build_dots(screen);
    watcher = lv_timer_create(watch_cb, LV_DEF_REFR_PERIOD, NULL);
    pager_set_count(1);
    return strip;
}
