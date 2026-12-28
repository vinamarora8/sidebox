// The editor: shows the layout, and lets you move the widgets around, on and off the screen, and
// change their settings and the sidebox's own.
//
// The layout itself is in store.js, and where things land is up to room.js.

'use strict';

const SCREEN_PX = 720;
const DRAG_PX = 4;     // less than this is a click, not a drag
const OUTSIDE_PX = 20; // the pointer may be this far off the screen (in board pixels) and still be on it
const OPEN_PAGE_MS = 700; // holding a widget over one of the small pages for this long opens it
const SETTLE_MS = 70;  // the others move once the pointer slows down, so that they don't jump about

const $ = (id) => document.getElementById(id);
const board = $('board');

const store = new Store(window.sidebox, {
  onReplaced() {
    cancelColorPreview();
    cancelDrag();
    pageDrag.cancel();
    swipe.stop();
    notice = '';
    minPages = 1;
    goTo(page);
  },
  onUpdate: () => render(),
});

let notice = '';     // about the last thing the user did
let page = 0;        // the one on the screen, counted from 0
let minPages = 1;    // the last ones may be empty. Those aren't in the layout, so they're gone after a reload
let hasMoved = false; // to another page, or the pages did, since the last render()
let selected = null; // the widget whose settings are in the sidebar, by keyOf(). It's on that page

// While a widget is held:
//   widget, key             which one. A new one has its name already, but no x and y
//   item                    what was pressed: its place on the screen, or its row in the library
//   isNew                   it's from the library, so it's not on the screen yet
//   pointer, startX, startY
//   grabX, grabY            where in the widget the pointer is, in board pixels
//   mover                   only once it's a drag, and not just a click
//   timer
//   target                  the layout that letting go would give, if it would change something
//   before                  { page, minPages, selected } from then, for when nothing comes of it
//   overPage                the small page that the pointer is on, or null. Letting go puts it there
//   opening                 a timer: waiting there for a moment opens that page
//   added                   the new page that waiting on + opened, until the pointer leaves the +
let drag = null;

/* --- Changing the layout -------------------------------------------------------------------- */

function change(next) {
  swipe.stop(); // the pages may have other numbers then
  notice = '';
  store.change(next);
}

function undo() {
  if (!store.canUndo || drag) return;
  pageDrag.cancel();
  swipe.stop();
  notice = '';
  const before = store.layout.widgets;
  store.undo();
  showChange(before);
}

/* --- Pages ------------------------------------------------------------------------------------ */

const pageCount = () => Math.max(minPages, usedPages(store.layout?.widgets ?? []));
const here = () => widgetsOn(store.layout.widgets, page);

// Or to the last page, if that one is gone. It then stays, also once there's nothing on it anymore.
function goTo(number) {
  page = Math.min(number, pageCount() - 1);
  hasMoved = true;
  minPages = Math.max(minPages, page + 1);
  if (selectedWidget() && pageOf(selectedWidget()) !== page) selected = null;
}

// The one after the last is a new one
function openPage(number) {
  minPages = Math.max(minPages, number + 1);
  notice = '';
  goTo(number);
  render();
}

function movePages(order) {
  const shown = page;
  change(withWidgets(withPageOrder(store.layout.widgets, order)));
  openPage(order.indexOf(shown));
}

// Takes its widgets along. No question first, since undo brings everything back.
function removePage(number) {
  if (!store.canChange || pageCount() < 2) return;
  pageDrag.cancel();
  const count = widgetsOn(store.layout.widgets, number).length;
  const order = [...Array(pageCount()).keys()].filter((each) => each !== number);
  const name = `Page ${number + 1}`;
  minPages = order.length;
  change(withWidgets(withPageOrder(store.layout.widgets, order)));
  goTo(number < page ? page - 1 : page); // the same one stays on the screen, unless it's gone
  if (count) notice = `${name} is gone, with ${count === 1 ? 'its widget' : `its ${count} widgets`}. Undo brings it back.`;
  render();
}

