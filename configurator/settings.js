// The settings: the sidebar for the widget that was clicked. Changing the layout is up to editor.js.

'use strict';

const settings = document.getElementById('settings');

// The widget that the sidebar was made for, by keyOf(). It's only made again for another one, so that
// a switch keeps the focus after it was pressed.
let madeFor = null;

// Without a widget, it says how to get here
function renderSettings(widget, canChange) {
  const key = widget ? keyOf(widget) : '';
  if (key !== madeFor) settings.replaceChildren(...(widget ? makeSettings(widget) : [makeHint('Click a widget to see its settings.')]));
  madeFor = key;
  for (const input of settings.querySelectorAll('input')) {
    input.checked = isOn(widget, input.name);
    input.disabled = !canChange;
  }
}

function makeSettings(widget) {
  const title = document.createElement('h2');
  title.textContent = nameOf(widget);
  const offered = isKnown(widget) && KNOWN[widget.type].settings;
  if (!offered) return [title, makeHint('This one has no settings.')];
  const group = document.createElement('fieldset');
  const legend = document.createElement('legend');
  legend.textContent = offered.title;
  group.append(legend, ...offered.switches.map(makeSwitch));
  return [title, group];
}

function makeSwitch({ name, label, color }) {
  const row = document.createElement('label');
  const dot = document.createElement('span');
  dot.className = 'widget dot'; // the design's colors only exist in a widget
  dot.style.backgroundColor = `var(${color})`;
  const input = document.createElement('input');
  input.type = 'checkbox';
  input.setAttribute('role', 'switch');
  input.name = name;
  input.tabIndex = 0; // without it, WebKit skips it when tabbing
  row.append(dot, label, input);
  return row;
}

function makeHint(text) {
  const hint = document.createElement('p');
  hint.textContent = text;
  return hint;
}
