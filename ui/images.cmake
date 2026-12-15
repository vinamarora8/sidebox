# The design's drawn icons, generated into ui/images/ by tools/make-images.py from the SVGs in
# design/widgets/volume.js, so the two can't drift. Used by both builds: sim/ and firmware/main/.

set(IMAGES_SCRIPT ${CMAKE_CURRENT_LIST_DIR}/../tools/make-images.py)
set(IMAGES_DESIGN ${CMAKE_CURRENT_LIST_DIR}/../design/widgets/volume.js)
set(IMAGES ${CMAKE_CURRENT_LIST_DIR}/images/speaker.c)

# Compile the images into `target`, (re)generating them when missing or out of date
function(add_design_images target)
    add_custom_command(
        OUTPUT ${IMAGES}
        COMMAND uv run --script ${IMAGES_SCRIPT}
        DEPENDS ${IMAGES_SCRIPT} ${IMAGES_DESIGN}
        COMMENT "Converting the design's icons"
        VERBATIM)
    target_sources(${target} PRIVATE ${IMAGES})
endfunction()
