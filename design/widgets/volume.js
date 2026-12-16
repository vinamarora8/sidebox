// Volume: the Mac's output volume, as three widgets: a rail to drag, a mute button, and one button that
// does both. Give them the same state, so a touch on one shows on the others.

'use strict';

const VOLUME_PX = 112;         // the volume button
const VOLUME_SLIDER_PX = 392;  // the slider that it opens: three columns. A drag this long is 0-100
const VOLUME_DRAG_PX = 8;      // a finger that moved this far up or down is dragging
const VOLUME_HOLD_MS = 350;    // holding still this long opens the slider
const VOLUME_DONE_MS = 700;    // press and drag in one go: the slider closes this long after release
const VOLUME_IDLE_MS = 2500;   // otherwise it closes once it's left alone for this long

const sampleVolume = () => ({ level: 62, muted: false });

const allWith = (state) => [{ type: 'rail', state }, { type: 'mute', state }, { type: 'volume', state }];
const sticksOut = VOLUME_SLIDER_PX - VOLUME_PX;
const openWith = (state) => [{ type: 'volume', state: { ...state, open: true }, above: sticksOut }];
const openDownWith = (state) => [{ type: 'volume', state: { ...state, open: true }, y: 24, below: sticksOut }];
CATALOG.volume = {
  title: 'Volume',
  states: {
    '50% and up': allWith(sampleVolume()),
    'under 50%': allWith({ level: 30, muted: false }),
    '0%': allWith({ level: 0, muted: false }),
    muted: allWith({ ...sampleVolume(), muted: true }),
    open: openWith(sampleVolume()),
    'open, 8%': openWith({ level: 8, muted: false }),
    'open, muted': openWith({ ...sampleVolume(), muted: true }),
    'open down': openDownWith(sampleVolume()),
    'open down, 95%': openDownWith({ level: 95, muted: false }),
  },
};

/* --- Speaker -------------------------------------------------------------------------------- */

const SPEAKER = `
<svg class="speaker" width="54" height="54" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
  <path d="M3.5 9.5h3l4-3.5v12l-4-3.5h-3z" fill="currentColor"/>
  <path class="wave wave-1" d="M14.5 9.5a3.5 3.5 0 0 1 0 5"/>
  <path class="wave wave-2" d="M17 7a7 7 0 0 1 0 10"/>
  <path class="wave wave-x" d="M15 9.5l5 5M20 9.5l-5 5"/>
</svg>`;

// It shows what's heard: one wave above 0, two from 50 up, a cross when silent
function renderSpeaker(element, { level, muted }) {
  const heard = muted ? 0 : level;
  const { classList } = element.querySelector('.speaker');
  classList.toggle('silent', heard === 0);
  classList.toggle('loud', heard >= 50);
}

/* --- Rail ----------------------------------------------------------------------------------- */

// The drag is relative: the level moves by how far the finger moved, wherever on the rail it
// landed. A stray touch therefore never jumps the volume, and a full sweep of the rail is 0-100.
WIDGETS.rail = (element, { state = sampleVolume(), send, changed }) => {
  element.innerHTML = `
    <button class="rail-zone" aria-label="Volume: drag up or down">
      <span class="rail-bar"><span class="rail-fill"></span></span>
    </button>`;
  const zone = element.querySelector('.rail-zone');
  const bar = element.querySelector('.rail-bar');
  const fill = element.querySelector('.rail-fill');
  let lastY = null; // set while the finger is down

  zone.addEventListener('pointerdown', (event) => {
    lastY = event.clientY;
    zone.setPointerCapture(event.pointerId);
    render();
  });
  zone.addEventListener('pointermove', (event) => {
    if (lastY === null || event.clientY === lastY) return;
    const railHeight = bar.getBoundingClientRect().height; // on-page size, so scaling is fine
    const before = Math.round(state.level);
    const moved = ((lastY - event.clientY) / railHeight) * 100;
    state.level = Math.max(0, Math.min(100, state.level + moved));
    lastY = event.clientY;
    if (Math.round(state.level) !== before) {
      state.muted = false; // moving the level unmutes, like the Mac's volume keys
      send('volume.set', { level: Math.round(state.level) });
    }
    changed();
  });
  const release = () => {
    lastY = null;
    render();
  };
  zone.addEventListener('pointerup', release);
  zone.addEventListener('pointercancel', release);

  function render() {
    element.classList.toggle('muted', state.muted);
    element.classList.toggle('dragging', lastY !== null);
    fill.style.height = `${state.level}%`;
  }
  return render;
};

/* --- Mute ----------------------------------------------------------------------------------- */

WIDGETS.mute = (element, { state = sampleVolume(), send, changed }) => {
  element.innerHTML = `<button class="btn glass" aria-label="Mute">${SPEAKER}</button>`;
  const button = element.querySelector('.btn');

  onTap(button, () => {
    state.muted = !state.muted;
    send('volume.mute', { muted: state.muted });
    changed();
  });

  return function render() {
    button.classList.toggle('on', state.muted);
    renderSpeaker(element, state);
  };
};

