// The settings of the sidebox itself, in a dialog in front of the page. The ones of a widget are in
// settings.js. Changing the layout is up to editor.js.

'use strict';

const preferences = document.getElementById('preferences');
const rotations = preferences.querySelectorAll('[name=rotation]');
const showsFps = preferences.querySelector('[name=show_fps]');

const helperRow = preferences.querySelector('#helper');
const startHelper = helperRow.querySelector('button');

// `onRotation(degrees)` gets how far the picture should be turned. `onClose()` is also called after Esc.
function makePreferences({ onRotation, onShowFps, onStart, onClose }) {
  for (const input of rotations) input.addEventListener('change', () => onRotation(Number(input.value)));
  showsFps.addEventListener('change', () => onShowFps(showsFps.checked));
  startHelper.addEventListener('click', async () => {
    startHelper.disabled = true;
    try {
      await onStart();
    } finally {
      startHelper.disabled = false;
    }
  });
  preferences.addEventListener('close', onClose);
}

function renderPreferences(layout, canChange, helper, connected) {
  for (const input of rotations) input.checked = Number(input.value) === (layout?.rotation ?? 0);
  showsFps.checked = layout?.show_fps ?? false;
  for (const input of [...rotations, showsFps]) input.disabled = !canChange;

  // A helper in a terminal can have the port even when the background one is stopped.
  const dev = helper.kind === 'dev';
  helperRow.hidden = !dev && (helper.kind !== 'stopped' || connected);
  if (helperRow.hidden) return;
  helperRow.querySelector('p').textContent = dev ? helper.checkout : 'It’s stopped, so the sidebox isn’t updated.';
  startHelper.textContent = dev ? 'Use Sidebox’s helper' : 'Start';
}
