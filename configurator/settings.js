// The settings: the sidebar for the widget that was clicked. Changing the layout is up to editor.js.

'use strict';

const settings = document.getElementById('settings');

// What the sidebar was made for: the widget, by keyOf(), and its choices. It's only made again when
// one of them is different, so that a switch keeps the focus after it was pressed.
let madeFor = null;

// Without a widget, it says how to get here. `choices` is what its menus offer: [{ value, label }].
// onChange(name, value) is for when the user changes a setting.
function renderSettings(widget, choices, canChange, onChange) {
  const key = widget ? JSON.stringify([keyOf(widget), choices]) : '';
  if (key !== madeFor) settings.replaceChildren(...makeSettings(widget, choices, onChange));
  madeFor = key;
  for (const input of settings.querySelectorAll('input')) input.checked = isOn(widget, input.name);
  for (const select of settings.querySelectorAll('select')) {
    const menu = KNOWN[widget.type].settings.menus.find(({ name }) => name === select.name);
    showChosen(select, chosen(widget, menu));
  }
  for (const control of settings.querySelectorAll('input, select')) control.disabled = !canChange;
}

function focusSettings() {
  settings.querySelector('input, select')?.focus();
}

function makeSettings(widget, choices, onChange) {
  if (!widget) return [makeHint('Click a widget to see its settings.')];
  const title = document.createElement('h2');
  title.textContent = nameOf(widget);
  const offered = isKnown(widget) && KNOWN[widget.type].settings;
  if (!offered) return [title, makeHint('This one has no settings.')];
  const group = document.createElement('fieldset');
  const legend = document.createElement('legend');
  legend.textContent = offered.title;
  group.append(legend);
  for (const each of offered.switches ?? []) group.append(makeSwitch(each, onChange));
  for (const each of offered.menus ?? []) group.append(makeMenu(each, offered.options, choices, onChange));
  if (!offered.menus || choices.length > 0) return [title, group];
  return [title, group, makeHint(offered.noChoices)];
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

function makeMenu({ name, label }, options, choices, onChange) {
  const row = document.createElement('label');
  row.className = 'menu';
  const select = document.createElement('select');
  select.name = name;
  select.tabIndex = 0; // like for a switch
  for (const [value, text] of Object.entries(options)) select.append(new Option(text, value));
  if (choices.length > 0) select.append(document.createElement('hr'));
  for (const { value, label } of choices) select.append(new Option(label, value));
  select.addEventListener('change', () => onChange(name, select.value));
  row.append(label, select);
  return row;
}

// Also when it isn't offered, e.g. a workspace that you left: it stays until something else is picked
function showChosen(select, value) {
  if (![...select.options].some((option) => option.value === value)) {
    select.append(new Option('Not available', value));
  }
  select.value = value;
}

function makeHint(text) {
  const hint = document.createElement('p');
  hint.textContent = text;
  return hint;
}
