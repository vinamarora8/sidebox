// sidebox design: what the widgets share. How a widget is made, and how buttons work.
//
// Plain scripts, so that a page with them opens without a server: first this file, then the ones
// in widgets/. Look and motion are in the stylesheets with the same names.

'use strict';

const SCREEN_PX = 720; // the board's screen, both ways
const SCREEN_MARGIN_PX = 24; // the screen margin (see theme.css)
const SLOP_PX = 20; // a finger this far outside a button still counts as on it

// How to build each type of widget. The files in widgets/ add theirs: a function that fills in
// `element`, and returns the function that shows `state` in it.
const WIDGETS = {};

// Every state that a widget can show, for the catalog (index.html). Each file in widgets/ adds its own,
// next to its sample data:
//
//   CATALOG.volume = { title: 'Volume', states: { muted: [{ type: 'rail', state }, { type: 'mute', state }] } }
//
// A state is a list of widgets, from top to bottom, with what createWidget() needs for them. The ones
// that belong together get the same `state`. One that sticks out of its box in that state also says how
// far, as `above` or `below`. The first state of a widget is its normal one: that's on the first page,
// and the others are in the widget's own view.
const CATALOG = {};

// Make a widget. It's a box of its own (`element`) that can go anywhere: the page only has to
// place it. There can be any number of the same type.
//
//   id             which macro it is. Only for the type `macro`
//   state          what it shows, changed by touches. Widgets that get the same one stay in step.
//                  Without it, a widget has its own, with the sample data
//   y              how far down the screen it is. Only for what opens over other widgets: that decides
//                  which way. Without it, it's in the bottom row
//   screen         the element that stands for the whole screen, for the same ones: a touch anywhere on
//                  it closes them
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

// Start a one-shot CSS animation (a class from "Motion") on an element, from the beginning.
// `others` are the ones it takes over from.
function replay(element, name, ...others) {
  element.classList.remove(name, ...others);
  void element.offsetWidth; // makes the browser notice the class went away
  element.classList.add(name);
}
