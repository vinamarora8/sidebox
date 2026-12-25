// The pages: which widget is on which one, and the row of small pages below the screen.
//
// A page is only in the layout because a widget is on it: a new, empty one is just here in the editor until
// something is put on it. What this row looks like is up to the editor, and how the pages move on the sidebox is
// in design/pages.js.

'use strict';

const MAX_PAGES = 10; // as in host/sidebox_host/layout_file.py

const usedPages = (widgets) => Math.max(1, ...widgets.map((widget) => pageOf(widget) + 1));
const widgetsOn = (widgets, page) => widgets.filter((widget) => pageOf(widget) === page);

// All widgets, with the ones on one page as they are in `arranged`. That has all of them, and maybe one more: from
// another page, or a new one. A new one can also be there in place of an old one, and then gets its spot in the
// list. Apart from that the order stays.
function withArranged(widgets, page, arranged) {
  const now = new Map(arranged.map((widget) => [keyOf(widget), widget]));
  const old = new Set(widgets.map(keyOf));
  const added = arranged.find((widget) => !old.has(keyOf(widget)));
  const next = widgets.map((widget) => now.get(keyOf(widget)) ?? (pageOf(widget) === page ? added : widget));
  return !added || next.includes(added) ? next : [...next, added];
}

// `order` has the old number of each page, from the first new one to the last. Pages that aren't in it are gone.
function withPageOrder(widgets, order) {
  return widgets.filter((widget) => order.includes(pageOf(widget))).map((widget) => onPage(widget, order.indexOf(pageOf(widget))));
}

/* --- The row of pages ------------------------------------------------------------------------ */

const pageRow = document.getElementById('pages');

// `page` is the one on the screen, and `target` the one that letting go would put a widget on
function renderPages(widgets, { page, count, target, canChange }) {
  pageRow.hidden = !widgets;
  if (!widgets) return;
  while (pageRow.children.length > count + 1) pageRow.lastElementChild.previousElementSibling.remove();
  while (pageRow.children.length < count + 1) pageRow.lastElementChild.before(makePageItem());
  const canRemove = canChange && count > 1;
  [...pageRow.children].slice(0, count).forEach((item, i) => {
    const [button, remove] = item.children;
    button.dataset.page = i;
    button.classList.toggle('on', i === page);
    button.classList.toggle('target', i === target);
    button.setAttribute('aria-current', i === page ? 'page' : 'false');
    const inside = widgetsOn(widgets, i);
    button.title = `Page ${i + 1}`;
    button.ariaLabel = `Page ${i + 1} of ${count}, ${inside.length} widget${inside.length === 1 ? '' : 's'}${canRemove ? '. Delete removes it.' : ''}`;
    button.replaceChildren(...inside.map(makeBlock));
    remove.hidden = !canRemove;
    remove.title = 'Remove page';
    remove.ariaLabel = `Remove page ${i + 1}`;
  });
  const add = pageRow.lastElementChild;
  add.disabled = !canChange || count >= MAX_PAGES;
  add.dataset.page = count;
  add.classList.toggle('target', target === count);
}

// The page, and the cross that removes it. Tab skips the cross, since Delete on the page does the same.
function makePageItem() {
  const item = document.createElement('div');
  item.className = 'page-item';
  item.innerHTML = `<button class="page" tabindex="0"></button>
    <button class="remove-page" tabindex="-1"><svg viewBox="0 0 16 16"><path d="M5.3 5.3l5.4 5.4M10.7 5.3l-5.4 5.4"/></svg></button>`;
  return item;
}

// A widget is only a light box in here: at this size, the real one would be a smudge
function makeBlock({ x, y, w, h }) {
  const block = document.createElement('i');
  const percent = (px) => `${(px / SCREEN_PX) * 100}%`;
  Object.assign(block.style, { left: percent(x), top: percent(y), width: percent(w), height: percent(h) });
  if (w === h) block.style.borderRadius = '50%';
  return block;
}

const pageButtons = () => [...pageRow.querySelectorAll('.page')]; // with the one for a new page
const pageButton = (number) => pageButtons()[number];

