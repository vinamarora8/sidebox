// LVGL config for the desktop simulator. Only overrides are listed; everything else uses
// LVGL's defaults (lv_conf_internal.h). Keep rendering-related settings in line with the
// board's sdkconfig so the simulator looks the same.
#ifndef LV_CONF_H
#define LV_CONF_H

// Same as the board: 16-bit RGB565 framebuffer, ~60Hz refresh
#define LV_COLOR_FORMAT_DEFAULT LV_COLOR_FORMAT_RGB565
#define LV_DEF_REFR_PERIOD 16

#define LV_USE_STDLIB_MALLOC  LV_STDLIB_CUSTOM  // memory.c: the C library's, and counted
#define LV_USE_STDLIB_STRING  LV_STDLIB_CLIB
#define LV_USE_STDLIB_SPRINTF LV_STDLIB_CLIB

#define LV_USE_SNAPSHOT 1 // pictures of the pages, for swiping (ui/pager.c)

#define LV_USE_LOG 1
#define LV_LOG_LEVEL LV_LOG_LEVEL_WARN
#define LV_LOG_PRINTF 1

// Simulator only: PNG loading (logo, --art) and saving (--screenshot)
#define LV_USE_LODEPNG 1

#define LV_USE_SDL 1
#define LV_SDL_INCLUDE_PATH <SDL2/SDL.h>
#define LV_SDL_RENDER_MODE LV_DISPLAY_RENDER_MODE_DIRECT
#define LV_SDL_DIRECT_EXIT 1  // closing the window quits

// On by default. They're 410 files we don't use (CMake's CONFIG_LV_BUILD_* follow these).
#define LV_BUILD_EXAMPLES 0
#define LV_BUILD_DEMOS 0

#endif
