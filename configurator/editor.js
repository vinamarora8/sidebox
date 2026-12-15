// The editor: shows the layout, and lets you move the widgets around, and on and off the screen.
//
// It talks to the Mac only through `sidebox` (see README.md). Where things land is up to room.js.

'use strict';

const SCREEN_PX = 720;
const DRAG_PX = 4;       // less than this is a click, not a drag
const OUTSIDE_PX = 20;   // the pointer may be this far off the screen (in board pixels) and still drop
const SETTLE_MS = 70;    // the others move once the pointer slows down, so that they don't jump about
const UPDATING_MS = 450; // how long "Updating…" stays at least, so that it can be read

// The widgets that the design has: what to call them, how round their corners are, and where to find
// them in the library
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
const GROUPS = ['Music and sound', 'Information', 'Buttons']; // from top to bottom

const $ = (id) => document.getElementById(id);
const board = $('board');

/* --- State ---------------------------------------------------------------------------------- */

// Layouts are never changed, only replaced: the same one can be shown, saved, and in `undo`
let layout = null;        // null until we have one
let defaultLayout = null; // null until the first answer
let connected = true;
let undo = [];

let onFile = null;     // what's in the file, as far as we know. Null if that's not a layout
let unsaved = false;   // `layout` is still on its way to the file, or didn't get there
let saveError = '';
let fileError = '';    // what's wrong with the file. Nothing can be moved until it's fixed
let notice = '';       // about the last thing the user did

// While a widget is held:
//   widget, key             which one. From the library, its x and y are missing
//   item                    what was pressed: its place on the screen, or its card in the library
//   isNew                   it's from the library
//   pointer, startX, startY
//   grabX, grabY            where in the widget the pointer is, in board pixels
//   mover                   only once it's a drag, and not just a click
//   timer
//   target                  the layout that letting go would give, if it would change something
let drag = null;

// Two layouts with the same content. The order of the fields doesn't matter, but that of the
// widgets does.
function same(a, b) {
  const sorted = (_, value) => (value && typeof value === 'object' && !Array.isArray(value)
    ? Object.fromEntries(Object.entries(value).sort(([x], [y]) => (x < y ? -1 : 1)))
    : value);
  return JSON.stringify(a, sorted) === JSON.stringify(b, sorted);
}

/* --- To and from the Mac -------------------------------------------------------------------- */

// One thing at a time, so that an answer is never older than what was saved last
let queue = Promise.resolve();
const enqueue = (task) => { queue = queue.then(task).catch(reportError); };

async function read() {
  let state;
  try {
    state = await sidebox.get();
  } catch (error) {
    state = { connected, defaultLayout, error: error.message };
  }
  connected = state.connected;
  defaultLayout = state.defaultLayout;
  fileError = state.error ?? '';
  if (fileError) {
    onFile = null;
    cancelDrag();
  } else if (same(state.layout, layout)) {
    onFile = layout;
    unsaved = false;
    saveError = '';
  } else if (!same(state.layout, onFile)) {
    adopt(state.layout);
  }
  render();
}

// The file has a layout that isn't from here. Going back past it would throw that one away, so undo
// starts over. Only what never got saved can still be brought back.
function adopt(next) {
  cancelDrag();
  undo = unsaved ? [layout] : [];
  layout = onFile = next;
  unsaved = false;
  saveError = notice = '';
}

async function write() {
  if (!unsaved) return; // an earlier write already had it
  const next = layout;
  try {
    await sidebox.save(next);
    onFile = next;
    unsaved = layout !== next;
    saveError = fileError = '';
  } catch (error) {
    saveError = error.message;
  }
  render();
}

let updatingTimer = null;
function save() {
  unsaved = true;
  clearTimeout(updatingTimer);
  updatingTimer = setTimeout(() => {
    updatingTimer = null;
    renderStatus();
  }, UPDATING_MS);
  enqueue(write);
  render();
}

/* --- Changing the layout -------------------------------------------------------------------- */

function change(next) {
  notice = '';
  const isNew = !same(next, layout);
  if (isNew && layout) undo.push(layout);
  layout = next;
  if (isNew || fileError) save();
  else render();
}

