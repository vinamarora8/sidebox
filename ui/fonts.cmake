# The design's fonts and icons, generated into ui/fonts/ by tools/make-fonts.py (San Francisco
# can't be in git, see there). Used by both builds: sim/ and firmware/main/.

set(FONTS_SCRIPT ${CMAKE_CURRENT_LIST_DIR}/../tools/make-fonts.py)
set(FONTS_SOURCES
    ${CMAKE_CURRENT_LIST_DIR}/../design/fonts/BebasNeue-Regular.ttf
    ${CMAKE_CURRENT_LIST_DIR}/../design/fonts/FontAwesome5-Solid+Brands+Regular.woff)
set(FONTS)
foreach(name font_20 font_24 font_40 font_clock font_icons_36 font_icons_46 font_icons_72)
    list(APPEND FONTS ${CMAKE_CURRENT_LIST_DIR}/fonts/${name}.c)
endforeach()

# Compile the fonts into `target`, (re)generating them when missing or out of date
function(add_design_fonts target)
    add_custom_command(
        OUTPUT ${FONTS}
        COMMAND uv run --script ${FONTS_SCRIPT}
        DEPENDS ${FONTS_SCRIPT} ${FONTS_SOURCES}
        COMMENT "Converting the design's fonts"
        VERBATIM)
    target_sources(${target} PRIVATE ${FONTS})
endfunction()
