// The library: the sidebar with all the widgets, on the screen or not. Dragging them in and out is up
// to editor.js.

'use strict';

// A widget is at most this big in its preview, which leaves some room around it
const PREVIEW_W = 62;
const PREVIEW_H = 40;

const library = document.getElementById('library');
const libraryList = document.getElementById('library-list');

const libraryRows = new Map(); // a row for each widget there is, by keyOf(): { widget, row, note, refresh }

const previewScale = ({ w, h }) => Math.min(PREVIEW_W / w, PREVIEW_H / h);

function makeLibrary() {
  for (const [type, { each }] of Object.entries(KNOWN)) {
    if (each) for (const id of Object.keys(each)) makeRow({ type, id });
    else makeRow({ type });
  }
}

function makeRow(type) {
  const { face, refresh } = makeFace(type);
  const row = document.createElement('div');
  row.className = 'row';
  row.dataset.key = keyOf(type);
  row.tabIndex = 0;
  row.setAttribute('role', 'button');
  const preview = document.createElement('div');
  preview.className = 'preview';
  preview.append(face);
  const name = document.createElement('div');
  name.className = 'name';
  name.textContent = nameOf(type);
  const note = document.createElement('div');
  note.className = 'note';
  const text = document.createElement('div');
  text.append(name, note);
  row.append(preview, text);
  libraryList.append(row);
  // How big a widget is, is only in its stylesheet
  const widget = { ...type, w: face.offsetWidth, h: face.offsetHeight };
  row.style.setProperty('--small', previewScale(widget));
  libraryRows.set(keyOf(type), { widget, row, note, refresh });
}

// `widgets` are the ones on the screen, if we know them. `drag` is the one in editor.js.
function renderLibrary(widgets, drag) {
  libraryList.hidden = !widgets;
  const onScreen = new Set(widgets?.map(keyOf));
  const dropKey = drag?.target && !onScreen.has(drag.key) ? drag.key : null; // letting go puts it here
  library.classList.toggle('target', dropKey !== null);
  for (const [key, { widget, row, note }] of libraryRows) {
    const isShown = onScreen.has(key);
    row.classList.toggle('on', isShown);
    row.classList.toggle('target', key === dropKey);
    row.classList.toggle('away', Boolean(drag?.mover) && drag.item === row);
    note.textContent = isShown ? 'On the screen' : aboutOf(widget);
    row.setAttribute('aria-label', isShown
      ? `${nameOf(widget)}: on the screen. Enter selects it.`
      : `${nameOf(widget)}: not on the screen. ${aboutOf(widget)}. Enter puts it on the screen.`);
  }
}

function isOverLibrary(event) {
  const box = library.getBoundingClientRect();
  return event.clientX >= box.left && event.clientX < box.right && event.clientY >= box.top && event.clientY < box.bottom;
}
