# The drawn icons of all widgets, generated into ui/images/ by tools/make-images.py from their
# designs (widgets/*/design.js), so the two can't drift. Used by both builds: sim/ and
# firmware/main/.

set(IMAGES_SCRIPT ${CMAKE_CURRENT_LIST_DIR}/../tools/make-images.py)
# CONFIGURE_DEPENDS: every build checks if there are files that came or went
file(GLOB IMAGES_DESIGNS CONFIGURE_DEPENDS ${CMAKE_CURRENT_LIST_DIR}/../widgets/*/design.js)
set(IMAGES ${CMAKE_CURRENT_LIST_DIR}/images/images.c)

# Compile the images into `target`, (re)generating them when a design was added, removed or changed
function(add_design_images target)
    add_custom_command(
        OUTPUT ${IMAGES}
        COMMAND uv run --script ${IMAGES_SCRIPT} ${IMAGES} ${IMAGES_DESIGNS}
        DEPENDS ${IMAGES_SCRIPT} ${IMAGES_DESIGNS}
        COMMENT "Converting the design's icons"
        VERBATIM)
    target_sources(${target} PRIVATE ${IMAGES})
endfunction()
