// What's behind the widgets: its settings, in the dialog with the sidebox's own (the rest of that is in
// preferences.js), and the art on the editor's screen. Changing the layout is up to editor.js.

'use strict';

// What a layout has without a `background`, or without one of its fields (docs/protocol.md)
const backdrop = document.getElementById('backdrop');
const backgroundScreen = backdrop.parentElement;
const BACKGROUND = {
  artwork: true,
  color: getComputedStyle(backgroundScreen).getPropertyValue('--default-background').trim(),
};

const backgroundSettings = document.getElementById('background-settings');
const usesArtwork = backgroundSettings.querySelector('[name=artwork]');
const artworkRow = backgroundSettings.querySelector('#artwork-row');

const colorWell = backgroundSettings.querySelector('[name=color]');
let pickedColor = null; // preview while the color picker is open

// A different layout arrived from disk. Closing the dialog mustn't save the old preview over it.
function cancelColorPreview() {
  pickedColor = null;
}

const backgroundOf = (layout) => ({ ...BACKGROUND, ...layout?.background });

// `onChange(name, value)` changes one field of the background
function makeBackground(onChange) {
  usesArtwork.addEventListener('change', () => onChange('artwork', usesArtwork.checked));

  // Preview the whole drag, then save it as one undo step.
  colorWell.addEventListener('input', () => {
    pickedColor = colorWell.value;
    backgroundScreen.style.setProperty('--screen-color', pickedColor);
  });
  function saveColor() {
    if (pickedColor === null) return;
    const color = pickedColor;
    pickedColor = null;
    onChange('color', color);
  }
  colorWell.addEventListener('change', saveColor);
  preferences.addEventListener('close', saveColor);
}

// The switch for the artwork is only there with a player. Without one, it keeps its value for when
// there's one again.
function renderBackground(layout, canChange) {
  const background = backgroundOf(layout);
  usesArtwork.checked = background.artwork;
  usesArtwork.disabled = colorWell.disabled = !canChange;
  colorWell.value = pickedColor ?? background.color;
  backgroundScreen.style.setProperty('--screen-color', colorWell.value);
  artworkRow.hidden = !artworkOf(layout?.widgets ?? []);
}

// The design supplies the sample art. `widgets` can be the ones of a drag.
function renderArt(layout, widgets) {
  const art = backgroundOf(layout).artwork ? artworkOf(widgets) : '';
  backdrop.style.backgroundImage = art;
  backgroundScreen.classList.toggle('without-art', !art);
}