// After an undo: go where something is different now. If something came back, e.g. with a page, that's it: the
// widgets on the pages after it only have another number.
function showChange(before) {
  const old = new Map(before.map((widget) => [keyOf(widget), JSON.stringify(widget)]));
  const now = new Set(store.layout.widgets.map(keyOf));
  const changed = store.layout.widgets.filter((widget) => old.get(keyOf(widget)) !== JSON.stringify(widget));
  const gone = before.filter((widget) => !now.has(keyOf(widget)));
  const back = changed.filter((widget) => !old.has(keyOf(widget)));
  const pages = (back.length ? back : [...changed, ...gone]).map(pageOf);
  goTo(pages.length && !pages.includes(page) ? pages[0] : page);
  render();
}

function reset() {
  if (!store.canReset || drag) return;
  pageDrag.cancel();
  swipe.stop();
  notice = '';
  minPages = 1;
  store.reset();
  goTo(page);
  render();
}

// A field that's about the sidebox itself.
function changePreference(name, value) {
  if (store.canChange) change({ ...store.layout, [name]: value });
}

// One field of the background. The others stay, also the ones that aren't used right now.
function changeBackground(name, value) {
  changePreference('background', { ...store.layout?.background, [name]: value });
}

// Also for a link to them, e.g. in a widget's settings
function openPreferences() {
  if (!canOpenPreferences() || drag) return;
  preferences.showModal();
  render();
}

const canOpenPreferences = () => store.canChange && !preferences.open && !spotifySheet.open && !setupSheet.open;

// Also with Settings open: that's where someone looks for it first
function installFirmware() {
  if (!canInstallFirmware() || drag) return;
  preferences.close();
  openReinstall();
  render();
}

// A mistake in the layout file doesn't matter for this
const canInstallFirmware = () => store.setup !== null && !store.firmware?.progress && !spotifySheet.open && !setupSheet.open;

// What the app's toolbar and menu offer: if it's possible right now, and doing it
const COMMANDS = {
  preferences: { isPossible: canOpenPreferences, run: openPreferences },
  install: { isPossible: canInstallFirmware, run: installFirmware },
  undo: { isPossible: () => store.canUndo, run: undo },
  reset: { isPossible: () => store.canReset, run: reset },
};

const withWidgets = (widgets) => ({ ...store.layout, widgets });
const without = (key) => withWidgets(store.layout.widgets.filter((widget) => keyOf(widget) !== key));

// Goes by its key, since `widget` may be from before another change
function changeSetting(widget, name, value) {
  change(withWidgets(store.layout.widgets.map((each) => (keyOf(each) === keyOf(widget)
    ? { ...each, settings: withSetting(each.settings, name, value) }
    : each))));
}

// Without a value, the field is gone
function withSetting(settings, name, value) {
  const { [name]: _, ...others } = settings ?? {};
  return value === undefined ? others : { ...others, [name]: value };
}

// A new widget in the place of one with the same size, if the pointer is on that. Null if not.
function swapIn(widget, x, y) {
  const widgets = here();
  const old = widgets.find((each) => each.w === widget.w && each.h === widget.h &&
    x >= each.x && x < each.x + each.w && y >= each.y && y < each.y + each.h);
  return old ? widgets.map((each) => (each === old ? { ...widget, x: old.x, y: old.y } : each)) : null;
}

// Once it's in, the new widget may not need its name anymore: swapIn() can take out the one that had it
function nameAgain(layout, key) {
  const isIt = (widget) => keyOf(widget) === key;
  const others = layout.widgets.filter((widget) => !isIt(widget));
  return { ...layout, widgets: layout.widgets.map((widget) => (isIt(widget) ? withFreeName(widget, others) : widget)) };
}

/* --- Selecting a widget, to see its settings ------------------------------------------------ */

const selectedWidget = () => store.layout?.widgets.find((widget) => keyOf(widget) === selected);

