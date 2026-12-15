// The board's end of the protocol with the Mac helper (docs/protocol.md).
#pragma once

#include "cJSON.h"

// Set up the CDC serial interface: received messages go to the UI (ui_on_message/ui_on_blob), or
// to update.c if they are about the firmware.
// Called by usb_start() once the USB driver is installed.
void link_init(void);

// Send a JSON message to the helper. Non-blocking; dropped if the helper isn't connected.
void link_send(const cJSON *msg);
