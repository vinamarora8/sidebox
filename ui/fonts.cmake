# The design's fonts, generated into ui/fonts/ by tools/make-fonts.py (they can't be in git, see
# there). Used by both builds: sim/ and firmware/main/.

set(FONTS_SCRIPT ${CMAKE_CURRENT_LIST_DIR}/../tools/make-fonts.py)
set(FONTS_CLOCK_TTF ${CMAKE_CURRENT_LIST_DIR}/../design/fonts/BebasNeue-Regular.ttf)
set(FONTS)
foreach(name font_20 font_24 font_40 font_clock)
    list(APPEND FONTS ${CMAKE_CURRENT_LIST_DIR}/fonts/${name}.c)
endforeach()

# Compile the fonts into `target`, (re)generating them when missing or out of date
function(add_design_fonts target)
    add_custom_command(
        OUTPUT ${FONTS}
        COMMAND uv run --script ${FONTS_SCRIPT}
        DEPENDS ${FONTS_SCRIPT} ${FONTS_CLOCK_TTF}
        COMMENT "Converting the design's fonts"
        VERBATIM)
    target_sources(${target} PRIVATE ${FONTS})
endfunction()