// The widget on the screen that a place is for. Or the one that Delete takes off in a row of the library,
// if there is one on this page: with several of its kind it's the selected one, or else the first.
function widgetOf(item) {
  const { key, kind } = item.dataset;
  if (key) return here().find((widget) => keyOf(widget) === key);
  return [selectedWidget(), ...here()].find((widget) => widget && kindOf(widget) === kind);
}

// What a row in the library gives. It isn't in the layout yet, so its name isn't taken by this.
const newWidget = (row) => withFreeName(libraryRows.get(row.dataset.kind).widget, store.layout.widgets);

function select(key) {
  selected = key;
  render();
}

function clickAway(event) {
  if (!event.target.closest('.place, .settings, .page-row')) select(null);
}

// To the settings and back, with the keyboard
function enterSettings(key) {
  select(key);
  focusSettings();
}

function leaveSettings() {
  if (settings.contains(document.activeElement)) shown.get(selected).place.focus();
}

/* --- With the keyboard ---------------------------------------------------------------------- */

// The focus goes along with the widget if it has a row in the library
function takeOff(widget) {
  change(without(keyOf(widget)));
  libraryRows.get(kindOf(widget))?.row.focus();
  $('spoken').textContent = `${nameOf(widget)}: taken off the screen`; // there may be another one
}

function putOn(widget) {
  const others = here();
  const widgets = mover([...others, onPage(widget, page)], others.length).anywhere();
  if (!widgets) {
    notice = 'There’s no room for it on this page. Take something off first, or add a page.';
    return render();
  }
  change(withWidgets(withArranged(store.layout.widgets, page, widgets)));
  shown.get(keyOf(widget)).place.focus();
  $('spoken').textContent = describe(widgets.at(-1));
}

function step(index, dx, dy) {
  const widgets = mover(here(), index).step(dx, dy);
  if (!widgets) {
    notice = 'There’s no room for it that way.';
    return render();
  }
  change(withWidgets(withArranged(store.layout.widgets, page, widgets)));
  $('spoken').textContent = describe(widgets[index]);
}

const ARROWS = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };

function onKey(event) {
  if (preferences.open || spotifySheet.open || setupSheet.open) return; // the keys are for what's in it
  if (event.key === 'Escape') {
    if (pageDrag.cancel()) return;
    return drag ? cancelDrag() : leaveSettings();
  }
  if (event.metaKey || event.ctrlKey || event.altKey || drag || !store.canChange) return;
  const item = document.activeElement.closest('.place, .row');
  const pageItem = document.activeElement.closest('.page-item');
  if (pageItem && isDelete(event.key)) {
    event.preventDefault();
    if (!event.repeat) removePage([...pageRow.children].indexOf(pageItem)); // or holding it takes all of them
  } else if (item) {
    if (pressKey(item, event.key)) event.preventDefault();
  } else if (isDelete(event.key) && selectedWidget()) { // e.g. after changing one of its settings
    event.preventDefault(); // Backspace can also go back a page
    takeOff(selectedWidget());
  }
}

const isDelete = (pressed) => pressed === 'Delete' || pressed === 'Backspace';

// Returns whether the key does something to the widget with the focus
function pressKey(item, pressed) {
  const isPress = pressed === 'Enter' || pressed === ' ';
  const widget = widgetOf(item);
  const isRow = item.matches('.row');
  if (isRow && isPress) putOn(newWidget(item));
  else if (!widget) return false;
  else if (isDelete(pressed)) takeOff(widget);
  else if (isPress) enterSettings(keyOf(widget));
  else if (!isRow && pressed in ARROWS) step(here().indexOf(widget), ...ARROWS[pressed]);
  else return false;
  return true;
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
  const item = event.target.closest('.place, .row');
  // Ctrl-click is a right click on a Mac. A second finger doesn't take over from the first.
  if (!item || drag || event.button !== 0 || event.ctrlKey || !store.canChange) return;
  const isNew = item.matches('.row');
  const widget = isNew ? newWidget(item) : widgetOf(item);
  const box = item.getBoundingClientRect(); // where it was pressed, also if its page is still moving
  swipe.stop();
  item.setPointerCapture(event.pointerId); // also when the pointer leaves the window
  drag = {
    widget, key: keyOf(widget), item, isNew, pointer: event.pointerId,
    startX: event.clientX, startY: event.clientY,
    // A row can be pressed anywhere, so a new widget is always held in its middle
    grabX: isNew ? widget.w / 2 : ((event.clientX - box.left) / box.width) * widget.w,
    grabY: isNew ? widget.h / 2 : ((event.clientY - box.top) / box.height) * widget.h,
    mover: null, timer: null, target: null,
    before: { page, minPages, selected }, overPage: null, opening: null, added: null,
  };
}

