// sidebox desktop simulator: runs the board's UI code (ui/ui.c) in a 720x720 SDL window with
// fake Spotify data, or renders one frame to a PNG.
//
//   sim/build/sidebox-sim [--scene NAME] [--art cover.png] [--screenshot out.png]
//
// Scenes: playing (default), paused, long, idle, waiting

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
#define ART_SIDE 400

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

/* --- Main -------------------------------------------------------------------------------- */

static void usage(void)
{
    fprintf(stderr, "usage: sidebox-sim [--scene NAME] [--art cover.png] [--screenshot out.png]\n"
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
        if (i + 1 < argc && strcmp(argv[i], "--scene") == 0) {
            scene_name = argv[++i];
        } else if (i + 1 < argc && strcmp(argv[i], "--art") == 0) {
            art_path = argv[++i];
        } else if (i + 1 < argc && strcmp(argv[i], "--screenshot") == 0) {
            screenshot = argv[++i];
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

    ui_init(png_image(SIDEBOX_ROOT "/assets/logo_240.png"));

    // Pretend to be the Mac helper: art once, then state every second
    np_state_t state = scene->state;
    if (scene->send_state && state.active) {
        uint32_t bg;
        const uint16_t *art = make_art(art_path, &bg);
        ui_set_art((const uint8_t *)art, ART_SIDE, ART_SIDE, bg);
    }
    if (scene->send_state) {
        ui_set_state(&state);
    }

    if (screenshot) {
        lv_refr_now(disp);
        return save_screenshot(screenshot);
    }

    uint32_t start = now_ms(), last_send = start, base_pos = state.position_ms;
    while (1) {
        uint32_t idle = lv_timer_handler();
        if (scene->send_state && now_ms() - last_send >= 1000) {
            last_send = now_ms();
            if (state.playing) {
                state.position_ms = base_pos + (last_send - start);
                if (state.position_ms > state.duration_ms) {  // loop the fake track
                    state.position_ms = base_pos = 0;
                    start = last_send;
                }
            }
            ui_set_state(&state);
        }
        usleep((idle < 5 ? idle : 5) * 1000);
    }
}
