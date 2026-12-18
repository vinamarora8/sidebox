// Interface between the simulator (main.c) and the features of its fake Mac
// (widgets/<feature>/fake.c).
//
// A fake stands in for one of the helper's providers (widgets/<feature>/provider.py): it sends the
// same messages (see the README.md there), with sample data, and reacts to the board's actions the
// way Spotify or the Mac would. Like the providers, fakes don't know about each other.
//
// To add one, define a `const fake_t fake_<feature> = {...}`, with the name of its folder. The
// build finds it there. Don't rely on the order they're called in.
#pragma once

#include <stdbool.h>
#include <stdint.h>
#include <time.h>

#include "cJSON.h"

#define SCREEN     720
#define SETTLE_MS  700 // for what moves when the UI first appears (the clock) to come to rest
#define UTC_OFFSET (-5 * 3600)

typedef struct {
    const char *name; // what it's called with `--scene`
    void (*set_up)(void);
} fake_scene_t;

typedef struct {
    const char *name; // gets the actions that start with it, e.g. "spotify.next"

    // The widgets that show its topics, by `type` in the layout, with a NULL at the end
    const char *const *widgets;

    // JSON: the settings that --write-pairs gives its widgets, so that they show all they can.
    // Optional.
    const char *settings;

    // The scenes where it starts out as something else than usual, with an empty one at the end. A
    // scene can be in several fakes. The ones that aren't here start like in "playing". Optional.
    const fake_scene_t *scenes;

    // Another option from the command line, e.g. "--art". False if it isn't one of its own.
    // Optional.
    bool (*set_option)(const char *option, const char *value);

    // Send all of its topics: at the start, and when one of its widgets was added to the layout or
    // got other settings
    void (*send)(void);

    // Called all the time. Send what changed. `beat` is true once a second: some providers then
    // send their topics again. Optional.
    void (*tick)(bool beat);

    // An action from the board. What it changes goes out with the next tick, like the real helper's
    // reply. Optional.
    void (*on_action)(const char *action, const cJSON *msg);

    // The art that it offers for the backdrop right now, like `artwork` in the real provider: a
    // 720x720 PNG, already blurred like the helper would (tools/make-backdrops.py does that). NULL
    // for none. The simulator shows it while one of its `widgets` is in the layout. Optional.
    const char *(*artwork)(void);
} fake_t;

// Every fake in widgets/, with a NULL at the end. The build makes this list (see CMakeLists.txt).
extern const fake_t *const fakes[];

uint32_t now_ms(void);  // since the start
time_t unix_time(void); // what the clock shows: --time, and what went by since then

// A message for the board, to add the rest to. `widget`: the name of the only one it's for, NULL:
// all of them
cJSON *new_message(const char *topic, const char *widget);
void deliver(cJSON *msg); // deletes it, too

// side^2 RGB565 pixels. With `has_alpha`, a byte of alpha for each comes after all of them
void send_image(const char *topic, const char *widget, const uint16_t *pixels, int side,
                bool has_alpha);

// Every widget of this type in the layout. `settings`: NULL if it has none
void for_each_widget(const char *type, void (*do_it)(const char *name, const cJSON *settings));

// "" without one
const char *text_of(const cJSON *obj, const char *key);
