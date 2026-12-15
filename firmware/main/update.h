// Firmware updates over the OTG link (`firmware.*` in docs/protocol.md), with a rollback when
// the new firmware doesn't work.
//
// The flash has two app slots. An update is written into the one that isn't running, then the
// board restarts into it. New firmware starts on trial: it has to keep getting messages from the
// Mac through to the UI for a while. If it crashes or hangs before that, or never connects, the
// board restarts into the previous firmware.
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "cJSON.h"

// If this firmware is on trial, start its countdown. Call before anything that could hang.
void update_init(void);

// Handle a message from the Mac. False if it isn't about the firmware, so it's for the UI.
bool update_on_message(const cJSON *msg);
bool update_on_blob(const cJSON *header, const uint8_t *data, size_t len);

// The UI has handled a message from the Mac. Enough of these in a row end the trial.
void update_ui_got_message(void);
