cmake_minimum_required(VERSION 3.16)

include(../tools/ccache.cmake)
# Ours replaces ESP-IDF's own ccache switch (idf.py --ccache, IDF_CCACHE_ENABLE)
set(CCACHE_ENABLE 0)

# The values in an existing sdkconfig win over sdkconfig.defaults, so an outdated one would silently
# keep old settings. Make a new one every time CMake runs, which a change to the defaults triggers.
file(REMOVE ${CMAKE_CURRENT_LIST_DIR}/sdkconfig)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    ${CMAKE_CURRENT_LIST_DIR}/sdkconfig.defaults)

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
# A commit that changes only the Mac app should leave the firmware identical.
set(PROJECT_VER "1")
project(sidebox)

# With CONFIG_LV_USE_PPA, a private header of LVGL's includes the PPA's driver. esp_lv_decoder uses that
# header, but LVGL keeps the dependency to itself, so its users don't find the driver.
idf_component_get_property(lvgl lvgl__lvgl COMPONENT_LIB)
target_link_libraries(${lvgl} PUBLIC idf::esp_driver_ppa)
