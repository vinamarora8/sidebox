// sidebox design: what the widgets share. How a widget is made, and how buttons and badges work.
//
// Plain scripts, so that a page with them opens without a server: first this file, then list.js, which
// loads each widget's own (widgets/*/design.js). Look and motion are in the stylesheets with the same
// names.

'use strict';

const SLOP_PX = 20; // a finger this far outside a button still counts as on it
const BADGE_MAX = 99; // what a badge has room for. Above that it says "99+"

// How to build each type of widget. Each design.js adds its own: a function that fills in
// `element`, and returns the function that shows `state` in it.
const WIDGETS = {};

// Every state that a widget can show, for the catalog (index.html). Each design.js adds its own,
// next to its sample data:
//
//   CATALOG.volume = { title: 'Volume', states: { muted: [{ type: 'rail', state }, { type: 'mute', state }] } }
//
// A state is a list of widgets, from top to bottom, with what createWidget() needs for them. The ones
// that belong together get the same `state`. The first state of a widget is its normal one: that's on
// the first page, and the others are in the widget's own view. One with a panel open also says how far that
// goes past its box: `above` and `below`.
const CATALOG = {};

// What the editor (configurator/) says about each type of widget, and what can be set there. Each
// design.js adds its own:
//
//   EDITOR.mute = { name: 'Mute', about: 'Turns the sound off' };
//
//   name, about         what it's called, and what it does in a few words. Each has to fit on one line in
//                       the library. Macros have them per button, in `each`
//   settings            a list of groups, from top to bottom. Each is a box with `rows`, one per setting, and
//                       can have a `title` above it
//   stateOf(settings)   the `state` that shows these settings, if they change how the widget looks. It gets
//                       them by name: true or false for a switch, the chosen option for a menu or a color,
//                       and a URL for an image. An image is null if there is none, and so is a menu that has
//                       its options from the Mac
//   artwork             for a widget whose provider offers art. `image` is the sample CSS image for the
//                       backdrop. `label` and `details` describe the shared background switch in the sidebar
//
// A row's `kind` is 'switch', 'menu', 'color' or 'image'. Its `name` is the field in the widget's `settings` in the
// layout, which the README.md next to the script lists. `details` go below it, for what its `label` can't
// say.
//
// A switch is on until it's turned off, or the other way around with `offByDefault`.
//
// A menu has `options`: what's in the layout for each, and what it's called, like { all: 'All' }. `byDefault`
// is the one it has without the field. If only the Mac knows what there is to choose from, it has `unset`
// instead: what it's called to have no such field. After that come the Mac's options (`choices` in
// configurator/README.md), which stateOf() gets with everything that the Mac says about them.
//
// A color has `options` and `byDefault` too. Each is the name of a token in theme.css, without the dashes:
// { red: 'Red' }.
//
// `uselessWhen` grays out a setting while another one has a value that it does nothing with, e.g.
// { top_shows: 'off' }.
//
// `needs` grays out a setting while the Mac doesn't have an account that it needs, or its login expired, e.g.
// 'spotify'. It keeps its value meanwhile, but a switch counts as off in stateOf(). In place of its `details`,
// the editor then says to connect the account in Settings, with a link there.
//
// An image is one of the user's own.
const EDITOR = {};

// Make a widget. It's a box of its own (`element`) that can go anywhere: the page only has to
// place it. There can be any number of the same type.
//
//   id             which macro it is. Only for the type `macro`
//   y              how far down the screen it is. Only for one that opens a panel: that decides where the
//                  panel goes. Without it, there's room on all sides
//   state          what it shows, changed by touches. Widgets that get the same one stay in step.
//                  Without it, a widget has its own, with the sample data
//   send(action, params)   what the board would send to the Mac for a touch
//   changed()      a touch changed `state`. By default, the widget shows it
//
// Call render() after changing `state`. To only show a widget, set `inert` on its element: touches
// then go to what's around it.
function createWidget(type, options) {
  const element = document.createElement('div');
  element.className = `widget ${type}`;
  const render = WIDGETS[type](element, { send: () => {}, changed: () => render(), ...options });
  render();
  return { element, render };
}

// `box` is the button's getBoundingClientRect()
function fingerOn(box, event) {
  return event.clientX >= box.left - SLOP_PX && event.clientX <= box.right + SLOP_PX &&
    event.clientY >= box.top - SLOP_PX && event.clientY <= box.bottom + SLOP_PX;
}

// Like on a phone: a button acts when the finger lifts, and only if it is still on the button.
// Dragging off lets the button go, dragging back presses it again.
function onTap(button, action) {
  let box = null; // set while the finger is down. Measured before the button grows.
  const hold = (event) => button.classList.toggle('pressed', box !== null && fingerOn(box, event));
  button.addEventListener('pointerdown', (event) => {
    box = button.getBoundingClientRect();
    button.setPointerCapture(event.pointerId);
    hold(event);
  });
  button.addEventListener('pointermove', hold);
  button.addEventListener('pointerup', (event) => {
    const tapped = box !== null && fingerOn(box, event);
    box = null;
    hold(event);
    if (tapped) action();
  });
  button.addEventListener('pointercancel', (event) => {
    box = null;
    hold(event);
  });
}

// Where a panel goes, from the top of the widget that opens it, which is at `y` on the screen (see
// createWidget()). It's centered on the widget, as far as the screen margin allows.
function panelTop(y, widgetHeight, height) {
  const centered = (widgetHeight - height) / 2;
  if (y === undefined) return centered;
  const from = 24, to = 720 - 24; // the margins (see theme.css)
  return Math.max(from - y, Math.min(to - height - y, centered));
}

// While a panel is open, a touch around it closes it and does nothing else. The one that opened it isn't
// caught: that goes on. Returns the function that stops this.
function catchTouchesAround(panel, close) {
  const caught = (event) => {
    if (panel.contains(event.target)) return;
    event.stopPropagation();
    close();
  };
  addEventListener('pointerdown', caught, true);
  return () => removeEventListener('pointerdown', caught, true);
}

// What a .badge says. There is none for 0, and none for `null`: the Mac doesn't know, or it's turned off.
function showCount(badge, count) {
  badge.hidden = !count;
  badge.textContent = count > BADGE_MAX ? `${BADGE_MAX}+` : count;
}

// Start a one-shot CSS animation (a class from "Motion") on an element, from the beginning.
// `others` are the ones it takes over from.
function replay(element, name, ...others) {
  element.classList.remove(name, ...others);
  void element.offsetWidth; // makes the browser notice the class went away
  element.classList.add(name);
}