const canUndo = () => undo.length > 0 && !fileError;
function undoLast() {
  if (!canUndo() || drag) return;
  layout = undo.pop();
  notice = '';
  save();
}

const keyOf = ({ type, id }) => JSON.stringify([type, id]);

// The default layout, with the fields that it doesn't have kept from the current one
function resetLayout() {
  const now = new Map(layout?.widgets.map((widget) => [keyOf(widget), widget]));
  const widgets = defaultLayout.widgets.map((widget) => ({ ...now.get(keyOf(widget)), ...widget }));
  return { ...defaultLayout, ...layout, widgets };
}
// With a mistake in the file it's always possible, since it replaces the file
const canReset = () => defaultLayout !== null && (fileError !== '' || !same(resetLayout(), layout));
function reset() {
  if (canReset() && !drag) change(resetLayout());
}

// Turn what the sidebox shows by 90 or -90 degrees (clockwise), for when it stands another way round.
// Here everything stays upright.
const canRotate = () => layout !== null && !fileError;
function rotate(degrees) {
  if (!canRotate() || drag) return;
  const rotation = ((layout.rotation ?? 0) + degrees + 360) % 360;
  change({ ...layout, rotation });
  notice = `${rotation ? `Turned by ${rotation}°` : 'Not turned anymore'}. The sidebox restarts to show it.`;
  render();
}

const isOnScreen = (key) => layout.widgets.some((widget) => keyOf(widget) === key);
const without = (key) => ({ ...layout, widgets: layout.widgets.filter((widget) => keyOf(widget) !== key) });

// A new widget in the place of one with the same size, if that's where it's dropped. Null if not.
function swapIn(widget, x, y) {
  const old = layout.widgets.find((each) => isKnown(each) && each.w === widget.w && each.h === widget.h &&
    Math.abs(each.x - x) < each.w / 2 && Math.abs(each.y - y) < each.h / 2);
  return old ? layout.widgets.map((each) => (each === old ? { ...widget, x: old.x, y: old.y } : each)) : null;
}

const NOT_IN_LIBRARY = 'This one isn’t in the list, so it can only be removed in the layout file.';

// Both are for the keyboard. The focus goes along with the widget.
function takeOff(widget) {
  if (!isKnown(widget)) {
    notice = NOT_IN_LIBRARY;
    return render();
  }
  const key = keyOf(widget);
  change(without(key));
  cards.get(key).card.focus();
  $('spoken').textContent = `${nameOf(widget)}: not on the screen`;
}

function putOn(widget) {
  const widgets = mover([...layout.widgets, widget], layout.widgets.length).anywhere();
  if (!widgets) {
    notice = 'There’s no room for it. Take something off the screen first.';
    return render();
  }
  change({ ...layout, widgets });
  shown.get(keyOf(widget)).place.focus();
  $('spoken').textContent = describe(widgets.at(-1));
}

function step(index, dx, dy) {
  const widgets = mover(layout.widgets, index).step(dx, dy);
  if (!widgets) {
    notice = 'There’s no room for it that way.';
    return render();
  }
  change({ ...layout, widgets });
  $('spoken').textContent = describe(layout.widgets[index]);
}

/* --- Dragging ------------------------------------------------------------------------------- */

// Where a pointer is, in board pixels
function boardPoint(event) {
  const box = board.getBoundingClientRect();
  const scale = box.width / SCREEN_PX;
  return { x: (event.clientX - box.left) / scale, y: (event.clientY - box.top) / scale };
}

function grab(event) {
  // The same pointer again, so its release got lost. Moves with no `buttons` would show that earlier,
  // but a WKWebView also says that for the last moves of a quick drag.
  if (event.pointerId === drag?.pointer) cancelDrag();
  const item = event.target.closest('.place, .card');
  // Ctrl-click is a right click on a Mac. A second finger doesn't take over from the first.
  if (!item || drag || event.button !== 0 || event.ctrlKey || fileError || !layout) return;
  const { key } = item.dataset;
  const isNew = !isOnScreen(key);
  const widget = isNew ? cards.get(key).widget : layout.widgets.find((each) => keyOf(each) === key);
  const box = (item.querySelector('.mini') ?? item).getBoundingClientRect();
  const within = (part) => Math.min(Math.max(part, 0), 1); // a card is bigger than the widget in it
  item.setPointerCapture(event.pointerId); // also when the pointer leaves the window
  drag = {
    widget, key, item, isNew, pointer: event.pointerId,
    startX: event.clientX, startY: event.clientY,
    grabX: within((event.clientX - box.left) / box.width) * widget.w,
    grabY: within((event.clientY - box.top) / box.height) * widget.h,
    mover: null, timer: null, target: null,
  };
}

