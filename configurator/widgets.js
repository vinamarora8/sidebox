// Which widgets there are: what they are called, and how to show one. How they look is in design/.

'use strict';

// The widgets that the design has: what to call them, how round their corners are, and where to find
// them in the library, where the groups have the same order as here
const KNOWN = {
  rail: { name: 'Volume rail', corner: 56, group: 'Music and sound' },
  mute: { name: 'Mute', corner: 56, group: 'Music and sound' },
  clock: { name: 'Clock', corner: 28, group: 'Information' },
  claude: { name: 'Claude usage', corner: 28, group: 'Information' },
  player: { name: 'Player', corner: 22, group: 'Music and sound' },
  macro: { corner: 56, group: 'Buttons' }, // called after what it does
  github: { name: 'GitHub notifications', corner: 56, group: 'Buttons' },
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

const cornerOf = (widget) => (isKnown(widget) ? KNOWN[widget.type].corner : UNKNOWN_CORNER);

// The widget itself, only to look at. One that the design doesn't have is a box with its name.
// refresh() shows what changes by itself: the time.
function makeFace(widget) {
  if (isKnown(widget)) {
    const { element, render } = createWidget(widget.type, { id: widget.id });
    element.inert = true;
    return { face: element, refresh: render };
  }
  const box = document.createElement('div');
  box.className = 'widget unknown';
  box.textContent = nameOf(widget);
  return { face: box, refresh: () => {} };
}