const isIn = ({ clientX, clientY }, element, aroundX, aroundY) => {
  const box = element.getBoundingClientRect();
  return clientX >= box.left - aroundX && clientX <= box.right + aroundX &&
    clientY >= box.top - aroundY && clientY <= box.bottom + aroundY;
};

// With the keyboard, on a page and not on the button for a new one
const hasPageFocus = () => pageRow.querySelector('.page-item .page:focus-visible') !== null;

// The page that a pointer is on, or for the button for a new one the number that it would get. Null if neither.
function pageAt(event) {
  const button = pageButtons().find((each) => isIn(event, each, 4, 6));
  return button ? Number(button.dataset.page) : null;
}

// On a page, or right next to one
const isOnPageRow = (event) => isIn(event, pageRow, 12, 12);

// Click to go there, drag sideways to put it somewhere else, or click its cross. `onMove(order)` is as in
// withPageOrder(). Returns { cancel }, which ends a drag with nothing moved. It says whether there was one.
function makePages({ onOpen, onMove, onRemove, canMove }) {
  let held = null;      // { item, startX, to }. `to` is null until it's a drag, and not just a click
  let wasDrag = false;  // the click that comes right after a drag isn't one

  const pageItems = () => [...pageRow.querySelectorAll('.page-item')];

  function hold(event) {
    const button = event.target.closest('.page');
    if (!button || button.disabled || event.button !== 0 || event.ctrlKey) return;
    button.setPointerCapture(event.pointerId);
    held = { item: button.closest('.page-item'), startX: event.clientX, to: null };
  }

  function move(event) {
    if (!held?.item || !canMove()) return; // or it's the button for a new page
    const dx = event.clientX - held.startX;
    if (held.to === null && Math.abs(dx) < 5) return;
    const items = pageItems();
    const from = items.indexOf(held.item);
    const pitch = items.length > 1 ? items[1].offsetLeft - items[0].offsetLeft : 1;
    pageRow.classList.add('reordering');
    held.to = Math.max(0, Math.min(items.length - 1, from + Math.round(dx / pitch)));
    items.forEach((item, i) => {
      const aside = i > from && i <= held.to ? -pitch : i < from && i >= held.to ? pitch : 0;
      item.style.transform = `translateX(${i === from ? dx : aside}px)`;
      item.classList.toggle('moving', i === from);
    });
  }

  // Everything is back in its place. Returns the order that the pages were in on the screen, or null.
  function stop() {
    if (!held || held.to === null) {
      held = null;
      return null;
    }
    const items = pageItems();
    const from = items.indexOf(held.item);
    const order = items.map((_, i) => i).filter((i) => i !== from);
    order.splice(held.to, 0, from);
    held = null;
    pageRow.classList.remove('reordering');
    for (const item of items) {
      item.style.transform = '';
      item.classList.remove('moving');
    }
    wasDrag = true;
    return order;
  }

  function drop() {
    const order = stop();
    if (order?.some((number, i) => number !== i)) onMove(order);
    setTimeout(() => { wasDrag = false; }); // there may be no click
  }

  // Only a click gives a page the focus (in onOpen). Otherwise a drag or a cross would, and then Delete is for a page
  // while the one that looks selected is a widget, or another page.
  pageRow.addEventListener('mousedown', (event) => event.preventDefault());
  pageRow.addEventListener('pointerdown', hold);
  pageRow.addEventListener('pointermove', move);
  pageRow.addEventListener('pointerup', drop);
  pageRow.addEventListener('pointercancel', () => {
    stop();
    wasDrag = false; // no click comes after it
  });
  // Also comes for Enter and Space
  pageRow.addEventListener('click', (event) => {
    const cross = event.target.closest('.remove-page');
    if (cross) return onRemove(pageItems().indexOf(cross.parentElement));
    const button = event.target.closest('.page');
    if (button && !wasDrag) onOpen(Number(button.dataset.page));
  });
  return { cancel: () => stop() !== null };
}
