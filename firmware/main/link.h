#pragma once

#include <stdint.h>

// Start the USB CDC link on the OTG port and feed received frames to the UI.
void link_start(void);

// Milliseconds since boot when the last complete frame arrived (0 = never).
uint32_t link_last_frame_ms(void);
