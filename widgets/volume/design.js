// Volume: the Mac's output volume, as three widgets: a rail to drag, a mute button, and one button that
// does both. Give them the same state, so a touch on one shows on the others.

'use strict';

const VOLUME_PX = 112;        // the volume button
const VOLUME_SLIDER_PX = 392; // the slider that it opens, three columns tall. A drag this long is 0-100
const VOLUME_DRAG_PX = 8;     // a finger that moved this far up or down is dragging
const VOLUME_HOLD_MS = 400;   // holding still this long opens the slider. A tap is shorter
const VOLUME_DONE_MS = 700;   // press and drag in one go: the slider closes this long after release
const VOLUME_IDLE_MS = 2500;  // otherwise it closes once it's left alone for this long

// `fixed`: the Mac's output has no volume control, so none can be touched. `open`: the volume button starts
// out as a slider, and stays one until it's touched
const sampleVolume = () => ({ level: 62, muted: false, fixed: false });

// An output without a volume control is always as loud as it gets
const shownVolume = (state) => (state.fixed ? { level: 100, muted: false } : state);

const allWith = (state) => [{ type: 'rail', state }, { type: 'mute', state }, { type: 'volume', state }];
function openAt(y, state) {
  const above = -panelTop(y, VOLUME_PX, VOLUME_SLIDER_PX);
  const below = VOLUME_SLIDER_PX - VOLUME_PX - above;
  return [{ type: 'volume', y, above, below, state: { ...sampleVolume(), open: true, ...state } }];
}
CATALOG.volume = {
  title: 'Volume',
  states: {
    '34% to 66%': allWith(sampleVolume()),
    '67% and up': allWith({ level: 80, muted: false }),
    'under 34%': allWith({ level: 20, muted: false }),
    '0%': allWith({ level: 0, muted: false }),
    muted: allWith({ ...sampleVolume(), muted: true }),
    'no volume control': allWith({ ...sampleVolume(), fixed: true }),
    open: openAt(584),
    'open, 14%': openAt(584, { level: 14 }),
    'open, muted': openAt(584, { muted: true }),
    'open in the middle': openAt(304, { level: 50 }),
    'open at the top': openAt(24),
  },
};

EDITOR.rail = { name: 'Volume rail', about: 'Drag to set volume' };
EDITOR.mute = { name: 'Mute', about: 'Turns the sound off' };
EDITOR.volume = { name: 'Volume button', about: 'Tap to mute, or drag' };

/* --- Speaker -------------------------------------------------------------------------------- */

// The board gets an image of each part, with the name in `data-board-image`
const SPEAKER = `
  <svg class="speaker" width="54" height="54" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path data-board-image="speaker_body" d="M3 9.5h3l4-3.5v12l-4-3.5h-3z" fill="currentColor"/>
    <path data-board-image="speaker_wave_1" class="wave wave-1" d="M13.2 9.8a4 4 0 0 1 0 4.5"/>
    <path data-board-image="speaker_wave_2" class="wave wave-2" d="M16.2 7.8a7.6 7.6 0 0 1 0 8.5"/>
    <path data-board-image="speaker_wave_3" class="wave wave-3" d="M19.2 5.7a11.2 11.2 0 0 1 0 12.5"/>
    <path data-board-image="speaker_cross" class="cross" d="M15.5 9.25l5.5 5.5M21 9.25l-5.5 5.5"/>
  </svg>`;

// From which level each of the waves is lit, the same as in the Mac's menu bar
const WAVES_FROM = [1, 34, 67];

function renderSpeakers(element, { level, muted }) {
  const heard = muted ? 0 : level;
  for (const speaker of element.querySelectorAll('.speaker')) {
    speaker.classList.toggle('silent', heard === 0);
    speaker.querySelectorAll('.wave').forEach((wave, i) => wave.classList.toggle('lit', heard >= WAVES_FROM[i]));
  }
}

/* --- Rail ----------------------------------------------------------------------------------- */

