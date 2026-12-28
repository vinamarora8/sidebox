// Focus timer: a button that starts a countdown. It shows the minutes that are left, with a ring that
// runs down. When the time is up, the Mac plays a sound and the button is on until it's tapped.

'use strict';

CATALOG.timer = {
  title: 'Focus timer',
  states: {
    idle: [{ type: 'timer' }],
    started: [{ type: 'timer', state: { minutes: 25, percent: 100 } }],
    running: [{ type: 'timer', state: { minutes: 10, percent: 40 } }],
    'time is up': [{ type: 'timer', state: { minutes: 0, percent: 0 } }],
  },
};

EDITOR.timer = {
  name: 'Focus timer', about: 'Counts down',
  settings: [{
    rows: [{ kind: 'menu', name: 'minutes', label: 'Length', unset: '25 minutes' }], // the others are in provider.py
  }],
};

// Font Awesome 5 solid, 46px tall
const TIMER_ICON = '<svg class="timer-icon" width="34.5" height="46" viewBox="0 0 384 512" fill="currentColor" aria-hidden="true"><path d="M360 0Q370 0 377 7Q384 14 384 24V40Q384 50 377 57Q370 64 360 64Q360 131 326 184Q292 238 239 256Q292 274 326 328Q360 381 360 448Q370 448 377 455Q384 462 384 472V488Q384 498 377 505Q370 512 360 512H24Q14 512 7 505Q0 498 0 488V472Q0 462 7 455Q14 448 24 448Q24 381 58 328Q92 274 145 256Q110 244 82 216Q55 188 40 148Q24 109 24 64Q14 64 7 57Q0 50 0 40V24Q0 14 7 7Q14 0 24 0ZM285 384Q272 348 247 326Q222 304 192 304Q162 304 137 326Q112 348 99 384ZM285 128Q296 98 296 64H88Q88 98 99 128Z"/></svg>';

// `minutes` is null while it's idle, and 0 when the time is up
WIDGETS.timer = (element, { state = { minutes: null, percent: null }, send, changed }) => {
  element.innerHTML = `
    <button class="btn glass" aria-label="Focus timer">
      ${TIMER_ICON}<span class="timer-minutes"></span>
      <svg class="timer-ring" viewBox="0 0 112 112" aria-hidden="true">
        <circle cx="56" cy="56" r="53"/><circle class="timer-left" cx="56" cy="56" r="53" pathLength="100"/>
      </svg>
    </button>`;
  const button = element.querySelector('.btn');

  // The Mac decides what a tap does, since only it knows how long the timer runs. Here it's always 25.
  onTap(button, () => {
    Object.assign(state, state.minutes === null ? { minutes: 25, percent: 100 } : { minutes: null, percent: null });
    send('timer.toggle');
    changed();
  });

  return function render() {
    element.classList.toggle('running', state.minutes > 0);
    button.classList.toggle('on', state.minutes === 0);
    element.querySelector('.timer-minutes').textContent = state.minutes;
    element.querySelector('.timer-left').style.strokeDasharray = `${state.percent} 100`;
  };
};
