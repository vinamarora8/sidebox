// sidebox desktop simulator: runs the board's UI (ui/) in a 720x720 SDL window, or renders one
// frame to a PNG. A fake Mac helper feeds it the same messages the real one sends
// (docs/protocol.md) and reacts to its actions the way Spotify and the Mac would.
//
//   sim/build/sidebox-sim [--scene NAME] [--art cover.png] [--screenshot out.png]
//                         [--tap X,Y] [--swipe X1,Y1,X2,Y2] [--drag X1,Y1,X2,Y2,MS[,HOLD_MS]] ...
//
// Scenes: playing (default), paused, long, idle, waiting, muted, no_volume, volume_keys
// --tap / --swipe / --drag play scripted touches (in order) before the screenshot, and every
// action the UI sends is printed (`action: volume.set level=40`), so touch handling can be tested
// without a window. --drag slides from X1,Y1 to X2,Y2 over MS, then holds still for HOLD_MS.

#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include "cJSON.h"
#include "lvgl.h"
#include "lvgl_private.h" // lv_image_decoder_dsc_t internals (decoded pixels)
#include "src/libs/lodepng/lodepng.h"
#include "ui.h"

#define SCREEN    720
#define ART_SIDE  360 // what the real helper sends (ART_SIDE in ui/views/now_playing.c)
#define SAMPLE_MS LV_DEF_REFR_PERIOD // the touch input is read once per display refresh

typedef struct {
    const char *name;
    bool helper_running; // false: send nothing, like when the helper isn't running
    bool active, playing;
    const char *title, *artist, *album;
    uint32_t duration_ms, position_ms;
    int volume; // 0..100, or -1: the Mac's output device has no volume control
    bool muted;
    bool volume_keys; // the Mac's volume keeps changing, as if someone pressed the volume keys
} scene_t;

#define TRACK                                                                                      \
    .active = true, .title = "Neon Afternoon", .artist = "The Placeholders",                       \
    .album = "Lorem Ipsum (Deluxe Edition)", .duration_ms = 214000, .position_ms = 83000

static const scene_t scenes[] = {
    { "playing", true, TRACK, .playing = true, .volume = 60 },
    { "paused", true, TRACK, .playing = false, .volume = 60 },
    { "long", true, .active = true, .playing = true,
      .title = "This Song Title Is Far Too Long To Fit On A Four Inch Screen",
      .artist = "An Artist With An Unreasonably Long Name, Featuring Several Friends",
      .album = "The Album Name Is Also Rather Long (Remastered 2026 Anniversary Edition)",
      .duration_ms = 3725000, .position_ms = 1999000, .volume = 25 },
    { "idle", true, .active = false, .volume = 60 },
    { "waiting", false },
    { "muted", true, TRACK, .playing = true, .volume = 60, .muted = true },
    { "no_volume", true, TRACK, .playing = true, .volume = -1 },
    { "volume_keys", true, TRACK, .playing = true, .volume = 60, .volume_keys = true },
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
    dsc->header.cf = LV_COLOR_FORMAT_RAW_ALPHA; // "encoded data, let a decoder handle it"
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
    uint64_t sum[3] = { 0 };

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
            if (src) { // nearest-neighbor resize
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

// LVGL rejects a misaligned buffer (and then draws nothing), so don't rely on the linker
static _Alignas(LV_DRAW_BUF_ALIGN) uint16_t framebuf[SCREEN * SCREEN];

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

/* --- Fake Mac helper ------------------------------------------------------------------- */

static const char *fake_titles[] = { "Neon Afternoon", "Second Track", "Third Track" };
static const scene_t *scene;
static int track_idx;
static bool playing;
static const char *title;
static uint32_t pos_base, pos_start; // position = pos_base + time since pos_start (if playing)
static bool state_changed;           // an action changed the fake Spotify state
static int volume;                   // the fake Mac's output volume, -1 for no volume control
static bool muted;
static bool volume_changed; // send volume.state from the main loop

static uint32_t fake_position(void)
{
    uint32_t pos = pos_base + (playing ? now_ms() - pos_start : 0);
    return pos < scene->duration_ms ? pos : scene->duration_ms;
}

static void deliver(cJSON *msg)
{
    ui_on_message(msg);
    cJSON_Delete(msg);
}

static void send_clock(void)
{
    cJSON *msg = cJSON_CreateObject();
    cJSON_AddStringToObject(msg, "topic", "clock");
    cJSON_AddNumberToObject(msg, "unix", (double)time(NULL));
    cJSON_AddNumberToObject(msg, "utc_offset", 0);
    deliver(msg);
}

static void send_spotify_state(void)
{
    cJSON *msg = cJSON_CreateObject();
    cJSON_AddStringToObject(msg, "topic", "spotify.state");
    cJSON_AddBoolToObject(msg, "active", scene->active);
    if (scene->active) {
        cJSON_AddBoolToObject(msg, "playing", playing);
        cJSON_AddStringToObject(msg, "title", title);
        cJSON_AddStringToObject(msg, "artist", scene->artist);
        cJSON_AddStringToObject(msg, "album", scene->album);
        cJSON_AddNumberToObject(msg, "duration_ms", scene->duration_ms);
        cJSON_AddNumberToObject(msg, "position_ms", fake_position());
    }
    deliver(msg);
}

static void send_volume_state(void)
{
    cJSON *msg = cJSON_CreateObject();
    cJSON_AddStringToObject(msg, "topic", "volume.state");
    cJSON_AddBoolToObject(msg, "available", volume >= 0);
    if (volume >= 0) {
        cJSON_AddNumberToObject(msg, "level", volume);
        cJSON_AddBoolToObject(msg, "muted", muted);
    }
    deliver(msg);
}

static void send_art(const char *art_path)
{
    uint32_t tint;
    const uint16_t *px = make_art(art_path, &tint);
    cJSON *header = cJSON_CreateObject();
    cJSON_AddStringToObject(header, "topic", "spotify.art");
    cJSON_AddNumberToObject(header, "w", ART_SIDE);
    cJSON_AddNumberToObject(header, "h", ART_SIDE);
    cJSON_AddStringToObject(header, "format", "rgb565");
    cJSON_AddNumberToObject(header, "tint", tint);
    ui_on_blob(header, (const uint8_t *)px, ART_SIDE * ART_SIDE * 2);
    cJSON_Delete(header);
}

// Prints `action: NAME key=value ...`
static void print_action(const char *action, const cJSON *msg)
{
    printf("action: %s", action);
    const cJSON *param;
    cJSON_ArrayForEach(param, msg)
    {
        if (strcmp(param->string, "action") != 0) {
            char *value = cJSON_PrintUnformatted(param);
            printf(" %s=%s", param->string, value);
            cJSON_free(value);
        }
    }
    printf("\n");
    fflush(stdout);
}

// Volume actions: react like the Mac would
static void on_volume_action(const char *action, const cJSON *msg)
{
    if (strcmp(action, "volume.set") == 0) {
        volume = (int)cJSON_GetNumberValue(cJSON_GetObjectItemCaseSensitive(msg, "level"));
        muted = false;
    } else if (strcmp(action, "volume.mute") == 0) {
        muted = cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(msg, "muted"));
    }
    volume_changed = true;
}

// ui_platform_t.send: an action from the UI. React like Spotify or the Mac would; the new state
// goes out from the main loop, like the real helper's reply.
static void on_action(const cJSON *msg)
{
    const char *action = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(msg, "action"));
    action = action ? action : "?";
    print_action(action, msg);
    if (strncmp(action, "volume.", 7) == 0) {
        on_volume_action(action, msg);
        return;
    }

    pos_base = fake_position();
    pos_start = now_ms();
    int n = sizeof(fake_titles) / sizeof(fake_titles[0]);
    if (strcmp(action, "spotify.play_pause") == 0) {
        playing = !playing;
    } else if (strcmp(action, "spotify.next") == 0 || strcmp(action, "spotify.prev") == 0) {
        track_idx = (track_idx + (strcmp(action, "spotify.next") == 0 ? 1 : n - 1)) % n;
        title = fake_titles[track_idx];
        pos_base = 0;
    }
    state_changed = true;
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
        script[script_len++] = (touch_sample_t){ (int16_t)x, (int16_t)y, pressed };
    }
}

