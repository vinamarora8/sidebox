// The settings of the sidebox itself, in a dialog in front of the page. The ones of a widget are in
// settings.js. Changing the layout is up to editor.js.

'use strict';

const preferences = document.getElementById('preferences');
const rotations = preferences.querySelectorAll('[name=rotation]');
const showsFps = preferences.querySelector('[name=show_fps]');

// Both about the Mac's side, in one box
const firmwareRow = preferences.querySelector('#firmware');
const updateFirmware = firmwareRow.querySelector('button');
const helperRow = preferences.querySelector('#helper');
const startHelper = helperRow.querySelector('button');
let canUpdate = false; // as of the last render, which can come before a click is done

const resetLayout = preferences.querySelector('#reset button');
const doneButton = preferences.querySelector('.done');

// `onRotation(degrees)` gets how far the picture should be turned. `onClose()` is also called after Esc.
function makePreferences({ onRotation, onShowFps, onStart, onUpdate, onReset, onClose }) {
  for (const input of rotations) input.addEventListener('change', () => onRotation(Number(input.value)));
  showsFps.addEventListener('change', () => onShowFps(showsFps.checked));
  for (const [button, run] of [[startHelper, onStart], [updateFirmware, onUpdate]]) {
    button.addEventListener('click', async () => {
      button.disabled = true;
      try {
        await run();
      } finally {
        button.disabled = button === updateFirmware && !canUpdate;
      }
    });
  }
  resetLayout.addEventListener('click', (event) => {
    if (event.detail > 1) return; // a double click on Start: its row is gone, so the second one lands here
    onReset();
    doneButton.focus(); // so that Enter closes the dialog
  });
  preferences.addEventListener('close', onClose);
}

// As long as in the release notes
function shortHash(hash) {
  const code = document.createElement('code');
  code.textContent = hash.slice(0, 12);
  return code;
}

// Without `available`, the board hasn't said which firmware it runs: e.g. while the helper restarts.
// Without `board`, it runs firmware from before the hashes.
function firmwareText(firmware, connected) {
  if (firmware.progress) return [firmware.progress];
  if (firmware.available === undefined) return [connected ? 'Unknown' : 'Not connected'];
  if (!firmware.available) return ['Up to date: ', shortHash(firmware.app)];
  const board = firmware.board ? shortHash(firmware.board) : 'older firmware';
  return ['Update available: ', board, ' → ', shortHash(firmware.app)];
}

function renderPreferences({ layout, canChange, canReset, helper, connected, firmware }) {
  for (const input of rotations) input.checked = Number(input.value) === (layout?.rotation ?? 0);
  showsFps.checked = layout?.show_fps ?? false;
  for (const input of [...rotations, showsFps]) input.disabled = !canChange;
  const cannotReset = !canChange || !canReset;
  if (cannotReset && document.activeElement === resetLayout) doneButton.focus(); // a disabled button loses it
  resetLayout.disabled = cannotReset;

  firmwareRow.hidden = !firmware;
  if (firmware) {
    canUpdate = Boolean(firmware.available && !firmware.progress);
    updateFirmware.disabled = !canUpdate;
    updateFirmware.hidden = !canUpdate && !firmware.progress;
    firmwareRow.querySelector('p').replaceChildren(...firmwareText(firmware, connected));
  }

  // A helper in a terminal can have the port even when the background one is stopped.
  const dev = helper.kind === 'dev';
  helperRow.hidden = Boolean(firmware?.progress) || (!dev && (helper.kind !== 'stopped' || connected));
  helperRow.parentElement.hidden = firmwareRow.hidden && helperRow.hidden;
  // A row that appears pushes it down, and Enter shouldn't reset while that's out of sight
  if (document.activeElement === resetLayout) resetLayout.scrollIntoView({ block: 'nearest' });
  if (helperRow.hidden) return;
  helperRow.querySelector('p').textContent = dev ? helper.checkout : 'Stopped until the next login.';
  startHelper.textContent = dev ? 'Use Sidebox’s helper' : 'Start';
}
