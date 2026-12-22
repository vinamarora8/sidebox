// The color picker in Settings and the background on the editor's screen.

'use strict';

const backdrop = document.getElementById('backdrop');
const backgroundScreen = backdrop.parentElement;
const defaultColor = getComputedStyle(backgroundScreen).getPropertyValue('--default-background').trim();
const colorWell = document.getElementById('color');
let pickedColor = null; // preview while the color picker is open

// A different layout arrived from disk. Closing the dialog mustn't save the old preview over it.
function cancelColorPreview() {
  pickedColor = null;
}

function makeBackground(onColor) {
  // Preview the whole drag, then save it as one undo step.
  colorWell.addEventListener('input', () => {
    pickedColor = colorWell.value;
    backgroundScreen.style.setProperty('--screen-color', pickedColor);
  });
  function saveColor() {
    if (pickedColor === null) return;
    const color = pickedColor;
    pickedColor = null;
    onColor(color);
  }
  colorWell.addEventListener('change', saveColor);
  preferences.addEventListener('close', saveColor);
}

function renderBackground(color, art, canChange) {
  colorWell.disabled = !canChange;
  colorWell.value = pickedColor ?? color ?? defaultColor;
  backgroundScreen.style.setProperty('--screen-color', colorWell.value);
  backdrop.style.backgroundImage = art;
  backgroundScreen.classList.toggle('without-art', !art);
}
