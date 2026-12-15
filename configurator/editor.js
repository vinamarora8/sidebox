// The editor: shows the layout, and lets you move the widgets around and change their settings.
//
// It talks to the Mac only through `sidebox` (see README.md). Where things land is up to room.js.

'use strict';

const SCREEN_PX = 720;
const DRAG_PX = 4;       // less than this is a click, not a drag
const OUTSIDE_PX = 20;   // the pointer may be this far off the screen (in board pixels) and still drop
const SETTLE_MS = 70;    // the others move once the pointer slows down, so that they don't jump about
const UPDATING_MS = 450; // how long "Updating…" stays at least, so that it can be read

// The widgets that the design has: what to call them, and how round their corners are. A widget with
// `settings` also has what it shows with those (`stateOf`). Each one is a field of the widget's
// `settings` in the layout, and on unless it's false. They are listed in docs/protocol.md.
const KNOWN = {
  rail: { name: 'Volume rail', corner: 56 },
  mute: { name: 'Mute', corner: 56 },
  clock: { name: 'Clock', corner: 28 },
  claude: { name: 'Claude usage', corner: 28 },
  player: { name: 'Player', corner: 22 },
  macro: { corner: 56 }, // called after what it does
  github: {
    name: 'GitHub notifications',
    corner: 56,
    settings: {
      title: 'Show a badge for',
      fields: [
        { field: 'show_unread', label: 'Unread', color: '--unread' },
        { field: 'show_read', label: 'Read, but not done', color: '--read' },
      ],
    },
    // No number for a badge that's off, like the helper does it
    stateOf: (widget) => ({
      unread: isOn(widget, 'show_unread') ? NOTIFICATIONS.unread : null,
      read: isOn(widget, 'show_read') ? NOTIFICATIONS.read : null,
    }),
  },
};
const UNKNOWN_CORNER = 28;
const isOn = (widget, field) => widget.settings?.[field] !== false;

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
let selected = null;   // the widget in the settings panel, by keyOf()

// { index, place, pointer, startX, startY, grabX, grabY, mover, timer, target }, while a widget is
// held. `mover` is there once it's a drag and not just a click, `target` is the layout it would give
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

function changeSetting(field, value) {
  const widgets = layout.widgets.map((widget) => (keyOf(widget) === selected
    ? { ...widget, settings: { ...widget.settings, [field]: value } }
    : widget));
  change({ ...layout, widgets });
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
  const place = event.target.closest('.place');
  // Ctrl-click is a right click on a Mac. A second finger doesn't take over from the first.
  if (!place || drag || event.button !== 0 || event.ctrlKey || fileError) return;
  const index = layout.widgets.findIndex((widget) => keyOf(widget) === place.dataset.key);
  const { x, y } = boardPoint(event);
  place.setPointerCapture(event.pointerId); // also when the pointer leaves the window
  drag = {
    index, place, pointer: event.pointerId,
    startX: event.clientX, startY: event.clientY,
    grabX: x - layout.widgets[index].x, grabY: y - layout.widgets[index].y,
    mover: null, timer: null, target: null,
  };
}

function follow(event) {
  if (event.pointerId !== drag?.pointer) return;
  if (!drag.mover) {
    if (Math.hypot(event.clientX - drag.startX, event.clientY - drag.startY) < DRAG_PX) return;
    drag.mover = mover(layout.widgets, drag.index);
    notice = '';
    render();
  }
  const { x, y } = boardPoint(event);
  moveTo(drag.place, x - drag.grabX, y - drag.grabY);
  clearTimeout(drag.timer);
  drag.timer = setTimeout(() => aim(event), SETTLE_MS);
}

// Find out where the widget would land, and show it
function aim(event) {
  const { x, y } = boardPoint(event);
  const inside = Math.min(x, y) > -OUTSIDE_PX && Math.max(x, y) < SCREEN_PX + OUTSIDE_PX;
  const widgets = inside ? drag.mover.near(x - drag.grabX, y - drag.grabY) : null;
  drag.target = widgets && { ...layout, widgets };
  notice = inside && !widgets ? 'There’s no room for it here.' : '';
  render();
}

