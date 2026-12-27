// The library: the sidebar with all the widgets, on the screen or not. Each row gives new ones, as many
// as fit. Dragging them in and out is up to editor.js.

'use strict';

// A widget is at most this big in its preview, which leaves some room around it
const PREVIEW_W = 62;
const PREVIEW_H = 40;

const library = document.getElementById('library');
const libraryList = document.getElementById('library-list');

const libraryRows = new Map(); // a row for each kind of widget, by kindOf(): { widget, row, note, refresh }

const previewScale = ({ w, h }) => Math.min(PREVIEW_W / w, PREVIEW_H / h);

function makeLibrary() {
  for (const [type, { each }] of Object.entries(EDITOR)) {
    if (each) for (const id of Object.keys(each)) makeRow({ type, id });
    else makeRow({ type });
  }
}

function makeRow(type) {
  const { face, refresh } = makeFace(type, {}, {}); // it has no settings, so nothing was chosen
  const row = document.createElement('div');
  row.className = 'row';
  row.dataset.kind = kindOf(type);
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
  libraryRows.set(kindOf(type), { widget, row, note, refresh });
}

// `widgets` are the ones on all pages, if we know them. `drag` is the one in editor.js, and `page` the one on the
// screen.
function renderLibrary(widgets, drag, page, pageCount) {
  libraryList.hidden = !widgets;
  const isGoing = drag?.target && !widgets.some((widget) => keyOf(widget) === drag.key);
  const dropKind = isGoing ? kindOf(drag.widget) : null; // letting go puts it here
  library.classList.toggle('target', libraryRows.has(dropKind));
  for (const [kind, { widget, row, note }] of libraryRows) {
    const copies = (widgets ?? []).filter((each) => kindOf(each) === kind);
    const count = copies.length;
    row.classList.toggle('on', count > 0);
    row.classList.toggle('target', kind === dropKind);
    row.classList.toggle('away', Boolean(drag?.mover) && drag.item === row);
    const where = pageCount > 1 ? onPages(copies) : onScreen(count);
    note.textContent = count ? where : aboutOf(widget);
    row.setAttribute('aria-label', `${nameOf(widget)}: ${spokenNote(widget, count, where, widgetsOn(copies, page).length > 0)}`);
  }
}

const onScreen = (count) => (count === 1 ? 'On the screen' : `${count} on the screen`);

function onPages(widgets) {
  const pages = [...new Set(widgets.map((widget) => pageOf(widget) + 1))].sort((a, b) => a - b);
  const where = `on page${pages.length === 1 ? '' : 's'} ${pages.join(', ')}`;
  return widgets.length === pages.length ? where.replace('on', 'On') : `${widgets.length} ${where}`;
}

// What a row says to a screen reader, after its name. Delete only takes one off the page that's on the screen.
function spokenNote(widget, count, where, isHere) {
  if (!count) return `not on the screen. ${aboutOf(widget)}. Enter puts it on the screen.`;
  const removing = isHere ? `, Delete takes ${count === 1 ? 'it' : 'one'} off the screen` : '';
  return `${where.toLowerCase()}. Enter adds another one${removing}.`;
}
