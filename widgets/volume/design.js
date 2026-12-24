// Volume: the Mac's output volume, as two widgets: a rail to drag, and a mute button. Give them
// the same state, so a touch on one shows on the other.

'use strict';

// `fixed`: the Mac's output has no volume control, so both can't be touched
const sampleVolume = () => ({ level: 62, muted: false, fixed: false });

// An output without a volume control is always as loud as it gets
const shownVolume = (state) => (state.fixed ? { level: 100, muted: false } : state);

const bothWith = (state) => [{ type: 'rail', state }, { type: 'mute', state }];
CATALOG.volume = {
  title: 'Volume',
  states: {
    '34% to 66%': bothWith(sampleVolume()),
    '67% and up': bothWith({ level: 80, muted: false }),
    'under 34%': bothWith({ level: 20, muted: false }),
    '0%': bothWith({ level: 0, muted: false }),
    muted: bothWith({ ...sampleVolume(), muted: true }),
    'no volume control': bothWith({ ...sampleVolume(), fixed: true }),
  },
};

EDITOR.rail = { name: 'Volume rail', about: 'Drag to set volume' };
EDITOR.mute = { name: 'Mute', about: 'Turns the sound off' };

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

// From which level each of the speaker's waves is lit, the same as in the Mac's menu bar
const WAVES_FROM = [1, 34, 67];

// The board gets an image of each part of the speaker, with the name in `data-board-image`
WIDGETS.mute = (element, { state = sampleVolume(), send, changed }) => {
  element.innerHTML = `
    <button class="btn glass" aria-label="Mute">
      <svg width="54" height="54" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path data-board-image="speaker_body" d="M3 9.5h3l4-3.5v12l-4-3.5h-3z" fill="currentColor"/>
        <path data-board-image="speaker_wave_1" class="wave wave-1" d="M13.2 9.8a4 4 0 0 1 0 4.5"/>
        <path data-board-image="speaker_wave_2" class="wave wave-2" d="M16.2 7.8a7.6 7.6 0 0 1 0 8.5"/>
        <path data-board-image="speaker_wave_3" class="wave wave-3" d="M19.2 5.7a11.2 11.2 0 0 1 0 12.5"/>
        <path data-board-image="speaker_cross" class="cross" d="M15.5 9.25l5.5 5.5M21 9.25l-5.5 5.5"/>
      </svg>
    </button>`;
  const button = element.querySelector('.btn');
  const waves = element.querySelectorAll('.wave');

  onTap(button, () => {
    state.muted = !state.muted;
    send('volume.mute', { muted: state.muted });
    changed();
  });

  return function render() {
    const { level, muted } = shownVolume(state);
    const heard = muted ? 0 : level;
    button.disabled = state.fixed;
    button.classList.toggle('on', muted);
    element.classList.toggle('silent', heard === 0);
    waves.forEach((wave, i) => wave.classList.toggle('lit', heard >= WAVES_FROM[i]));
  };
};
