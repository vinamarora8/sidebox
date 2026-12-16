// LVGL's allocator in the simulator (LV_STDLIB_CUSTOM in lv_conf.h): the same malloc() as on the
// board, plus counting.
#include "memory.h"

#include <malloc/malloc.h>
#include <stdlib.h>

#include "lvgl.h"

static size_t in_use;

size_t memory_in_use(void)
{
    return in_use;
}

void *lv_malloc_core(size_t size)
{
    void *p = malloc(size);
    in_use += malloc_size(p);
    return p;
}

void *lv_realloc_core(void *p, size_t size)
{
    size_t before = malloc_size(p);
    void *moved = realloc(p, size);
    if (moved) {
        in_use += malloc_size(moved) - before;
    }
    return moved;
}

void lv_free_core(void *p)
{
    in_use -= malloc_size(p);
    free(p);
}

// The rest of what LVGL wants from an allocator. There's nothing to do for it

void lv_mem_init(void)
{
}

void lv_mem_deinit(void)
{
}

void lv_mem_monitor_core(lv_mem_monitor_t *monitor)
{
    (void)monitor;
}

lv_result_t lv_mem_test_core(void)
{
    return LV_RESULT_OK;
}
