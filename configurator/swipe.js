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
  let others = [];    // pages that were open before, on the way to the open one: { page, offset } from there
  let swipe = null;   // { x, y, time }, and once it's sideways: { from, speed }
  let still = null;   // timers
  let landing = null;

  function show() {
    strip.style.transform = `translateX(${-(getPages().page * PAGE_PX + shift)}px)`;
  }

  // The page on one side of the open one. After a click it can be another one than usual, so that it's always the same
  // motion, and not all the pages in between. Swiping back then goes there too, since that's what you see.
  function nextTo(way) {
    return others.find(({ offset }) => offset === way)?.page ?? getPages().page + way;
  }

  // Counted in pages. Null if it's not needed.
  function slotOf(number) {
    const { page } = getPages();
    if (number === page) return page;
    if (!on) return null;
    const seen = others.find((other) => other.page === number);
    const offset = seen?.offset ?? [-1, 1].find((way) => nextTo(way) === number);
    return offset === undefined ? null : page + offset;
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
    others = [];
    setOn(false);
  }

  // What's still scrolling after this belongs to the same swipe, so it's ignored
  function stop() {
    swipe = null;
    settle();
  }

  // What's in view stays where it is, and so does what comes by until it lands
  function turnTo(number, way) {
    shift -= way * PAGE_PX;
    const first = Math.min(0, Math.floor(shift / PAGE_PX)), last = Math.max(0, Math.ceil(shift / PAGE_PX));
    others = [...others, { page: getPages().page, offset: 0 }]
      .map(({ page, offset }) => ({ page, offset: offset - way }))
      .filter(({ page, offset }) => page !== number && offset >= first && offset <= last);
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
    Object.assign(swipe, { from: seen, speed: 0 });
    setOn(true);
  }

  // How far the fingers went, without the first bit that didn't move the pages yet. So it's 0 once they're back.
  const wentFar = ({ x }) => Math.sign(x) * Math.max(0, Math.abs(x) - CLAIM_PX);

  function follow() {
    const { from } = swipe;
    const went = (isPastTheEnd(from) ? from * EDGE_DRAG : from) + wentFar(swipe);
    const dragged = isPastTheEnd(went) ? went / EDGE_DRAG : went;
    // At most one page per swipe. After a few quick ones, it can start from further away
    shift = Math.max(Math.min(-PAGE_PX, from), Math.min(Math.max(PAGE_PX, from), dragged));
    show();
  }

  function move(dx, dy, time) {
    swipe.x += dx;
    swipe.y += dy;
    if (swipe.from === undefined) {
      const far = Math.abs(swipe.x);
      if (far >= CLAIM_PX && far > Math.abs(swipe.y)) startSwipe();
      else if (Math.abs(swipe.y) >= CLAIM_PX) swipe = null; // up or down
    } else {
      const seconds = Math.max(1, time - swipe.time) / 1000;
      swipe.speed = (swipe.speed + dx / seconds) / 2;
    }
    if (!swipe) return;
    swipe.time = time;
    if (swipe.from !== undefined) follow();
  }

  // `time` is when. Without one, the pages go back.
  function letGo(time) {
    const last = swipe;
    swipe = null;
    if (last?.from === undefined) return;
    const moved = wentFar(last);
    const speed = time - last.time < STILL_MS ? last.speed : 0;
    const isFar = Math.abs(moved) > FAR_PX || (moved * speed > 0 && Math.abs(speed) > FLICK_PX);
    const way = Math.sign(moved);
    if (time !== undefined && isFar && !isPastTheEnd(way)) turnTo(nextTo(way), way);
    land();
  }

  function start({ x, y, time }) {
    clearTimeout(still);
    still = null;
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
      if (still === null) start(event);
      clearTimeout(still);
      still = setTimeout(() => {
        still = null;
        letGo(Infinity);
      }, STILL_MS);
    } else if (phase === 'start') start(event);
    if (!swipe) return;
    const scale = PAGE_PX / element.getBoundingClientRect().width;
    move(dx * scale, dy * scale, time);
  }

  return { slotOf, show, slideTo, scroll, stop };
}
