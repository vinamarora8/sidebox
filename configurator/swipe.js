// Moving from page to page. Swiping sideways over the screen with two fingers goes to the next or previous one, and
// the pages move along, as they do with a finger on the sidebox: its numbers are from design/pages.js. Opening
// another page with a click moves them too.
//
// The browser only says how far something scrolled. That the fingers are lifted comes from the Mac (setFingers), which
// goes on scrolling for a while after that. A mouse wheel has no fingers, so it's let go once it stops.

'use strict';

const STILL_MS = 150;   // nothing scrolled for this long: the wheel stopped, or the fingers are held still
const LANDING_MS = 280; // as in .strip.landing

// `strip` has the pages next to each other. `getPages()` gives { page, count } right now, and a count of 0 while there
// can't be a swipe. `onTurn(page)` has to open that one, and `onChange` comes when the ones next to it are needed, or
// not anymore. Returns { slotOf, show, slideTo, setFingers, stop }: where a page is on the strip right now, putting
// the strip where it belongs, opening a page, what the fingers do, and ending all of that right away.
function makeSwipe(element, strip, { getPages, onTurn, onChange }) {
  let on = false;     // the pages are moving, or landing
  let shift = 0;      // how far they are to the left of where they belong, in board pixels
  let left = null;    // the page that a click left: { page, slot }
  let fingers = null; // true while they're on the trackpad, false once they're lifted, null for a mouse wheel
  // { x, y, isOver }, and once it's sideways: { caught, went, speed, time }. The rest is ignored once it's over
  let swipe = null;
  let still = null;   // timers
  let landing = null;

  const clamp = (px) => Math.max(-PAGE_PX, Math.min(PAGE_PX, px)); // at most one page per swipe

  function show() {
    strip.style.transform = `translateX(${-(getPages().page * PAGE_PX + shift)}px)`;
  }

  // Counted in pages. Null if it's not needed. After a click, the page that was left is right next to the new one,
  // wherever it really is: so it's always the same motion, and not all the pages in between.
  function slotOf(number) {
    const { page } = getPages();
    if (number === page) return page;
    if (!on) return null;
    if (left) return number === left.page ? left.slot : null;
    return Math.abs(number - page) === 1 ? number : null;
  }

  function setOn(isOn) {
    on = isOn;
    element.classList.toggle('swiping', on);
    onChange();
  }

  function endLanding() {
    clearTimeout(landing);
    strip.classList.remove('landing');
    for (const animation of strip.getAnimations()) animation.finish(); // or it goes on, against what comes next
  }

  function settle() {
    if (!on) return;
    endLanding();
    shift = 0;
    left = null;
    setOn(false);
  }

  // What's still scrolling after this belongs to the same swipe
  function stop() {
    if (swipe) swipe.isOver = true;
    settle();
  }

  // On the page that's open now
  function land() {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return settle();
    shift = 0;
    strip.classList.add('landing');
    show();
    clearTimeout(landing);
    landing = setTimeout(settle, LANDING_MS);
  }

  function slideTo(number) {
    stop();
    const from = getPages().page;
    if (number === from) return onTurn(number);
    const way = Math.sign(number - from);
    left = { page: from, slot: number - way };
    shift = -way * PAGE_PX;
    on = true;
    element.classList.add('swiping');
    onTurn(number);
    void strip.offsetWidth; // makes the browser notice where it starts
    land();
  }

  // Past the first or last page, they only move a part of how far the fingers went
  function isPastTheEnd(px) {
    const { page, count } = getPages();
    const next = page + Math.sign(px);
    return next < 0 || next >= count;
  }

  // Takes the pages from where they are, also in the middle of landing
  function startSwipe() {
    const seen = -new DOMMatrix(getComputedStyle(strip).transform).e - getPages().page * PAGE_PX;
    endLanding();
    shift = seen;
    left = null;
    const went = isPastTheEnd(seen) ? seen * EDGE_DRAG : seen;
    Object.assign(swipe, { caught: seen, went, speed: 0 });
    setOn(true);
  }

  function follow(px) {
    swipe.went = clamp(swipe.went + px);
    shift = isPastTheEnd(swipe.went) ? swipe.went / EDGE_DRAG : swipe.went;
    show();
  }

  function letGo() {
    clearTimeout(still);
    const last = swipe;
    swipe = null;
    if (!last || last.isOver || last.caught === undefined) return;
    const moved = shift - last.caught;
    const speed = performance.now() - last.time < STILL_MS ? last.speed : 0;
    const isFar = Math.abs(moved) > FAR_PX || (moved * speed > 0 && Math.abs(speed) > FLICK_PX);
    if (isFar && !isPastTheEnd(moved)) {
      const way = Math.sign(moved);
      shift -= way * PAGE_PX; // the strip is still where it was
      onTurn(getPages().page + way);
    }
    land();
  }

  function setFingers(areDown) {
    fingers = areDown;
    if (fingers) clearTimeout(still);
    else if (fingers === false) letGo();
  }

  function scroll(event) {
    if (event.ctrlKey) return; // pinching
    event.preventDefault();
    if (fingers === false) return;
    if (fingers === null) {
      clearTimeout(still);
      still = setTimeout(letGo, STILL_MS);
    }
    const time = event.timeStamp;
    const scale = PAGE_PX / element.getBoundingClientRect().width;
    const dx = event.deltaX * scale, dy = event.deltaY * scale;
    swipe ??= { x: 0, y: 0, isOver: getPages().count < 2, time };
    if (swipe.isOver) return;
    if (swipe.caught !== undefined) {
      const seconds = Math.max(1, time - swipe.time) / 1000;
      swipe.speed = (swipe.speed + dx / seconds) / 2;
      follow(dx);
    } else {
      swipe.x += dx;
      swipe.y += dy;
      const far = Math.abs(swipe.x);
      if (far >= CLAIM_PX && far > Math.abs(swipe.y)) {
        startSwipe();
        follow(swipe.x - Math.sign(swipe.x) * CLAIM_PX);
      } else if (Math.abs(swipe.y) >= CLAIM_PX) swipe.isOver = true; // up or down
    }
    swipe.time = time;
  }

  element.addEventListener('wheel', scroll, { passive: false });
  return { slotOf, show, slideTo, setFingers, stop };
}
