// The settings of the sidebox itself, in a dialog in front of the page. The ones of a widget are in
// settings.js. Changing the layout is up to editor.js.

'use strict';

const preferences = document.getElementById('preferences');
const rotations = preferences.querySelectorAll('[name=rotation]');
const showsFps = preferences.querySelector('[name=show_fps]');

// `onRotation(degrees)` gets how far the picture should be turned. `onClose()` is also called after Esc.
function makePreferences({ onRotation, onShowFps, onClose }) {
  for (const input of rotations) input.addEventListener('change', () => onRotation(Number(input.value)));
  showsFps.addEventListener('change', () => onShowFps(showsFps.checked));
  preferences.addEventListener('close', onClose);
}

function renderPreferences(layout, canChange) {
  for (const input of rotations) input.checked = Number(input.value) === (layout?.rotation ?? 0);
  showsFps.checked = layout?.show_fps ?? false;
  for (const input of [...rotations, showsFps]) input.disabled = !canChange;
}