static void script_tap(int x, int y)
{
    script_add(x, y, true, 5);
    script_add(x, y, false, 15);
}

// Press at (x1,y1), slide to (x2,y2) over `ms`, hold still for `hold_ms`, release
static void script_drag(int x1, int y1, int x2, int y2, int ms, int hold_ms)
{
    int steps = ms / SAMPLE_MS > 0 ? ms / SAMPLE_MS : 1;
    for (int i = 0; i <= steps; i++) {
        script_add(x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps, true, 1);
    }
    script_add(x2, y2, true, hold_ms / SAMPLE_MS);
    script_add(x2, y2, false, 15);
}

static void script_swipe(int x1, int y1, int x2, int y2)
{
    script_drag(x1, y1, x2, y2, 200, 0);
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
    fprintf(
        stderr,
        "usage: sidebox-sim [--scene NAME] [--art cover.png] [--screenshot out.png]\n"
        "                   [--tap X,Y] [--swipe X1,Y1,X2,Y2] [--drag X1,Y1,X2,Y2,MS[,HOLD_MS]]\n"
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
        int x1, y1, x2, y2, ms, hold_ms = 0;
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
        } else if (i + 1 < argc && strcmp(argv[i], "--drag") == 0 &&
                   sscanf(argv[++i], "%d,%d,%d,%d,%d,%d", &x1, &y1, &x2, &y2, &ms, &hold_ms) >= 5) {
            script_drag(x1, y1, x2, y2, ms, hold_ms);
        } else {
            usage();
        }
    }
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

    static ui_platform_t platform = { .send = on_action };
    platform.logo = png_image(SIDEBOX_ROOT "/assets/logo_240.png");
    ui_init(&platform);

    playing = scene->playing;
    title = scene->title;
    pos_base = scene->position_ms;
    pos_start = now_ms();
    volume = scene->volume;
    muted = scene->muted;
    if (scene->helper_running) {
        send_clock();
        send_spotify_state();
        send_volume_state();
        if (scene->active) {
            send_art(art_path);
        }
    }

    uint32_t last_beat = now_ms(), last_key = now_ms();
    while (!screenshot || script_pos < script_len) {
        uint32_t idle = lv_timer_handler();
        if (scene->helper_running && now_ms() - last_beat >= 1000) {
            last_beat = now_ms();
            send_clock();
            state_changed = true; // the real helper also resends these at least once a second
            volume_changed = true;
        }
        if (scene->volume_keys && now_ms() - last_key >= 100) {
            last_key = now_ms();
            volume = (volume + 6) % 100;
            volume_changed = true;
        }
        if (state_changed) {
            state_changed = false;
            send_spotify_state();
        }
        if (volume_changed) {
            volume_changed = false;
            send_volume_state();
        }
        usleep((idle < 2 ? idle : 2) * 1000);
    }

    lv_refr_now(disp);
    return save_screenshot(screenshot);
}