// For what's held, among the widgets on this page. It can be from another one.
function moverHere() {
  const widgets = here();
  const index = widgets.findIndex((widget) => keyOf(widget) === drag.key);
  return index < 0 ? mover([...widgets, onPage(drag.widget, page)], widgets.length) : mover(widgets, index);
}

const isOnScreen = ({ x, y }) => Math.min(x, y) > -OUTSIDE_PX && Math.max(x, y) < SCREEN_PX + OUTSIDE_PX;

function follow(event) {
  if (event.pointerId !== drag?.pointer) return;
  // Measured first: after render() that would show a new widget in its full size for a moment
  const point = boardPoint(event);
  if (!drag.mover) {
    if (Math.hypot(event.clientX - drag.startX, event.clientY - drag.startY) < DRAG_PX) return;
    drag.mover = moverHere();
    notice = '';
    render();
  }
  const { place } = shown.get(drag.key);
  moveTo(place, point.x - drag.grabX, point.y - drag.grabY);
  place.classList.toggle('small', !isOnScreen(point));
  clearTimeout(drag.timer);
  drag.timer = setTimeout(() => aim(event), SETTLE_MS);
}

// Find out what letting go here would do, and show it
function aim(event) {
  const point = boardPoint(event);
  drag.target = null;
  notice = '';
  watchPage(pageUnder(event));
  if (drag.overPage !== null) aimAtPage(drag.overPage);
  else if (isOnScreen(point)) aimAtScreen(point.x, point.y);
  else if (isOnPageRow(event)) notice = 'Drop it on one of the pages, or on + for a new one.'; // a near miss
  else aimOutside();
  render();
}

// Like pageAt(), but a + that just opened a new page is still for that one, and not already for the next
function pageUnder(event) {
  const number = pageAt(event);
  if (number !== pageCount()) drag.added = null;
  return drag.added ?? number;
}

// Letting go on one of the small pages puts it there, wherever there's room
function aimAtPage(number) {
  if (number === MAX_PAGES) {
    notice = `There can only be ${MAX_PAGES} pages.`;
    return;
  }
  if (!drag.isNew && number === pageOf(drag.widget)) {
    notice = 'It’s on this page already.';
    return;
  }
  const others = widgetsOn(store.layout.widgets, number).filter((widget) => keyOf(widget) !== drag.key);
  const widgets = mover([...others, onPage(drag.widget, number)], others.length).anywhere();
  const name = number === pageCount() ? 'a new page' : `page ${number + 1}`;
  if (!widgets) {
    notice = `There’s no room for it on ${name}.`;
    return;
  }
  drag.target = withWidgets(withArranged(store.layout.widgets, number, widgets));
  notice = number === page ? `Let go to put it on ${name}.` : `Let go to put it on ${name}, or wait to go there.`;
}

// Holding it there for a moment opens the page, to choose the place
function watchPage(number) {
  if (number === drag.overPage) return;
  clearTimeout(drag.opening);
  drag.overPage = number;
  if (number === null || number === page || number === MAX_PAGES) return;
  drag.opening = setTimeout(() => {
    if (number === pageCount()) drag.added = number;
    openPage(number);
    drag.mover = moverHere();
    drag.target = null;
    aimAtPage(number); // the pointer may stay where it is
    render();
  }, OPEN_PAGE_MS);
}

