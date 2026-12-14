idf_component_register(
    SRCS "main.c" "usb.c" "link.c" "perf.c" "png_image.c"
         "../../ui/ui.c"  # shared with the desktop simulator (sim/)
    INCLUDE_DIRS "." "../../ui"
    EMBED_FILES "../../assets/logo_240.png"
)
