#pragma once

// Set up the CDC serial interface that receives frames from the Mac helper and feeds them to
// the UI. Called by usb_start() once the USB driver is installed.
void link_init(void);