// Anywhere outside, not only on the library
function aimOutside() {
  if (drag.isNew) return; // back to where it was
  drag.target = without(drag.key);
  notice = 'Let go to take it off the screen. Esc puts it back.';
  libraryRows.get(kindOf(drag.widget))?.row.scrollIntoView({ block: 'nearest' });
}

function aimAtScreen(x, y) {
  const widgets = drag.mover.near(x - drag.grabX, y - drag.grabY) ?? (drag.isNew ? swapIn(drag.widget, x, y) : null);
  if (widgets) drag.target = withWidgets(withArranged(store.layout.widgets, page, widgets));
  else notice = `There’s no room for it here.${drag.isNew ? ' Take something off first, or drop it on a widget of the same size.' : ''}`;
}

function drop(event) {
  if (event.pointerId !== drag?.pointer) return;
  follow(event); // it may be somewhere else than at the last move
  const { key, isNew } = drag;
  if (!drag.mover) { // a click: the widget gets the focus, so the arrow keys move it
    drag = null;
    if (isNew) return;
    select(key);
    shown.get(key).place.focus();
    return;
  }
  aim(event);
  const { target } = drag;
  if (!target) return goBack(); // the notice says why
  endDrag();
  const landed = target.widgets.find((widget) => keyOf(widget) === key);
  if (landed && pageOf(landed) !== page) openPage(pageOf(landed));
  change(isNew ? nameAgain(target, key) : target);
}

// Nothing came of the drag. It may have opened another page, also a new one.
function goBack() {
  if (store.layout) ({ page, minPages, selected } = drag.before);
  endDrag();
  render();
}

function cancelDrag() {
  if (!drag) return;
  notice = '';
  goBack();
}

function endDrag() {
  clearTimeout(drag.timer);
  clearTimeout(drag.opening);
  if (drag.mover) drag.item.blur(); // the pointer focused it
  drag = null;
}

/* --- The screen ----------------------------------------------------------------------------- */

const shown = new Map(); // the widgets on the screen, by keyOf(): { widget, place, corner, refresh }

function describe(widget) {
  const { x, y } = toCells(widget);
  return `${nameOf(widget)}: column ${Math.round(x) + 1}, row ${Math.round(y) + 1}`;
}

function makePlace(widget) {
  const { face, refresh } = makeFace(widget, store.choices, store.accounts);
  const place = document.createElement('div');
  place.className = 'place';
  place.dataset.key = keyOf(widget);
  place.tabIndex = 0;
  place.setAttribute('role', 'button');
  place.setAttribute('aria-roledescription', 'movable widget');
  place.style.setProperty('--small', previewScale(widget));
  place.append(face);
  $('strip').append(place);
  const corner = `${cornerOf(face)}px`;
  place.style.setProperty('--corner', corner);
  return { widget, place, corner, refresh };
}

function moveTo(element, x, y) {
  element.style.transform = `translate(${x}px, ${y}px)`;
}

// Where a page starts on the strip, in board pixels
const startOf = (number) => number * PAGE_PX;

// `widgets` are the ones on this page, and on the ones that are next to it while they move
function renderScreen(widgets) {
  const landing = widgets.find((widget) => drag?.target && keyOf(widget) === drag.key);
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
    const isNew = !shown.has(key);
    if (isNew) shown.set(key, makePlace(widget));
    const { place, refresh } = shown.get(key);
    shown.get(key).widget = widget;
    refresh(widget, store.choices, store.accounts);
    place.classList.toggle('selected', key === selected);
    const held = Boolean(drag?.mover) && drag.key === key;
    place.classList.toggle('held', held);
    if (held) {
      place.style.setProperty('--grab-x', `${drag.grabX}px`);
      place.style.setProperty('--grab-y', `${drag.grabY}px`);
    }
    place.inert = !held && pageOf(widget) !== page; // it's only sliding by
    place.style.left = `${startOf(held ? page : swipe.slotOf(pageOf(widget)))}px`; // what's held goes along to another page
    place.style.width = `${widget.w}px`;
    place.style.height = `${widget.h}px`;
    place.setAttribute('aria-label', held && !landing
      ? nameOf(widget)
      : `${describe(widget)}. Arrow keys move it, Enter shows its settings, Delete takes it off the screen.`);
    if (!held) moveTo(place, widget.x, widget.y);
    // On a page that opens, everything is in its place already. E.g. the clock's digits don't roll in
    if (isNew) place.getAnimations({ subtree: true }).forEach((animation) => animation.finish());
  }
  renderSlot(landing);
  swipe.show();
}

