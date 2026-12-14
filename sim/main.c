// sidebox desktop simulator: runs the board's UI code (ui/ui.c) in a 720x720 SDL window with
// fake Spotify data, or renders one frame to a PNG.
//
//   sim/build/sidebox-sim [--scene NAME] [--art cover.png] [--screenshot out.png]
//                         [--tap X,Y] [--swipe X1,Y1,X2,Y2] ...
//
// Scenes: playing (default), paused, long, idle, waiting
// --tap / --swipe play scripted touches (in order) before the screenshot, and every UI action
// is printed, so touch handling can be tested without a window.

#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include "lvgl.h"
#include "lvgl_private.h"  // lv_image_decoder_dsc_t internals (decoded pixels)
#include "src/libs/lodepng/lodepng.h"
#include "ui.h"

#define SCREEN   720
#define ART_SIDE UI_ART_SIDE

typedef struct {
    const char *name;
    bool send_state;  // false: behave as if the Mac helper isn't running
    np_state_t state;
} scene_t;

#define TRACK                                    \
    .active = true, .title = "Neon Afternoon",   \
    .artist = "The Placeholders",                \
    .album = "Lorem Ipsum (Deluxe Edition)",     \
    .duration_ms = 214000, .position_ms = 83000

static const scene_t scenes[] = {
    {"playing", true, {TRACK, .playing = true}},
    {"paused", true, {TRACK, .playing = false}},
    {"long", true, {
        .active = true, .playing = true,
        .title = "This Song Title Is Far Too Long To Fit On A Four Inch Screen",
        .artist = "An Artist With An Unreasonably Long Name, Featuring Several Friends",
        .album = "The Album Name Is Also Rather Long (Remastered 2026 Anniversary Edition)",
        .duration_ms = 3725000, .position_ms = 1999000,
    }},
    {"idle", true, {.active = false}},
    {"waiting", false, {0}},
};

static uint32_t now_ms(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint32_t)(ts.tv_sec * 1000 + ts.tv_nsec / 1000000);
}

/* --- Files and images ------------------------------------------------------------------ */

static unsigned char *read_file(const char *path, size_t *len)
{
    FILE *f = fopen(path, "rb");
    if (!f) {
        return NULL;
    }
    fseek(f, 0, SEEK_END);
    *len = (size_t)ftell(f);
    fseek(f, 0, SEEK_SET);
    unsigned char *buf = malloc(*len);
    if (buf && fread(buf, 1, *len, f) != *len) {
        free(buf);
        buf = NULL;
    }
    fclose(f);
    return buf;
}

// A PNG file as an LVGL image source. LVGL's PNG decoder (LV_USE_LODEPNG) decodes it when
// drawn. The file's bytes are kept for the lifetime of the program.
static const lv_image_dsc_t *png_image(const char *path)
{
    size_t len;
    unsigned char *png = read_file(path, &len);
    if (!png) {
        fprintf(stderr, "can't read %s\n", path);
        return NULL;
    }
    lv_image_dsc_t *dsc = calloc(1, sizeof(*dsc));
    dsc->header.magic = LV_IMAGE_HEADER_MAGIC;
    dsc->header.cf = LV_COLOR_FORMAT_RAW_ALPHA;  // "encoded data, let a decoder handle it"
    dsc->data_size = (uint32_t)len;
    dsc->data = png;
    return dsc;
}