function isOverLibrary(event) {
  const box = $('library').getBoundingClientRect();
  return event.clientX >= box.left && event.clientX < box.right && event.clientY >= box.top && event.clientY < box.bottom;
}

function follow(event) {
  if (event.pointerId !== drag?.pointer) return;
  if (!drag.mover) {
    if (Math.hypot(event.clientX - drag.startX, event.clientY - drag.startY) < DRAG_PX) return;
    const widgets = drag.isNew ? [...layout.widgets, drag.widget] : layout.widgets;
    drag.mover = mover(widgets, widgets.indexOf(drag.widget));
    notice = '';
    render();
  }
  const { x, y } = boardPoint(event);
  const { place } = shown.get(drag.key);
  moveTo(place, x - drag.grabX, y - drag.grabY);
  place.classList.toggle('small', isOverLibrary(event));
  clearTimeout(drag.timer);
  drag.timer = setTimeout(() => aim(event), SETTLE_MS);
}

// Find out what letting go here would do, and show it
function aim(event) {
  const { x, y } = boardPoint(event);
  const inside = Math.min(x, y) > -OUTSIDE_PX && Math.max(x, y) < SCREEN_PX + OUTSIDE_PX;
  drag.target = null;
  notice = '';
  if (isOverLibrary(event)) aimAtLibrary();
  else if (inside) aimAtScreen(x - drag.grabX, y - drag.grabY);
  render();
}

function aimAtLibrary() {
  if (drag.isNew) return; // back to where it was
  if (isKnown(drag.widget)) drag.target = without(drag.key);
  else notice = NOT_IN_LIBRARY;
}

function aimAtScreen(x, y) {
  const widgets = drag.mover.near(x, y) ?? (drag.isNew ? swapIn(drag.widget, x, y) : null);
  if (widgets) drag.target = { ...layout, widgets };
  else notice = `There’s no room for it here.${drag.isNew ? ' Take something off first, or drop it on a widget of the same size.' : ''}`;
}

function drop(event) {
  if (event.pointerId !== drag?.pointer) return;
  follow(event); // it may be somewhere else than at the last move
  if (!drag.mover) { // a click: the widget has the focus now, so the arrow keys move it
    drag = null;
    return;
  }
  aim(event);
  const { target } = drag;
  endDrag();
  if (target) change(target);
  else render();
}

function cancelDrag() {
  if (!drag) return;
  notice = '';
  endDrag();
  render();
}

function endDrag() {
  clearTimeout(drag.timer);
  if (drag.mover) drag.item.blur(); // the pointer focused it
  drag = null;
}

/* --- Showing it ----------------------------------------------------------------------------- */

const isKnown = ({ type, id }) => Object.hasOwn(KNOWN, type) &&
  (type === 'macro' ? Object.hasOwn(MACROS, id) : id === undefined);

function nameOf(widget) {
  if (!isKnown(widget)) return `${widget.type} ${widget.id ?? ''}`.trim();
  return widget.type === 'macro' ? MACROS[widget.id].label : KNOWN[widget.type].name;
}

function describe(widget) {
  const { x, y } = toCells(widget);
  return `${nameOf(widget)}: column ${Math.round(x) + 1}, row ${Math.round(y) + 1}`;
}

const shown = new Map(); // the widgets on the page, by keyOf(): { place, refresh }

function makeFace(widget) {
  const { element, render: refresh } = createWidget(widget.type, { id: widget.id });
  element.inert = true;
  return { face: element, refresh };
}