// Where the held widget will land, if it does
function renderSlot(landing) {
  const slot = $('slot');
  slot.classList.toggle('on', Boolean(landing));
  if (!landing) return;
  moveTo(slot, landing.x, landing.y);
  slot.style.left = `${startOf(page)}px`;
  slot.style.width = `${landing.w}px`;
  slot.style.height = `${landing.h}px`;
  slot.style.setProperty('--corner', shown.get(drag.key).corner);
}

/* --- The whole page ------------------------------------------------------------------------- */

function status() {
  if (store.firmware?.progress) return store.firmware.progress;
  if (store.updating && store.connected) return 'Updating…';
  if (store.saveError) return 'Not saved';
  if (!store.connected && store.setup?.first) return 'Not set up';
  if (!store.connected && store.helper.kind === 'stopped') return 'Helper stopped (start from settings)';
  const connection = store.connected ? 'Connected' : 'Not connected';
  if (store.helper.kind === 'dev') return `${connection} · Dev helper`;
  return store.firmware?.available ? 'Connected · Firmware update available' : connection;
}

function message() {
  if (store.saveError) return `That couldn’t be saved: ${store.saveError}. Your changes are still here.`;
  // What to do comes first, since a small window cuts off the end of a long error
  if (store.fileError && store.canReset) return `Fix the layout file, or choose Edit → Reset to Default Layout. Problem: ${store.fileError}.`;
  if (store.fileError) return `The layout can’t be read: ${store.fileError}.`;
  if (notice) return notice;
  if (store.firmware?.progress) return 'Keep the sidebox plugged in until the update is done.';
  if (!store.connected) return 'Changes are saved, and show up once it’s connected.';
  if (hasPageFocus() && store.canChange && pageCount() > 1) return 'Press Enter to show this page, or Delete to remove it.';
  if (selectedWidget()) return 'Press Delete or drag it off the screen to remove it.';
  if (!here().length) return `Drag a widget onto this page${page >= usedPages(store.layout.widgets) ? ' to show it on the sidebox' : ''}.`;
  return `Drag widgets to rearrange them, ${pageCount() > 1 ? 'onto another page, ' : ''}or off the screen to remove them.`;
}

// Only when it's different, since screen readers read it again every time
function setText(id, text) {
  if ($(id).textContent !== text) $(id).textContent = text;
}

function render() {
  document.body.classList.toggle('dragging', Boolean(drag?.mover));
  document.body.classList.toggle('unplugged', !store.connected);
  document.body.classList.toggle('unsaved', Boolean(store.saveError));
  document.body.classList.toggle('locked', Boolean(store.fileError));
  $('retry').hidden = !store.saveError;
  setText('message', message());
  $('message').title = store.saveError || store.fileError; // all of it, since a long one gets cut off
  renderSetup(store.setup, store.firmware); // first, since it can open: no commands then
  sidebox.show({ status: status(), commands: Object.keys(COMMANDS).filter((name) => COMMANDS[name].isPossible()) });
  const widgets = (drag?.target ?? store.layout)?.widgets;
  renderScreen((widgets ?? []).filter((widget) => swipe.slotOf(pageOf(widget)) !== null));
  showDots($('dots'), pageCount(), page);
  const wasInRow = pageRow.contains(document.activeElement);
  renderPages(widgets, { page, count: pageCount(), target: drag?.target ? drag.overPage : null, canChange: store.canChange });
  renderLibrary(widgets, drag, page, pageCount());
  const useArtwork = store.layout?.background?.artwork ?? true;
  if (selectedWidget()) {
    renderSettings(selectedWidget(), store.choices, store.accounts, store.canChange, {
      onChange: changeSetting,
      onPreferences: openPreferences,
      useArtwork,
      onArtwork: (value) => store.afterReading(() => changeBackground('artwork', value)),
    });
  } else {
    renderPageSettings(pageCount() > 1 ? `Page ${page + 1}` : '', !store.layout || here().length > 0);
  }
  renderPreferences(store);
  renderAccounts(store.accounts);
  const art = useArtwork ? artworkOf(widgets ?? []) : '';
  renderBackground(store.layout?.background?.color, art, store.canChange);
  // The focus is on the page that's shown then, so that Delete is never for one that has only its old number
  if (wasInRow && (hasMoved || !pageRow.contains(document.activeElement))) pageButton(Math.min(page, pageCount() - 1)).focus();
  hasMoved = false;
}

