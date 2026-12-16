// Which widgets there are: what they are called, their settings, and how to show one. How they look is
// in design/.

'use strict';

// The widgets that the design has: what to call them, what they do in a few words, and how round their
// corners are. The library has the same order, so related ones are next to each other.
//
// The name and `about` have to fit on one line there. Macros have them per button, in `each`.
//
// `settings` is a list of groups, from top to bottom. Each has switches, a menu or an image, and an
// optional `title`. With `appliesTo`, it's only there for the widgets that it says yes to. Each switch, menu
// or image is a field of the widget's `settings` in the layout, and docs/protocol.md lists them. If they
// change how the widget looks, stateOf() is what it shows with them. It also gets the choices (see below).
//
// A switch is on until it's turned off, or the other way around with `offByDefault`. `color` is for one
// that's about something with that color in the widget. `details` go below it, for what the label can't say.
//
// A menu offers what the Mac says there is to choose from (`choices` in README.md). Before that comes
// `unset`: what it's called to have no such field.
//
// An image is one of the user's own (see images.js).
const KNOWN = {
  player: { name: 'Player', about: 'Controls Spotify', corner: 22 },
  rail: { name: 'Volume rail', about: 'Drag to set volume', corner: 56 },
  mute: { name: 'Mute', about: 'Turns the sound off', corner: 56 },
  clock: { name: 'Clock', about: 'Time and date', corner: 28 },
  claude: {
    name: 'Claude usage', about: 'What’s left to use', corner: 28,
    settings: [{
      switches: [{
        name: 'show_used', label: 'Show usage consumed', offByDefault: true,
        details: 'Fill usage limit bars from 0% to 100% used instead of draining the remaining allowance.',
      }],
    }],
    stateOf: (widget) => ({ ...(isOn(widget, 'show_used') ? USAGE.used : USAGE.left) }),
  },
  github: {
    name: 'GitHub', about: 'Your notifications', corner: 56,
    settings: [{
      title: 'Show a badge for',
      switches: [
        { name: 'show_unread', label: 'Unread', color: '--unread' },
        { name: 'show_read', label: 'Read, but not done', color: '--read' },
      ],
    }],
    // No number for a badge that's off, like the helper does it
    stateOf: (widget) => ({
      unread: isOn(widget, 'show_unread') ? NOTIFICATIONS.unread : null,
      read: isOn(widget, 'show_read') ? NOTIFICATIONS.read : null,
    }),
  },
  slack: {
    name: 'Slack', about: 'Opens a workspace', corner: 56,
    settings: [
      { title: 'Workspace to open', menu: { name: 'workspace', unset: 'Whichever is open' } },
      { title: 'Icon', image: { name: 'image' } },
      {
        // The others have Slack's logo, or an image that's shown as it is
        appliesTo: ({ settings }) => Boolean(settings?.workspace && !settings.image),
        switches: [{
          name: 'remove_white', label: 'Remove white',
          details: 'Cut out the white around the workspace’s icon.',
        }],
      },
    ],
    // Without a workspace, the badge counts all of them
    stateOf: (widget, choices) => ({
      count: widget.settings?.workspace ? SLACK_UNREAD.one : SLACK_UNREAD.all,
      image: imageUrl(widget.settings?.image) ?? workspaceIcon(widget, choices),
    }),
  },
  macro: {
    corner: 56,
    each: {
      mic: { name: 'Mute mic', about: 'Turns the mic off' },
      awake: { name: 'Keep awake', about: 'Prevents sleep' },
      screenshot: { name: 'Screenshot', about: 'Like Cmd-Shift-5' },
      lock: { name: 'Lock', about: 'Locks the Mac' },
    },
  },
};
const UNKNOWN_CORNER = 28;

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

const isKnown = ({ type, id }) => Object.hasOwn(KNOWN, type) &&
  (KNOWN[type].each ? Object.hasOwn(KNOWN[type].each, id) : id === undefined);

const textsOf = ({ type, id }) => KNOWN[type].each?.[id] ?? KNOWN[type];
const nameOf = (widget) => (isKnown(widget) ? textsOf(widget).name : `${widget.type} ${widget.id ?? ''}`.trim());
const aboutOf = (widget) => textsOf(widget).about; // only for known ones

// Whether one of its switches is on. Anything else than true and false is the default, like in the helper.
function isOn(widget, name) {
  const switches = KNOWN[widget.type].settings.flatMap((group) => group.switches ?? []);
  const { offByDefault } = switches.find((each) => each.name === name);
  const value = widget.settings?.[name];
  return offByDefault ? value === true : value !== false;
}

// Null for a button without a workspace, and if the Mac doesn't have the icon
function workspaceIcon(widget, choices) {
  const workspace = choices.slack?.workspace.find(({ value }) => value === widget.settings?.workspace);
  const withWhite = isOn(widget, 'remove_white') ? null : workspace?.icon_with_white;
  return withWhite ?? workspace?.icon ?? null;
}

const cornerOf = (widget) => (isKnown(widget) ? KNOWN[widget.type].corner : UNKNOWN_CORNER);

// The widget itself, only to look at. One that the design doesn't have is a box with its name.
// refresh(widget, choices) shows its settings of now, and what changes by itself: the time. `choices` is
// what the Mac says there is to choose from, for all widgets.
function makeFace(widget, choices) {
  if (isKnown(widget)) {
    const { stateOf } = KNOWN[widget.type];
    const state = stateOf?.(widget, choices); // without one, it shows its sample data
    const { element, render } = createWidget(widget.type, { id: widget.id, state });
    element.inert = true;
    const refresh = (now, nowChoices) => {
      if (stateOf) Object.assign(state, stateOf(now, nowChoices));
      render();
    };
    return { face: element, refresh };
  }
  const box = document.createElement('div');
  box.className = 'widget unknown';
  box.textContent = nameOf(widget);
  return { face: box, refresh: () => {} };
}