function makePlace(widget) {
  const place = document.createElement('div');
  place.className = 'place';
  place.dataset.key = keyOf(widget);
  place.tabIndex = 0;
  place.setAttribute('role', 'button');
  place.setAttribute('aria-roledescription', 'movable widget');
  place.style.setProperty('--corner', `${cornerOf(widget)}px`);
  let face;
  let refresh = () => {};
  if (isKnown(widget)) {
    ({ face, refresh } = makeFace(widget));
  } else {
    face = document.createElement('div');
    face.className = 'widget unknown';
    face.textContent = nameOf(widget);
  }
  place.append(face);
  board.append(place);
  return { place, refresh };
}

const cornerOf = (widget) => (isKnown(widget) ? KNOWN[widget.type].corner : UNKNOWN_CORNER);

function moveTo(element, x, y) {
  element.style.transform = `translate(${x}px, ${y}px)`;
}

function renderBoard() {
  let widgets = (drag?.target ?? layout)?.widgets ?? [];
  const landing = drag?.target?.widgets.find((widget) => keyOf(widget) === drag.key);
  // What's held is always there, also if it's not on the screen before or after
  if (drag?.mover && !widgets.some((widget) => keyOf(widget) === drag.key)) widgets = [...widgets, drag.widget];
  const keys = new Set(widgets.map(keyOf));
  for (const [key, { place }] of shown) {
    if (keys.has(key)) continue;
    place.remove();
    shown.delete(key);
  }
  for (const widget of widgets) {
    const key = keyOf(widget);
    if (!shown.has(key)) shown.set(key, makePlace(widget));
    const { place } = shown.get(key);
    const held = Boolean(drag?.mover) && drag.key === key;
    place.classList.toggle('held', held);
    if (held) place.firstChild.style.transformOrigin = `${drag.grabX}px ${drag.grabY}px`;
    place.style.width = `${widget.w}px`;
    place.style.height = `${widget.h}px`;
    place.setAttribute('aria-label', held && !landing
      ? nameOf(widget)
      : `${describe(widget)}. Arrow keys move it, Delete takes it off the screen.`);
    if (!held) moveTo(place, widget.x, widget.y);
  }

  const slot = $('slot');
  slot.classList.toggle('on', Boolean(landing));
  if (landing) {
    moveTo(slot, landing.x, landing.y);
    slot.style.width = `${landing.w}px`;
    slot.style.height = `${landing.h}px`;
    slot.style.setProperty('--corner', `${cornerOf(landing)}px`);
  }
}

/* --- The library ---------------------------------------------------------------------------- */

// A card for each widget there is, by keyOf(): { widget, card, refresh }. Only the ones that aren't
// on the screen are visible, so this never has to be saved or kept in step with the layout.
const cards = new Map();