// The drag is relative: the level moves by how far the finger moved, wherever on the rail it
// landed. A stray touch therefore never jumps the volume, and a full sweep of the rail is 0-100.
WIDGETS.rail = (element, { state = sampleVolume(), send, changed }) => {
  element.innerHTML = `
    <button class="rail-zone" data-own-drags aria-label="Volume: drag up or down">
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
    const { level, muted } = shownVolume(state);
    zone.disabled = state.fixed;
    element.classList.toggle('muted', muted);
    element.classList.toggle('dragging', lastY !== null);
    fill.style.height = `${level}%`;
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
    const shown = shownVolume(state);
    button.disabled = state.fixed;
    button.classList.toggle('on', shown.muted);
    renderSpeakers(element, shown);
  };
};

/* --- Volume button -------------------------------------------------------------------------- */

// Volume and mute in one button, for a screen without the rail. A tap mutes. A drag up or down, or holding
// still, stretches the button into a slider: a panel over the other widgets. A tap on the slider mutes too.
//
// The drag is relative, like the rail's: the slider goes to where there's room, not to where the finger is.
WIDGETS.volume = (element, { state = sampleVolume(), y, send, changed }) => {
  element.innerHTML = `
    <button class="btn glass" aria-label="Volume: tap for silence, drag up or down">
      ${SPEAKER}
      <svg class="volume-ring" viewBox="0 0 112 112" aria-hidden="true">
        <circle cx="56" cy="56" r="53.5"/><circle class="volume-ring-level" cx="56" cy="56" r="53.5" pathLength="100"/>
      </svg>
    </button>
    <button class="volume-slider panel" aria-label="Volume slider">
      ${SPEAKER}<span class="volume-fill">${SPEAKER}</span>
    </button>`;
  const [button, slider] = element.querySelectorAll('button');
  const fill = element.querySelector('.volume-fill');
  const ring = element.querySelector('.volume-ring-level');
  const top = panelTop(y, VOLUME_PX, VOLUME_SLIDER_PX);
  element.style.setProperty('--above', `${-top}px`);

  let open = Boolean(state.open);
  let box = null;     // of what the finger is on, while it's down
  let landedY = null; // where it landed
  let lastY = null;   // set once it's a drag
  let isShort = true; // it's not down for long enough yet to hold
  let opens = null, closes = null; // timers
  let stopCatching = () => {};

  function show(isOpen) {
    open = isOpen;
    stopCatching();
    stopCatching = open ? catchTouchesAround(slider, () => show(false)) : () => {};
    clearTimeout(closes);
    render();
  }

  function press(event) {
    const pressed = event.currentTarget;
    pressed.setPointerCapture(event.pointerId);
    pressed.classList.add('pressed');
    box = pressed.getBoundingClientRect();
    landedY = event.clientY;
    isShort = true;
    clearTimeout(closes);
    opens = setTimeout(() => {
      isShort = false;
      if (!open && button.classList.contains('pressed')) show(true); // unless it slid off
    }, VOLUME_HOLD_MS);
  }

  function move(event) {
    if (box === null) return;
    const scale = button.offsetWidth / element.getBoundingClientRect().width; // from px on the page
    const moved = (event.clientY - landedY) * scale;
    if (lastY === null && Math.abs(moved) >= VOLUME_DRAG_PX) {
      lastY = landedY + (Math.sign(moved) * VOLUME_DRAG_PX) / scale; // the level doesn't start with a jump
      clearTimeout(opens);
      if (!open) show(true);
    }
    if (open) event.stopPropagation(); // from here on it can't turn the page anymore
    if (lastY !== null) drag(event, scale);
    else event.currentTarget.classList.toggle('pressed', fingerOn(box, event));
  }

  function drag(event, scale) {
    const before = Math.round(state.level);
    const moved = (((lastY - event.clientY) * scale) / VOLUME_SLIDER_PX) * 100;
    state.level = Math.max(0, Math.min(100, state.level + moved));
    lastY = event.clientY;
    if (Math.round(state.level) !== before) {
      state.muted = false; // moving the level unmutes, like the Mac's volume keys
      send('volume.set', { level: Math.round(state.level) });
    }
    changed();
  }

  function release(event) {
    if (box === null) return;
    clearTimeout(opens);
    if (event.type === 'pointerup' && lastY === null && isShort && fingerOn(box, event)) {
      state.muted = !state.muted;
      send('volume.mute', { muted: state.muted });
    }
    const inOneGo = event.currentTarget === button && lastY !== null;
    if (open) closes = setTimeout(() => show(false), inOneGo && !ranOut() ? VOLUME_DONE_MS : VOLUME_IDLE_MS);
    event.currentTarget.classList.remove('pressed');
    box = lastY = null;
    changed();
  }

  // The finger went past the end of the slider, and the level still isn't where it wanted. In the bottom row
  // it gets to the edge of the screen after ~20%. The slider then stays for longer, to grab it again.
  function ranOut() {
    const { top: from, bottom: to } = slider.getBoundingClientRect();
    return (lastY < from || lastY > to) && state.level > 0 && state.level < 100;
  }

  for (const touched of [button, slider]) {
    touched.addEventListener('pointerdown', press);
    touched.addEventListener('pointermove', move);
    touched.addEventListener('pointerup', release);
    touched.addEventListener('pointercancel', release);
  }

  function render() {
    const { level, muted } = shownVolume(state);
    button.disabled = state.fixed;
    button.classList.toggle('on', muted);
    element.classList.toggle('open', open);
    element.classList.toggle('muted', muted);
    element.classList.toggle('dragging', lastY !== null);
    ring.style.strokeDasharray = `${level} 100`;
    fill.style.height = `${level}%`;
    renderSpeakers(element, { level, muted });
  }
  return render;
};
