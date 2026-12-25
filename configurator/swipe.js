// Moving from page to page. Swiping sideways over the screen with two fingers goes to the next or previous one, and
// the pages move along, as they do with a finger on the sidebox: its numbers are from design/pages.js. Opening
// another page with a click moves them too.
//
// The browser says how far something scrolled, but not when the fingers are lifted. After that the Mac even goes on
// scrolling for up to a second or so, slower and slower. So a page turns as soon as it's been moved far enough, and
// the rest of that swipe is ignored.

'use strict';

const QUIET_MS = 150;     // nothing scrolled for this long, so the swipe is over
const LANDING_MS = 280;   // as in .strip.landing
const SPEEDS_UP = 2;      // scrolling this many times as fast as before is the next swipe, since a lifted one slows down
const MIN_SPEED_UP = 0.2; // and by at least this much (px per ms)

// `strip` has the pages next to each other. `getPages()` gives { page, count } right now, and a count of 0 while there
// can't be a swipe. `onTurn(page)` has to open that one, and `onChange` comes when the ones next to it are needed, or
// not anymore. Returns { slotOf, show, slideTo, stop }: where a page is on the strip right now, putting the strip
// where it belongs, opening a page, and ending all of that right away.
function makeSwipe(element, strip, { getPages, onTurn, onChange }) {
  let on = false;      // the pages are moving, or landing
  let shift = 0;       // how far they are to the left of where they belong, in board pixels
  let swipe = null;    // { x, y, isSideways, spentAt, time, speed, slowest }. Once it's spent, the rest is ignored
  let left = null;     // the page that a click left: { page, slot }
  let quiet = null;    // timers
  let landing = null;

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

  function move(px) {
    endLanding();
    shift = px;
    if (on && !left) return show();
    left = null;
    setOn(true);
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

  // On the page that's open now
  function land() {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return stop();
    shift = 0;
    strip.classList.add('landing');
    show();
    clearTimeout(landing);
    landing = setTimeout(stop, LANDING_MS);
  }

  // What's still scrolling after this belongs to the same swipe
  function stop() {
    if (!on) return;
    if (swipe) swipe.spentAt ??= swipe.time;
    shift = 0;
    left = null;
    endLanding();
    setOn(false);
  }

  function end() {
    const wasMoving = swipe.isSideways && swipe.spentAt === null;
    swipe = null;
    if (wasMoving) land(); // not far enough
  }

  // Two swipes can come right after each other, without a break in the scrolling
  function isNextSwipe() {
    if (swipe.time - swipe.spentAt < LANDING_MS) { // it may still be getting faster
      swipe.slowest = swipe.speed;
      return false;
    }
    swipe.slowest = Math.min(swipe.slowest, swipe.speed);
    return swipe.speed > swipe.slowest * SPEEDS_UP + MIN_SPEED_UP;
  }

  const start = (time) => ({ x: 0, y: 0, isSideways: false, spentAt: null, time, speed: 0, slowest: 0 });

  function scroll(event) {
    if (event.ctrlKey) return; // pinching
    event.preventDefault();
    clearTimeout(quiet);
    quiet = setTimeout(end, QUIET_MS);

    const time = event.timeStamp;
    const scale = PAGE_PX / element.getBoundingClientRect().width;
    const dx = event.deltaX * scale, dy = event.deltaY * scale;
    swipe ??= start(time);
    swipe.speed = (swipe.speed + Math.abs(dx) / Math.max(1, time - swipe.time)) / 2;
    swipe.time = time;
    if (swipe.spentAt !== null) {
      if (!isNextSwipe()) return;
      swipe = start(time);
    }

    const { page, count } = getPages();
    if (count < 2) {
      swipe.spentAt = time;
      return;
    }
    swipe.x = Math.max(-FAR_PX, Math.min(FAR_PX, swipe.x + dx));
    swipe.y += dy;
    const far = Math.abs(swipe.x);
    if (!swipe.isSideways) {
      if (far >= CLAIM_PX && far > Math.abs(swipe.y)) swipe.isSideways = true;
      else if (Math.abs(swipe.y) >= CLAIM_PX) swipe.spentAt = time; // up or down
      if (!swipe.isSideways) return;
    }
    const next = page + Math.sign(swipe.x);
    const isThere = next >= 0 && next < count;
    move(isThere ? swipe.x : swipe.x / EDGE_DRAG);
    if (far < FAR_PX) return;
    swipe.spentAt = time;
    if (isThere) {
      shift -= (next - page) * PAGE_PX; // the strip is still where it was
      onTurn(next);
    }
    land();
  }

  element.addEventListener('wheel', scroll, { passive: false });
  return { slotOf, show, slideTo, stop };
}
