cmake_minimum_required(VERSION 3.19)
project(sidebox_sim C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)
include(../tools/ccache.cmake)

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

# Clone `repo` at `tag`, once for all worktrees, and set <name>_SOURCE_DIR to it. Each version gets
# its own folder, so branches can use different ones. Treat them as read-only.
function(fetch_shared name repo tag)
    set(cache $ENV{HOME}/Library/Caches/sidebox)
    set(dir ${cache}/${name}-${tag})
    file(LOCK ${cache} DIRECTORY GUARD FUNCTION)  # another worktree may be cloning it right now
    if(NOT EXISTS ${dir})
        message(STATUS "Downloading ${name} ${tag} to ${dir}")
        file(REMOVE_RECURSE ${dir}.tmp)  # left over if an earlier clone was interrupted
        execute_process(
            COMMAND git -c advice.detachedHead=false clone --quiet --depth 1 --branch ${tag}
                    ${repo} ${dir}.tmp
            COMMAND_ERROR_IS_FATAL ANY)
        file(RENAME ${dir}.tmp ${dir})
    endif()
    set(${name}_SOURCE_DIR ${dir} PARENT_SCOPE)
endfunction()

fetch_shared(lvgl https://github.com/lvgl/lvgl.git v${LVGL_VERSION})
# cJSON: same version ESP-IDF bundles. Only its source file is used, so skip its own CMake.
fetch_shared(cjson https://github.com/DaveGamble/cJSON.git v1.7.19)

set(LV_BUILD_SET_CONFIG_OPTS ON CACHE BOOL "" FORCE)  # lets LVGL's CMake see LV_USE_SDL
set(LV_FETCH_DEPENDENCIES OFF CACHE BOOL "" FORCE)    # use Homebrew's SDL2
set(CONFIG_LV_USE_THORVG OFF CACHE BOOL "" FORCE)
add_subdirectory(${lvgl_SOURCE_DIR} lvgl)

# The board's UI, as-is. New widgets are picked up automatically.
file(GLOB UI_SOURCES CONFIGURE_DEPENDS ../ui/*.c ../ui/widgets/*.c)

add_executable(sidebox-sim main.c memory.c ${UI_SOURCES} ${cjson_SOURCE_DIR}/cJSON.c)
include(../ui/fonts.cmake)
add_design_fonts(sidebox-sim)
include(../ui/images.cmake)
add_design_images(sidebox-sim)
include(../ui/widgets.cmake)
add_widget_list(sidebox-sim)

# The backdrops of the fake Spotify's tracks, rendered by the helper's own code. The simulator
# only loads the PNGs.
set(BACKDROPS_DIR ${CMAKE_CURRENT_BINARY_DIR}/backdrops)
set(BACKDROPS_SCRIPT ${CMAKE_CURRENT_SOURCE_DIR}/../tools/make-backdrops.py)
set(HOST ${CMAKE_CURRENT_SOURCE_DIR}/../host)
add_custom_command(
    OUTPUT ${BACKDROPS_DIR}/0.png
    COMMAND uv run --project ${HOST} ${BACKDROPS_SCRIPT} --design ${BACKDROPS_DIR}
    DEPENDS ${BACKDROPS_SCRIPT} ${HOST}/sidebox_host/artwork.py
            ${CMAKE_CURRENT_SOURCE_DIR}/../design/widgets/player.js
    COMMENT "Rendering the backdrops of the design's tracks"
    VERBATIM)
target_sources(sidebox-sim PRIVATE ${BACKDROPS_DIR}/0.png)

target_include_directories(sidebox-sim PRIVATE ../ui ${cjson_SOURCE_DIR})
find_package(SDL2 REQUIRED)  # for main.c: LVGL's private headers include SDL's
target_link_libraries(sidebox-sim PRIVATE lvgl::lvgl SDL2::SDL2)
target_compile_options(sidebox-sim PRIVATE -Wall)
target_compile_definitions(sidebox-sim PRIVATE
    SIDEBOX_ROOT="${CMAKE_CURRENT_SOURCE_DIR}/.."
    BACKDROPS_DIR="${BACKDROPS_DIR}")