/* --- Volume button -------------------------------------------------------------------------- */

// Volume and mute in one button, for a screen without the rail. A tap mutes. A drag up or down, or
// holding still, stretches the button into a slider, over the other widgets. A tap on the open slider
// mutes too. `state.open` is whether it's open.
//
// The drag is relative, like the rail's. And up is always louder, also when the slider opens downwards.
WIDGETS.volume = (element, { state = sampleVolume(), y = 584, screen, send, changed }) => {
  element.innerHTML = `
    <button class="volume-slider" aria-label="Mute, or drag up or down to change the volume">
      <span class="volume-fill"></span>${SPEAKER}
    </button>`;
  const button = element.querySelector('.volume-slider');
  const fill = element.querySelector('.volume-fill');
  // Upwards, unless there's no room for that
  const opensDown = y + VOLUME_PX - VOLUME_SLIDER_PX < SCREEN_MARGIN_PX;
  const iconAt = opensDown ? VOLUME_SLIDER_PX - VOLUME_PX / 2 : VOLUME_PX / 2; // its middle, from the bottom

  let box = null;        // set while the finger is down
  let startY = null;     // where it landed
  let lastY = null;      // set once it is a drag
  let wasOpen = false;   // when the finger landed
  let opensOnHold = null;
  let closes = null;

  // Where the finger is on the screen, in board pixels. It can't go further than the edge, so a drag
  // ends there in here too.
  function fingerY(event) {
    const { top, height } = element.getBoundingClientRect();
    return Math.max(0, Math.min(SCREEN_PX, y + ((event.clientY - top) / height) * VOLUME_PX));
  }

  function close() {
    clearTimeout(closes);
    state.open = false;
    changed();
  }

  function drag(event) {
    const before = Math.round(state.level);
    const moved = ((lastY - fingerY(event)) / VOLUME_SLIDER_PX) * 100;
    state.level = Math.max(0, Math.min(100, state.level + moved));
    lastY = fingerY(event);
    if (Math.round(state.level) !== before) {
      state.muted = false; // moving the level unmutes, like the Mac's volume keys
      send('volume.set', { level: Math.round(state.level) });
    }
  }

  button.addEventListener('pointerdown', (event) => {
    clearTimeout(closes);
    wasOpen = Boolean(state.open);
    box = button.getBoundingClientRect();
    startY = fingerY(event);
    button.setPointerCapture(event.pointerId);
    button.classList.add('pressed');
    opensOnHold = setTimeout(() => {
      if (!button.classList.contains('pressed')) return;
      state.open = true;
      changed();
    }, VOLUME_HOLD_MS);
  });

  button.addEventListener('pointermove', (event) => {
    if (box === null) return;
    const moved = fingerY(event) - startY;
    if (lastY === null && Math.abs(moved) >= VOLUME_DRAG_PX) {
      clearTimeout(opensOnHold);
      lastY = startY + Math.sign(moved) * VOLUME_DRAG_PX; // from here on, so it doesn't start with a jump
      state.open = true;
    }
    if (lastY === null) button.classList.toggle('pressed', fingerOn(box, event));
    else drag(event);
    changed();
  });

  function release(event) {
    if (box === null) return;
    clearTimeout(opensOnHold);
    const dragged = lastY !== null;
    const openedNow = state.open && !wasOpen;
    if (event.type === 'pointerup' && !dragged && !openedNow && fingerOn(box, event)) {
      state.muted = !state.muted;
      send('volume.mute', { muted: state.muted });
    }
    if (state.open) closes = setTimeout(close, dragged && openedNow && !ranOut() ? VOLUME_DONE_MS : VOLUME_IDLE_MS);
    button.classList.remove('pressed');
    box = lastY = null;
    changed();
  }
  button.addEventListener('pointerup', release);
  button.addEventListener('pointercancel', release);

  // The drag got to the edge of the screen before the level was where it can't go further. The slider
  // then stays, to grab it again: from the bottom row there are only ~20% below the finger.
  function ranOut() {
    const atEdge = lastY < SCREEN_MARGIN_PX || lastY > SCREEN_PX - SCREEN_MARGIN_PX;
    return atEdge && state.level > 0 && state.level < 100;
  }

  // While the slider is open, a touch anywhere else closes it and does nothing more
  screen?.addEventListener('pointerdown', (event) => {
    if (!state.open || button.contains(event.target)) return;
    close();
    event.stopPropagation();
  }, true);

  return function render() {
    const { level, muted, open = false } = state;
    element.classList.toggle('down', opensDown);
    element.classList.toggle('open', open);
    element.classList.toggle('muted', muted);
    element.classList.toggle('dragging', lastY !== null);
    element.classList.toggle('icon-covered', (level / 100) * VOLUME_SLIDER_PX >= iconAt);
    button.style.setProperty('--level', level);
    fill.style.height = `${level}%`;
    renderSpeaker(element, state);
  };
};
