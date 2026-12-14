#pragma once

// Set up the CDC serial interface that receives frames from the Mac helper and feeds them to
// the UI. Called by usb_start() once the USB driver is installed.
void link_init(void);

// Ask the Mac helper to run a playback command in Spotify ("play_pause", "next", "prev").
// Non-blocking; dropped if the helper isn't connected. See PROTO_CMD in proto.h.
void link_send_command(const char *cmd);
