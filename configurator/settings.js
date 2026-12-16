// The settings: the sidebar for the widget that was clicked. Changing the layout is up to editor.js.

'use strict';

const settings = document.getElementById('settings');

// The widget that the sidebar was made for, by keyOf(). It's only made again for another one, so that
// a switch keeps the focus after it was pressed.
let madeFor = null;

// Without a widget, it says how to get here. `actions` is what the user can do:
//   onChange(name, value)   change a setting
//   onTakeOff(widget)       take the widget off the screen
function renderSettings(widget, canChange, actions) {
  const key = widget ? keyOf(widget) : '';
  if (key !== madeFor) settings.replaceChildren(...makeSettings(widget, actions));
  madeFor = key;
  for (const input of settings.querySelectorAll('input')) {
    input.checked = isOn(widget, input.name);
    input.disabled = !canChange;
  }
  for (const button of settings.querySelectorAll('button')) button.disabled = !canChange;
}

function focusSettings() {
  settings.querySelector('input')?.focus();
}

function makeSettings(widget, { onChange, onTakeOff }) {
  if (!widget) return [makeHint('Click a widget to see its settings.')];
  const title = document.createElement('h2');
  title.textContent = nameOf(widget);
  if (!isKnown(widget)) return [title, makeHint('This one has no settings.')];
  const offered = KNOWN[widget.type].settings;
  return [
    title,
    offered ? makeSwitches(offered, onChange) : makeHint('This one has no settings.'),
    makeTakeOff(() => onTakeOff(widget)),
  ];
}

function makeSwitches(offered, onChange) {
  const group = document.createElement('fieldset');
  const legend = document.createElement('legend');
  legend.textContent = offered.title;
  group.append(legend, ...offered.switches.map((each) => makeSwitch(each, onChange)));
  return group;
}

function makeTakeOff(onClick) {
  const button = document.createElement('button');
  button.className = 'tool';
  button.tabIndex = 0; // like the switches
  const key = document.createElement('span');
  key.textContent = '⌫'; // it does the same
  key.setAttribute('aria-hidden', 'true');
  button.append('Take off the screen', key);
  button.addEventListener('click', onClick);
  return button;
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
