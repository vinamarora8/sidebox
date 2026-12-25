// Moving from page to page. Swiping sideways over the screen with two fingers goes to the next or previous one, and
// the pages move along, as they do with a finger on the sidebox: its numbers are from design/pages.js. Opening
// another page with a click moves them too.
//
// The scrolling comes from the Mac (see `onscroll` in README.md). The browser's own events don't say when the fingers
// are lifted, and the Mac goes on scrolling for a while after that.

'use strict';

const STILL_MS = 150;   // nothing scrolled for this long: the wheel stopped, or the fingers are held still
const LANDING_MS = 280; // as in .strip.landing

// `strip` has the pages next to each other. `getPages()` gives { page, count } right now, and a count of 0 while there
// can't be a swipe. `onTurn(page)` has to open that one, and `onChange` comes when the ones next to it are needed, or
// not anymore. Returns { slotOf, show, slideTo, scroll, stop }: where a page is on the strip right now, putting the
// strip where it belongs, opening a page, what was scrolled, and ending all of that right away.
function makeSwipe(element, strip, { getPages, onTurn, onChange }) {
  let on = false;     // the pages are moving, or landing
  let shift = 0;      // how far they are to the left of where they belong, in board pixels
  let left = null;    // the page that was open before: { page, slot }. It's next to the new one, wherever it really is
  let swipe = null;   // { x, y, time }, and once it's sideways: { from, went, speed }
  let still = null;   // timers
  let landing = null;

  function show() {
    strip.style.transform = `translateX(${-(getPages().page * PAGE_PX + shift)}px)`;
  }

  // The page on one side of the open one. After a click it can be another one than usual, so that it's always the same
  // motion, and not all the pages in between. Swiping back then goes there too, since that's what you see.
  function nextTo(way) {
    const slot = getPages().page + way;
    return left?.slot === slot ? left.page : slot;
  }

  // Counted in pages. Null if it's not needed.
  function slotOf(number) {
    const { page } = getPages();
    if (number === page) return page;
    const way = on && [-1, 1].find((each) => nextTo(each) === number);
    return way ? page + way : null;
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

  // What's still scrolling after this belongs to the same swipe, so it's ignored
  function stop() {
    swipe = null;
    settle();
  }

  // The pages stay where they are, until they land
  function turnTo(number, way) {
    left = { page: getPages().page, slot: number - way };
    shift -= way * PAGE_PX;
    onTurn(number);
  }

  // On the page that's open now
  function land() {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return settle();
    void strip.offsetWidth; // makes the browser notice where it starts
    shift = 0;
    strip.classList.add('landing');
    show();
    clearTimeout(landing);
    landing = setTimeout(settle, LANDING_MS);
  }

  function slideTo(number) {
    stop();
    const { page } = getPages();
    if (number === page) return onTurn(number);
    on = true;
    element.classList.add('swiping');
    turnTo(number, Math.sign(number - page));
    land();
  }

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
    const from = isPastTheEnd(seen) ? seen * EDGE_DRAG : seen;
    Object.assign(swipe, { from, went: from, speed: 0 });
    setOn(true);
  }

  // `went` is how far the fingers are, also when the pages can't go that far
  function follow(px) {
    swipe.went += px;
    const dragged = isPastTheEnd(swipe.went) ? swipe.went / EDGE_DRAG : swipe.went;
    shift = Math.max(-PAGE_PX, Math.min(PAGE_PX, dragged)); // at most one page per swipe
    show();
  }

  function move(dx, dy, time) {
    if (swipe.from !== undefined) {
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
      } else if (Math.abs(swipe.y) >= CLAIM_PX) swipe = null; // up or down
    }
    if (swipe) swipe.time = time;
  }

  // `time` is when. Without one, the pages go back.
  function letGo(time) {
    const last = swipe;
    swipe = null;
    if (last?.from === undefined) return;
    const moved = last.went - last.from;
    const speed = time - last.time < STILL_MS ? last.speed : 0;
    const isFar = Math.abs(moved) > FAR_PX || (moved * speed > 0 && Math.abs(speed) > FLICK_PX);
    const way = Math.sign(moved);
    if (time !== undefined && isFar && !isPastTheEnd(way)) turnTo(nextTo(way), way);
    land();
  }

  function start({ x, y, time }) {
    letGo(); // if the last one never ended
    const isOver = element.contains(document.elementFromPoint(x, y));
    if (isOver && getPages().count > 1) swipe = { x: 0, y: 0, time };
  }

  function scroll(event) {
    const { phase, dx, dy, time } = event;
    if (phase === 'end') return letGo(time);
    if (phase === 'cancel') return letGo();
    // A mouse wheel has no fingers that are lifted, so it's let go once it stops
    if (phase === 'wheel') {
      const isGoingOn = still !== null;
      clearTimeout(still);
      still = setTimeout(() => {
        still = null;
        letGo(Infinity);
      }, STILL_MS);
      if (!isGoingOn) start(event);
    } else if (phase === 'start') start(event);
    if (!swipe) return;
    const scale = PAGE_PX / element.getBoundingClientRect().width;
    move(dx * scale, dy * scale, time);
  }

  return { slotOf, show, slideTo, scroll, stop };
}
