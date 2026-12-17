// Macros: buttons that each do one thing on the Mac. Every button is a widget of its own: its `id`
// says which one.

'use strict';

// `name` and `about` are for the editor, which has the macros in this order too. `toggle`: stays on until
// tapped again. Icons are Font Awesome 5 solid, 46px tall.
const MACROS = {
  mic: { name: 'Mute mic', about: 'Turns the mic off', label: 'Mute the microphone', toggle: true,
    icon: '<svg width="57.5" height="46" viewBox="0 0 640 512" fill="currentColor" aria-hidden="true"><path d="M633.82 458.1l-157.8-121.96C488.61 312.13 496 285.01 496 256v-48c0-8.84-7.16-16-16-16h-16c-8.84 0-16 7.16-16 16v48c0 17.92-3.96 34.8-10.72 50.2l-26.55-20.52c3.1-9.4 5.28-19.22 5.28-29.67V96c0-53.02-42.98-96-96-96s-96 42.98-96 96v45.36L45.47 3.37C38.49-2.05 28.43-.8 23.01 6.18L3.37 31.45C-2.05 38.42-.8 48.47 6.18 53.9l588.36 454.73c6.98 5.43 17.03 4.17 22.46-2.81l19.64-25.27c5.41-6.97 4.16-17.02-2.82-22.45zM400 464h-56v-33.77c11.66-1.6 22.85-4.54 33.67-8.31l-50.11-38.73c-6.71.4-13.41.87-20.35.2-55.85-5.45-98.74-48.63-111.18-101.85L144 241.31v6.85c0 89.64 63.97 169.55 152 181.69V464h-56c-8.84 0-16 7.16-16 16v16c0 8.84 7.16 16 16 16h160c8.84 0 16-7.16 16-16v-16c0-8.84-7.16-16-16-16z"/></svg>' },
  awake: { name: 'Keep awake', about: 'Prevents sleep', label: 'Keep the Mac awake', toggle: true,
    icon: '<svg width="57.5" height="46" viewBox="0 0 640 512" fill="currentColor" aria-hidden="true"><path d="M192 384Q152 384 124 356Q96 328 96 288V56Q96 46 103 39Q110 32 120 32H512Q565 32 602.5 69.5Q640 107 640 160Q640 213 602.5 250.5Q565 288 512 288H480Q480 328 452 356Q424 384 384 384ZM512 96H480V224H512Q538 224 557 205Q576 186 576 160Q576 134 557 115Q538 96 512 96ZM560 480H48Q15 480 3 448Q-6 424 7 417Q9 416 12 416H596Q611 416 607 439Q602 468 576 477Q568 480 560 480Z"/></svg>' },
  screenshot: { name: 'Screenshot', about: 'Like Cmd-Shift-5', label: 'Take a screenshot',
    icon: '<svg width="46" height="46" viewBox="0 0 512 512" fill="currentColor" aria-hidden="true"><path d="M488 352h-40V96c0-17.67-14.33-32-32-32H192v96h160v328c0 13.25 10.75 24 24 24h48c13.25 0 24-10.75 24-24v-40h40c13.25 0 24-10.75 24-24v-48c0-13.26-10.75-24-24-24zM160 24c0-13.26-10.75-24-24-24H88C74.75 0 64 10.74 64 24v40H24C10.75 64 0 74.74 0 88v48c0 13.25 10.75 24 24 24h40v256c0 17.67 14.33 32 32 32h224v-96H160V24z"/></svg>' },
  lock: { name: 'Lock', about: 'Locks the Mac', label: 'Lock the Mac',
    icon: '<svg width="40.25" height="46" viewBox="0 0 448 512" fill="currentColor" aria-hidden="true"><path d="M400 224h-24v-72C376 68.2 307.8 0 224 0S72 68.2 72 152v72H48c-26.5 0-48 21.5-48 48v192c0 26.5 21.5 48 48 48h352c26.5 0 48-21.5 48-48V272c0-26.5-21.5-48-48-48zm-104 0H152v-72c0-39.7 32.3-72 72-72s72 32.3 72 72v72z"/></svg>' },
};

CATALOG.macro = { title: 'Macros', states: {} };
for (const [id, { toggle }] of Object.entries(MACROS)) {
  CATALOG.macro.states[id] = [{ type: 'macro', id }];
  if (toggle) CATALOG.macro.states[`${id}, on`] = [{ type: 'macro', id, state: { on: true } }];
}

EDITOR.macro = { each: MACROS };

WIDGETS.macro = (element, { id, state = { on: false }, send, changed }) => {
  const { label, toggle, icon } = MACROS[id];
  element.innerHTML = `<button class="btn glass" aria-label="${label}">${icon}</button>`;
  const button = element.querySelector('.btn');

  // What each one does is up to the Mac. One with an on and an off flips at once, like play/pause.
  onTap(button, () => {
    if (toggle) state.on = !state.on;
    send('macro.run', toggle ? { id, on: state.on } : { id });
    changed();
  });

  return function render() {
    button.classList.toggle('on', state.on);
  };
};