static uint16_t rgb565(unsigned r, unsigned g, unsigned b)
{
    return (uint16_t)(((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3));
}

// Album art as the helper sends it: ART_SIDE^2 RGB565 + a darkened average color.
// Without --art, draw a gradient so there's something to look at.
static uint16_t *make_art(const char *path, uint32_t *bg)
{
    static uint16_t art[ART_SIDE * ART_SIDE];
    uint64_t sum[3] = {0};

    // Decode through LVGL: gives ARGB8888 pixels (B, G, R, A in memory)
    lv_image_decoder_dsc_t dec;
    const lv_image_dsc_t *png = path ? png_image(path) : NULL;
    const lv_draw_buf_t *src = NULL;
    if (png && lv_image_decoder_open(&dec, png, NULL) == LV_RESULT_OK) {
        src = dec.decoded;
    } else if (path) {
        fprintf(stderr, "can't decode %s, using a gradient\n", path);
    }

    for (int y = 0; y < ART_SIDE; y++) {
        for (int x = 0; x < ART_SIDE; x++) {
            unsigned r, g, b;
            if (src) {  // nearest-neighbor resize
                const uint8_t *p = src->data + (y * src->header.h / ART_SIDE) * src->header.stride +
                                   (x * src->header.w / ART_SIDE) * 4;
                r = p[2], g = p[1], b = p[0];
            } else {
                r = 40 + x * 180 / ART_SIDE;
                g = 60 + (x + y) * 60 / (2 * ART_SIDE);
                b = 200 - y * 120 / ART_SIDE;
            }
            sum[0] += r, sum[1] += g, sum[2] += b;
            art[y * ART_SIDE + x] = rgb565(r, g, b);
        }
    }
    if (src) {
        lv_image_decoder_close(&dec);
    }

    const unsigned n = ART_SIDE * ART_SIDE;
    *bg = ((uint32_t)(sum[0] / n * 35 / 100) << 16) | ((uint32_t)(sum[1] / n * 35 / 100) << 8) |
          (uint32_t)(sum[2] / n * 35 / 100);
    return art;
}

/* --- Headless rendering ---------------------------------------------------------------- */

static uint16_t framebuf[SCREEN * SCREEN];

static void headless_flush_cb(lv_display_t *disp, const lv_area_t *area, uint8_t *px)
{
    lv_display_flush_ready(disp);
}

static lv_display_t *headless_display(void)
{
    lv_tick_set_cb(now_ms);
    lv_display_t *disp = lv_display_create(SCREEN, SCREEN);
    lv_display_set_color_format(disp, LV_COLOR_FORMAT_RGB565);
    lv_display_set_buffers(disp, framebuf, NULL, sizeof(framebuf), LV_DISPLAY_RENDER_MODE_FULL);
    lv_display_set_flush_cb(disp, headless_flush_cb);
    return disp;
}

static int save_screenshot(const char *path)
{
    static unsigned char rgba[SCREEN * SCREEN * 4];
    for (int i = 0; i < SCREEN * SCREEN; i++) {
        uint16_t c = framebuf[i];
        rgba[i * 4 + 0] = (uint8_t)(((c >> 11) & 0x1f) * 255 / 31);
        rgba[i * 4 + 1] = (uint8_t)(((c >> 5) & 0x3f) * 255 / 63);
        rgba[i * 4 + 2] = (uint8_t)((c & 0x1f) * 255 / 31);
        rgba[i * 4 + 3] = 255;
    }
    unsigned char *png = NULL;
    size_t len = 0;
    unsigned err = lodepng_encode32(&png, &len, rgba, SCREEN, SCREEN);
    FILE *f = err ? NULL : fopen(path, "wb");
    if (!f || fwrite(png, 1, len, f) != len) {
        fprintf(stderr, "can't write %s\n", path);
        return 1;
    }
    fclose(f);
    lv_free(png);
    printf("wrote %s\n", path);
    return 0;
}

/* --- Fake Mac helper -------------------------------------------------------------------- */

static const char *fake_titles[] = {"Neon Afternoon", "Second Track", "Third Track"};
static int track_idx;
static np_state_t state;
static uint32_t pos_base, pos_start;  // position = pos_base + time since pos_start (if playing)

static uint32_t fake_position(void)
{
    uint32_t pos = pos_base + (state.playing ? now_ms() - pos_start : 0);
    return pos < state.duration_ms ? pos : state.duration_ms;
}

static void send_state(void)
{
    state.position_ms = fake_position();
    ui_set_state(&state);
}

// What Spotify would do when the board sends a media key
static void on_action(ui_action_t action)
{
    static const char *names[] = {"prev", "play/pause", "next"};
    printf("action: %s\n", names[action]);
    fflush(stdout);

    pos_base = fake_position();
    pos_start = now_ms();
    if (action == UI_ACTION_PLAY_PAUSE) {
        state.playing = !state.playing;
    } else {
        int n = sizeof(fake_titles) / sizeof(fake_titles[0]);
        track_idx = (track_idx + (action == UI_ACTION_NEXT ? 1 : n - 1)) % n;
        snprintf(state.title, sizeof(state.title), "%s", fake_titles[track_idx]);
        pos_base = 0;
    }
    send_state();
}

/* --- Scripted touch input ---------------------------------------------------------------- */

typedef struct {
    int16_t x, y;
    bool pressed;
} touch_sample_t;

static touch_sample_t script[1024];
static int script_len, script_pos;

static void script_add(int x, int y, bool pressed, int count)
{
    while (count-- > 0 && script_len < (int)(sizeof(script) / sizeof(script[0]))) {
        script[script_len++] = (touch_sample_t){(int16_t)x, (int16_t)y, pressed};
    }
}

static void script_tap(int x, int y)
{
    script_add(x, y, true, 5);
    script_add(x, y, false, 15);
}

static void script_swipe(int x1, int y1, int x2, int y2)
{
    const int steps = 12;  // one sample per indev read (~16ms): ~200ms swipe
    for (int i = 0; i <= steps; i++) {
        script_add(x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps, true, 1);
    }
    script_add(x2, y2, false, 15);
}

static void script_read_cb(lv_indev_t *indev, lv_indev_data_t *data)
{
    static touch_sample_t last;
    if (script_pos < script_len) {
        last = script[script_pos++];
    } else {
        last.pressed = false;
    }
    data->point.x = last.x;
    data->point.y = last.y;
    data->state = last.pressed ? LV_INDEV_STATE_PRESSED : LV_INDEV_STATE_RELEASED;
}

/* --- Main -------------------------------------------------------------------------------- */

static void usage(void)
{
    fprintf(stderr, "usage: sidebox-sim [--scene NAME] [--art cover.png] [--screenshot out.png]\n"
                    "                   [--tap X,Y] [--swipe X1,Y1,X2,Y2] ...\n"
                    "scenes:");
    for (size_t i = 0; i < sizeof(scenes) / sizeof(scenes[0]); i++) {
        fprintf(stderr, " %s", scenes[i].name);
    }
    fprintf(stderr, "\n");
    exit(2);
}

int main(int argc, char **argv)
{
    const char *scene_name = "playing", *art_path = NULL, *screenshot = NULL;
    for (int i = 1; i < argc; i++) {
        int x1, y1, x2, y2;
        if (i + 1 < argc && strcmp(argv[i], "--scene") == 0) {
            scene_name = argv[++i];
        } else if (i + 1 < argc && strcmp(argv[i], "--art") == 0) {
            art_path = argv[++i];
        } else if (i + 1 < argc && strcmp(argv[i], "--screenshot") == 0) {
            screenshot = argv[++i];
        } else if (i + 1 < argc && strcmp(argv[i], "--tap") == 0 &&
                   sscanf(argv[++i], "%d,%d", &x1, &y1) == 2) {
            script_tap(x1, y1);
        } else if (i + 1 < argc && strcmp(argv[i], "--swipe") == 0 &&
                   sscanf(argv[++i], "%d,%d,%d,%d", &x1, &y1, &x2, &y2) == 4) {
            script_swipe(x1, y1, x2, y2);
        } else {
            usage();
        }
    }
    const scene_t *scene = NULL;
    for (size_t i = 0; i < sizeof(scenes) / sizeof(scenes[0]); i++) {
        if (strcmp(scenes[i].name, scene_name) == 0) {
            scene = &scenes[i];
        }
    }
    if (!scene) {
        usage();
    }

    lv_init();
    lv_display_t *disp;
    if (screenshot) {
        disp = headless_display();
    } else {
        disp = lv_sdl_window_create(SCREEN, SCREEN);
        lv_sdl_window_set_title(disp, "sidebox");
        lv_sdl_mouse_create();
    }
    if (script_len > 0) {
        lv_indev_t *touch = lv_indev_create();
        lv_indev_set_type(touch, LV_INDEV_TYPE_POINTER);
        lv_indev_set_read_cb(touch, script_read_cb);
    }

    ui_init(png_image(SIDEBOX_ROOT "/assets/logo_240.png"));
    ui_set_action_cb(on_action);

    // Pretend to be the Mac helper: art once, then state every second
    state = scene->state;
    pos_base = state.position_ms;
    pos_start = now_ms();
    if (scene->send_state && state.active) {
        uint32_t bg;
        const uint16_t *art = make_art(art_path, &bg);
        ui_set_art((const uint8_t *)art, ART_SIDE, ART_SIDE, bg);
    }
    if (scene->send_state) {
        send_state();
    }

    uint32_t last_send = now_ms();
    while (!screenshot || script_pos < script_len) {
        uint32_t idle = lv_timer_handler();
        if (scene->send_state && now_ms() - last_send >= 1000) {
            last_send = now_ms();
            send_state();
        }
        usleep((idle < 2 ? idle : 2) * 1000);
    }

    lv_refr_now(disp);
    return save_screenshot(screenshot);
}
