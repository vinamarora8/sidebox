idf_component_register(
    # Every .c in these directories is built, so new files are picked up automatically. So are new
    # widgets, by add_widgets() below. The UI is shared with the desktop simulator (sim/).
    SRC_DIRS "." "../../ui"
    INCLUDE_DIRS "." "../../ui"
    EMBED_FILES "../../assets/logo_240.png"
)

include(../../ui/fonts.cmake)
add_design_fonts(${COMPONENT_LIB})
include(../../ui/images.cmake)
add_design_images(${COMPONENT_LIB})
include(../../ui/widgets.cmake)
add_widgets(${COMPONENT_LIB})

# For esp_async_fbcpy.h (swipe.c), which ESP-IDF 5.5 keeps to itself. LVGL's adapter uses it like this too
idf_component_get_property(lcd_dir esp_lcd COMPONENT_DIR)
target_include_directories(${COMPONENT_LIB} PRIVATE "${lcd_dir}/priv_include")