function drop(event) {
  if (event.pointerId !== drag?.pointer) return;
  follow(event); // it may be somewhere else than at the last move
  if (!drag.mover) { // a click: the widget has the focus now, so the arrow keys move it
    select(drag.place.dataset.key);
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
  if (drag.mover) drag.place.blur(); // the pointer focused it
  drag = null;
}

/* --- Selecting a widget, to see its settings ------------------------------------------------ */

function select(key) {
  selected = key;
  render();
}

// Anywhere around the widgets. The buttons at the top don't count: Undo is also for settings.
function clickAway(event) {
  if (selected && !event.target.closest('.place, .panel, .bar')) select(null);
}

// To its settings and back, for the keyboard
function enterPanel(place) {
  select(place.dataset.key);
  $('panel').querySelector('input')?.focus();
}
function leavePanel() {
  if ($('panel').contains(document.activeElement)) shown.get(selected)?.place.focus();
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

const shown = new Map(); // the widgets on the page, by keyOf(): { place, refresh, update }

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
  let update = () => {};
  if (isKnown(widget)) {
    const { stateOf } = KNOWN[widget.type];
    const state = stateOf?.(widget); // without one, the widget shows its sample data
    ({ element: face, render: refresh } = createWidget(widget.type, { id: widget.id, state }));
    if (stateOf) {
      update = (next) => {
        Object.assign(state, stateOf(next));
        refresh();
      };
    }
  } else {
    face = document.createElement('div');
    face.className = 'widget unknown';
    face.textContent = nameOf(widget);
  }
  face.inert = true;
  place.append(face);
  board.append(place);
  return { place, refresh, update };
}

const cornerOf = (widget) => (isKnown(widget) ? KNOWN[widget.type].corner : UNKNOWN_CORNER);

function moveTo(element, x, y) {
  element.style.transform = `translate(${x}px, ${y}px)`;
}

function renderBoard() {
  const widgets = (drag?.target ?? layout)?.widgets ?? [];
  const keys = new Set(widgets.map(keyOf));
  for (const [key, { place }] of shown) {
    if (keys.has(key)) continue;
    place.remove();
    shown.delete(key);
  }
  widgets.forEach((widget, index) => {
    const key = keyOf(widget);
    if (!shown.has(key)) shown.set(key, makePlace(widget));
    const { place, update } = shown.get(key);
    update(widget);
    const held = Boolean(drag?.mover) && drag.index === index;
    place.classList.toggle('held', held);
    place.classList.toggle('selected', key === selected);
    place.style.width = `${widget.w}px`;
    place.style.height = `${widget.h}px`;
    place.setAttribute('aria-label', `${describe(widget)}. Arrow keys move it, Enter shows its settings.`);
    if (!held) moveTo(place, widget.x, widget.y);
  });

  const slot = $('slot');
  slot.classList.toggle('on', Boolean(drag?.target));
  if (drag?.target) {
    const widget = widgets[drag.index];
    moveTo(slot, widget.x, widget.y);
    slot.style.width = `${widget.w}px`;
    slot.style.height = `${widget.h}px`;
    slot.style.setProperty('--corner', `${cornerOf(widget)}px`);
  }
}

// The widget that the panel was made for, by keyOf(). It's only made again for another one, so that a
// switch keeps the focus after it was pressed.
let panelFor = null;

function renderPanel() {
  const widget = layout?.widgets.find((each) => keyOf(each) === selected);
  const key = widget && keyOf(widget); // undefined without one, so never the null from above
  if (panelFor !== key) {
    panelFor = key;
    $('panel').replaceChildren(...makeSettings(widget));
  }
  for (const input of $('panel').querySelectorAll('input')) {
    input.checked = isOn(widget, input.name);
    input.disabled = Boolean(fileError);
  }
}

function makeSettings(widget) {
  if (!widget) return [hint('Click a widget to see its settings.')];
  const title = document.createElement('h2');
  title.textContent = nameOf(widget);
  const settings = isKnown(widget) && KNOWN[widget.type].settings;
  if (!settings) return [title, hint('This one has no settings.')];
  const group = document.createElement('fieldset');
  const legend = document.createElement('legend');
  legend.textContent = settings.title;
  group.append(legend, ...settings.fields.map(makeSwitch));
  return [title, group];
}

function makeSwitch({ field, label, color }) {
  const row = document.createElement('label');
  const dot = document.createElement('span');
  dot.className = 'widget dot'; // the design's colors only exist in a widget
  dot.style.backgroundColor = `var(${color})`;
  const input = document.createElement('input');
  input.type = 'checkbox';
  input.setAttribute('role', 'switch');
  input.name = field;
  input.tabIndex = 0; // without it, WebKit skips it when tabbing
  input.addEventListener('change', () => changeSetting(field, input.checked));
  row.append(dot, label, input);
  return row;
}

function hint(text) {
  const line = document.createElement('p');
  line.textContent = text;
  return line;
}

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
  return 'Drag widgets to rearrange them. The others make room.';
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
  renderPanel();
}

/* --- Wiring --------------------------------------------------------------------------------- */

board.addEventListener('pointerdown', grab);
board.addEventListener('pointermove', follow);
board.addEventListener('pointerup', drop);
board.addEventListener('pointercancel', (event) => { if (event.pointerId === drag?.pointer) cancelDrag(); });
board.addEventListener('lostpointercapture', (event) => { if (event.pointerId === drag?.pointer) cancelDrag(); });
addEventListener('pointerdown', clickAway);

$('rotate-left').addEventListener('click', () => rotate(-90));
$('rotate-right').addEventListener('click', () => rotate(90));
$('undo').addEventListener('click', undoLast);
$('reset').addEventListener('click', reset);
$('retry').addEventListener('click', save);

const ARROWS = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
addEventListener('keydown', (event) => {
  if (event.key === 'Escape') return drag ? cancelDrag() : leavePanel();
  const command = event.metaKey || event.ctrlKey;
  if (command && !event.shiftKey && event.key.toLowerCase() === 'z') {
    event.preventDefault();
    return undoLast();
  }
  const place = document.activeElement.closest('.place');
  const arrow = ARROWS[event.key];
  const press = event.key === 'Enter' || event.key === ' ';
  if (!place || !(arrow || press) || command || event.altKey || drag || fileError) return;
  event.preventDefault();
  if (press) return enterPanel(place);
  step(layout.widgets.findIndex((widget) => keyOf(widget) === place.dataset.key), ...arrow);
});

$('backdrop').style.backgroundImage = coverUrl(TRACKS[samplePlayer().track].cover);
setInterval(() => shown.forEach(({ refresh }) => refresh()), 1000); // the clock
// style.css makes the sidebox as big as fits. The board in it has a fixed size, so scale it along.
new ResizeObserver(([{ contentRect }]) => {
  board.style.transform = `scale(${contentRect.width / SCREEN_PX})`;
}).observe($('device'));

sidebox.onchange = () => enqueue(read);
enqueue(read);
