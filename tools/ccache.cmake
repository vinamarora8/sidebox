# Compile through ccache (if it's installed), so a new worktree reuses what others already
# compiled. Used by both builds: sim/ and firmware/. Include it before the project's targets.

find_program(CCACHE ccache)
if(CCACHE)
    # The settings are part of the command, not environment variables, so it doesn't matter who
    # starts the build. Both make the results independent of where the worktree is:
    #   base_dir: look up paths inside the worktree as relative ones
    #   hash_dir: ignore the build folder, which is in the debug info. So a cached file's debug
    #             info may name another worktree.
    # base_dir also makes the paths in warnings relative (../main.c), so absolute_paths_in_stderr
    # turns them back: tools/check.sh finds the warnings in our own code by their path.
    get_filename_component(CCACHE_BASE_DIR ${CMAKE_CURRENT_LIST_DIR}/.. ABSOLUTE)
    set(CMAKE_C_COMPILER_LAUNCHER ${CCACHE} base_dir=${CCACHE_BASE_DIR} hash_dir=false
        absolute_paths_in_stderr=true)
    set(CMAKE_CXX_COMPILER_LAUNCHER ${CMAKE_C_COMPILER_LAUNCHER})
else()
    message(STATUS "ccache not found: full builds will be slower (brew install ccache)")
endif()
