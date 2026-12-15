cmake_minimum_required(VERSION 3.16)
project(sidebox_sim C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

# Use the same LVGL version as the firmware: read it from firmware/dependencies.lock, e.g.
#   lvgl/lvgl:
#     ...
#     version: 9.6.0~1     <- the component's own version (nested deps are indented deeper)
set(DEPS_LOCK ${CMAKE_CURRENT_SOURCE_DIR}/../firmware/dependencies.lock)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${DEPS_LOCK})
file(READ ${DEPS_LOCK} lock)
string(FIND "${lock}" "\n  lvgl/lvgl:\n" pos)
if(pos EQUAL -1)
    message(FATAL_ERROR "lvgl/lvgl not found in ${DEPS_LOCK}")
endif()
string(SUBSTRING "${lock}" ${pos} -1 lock)
if(NOT lock MATCHES "\n    version: ([0-9]+\\.[0-9]+\\.[0-9]+)")
    message(FATAL_ERROR "can't find the LVGL version in ${DEPS_LOCK}")
endif()
set(LVGL_VERSION ${CMAKE_MATCH_1})
message(STATUS "LVGL ${LVGL_VERSION} (from firmware/dependencies.lock)")

include(FetchContent)
FetchContent_Declare(lvgl
    GIT_REPOSITORY https://github.com/lvgl/lvgl.git
    GIT_TAG v${LVGL_VERSION}
    GIT_SHALLOW TRUE)

set(LV_BUILD_CONF_PATH ${CMAKE_CURRENT_SOURCE_DIR}/lv_conf.h CACHE PATH "" FORCE)
set(LV_BUILD_SET_CONFIG_OPTS ON CACHE BOOL "" FORCE)  # lets LVGL's CMake see LV_USE_SDL
set(LV_FETCH_DEPENDENCIES OFF CACHE BOOL "" FORCE)    # use Homebrew's SDL2
set(CONFIG_LV_BUILD_DEMOS OFF CACHE BOOL "" FORCE)
set(CONFIG_LV_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(CONFIG_LV_USE_THORVG OFF CACHE BOOL "" FORCE)
FetchContent_MakeAvailable(lvgl)

# cJSON: same version ESP-IDF bundles. Only its source file is used, so skip its own CMake.
FetchContent_Declare(cjson
    GIT_REPOSITORY https://github.com/DaveGamble/cJSON.git
    GIT_TAG v1.7.19
    GIT_SHALLOW TRUE
    SOURCE_SUBDIR do-not-build)
FetchContent_MakeAvailable(cjson)

# The board's UI, as-is. New views are picked up automatically.
file(GLOB UI_SOURCES CONFIGURE_DEPENDS ../ui/*.c ../ui/views/*.c)

add_executable(sidebox-sim main.c ${UI_SOURCES} ${cjson_SOURCE_DIR}/cJSON.c)
include(../ui/fonts.cmake)
add_design_fonts(sidebox-sim)
include(../ui/images.cmake)
add_design_images(sidebox-sim)

# The backdrops of the fake Spotify's tracks, rendered by the helper's own code. The simulator
# only loads the PNGs.
set(BACKDROPS_DIR ${CMAKE_CURRENT_BINARY_DIR}/backdrops)
set(BACKDROPS_SCRIPT ${CMAKE_CURRENT_SOURCE_DIR}/../tools/make-backdrops.py)
set(HOST ${CMAKE_CURRENT_SOURCE_DIR}/../host)
add_custom_command(
    OUTPUT ${BACKDROPS_DIR}/0.png
    COMMAND uv run --project ${HOST} ${BACKDROPS_SCRIPT} --design ${BACKDROPS_DIR}
    DEPENDS ${BACKDROPS_SCRIPT} ${HOST}/sidebox_host/artwork.py
            ${CMAKE_CURRENT_SOURCE_DIR}/../design/app.js
    COMMENT "Rendering the backdrops of the design's tracks"
    VERBATIM)
target_sources(sidebox-sim PRIVATE ${BACKDROPS_DIR}/0.png)

target_include_directories(sidebox-sim PRIVATE ../ui ${cjson_SOURCE_DIR})
target_link_libraries(sidebox-sim PRIVATE lvgl::lvgl)
target_compile_options(sidebox-sim PRIVATE -Wall)
target_compile_definitions(sidebox-sim PRIVATE
    SIDEBOX_ROOT="${CMAKE_CURRENT_SOURCE_DIR}/.."
    BACKDROPS_DIR="${BACKDROPS_DIR}")
