// The settings of the sidebox itself, in a dialog in front of the page. The ones of a widget are in
// settings.js. Changing the layout is up to editor.js.

'use strict';

const preferences = document.getElementById('preferences');
const showsFps = preferences.querySelector('[name=show_fps]');

// `onRotate(degrees)` turns the picture by that much more. `onClose()` is also called after Esc.
function makePreferences({ onRotate, onShowFps, onClose }) {
  for (const button of preferences.querySelectorAll('[data-degrees]')) {
    button.addEventListener('click', () => onRotate(Number(button.dataset.degrees)));
  }
  showsFps.addEventListener('change', () => onShowFps(showsFps.checked));
  preferences.addEventListener('close', onClose);
}

function renderPreferences(layout, canChange) {
  const rotation = `${layout?.rotation ?? 0}°`;
  const shown = preferences.querySelector('output');
  if (shown.value !== rotation) shown.value = rotation; // or screen readers would read it every time
  showsFps.checked = layout?.show_fps ?? false;
  for (const control of preferences.querySelectorAll('input, [data-degrees]')) control.disabled = !canChange;
}
