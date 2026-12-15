// The settings: the sidebar for the widget that was clicked. Changing the layout is up to editor.js.

'use strict';

const settings = document.getElementById('settings');

// The widget that the sidebar was made for, by keyOf(). It's only made again for another one, so that
// a switch keeps the focus after it was pressed.
let madeFor = null;

// Without a widget, it says how to get here. onChange(name, value) is for when the user changes one.
function renderSettings(widget, canChange, onChange) {
  const key = widget ? keyOf(widget) : '';
  if (key !== madeFor) settings.replaceChildren(...makeSettings(widget, onChange));
  madeFor = key;
  for (const input of settings.querySelectorAll('input')) {
    input.checked = isOn(widget, input.name);
    input.disabled = !canChange;
  }
}

function focusSettings() {
  settings.querySelector('input')?.focus();
}

function makeSettings(widget, onChange) {
  if (!widget) return [makeHint('Click a widget to see its settings.')];
  const title = document.createElement('h2');
  title.textContent = nameOf(widget);
  const offered = isKnown(widget) && KNOWN[widget.type].settings;
  if (!offered) return [title, makeHint('This one has no settings.')];
  const group = document.createElement('fieldset');
  const legend = document.createElement('legend');
  legend.textContent = offered.title;
  group.append(legend, ...offered.switches.map((each) => makeSwitch(each, onChange)));
  return [title, group];
}

function makeSwitch({ name, label, color }, onChange) {
  const row = document.createElement('label');
  const dot = document.createElement('span');
  dot.className = 'widget dot'; // the design's colors only exist in a widget
  dot.style.backgroundColor = `var(${color})`;
  const input = document.createElement('input');
  input.type = 'checkbox';
  input.setAttribute('role', 'switch');
  input.name = name;
  input.tabIndex = 0; // without it, WebKit skips it when tabbing
  input.addEventListener('change', () => onChange(name, input.checked));
  row.append(dot, label, input);
  return row;
}

function makeHint(text) {
  const hint = document.createElement('p');
  hint.textContent = text;
  return hint;
}
