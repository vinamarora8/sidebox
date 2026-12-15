// The library: the sidebar with the widgets that aren't on the screen. Dragging them in and out is up
// to editor.js.

'use strict';

const library = document.getElementById('library');

// A card for each widget there is, by keyOf(): { widget, card, refresh }. Only the ones that aren't
// on the screen are visible, so this never has to be saved or kept in step with the layout.
const cards = new Map();

function makeLibrary() {
  const widgets = Object.keys(KNOWN)
    .flatMap((type) => (type === 'macro' ? Object.keys(MACROS).map((id) => ({ type, id })) : { type }));
  for (const group of new Set(Object.values(KNOWN).map((known) => known.group))) {
    const title = document.createElement('h3');
    title.textContent = group;
    const list = document.createElement('div');
    list.className = 'cards';
    const empty = document.createElement('p');
    empty.textContent = 'All on the screen';
    library.append(title, list, empty);
    for (const widget of widgets) if (KNOWN[widget.type].group === group) makeCard(widget, list);
  }
}

function makeCard(type, list) {
  const { face, refresh } = makeFace(type);
  const card = document.createElement('div');
  card.className = 'card';
  card.dataset.key = keyOf(type);
  card.tabIndex = 0;
  card.setAttribute('role', 'button');
  card.setAttribute('aria-roledescription', 'widget that is not on the screen');
  card.setAttribute('aria-label', `${nameOf(type)}. Enter puts it on the screen.`);
  card.title = nameOf(type);
  card.append(face);
  list.append(card);
  // How big a widget is, is only in its stylesheet
  const widget = { ...type, w: face.offsetWidth, h: face.offsetHeight };
  card.style.setProperty('--corner', `${cornerOf(type)}px`);
  card.style.setProperty('--w', widget.w);
  card.style.setProperty('--h', widget.h);
  cards.set(keyOf(type), { widget, card, refresh });
}

// `widgets` are the ones on the screen, if we know them. `drag` is the one in editor.js.
function renderLibrary(widgets, drag) {
  const onScreen = new Set(widgets?.map(keyOf));
  for (const [key, { card }] of cards) {
    card.classList.toggle('away', Boolean(drag?.mover) && drag.key === key);
    // The one that's being dragged out stays, since it gets the pointer's events
    card.hidden = !widgets || (onScreen.has(key) && card !== drag?.item);
  }
  for (const list of library.querySelectorAll('.cards')) {
    list.nextElementSibling.hidden = !widgets || list.querySelector('.card:not([hidden])') !== null;
  }
  library.classList.toggle('target', Boolean(drag?.target) && !onScreen.has(drag.key));
}

function isOverLibrary(event) {
  const box = library.getBoundingClientRect();
  return event.clientX >= box.left && event.clientX < box.right && event.clientY >= box.top && event.clientY < box.bottom;
}