const cancelled = (event) => { if (event.pointerId === drag?.pointer) cancelDrag(); };
$('main').addEventListener('pointerdown', grab);
$('main').addEventListener('pointerdown', clickAway);
$('main').addEventListener('pointermove', follow);
$('main').addEventListener('pointerup', drop);
$('main').addEventListener('pointercancel', cancelled);
$('main').addEventListener('lostpointercapture', cancelled);
addEventListener('keydown', onKey);
for (const type of ['focusin', 'focusout']) pageRow.addEventListener(type, () => setText('message', message()));

$('retry').addEventListener('click', () => store.save());
makePreferences({
  onRotation: (degrees) => store.afterReading(() => changePreference('rotation', degrees)),
  onShowFps: (show) => store.afterReading(() => changePreference('show_fps', show)),
  onStart: () => sidebox.startHelper(),
  onUpdate: () => sidebox.updateFirmware(),
  onReset: () => store.afterReading(() => { if (store.canChange) reset(); }), // a mistake in the file is only for the menu
  onClose: render,
});
// Afterwards the page reads what the Mac has now, so that the row doesn't show the old account for a moment
makeAccounts({
  onConnect: (clientId) => sidebox.connectSpotify(clientId).then(() => store.read()),
  onDisconnect: () => sidebox.disconnectSpotify().then(() => store.read()),
  onOpen: (url) => sidebox.open(url),
});
makeSetup({
  onInstall: (port) => sidebox.installFirmware(port),
  onOpenLoginItems: () => sidebox.openLoginItems(),
  onOpen: (url) => sidebox.open(url),
  onClose: render,
});
makeBackground((color) => store.afterReading(() => changeBackground('color', color)));

const pageDrag = makePages({
  onOpen: (number) => {
    selected = null; // the sidebar is about the page then
    swipe.slideTo(number);
    // With the mouse, so without the ring and the hint that are for the keyboard. If the focus was in the row, it's there
    if (!pageRow.contains(document.activeElement)) pageButton(number).focus({ focusVisible: false });
  },
  onMove: movePages,
  onRemove: removePage,
  canMove: () => store.canChange && !drag,
});
const swipe = makeSwipe(board, $('strip'), {
  getPages: () => ({ page, count: drag ? 0 : pageCount() }),
  onTurn: openPage,
  onChange: () => render(),
});
makeLibrary();
setInterval(() => [...shown.values(), ...libraryRows.values()].forEach(({ widget, refresh }) => refresh(widget, store.choices, store.accounts)), 1000); // the clock
// style.css makes the sidebox as big as fits. The board in it has a fixed size, so scale it along.
new ResizeObserver(([{ contentRect }]) => {
  const scale = contentRect.width / SCREEN_PX;
  board.style.transform = `scale(${scale})`;
  board.style.setProperty('--scale', scale);
}).observe($('device'));

onImage = render;
if (window.sidebox) {
  sidebox.onchange = () => { store.read(); }; // the Mac waits for nothing
  sidebox.onscroll = swipe.scroll;
  sidebox.oncommand = (name) => store.afterReading(COMMANDS[name].run);
  store.read();
} else {
  document.body.textContent = 'This page only works in the Mac app: see configurator/README.md.';
}
