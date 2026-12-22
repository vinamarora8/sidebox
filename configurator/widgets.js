// The widgets in a layout: telling them apart, what they're called, what's set, and how to show one. Which
// ones there are is up to design/, and so is what each has to say here (EDITOR in theme.js there).

'use strict';

// Which kind of widget it is. The library has a row for each, and a layout can have several of one.
const kindOf = ({ type, id }) => JSON.stringify([type, id]);

// Its name in the layout, which no other widget there has. One without a `name` has its kind's: the same
// as name_of() in the helper (host/sidebox_host/layout_file.py). Not to be shown: that's nameOf().
const layoutName = ({ type, id, name }) => name || (id ? `${type}-${id}` : type);

// Tells the widgets apart. The type and id are in it for when another layout gives the name to another
// kind.
const keyOf = (widget) => JSON.stringify([widget.type, widget.id, layoutName(widget)]);

// The widget with a `name` that none of the others has, whatever their kind. Without one, if its kind's
// own name is still free.
function withFreeName({ name: _, ...widget }, others) {
  const taken = new Set(others.map(layoutName));
  const kindName = layoutName(widget);
  if (!taken.has(kindName)) return widget;
  let number = 2;
  while (taken.has(`${kindName}-${number}`)) number++;
  return { ...widget, name: `${kindName}-${number}` };
}

// Which page it's on, counted from 0. The first one is left out of the layout, so one with a single page is the
// same as from before there were pages.
const pageOf = (widget) => widget.page ?? 0;
const onPage = ({ page: _, ...widget }, page) => (page ? { ...widget, page } : widget);

// Whether the design has it
const isKnown = ({ type, id }) => Object.hasOwn(EDITOR, type) &&
  (EDITOR[type].each ? Object.hasOwn(EDITOR[type].each, id) : id === undefined);

const textsOf = ({ type, id }) => EDITOR[type].each?.[id] ?? EDITOR[type];
const nameOf = (widget) => (isKnown(widget) ? textsOf(widget).name : `${widget.type} ${widget.id ?? ''}`.trim());

// What's behind the widgets: the art of the first one that has some, like the helper's backdrop.py. ''
// without any, which shows the color of the screen.
const artworkOf = (widgets) => widgets.filter(isKnown).map(({ type }) => EDITOR[type].artwork?.image).find(Boolean) ?? '';

// These are only for known ones
const aboutOf = (widget) => textsOf(widget).about;
const settingsOf = (widget) => EDITOR[widget.type].settings ?? []; // the groups
const rowsOf = (widget) => settingsOf(widget).flatMap((group) => group.rows);

// Whether one of its switches is on. Anything else than true and false is the default, like in the helper.
function isOn(widget, name) {
  const { offByDefault } = rowOf(widget, name);
  const value = widget.settings?.[name];
  return offByDefault ? value === true : value !== false;
}

const rowOf = (widget, name) => rowsOf(widget).find((each) => each.name === name);

// Which of the `options` in the design is chosen. Anything else is the default, like in the helper.
function optionOf(widget, name) {
  const { options, byDefault } = rowOf(widget, name);
  const value = widget.settings?.[name];
  return Object.hasOwn(options, value) ? value : byDefault;
}

// Whether a setting does nothing right now, because of what another one is set to
const isUseless = (widget, name) => Object.entries(rowOf(widget, name)?.uselessWhen ?? {})
  .some(([other, value]) => optionOf(widget, other) === value);

// Whether a setting needs an account that the Mac doesn't have, or whose login expired. `accounts` are the
// ones that it has, by name.
function lacksAccount(widget, name, accounts) {
  const needs = rowOf(widget, name)?.needs;
  return Boolean(needs) && (!accounts[needs] || accounts[needs].expired);
}

// The option that was chosen in a menu with the Mac's. One that it doesn't offer only has its `value`.
function chosenOf(widget, name, choices) {
  const value = widget.settings?.[name];
  if (!value) return null;
  return choices[widget.type]?.[name]?.find((option) => option.value === value) ?? { value };
}

// What stateOf() in the design gets: all its settings by name, also the ones that aren't in the layout
function valuesOf(widget, choices, accounts) {
  const valueOf = {
    switch: (name) => isOn(widget, name) && !lacksAccount(widget, name, accounts),
    menu: (name) => (rowOf(widget, name).options ? optionOf(widget, name) : chosenOf(widget, name, choices)),
    color: (name) => optionOf(widget, name),
    image: (name) => imageUrl(widget.settings?.[name]),
  };
  return Object.fromEntries(rowsOf(widget).map(({ kind, name }) => [name, valueOf[kind](name)]));
}

// How round a face is, in board pixels. Its box is the first thing in it with round corners: a tile, a
// button, or the player's art. The face has to be in the page already, or it has no styles.
function cornerOf(face) {
  for (const element of [face, ...face.querySelectorAll('*')]) {
    const radius = getComputedStyle(element).borderTopLeftRadius;
    const number = parseFloat(radius);
    if (number) return radius.endsWith('%') ? (number / 100) * element.offsetWidth : number;
  }
  return 0;
}

// The widget itself, only to look at. One that the design doesn't have is a box with its name.
// refresh(widget, choices, accounts) shows its settings of now, and what changes by itself: the time.
// `choices` is what the Mac says there is to choose from, for all widgets, and `accounts` are the ones that it
// has.
function makeFace(widget, choices, accounts) {
  if (isKnown(widget)) {
    const { stateOf } = EDITOR[widget.type];
    const state = stateOf && { ...stateOf(valuesOf(widget, choices, accounts)) }; // without one, it shows its sample data
    const { element, render } = createWidget(widget.type, { id: widget.id, state });
    element.inert = true;
    const refresh = (now, nowChoices, nowAccounts) => {
      if (stateOf) Object.assign(state, stateOf(valuesOf(now, nowChoices, nowAccounts)));
      render();
    };
    return { face: element, refresh };
  }
  const box = document.createElement('div');
  box.className = 'widget unknown';
  box.textContent = nameOf(widget);
  return { face: box, refresh: () => {} };
}
