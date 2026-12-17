idf_component_register(
    # Every .c in these directories is built, so new files (and new widgets) are picked up
    # automatically. The UI is shared with the desktop simulator (sim/).
    SRC_DIRS "." "../../ui" "../../ui/widgets"
    INCLUDE_DIRS "." "../../ui"
    EMBED_FILES "../../assets/logo_240.png"
)

include(../../ui/fonts.cmake)
add_design_fonts(${COMPONENT_LIB})
include(../../ui/images.cmake)
add_design_images(${COMPONENT_LIB})
include(../../ui/widgets.cmake)
add_widget_list(${COMPONENT_LIB})
