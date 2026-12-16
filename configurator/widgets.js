// Which widgets there are: what they are called, their settings, and how to show one. How they look is
// in design/.

'use strict';

// The widgets that the design has: what to call them, how round their corners are, and where to find
// them in the library, where the groups have the same order as here.
//
// One with `settings` also has stateOf(): what it shows with those. Each switch or menu is a field of
// the widget's `settings` in the layout, and docs/protocol.md lists them. A menu has the `options`, and
// then what the Mac says there is to choose from (`choices` in README.md).
const KNOWN = {
  rail: { name: 'Volume rail', corner: 56, group: 'Music and sound' },
  mute: { name: 'Mute', corner: 56, group: 'Music and sound' },
  clock: { name: 'Clock', corner: 28, group: 'Information' },
  claude: { name: 'Claude usage', corner: 28, group: 'Information' },
  player: { name: 'Player', corner: 22, group: 'Music and sound' },
  macro: { corner: 56, group: 'Buttons' }, // called after what it does
  github: {
    name: 'GitHub notifications', corner: 56, group: 'Buttons',
    settings: {
      title: 'Show a badge for',
      switches: [
        { name: 'show_unread', label: 'Unread', color: '--unread' },
        { name: 'show_read', label: 'Read, but not done', color: '--read' },
      ],
    },
    // No number for a badge that's off, like the helper does it
    stateOf: (widget) => ({
      unread: isOn(widget, 'show_unread') ? NOTIFICATIONS.unread : null,
      read: isOn(widget, 'show_read') ? NOTIFICATIONS.read : null,
    }),
  },
  slack: {
    name: 'Slack', corner: 56, group: 'Buttons',
    settings: {
      title: 'Unread mentions and DMs in',
      menus: [
        { name: 'top_left', label: 'Top left', byDefault: 'off' },
        { name: 'top_right', label: 'Top right', byDefault: 'all' },
        { name: 'bottom_left', label: 'Bottom left', byDefault: 'off' },
        { name: 'bottom_right', label: 'Bottom right', byDefault: 'off' },
      ],
      options: { off: 'No badge', all: 'All workspaces' },
      noChoices: 'Your workspaces show up here once the helper has found them. It needs the Slack app.',
    },
    // The same number everywhere: how many there are in a workspace is up to the helper
    stateOf: (widget) => Object.fromEntries(KNOWN.slack.settings.menus.map((menu) =>
      [menu.name, chosen(widget, menu) === 'off' ? null : MENTIONS.top_right])),
  },
};
const UNKNOWN_CORNER = 28;

// Tells the widgets apart. A layout has each of them only once.
const keyOf = ({ type, id }) => JSON.stringify([type, id]);

const isKnown = ({ type, id }) => Object.hasOwn(KNOWN, type) &&
  (type === 'macro' ? Object.hasOwn(MACROS, id) : id === undefined);

function nameOf(widget) {
  if (!isKnown(widget)) return `${widget.type} ${widget.id ?? ''}`.trim();
  return widget.type === 'macro' ? MACROS[widget.id].label : KNOWN[widget.type].name;
}

// A switch is on unless it was turned off
const isOn = (widget, name) => widget.settings?.[name] !== false;
const chosen = (widget, { name, byDefault }) => String(widget.settings?.[name] ?? byDefault);

const cornerOf = (widget) => (isKnown(widget) ? KNOWN[widget.type].corner : UNKNOWN_CORNER);

// The widget itself, only to look at. One that the design doesn't have is a box with its name.
// refresh(widget) shows its settings of now, and what changes by itself: the time.
function makeFace(widget) {
  if (isKnown(widget)) {
    const { stateOf } = KNOWN[widget.type];
    const state = stateOf?.(widget); // without one, it shows its sample data
    const { element, render } = createWidget(widget.type, { id: widget.id, state });
    element.inert = true;
    const refresh = (now) => {
      if (stateOf) Object.assign(state, stateOf(now));
      render();
    };
    return { face: element, refresh };
  }
  const box = document.createElement('div');
  box.className = 'widget unknown';
  box.textContent = nameOf(widget);
  return { face: box, refresh: () => {} };
}
