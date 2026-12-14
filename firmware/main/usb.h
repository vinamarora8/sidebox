#pragma once

#include <stdint.h>

// Start the USB device on the OTG port: a composite of
//  - CDC serial: the data link from the Mac helper (link.c)
//  - HID consumer control: media keys (play/pause, next, ...) sent to the Mac
void usb_start(void);

// Press and release a media key, e.g. HID_USAGE_CONSUMER_PLAY_PAUSE. Non-blocking (queued);
// dropped if the Mac isn't connected.
void usb_send_media_key(uint16_t usage);
