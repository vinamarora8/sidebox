// What's behind the widgets: its settings, in the dialog with the sidebox's own (the rest of that is in
// preferences.js), and the art on the editor's screen. Changing the layout is up to editor.js.

'use strict';

// What a layout has without a `background`, or without one of its fields (docs/protocol.md)
const BACKGROUND = { artwork: true };

const backgroundSettings = document.getElementById('background-settings');
const usesArtwork = backgroundSettings.querySelector('[name=artwork]');
const artworkRow = backgroundSettings.querySelector('#artwork-row');

const backgroundOf = (layout) => ({ ...BACKGROUND, ...layout?.background });

// `onChange(name, value)` changes one field of the background
function makeBackground(onChange) {
  usesArtwork.addEventListener('change', () => onChange('artwork', usesArtwork.checked));
}

// The switch for the artwork is only there with a player. Without one, it keeps its value for when
// there's one again.
function renderBackground(layout, canChange) {
  usesArtwork.checked = backgroundOf(layout).artwork;
  usesArtwork.disabled = !canChange;
  artworkRow.hidden = !artworkOf(layout?.widgets ?? []);
  backgroundSettings.hidden = artworkRow.hidden;
}

// The design supplies the sample art. `widgets` can be the ones of a drag.
function renderArt(layout, widgets) {
  document.getElementById('backdrop').style.backgroundImage = backgroundOf(layout).artwork ? artworkOf(widgets) : '';
}