function makeLibrary() {
  const widgets = Object.keys(KNOWN)
    .flatMap((type) => (type === 'macro' ? Object.keys(MACROS).map((id) => ({ type, id })) : { type }));
  for (const group of GROUPS) {
    const title = document.createElement('h3');
    title.textContent = group;
    const list = document.createElement('div');
    list.className = 'cards';
    const empty = document.createElement('p');
    empty.textContent = 'All on the screen';
    $('library').append(title, list, empty);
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
  const mini = document.createElement('div');
  mini.className = 'mini';
  mini.append(face);
  card.append(mini);
  list.append(card);
  // How big a widget is, is only in its stylesheet
  const widget = { ...type, w: face.offsetWidth, h: face.offsetHeight };
  card.style.setProperty('--corner', `${cornerOf(type)}px`);
  card.style.setProperty('--w', widget.w);
  card.style.setProperty('--h', widget.h);
  cards.set(keyOf(type), { widget, card, refresh });
}

function renderLibrary() {
  const onScreen = new Set((drag?.target ?? layout)?.widgets.map(keyOf));
  for (const [key, { card }] of cards) {
    const away = Boolean(drag?.mover) && drag.key === key;
    card.classList.toggle('away', away);
    // The one that's being dragged out stays, since it gets the pointer's events
    card.hidden = !layout || (onScreen.has(key) && !(away && drag.isNew));
  }
  for (const list of $('library').querySelectorAll('.cards')) {
    list.nextElementSibling.hidden = !layout || list.querySelector('.card:not([hidden])') !== null;
  }
  $('library').classList.toggle('target', Boolean(drag?.target) && !onScreen.has(drag.key));
}

/* --- Around it ------------------------------------------------------------------------------ */

function renderStatus() {
  const updating = updatingTimer !== null || (unsaved && !saveError);
  let text = connected ? 'Connected' : 'Not connected';
  if (saveError) text = 'Not saved';
  if (updating && connected) text = 'Updating…';
  setText('status', text);
}

function message() {
  if (saveError) return `That couldn’t be saved: ${saveError}. Your changes are still here.`;
  if (fileError) return `The layout can’t be read: ${fileError}.${canReset() ? ' Fix the file, or press Reset to start over.' : ''}`;
  if (notice) return notice;
  if (!connected) return 'Changes are saved, and show up once it’s connected.';
  return 'Drag widgets to rearrange them, or to the left to take them off the screen.';
}

// Only when it's different, since screen readers read it again every time
function setText(id, text) {
  if ($(id).textContent !== text) $(id).textContent = text;
}

function render() {
  document.body.classList.toggle('dragging', Boolean(drag?.mover));
  document.body.classList.toggle('unplugged', !connected);
  document.body.classList.toggle('unsaved', Boolean(saveError));
  document.body.classList.toggle('locked', Boolean(fileError));
  $('rotate-left').setAttribute('aria-disabled', !canRotate());
  $('rotate-right').setAttribute('aria-disabled', !canRotate());
  $('undo').setAttribute('aria-disabled', !canUndo());
  $('reset').setAttribute('aria-disabled', !canReset());
  $('retry').hidden = !saveError;
  setText('message', message());
  renderStatus();
  renderBoard();
  renderLibrary();
}

/* --- Wiring --------------------------------------------------------------------------------- */

$('main').addEventListener('pointerdown', grab);
$('main').addEventListener('pointermove', follow);
$('main').addEventListener('pointerup', drop);
$('main').addEventListener('pointercancel', (event) => { if (event.pointerId === drag?.pointer) cancelDrag(); });
$('main').addEventListener('lostpointercapture', (event) => { if (event.pointerId === drag?.pointer) cancelDrag(); });

$('rotate-left').addEventListener('click', () => rotate(-90));
$('rotate-right').addEventListener('click', () => rotate(90));
$('undo').addEventListener('click', undoLast);
$('reset').addEventListener('click', reset);
$('retry').addEventListener('click', save);

const ARROWS = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
addEventListener('keydown', (event) => {
  if (event.key === 'Escape') return cancelDrag();
  const command = event.metaKey || event.ctrlKey;
  if (command && !event.shiftKey && event.key.toLowerCase() === 'z') {
    event.preventDefault();
    return undoLast();
  }
  const { key } = document.activeElement.closest('.place, .card')?.dataset ?? {};
  if (!key || command || event.altKey || drag || fileError) return;
  const action = isOnScreen(key) ? keyOnScreen(key, event.key) : keyInLibrary(key, event.key);
  if (!action) return;
  event.preventDefault();
  action();
});

// What a key does to the widget with the focus, if anything
function keyOnScreen(key, pressed) {
  const index = layout.widgets.findIndex((widget) => keyOf(widget) === key);
  if (pressed in ARROWS) return () => step(index, ...ARROWS[pressed]);
  if (pressed === 'Delete' || pressed === 'Backspace') return () => takeOff(layout.widgets[index]);
  return null;
}
function keyInLibrary(key, pressed) {
  return pressed === 'Enter' || pressed === ' ' ? () => putOn(cards.get(key).widget) : null;
}

$('backdrop').style.backgroundImage = coverUrl(TRACKS[samplePlayer().track].cover);
makeLibrary();
setInterval(() => [...shown.values(), ...cards.values()].forEach(({ refresh }) => refresh()), 1000); // the clock
// style.css makes the sidebox as big as fits. The board in it has a fixed size, so scale it along.
new ResizeObserver(([{ contentRect }]) => {
  const scale = contentRect.width / SCREEN_PX;
  board.style.transform = `scale(${scale})`;
  board.style.setProperty('--scale', scale);
}).observe($('device'));

sidebox.onchange = () => enqueue(read);
enqueue(read);
