// sidebox design: pages of widgets. Swiping sideways goes to the next or previous one, and dots show which
// one it is. What they look like and how they land is in theme.css.

'use strict';

const PAGE_PX = 720;  // from one page to the next
const CLAIM_PX = 16;  // a finger that moved this far sideways is swiping, not pressing something
const FAR_PX = 200;   // letting go after this much goes to the next page...
const FLICK_PX = 250; // ...and so does less, if the finger was still this fast (px per second)
const EDGE_DRAG = 3;  // past the first or last page, it only moves a third as far as the finger

// Fill in a .dots. There are none for a single page.
function showDots(dots, count, page) {
  dots.innerHTML = count > 1 ? '<i></i>'.repeat(count) : '';
  dots.children[page]?.classList.add('on');
}

// `pages` are elements as big as the screen, from left to right. Returns the one to put into the page.
//
// A swipe can start on anything, e.g. on a button. That one then gets a `pointercancel`, so it isn't pressed.
// Only what's dragged itself keeps its swipes, like a rail or a seek bar: it has `data-own-drags`. Something
// disabled doesn't, but it needs `pointer-events: none` for that.
function createPages(pages) {
  const element = document.createElement('div');
  element.className = 'pages';
  element.innerHTML = '<div class="strip"></div><div class="dots"></div>';
  const [strip, dots] = element.children;
  strip.append(...pages);

  const last = pages.length - 1;
  const clamp = (value, from, to) => Math.max(from, Math.min(to, value));
  let page = 0;
  let shift = 0;     // how far the pages are to the left, in px
  let finger = null; // { id, x, y, target }, and once it's swiping: { caught, grip, lastX, lastTime, speed }

  // The dots are ahead of the pages while those land
  function show() {
    strip.style.transform = `translateX(${-shift}px)`;
    showDots(dots, pages.length, clamp(Math.round(shift / PAGE_PX), 0, last));
  }

  // Past the first or last page, `shift` is only a part of how far the finger went
  const inside = (px) => clamp(px, 0, last * PAGE_PX);
  const withDrag = (went) => inside(went) + (went - inside(went)) / EDGE_DRAG;
  const withoutDrag = (shifted) => inside(shifted) + (shifted - inside(shifted)) * EDGE_DRAG;

  // Where the pages are right now, also in the middle of landing
  const seenShift = () => -new DOMMatrix(getComputedStyle(strip).transform).e;

  function startSwipe(event) {
    finger.target.dispatchEvent(new PointerEvent('pointercancel', { pointerId: finger.id, bubbles: true }));
    shift = seenShift(); // the last swipe may not have landed
    strip.classList.remove('landing');
    const { clientX: x, timeStamp: time } = event;
    // `grip` is what it holds, in px from the first page's left edge
    Object.assign(finger, { swiping: true, caught: shift, grip: withoutDrag(shift) + x, lastX: x, lastTime: time, speed: 0 });
    strip.setPointerCapture(finger.id);
  }

  strip.addEventListener('pointerdown', (event) => {
    if (finger || event.button !== 0 || event.target.closest('[data-own-drags]')) return;
    finger = { id: event.pointerId, x: event.clientX, y: event.clientY, target: event.target };
  });

  strip.addEventListener('pointermove', (event) => {
    if (event.pointerId !== finger?.id) return;
    if (!finger.swiping) {
      const dx = Math.abs(event.clientX - finger.x), dy = Math.abs(event.clientY - finger.y);
      if (dx >= CLAIM_PX && dx > dy) startSwipe(event);
      else if (dy >= CLAIM_PX) finger = null; // up or down
      return;
    }
    const moved = event.clientX - finger.lastX;
    const seconds = Math.max(1, event.timeStamp - finger.lastTime) / 1000;
    finger.speed = (finger.speed + moved / seconds) / 2;
    finger.lastX = event.clientX;
    finger.lastTime = event.timeStamp;
    // At most one page per swipe
    shift = clamp(withDrag(finger.grip - event.clientX), (page - 1) * PAGE_PX, (page + 1) * PAGE_PX);
    show();
  });

  function letGo(event) {
    if (event.pointerId !== finger?.id || !event.isTrusted) return; // or it's the one from startSwipe()
    const { swiping, speed, caught } = finger;
    finger = null;
    if (!swiping) return;
    const moved = shift - caught;
    if (moved > FAR_PX || (moved > 0 && speed < -FLICK_PX)) page = Math.min(page + 1, last);
    else if (moved < -FAR_PX || (moved < 0 && speed > FLICK_PX)) page = Math.max(page - 1, 0);
    shift = page * PAGE_PX;
    strip.classList.add('landing');
    show();
  }
  strip.addEventListener('pointerup', letGo);
  strip.addEventListener('pointercancel', letGo);

  show();
  return element;
}
