// How much memory LVGL uses, to notice when something isn't given back
#pragma once

#include <stddef.h>

// Bytes that are allocated right now: everything from lv_malloc(), so also what ui/ takes with it
size_t memory_in_use(void);
