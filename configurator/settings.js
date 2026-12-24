// The settings: the sidebar for the widget that was clicked, or without one for the page on the screen. Changing
// the layout is up to editor.js.

'use strict';

const settings = document.getElementById('settings');

// The widget that the sidebar was made for, by keyOf(), or the page's title. It's only made again for another
// one, so that a switch keeps the focus after it was pressed.
let madeFor = null;

// What a setting says while an account that it `needs` is missing, by its name in `accounts`
const ACCOUNT_NAMES = { spotify: 'Spotify' };

// `choices` is what the Mac says there is to choose from, for
// all widgets, and `accounts` are the ones that it has. `onChange(widget, name, value)` changes a setting.
// Without a value, it goes back to not being set. `onPreferences()` opens Settings, which has the accounts.
// A widget that supplies artwork also gets the switch for the whole screen, shared by all copies.
function renderSettings(widget, choices, accounts, canChange, { onChange, onPreferences, useArtwork, onArtwork }) {
  if (madeFor !== keyOf(widget)) settings.replaceChildren(...makeSettings(widget, onChange, onArtwork));
  madeFor = keyOf(widget);
  for (const note of settings.querySelectorAll('[data-needs]')) {
    renderNeeds(note, lacksAccount(widget, note.dataset.name, accounts), onPreferences);
  }
  for (const input of settings.querySelectorAll('[role=switch]')) {
    input.checked = input.name === 'background.artwork' ? useArtwork : isOn(widget, input.name);
  }
  for (const select of settings.querySelectorAll('select')) {
    if (rowOf(widget, select.name).options) select.value = optionOf(widget, select.name);
    else renderMenu(select, choices[widget.type]?.[select.name] ?? [], widget.settings?.[select.name]);
  }
  for (const input of settings.querySelectorAll('[type=radio]')) input.checked = input.value === optionOf(widget, input.name);
  for (const group of settings.querySelectorAll('.image')) renderImage(group, widget.settings?.[group.dataset.name]);
  for (const control of settings.querySelectorAll('input, select, button')) {
    control.disabled = !canChange || isUseless(widget, control.name) || lacksAccount(widget, control.name, accounts);
  }
}

// While no widget is selected. With a single page there's nothing to set, and its `title` is ''.
function renderPageSettings(title, canChange, onRemove) {
  if (madeFor !== title) settings.replaceChildren(...makePageSettings(title, onRemove));
  madeFor = title;
  for (const button of settings.querySelectorAll('button')) button.disabled = !canChange;
}

function makePageSettings(title, onRemove) {
  const hint = makeHint('Click a widget to see its settings.');
  if (!title) return [hint];
  const heading = document.createElement('h2');
  heading.textContent = title;
  const remove = makeButton('Remove page', onRemove);
  remove.classList.add('remove-page');
  return [heading, hint, remove];
}

// While the account is missing, the line below the setting says where to connect it, in place of its details
function renderNeeds(note, missing, onPreferences) {
  if (note.classList.contains('missing') === missing) return; // or a link with the focus would be gone
  note.classList.toggle('missing', missing);
  if (!missing) return note.replaceChildren(note.dataset.details);
  const link = makeButton('Settings', onPreferences);
  link.className = 'link';
  note.replaceChildren(`Connect your ${ACCOUNT_NAMES[note.dataset.needs]} account in `, link, '.');
}

// A menu with the Mac's options. The first one is always the one for no value.
function renderMenu(select, offered, value) {
  const current = String(value ?? '');
  const options = [{ value: '', label: select.options[0].textContent }, ...offered.map(({ value, label }) => ({ value, label }))];
  // Also one that isn't offered, e.g. a workspace that was set by hand
  if (!options.some((option) => option.value === current)) options.push({ value: current, label: current });
  const shown = [...select.options].map((option) => ({ value: option.value, label: option.textContent }));
  if (!same(options, shown)) { // or leave them alone, since the menu may be open
    select.replaceChildren(...options.map(({ label, value }) => new Option(label, value)));
  }
  select.value = current;
}

// The first control that can have the focus: a switch that needs an account may not
function focusSettings() {
  settings.querySelector(':is(input, select, button):enabled:not([hidden])')?.focus();
}

function makeSettings(widget, onChange, onArtwork) {
  const title = document.createElement('h2');
  title.textContent = nameOf(widget);
  const groups = isKnown(widget) ? settingsOf(widget) : [];
  const boxes = groups.map((group) => makeGroup(group, (name, value) => onChange(widget, name, value)));
  const artwork = isKnown(widget) && EDITOR[widget.type].artwork;
  if (artwork) {
    const row = { kind: 'switch', name: 'background.artwork', label: artwork.label, details: artwork.details };
    boxes.push(makeGroup({ title: 'Background', rows: [row] }, (_, value) => onArtwork(value)));
  }
  if (!boxes.length) boxes.push(makeHint('This widget has no settings.'));
  return [title, ...boxes];
}

// A box with a row per setting
function makeGroup({ title, rows }, onChange) {
  const group = document.createElement('fieldset');
  if (title) {
    const legend = document.createElement('legend');
    legend.textContent = title;
    group.append(legend);
  }
  const box = document.createElement('div');
  box.className = 'box';
  box.append(...rows.map((row) => makeSetting(row, (value) => onChange(row.name, value))));
  group.append(box);
  return group;
}

const makeLine = { switch: makeSwitch, menu: makeMenu, color: makeColors, image: makeImage };

// The label with its control, and below that the details, if it has any. renderNeeds() changes them.
function makeSetting(setting, onChange) {
  const row = document.createElement('div');
  row.className = 'setting';
  row.append(...makeLine[setting.kind](setting, onChange));
  if (setting.details || setting.needs) {
    const text = makeHint(setting.details ?? ''); // not in the label, or it would be part of the control's name
    text.id = `${setting.name}-details`;
    if (setting.needs) Object.assign(text.dataset, { name: setting.name, needs: setting.needs, details: text.textContent });
    row.querySelector('input, select').setAttribute('aria-describedby', text.id);
    row.append(text);
  }
  return row;
}

function makeSwitch({ name, label }, onChange) {
  const line = document.createElement('label');
  line.className = 'line';
  const input = document.createElement('input');
  input.type = 'checkbox';
  input.setAttribute('role', 'switch');
  input.name = name;
  input.tabIndex = 0; // without it, WebKit skips it when tabbing
  input.addEventListener('change', () => onChange(input.checked));
  line.append(label, input);
  return [line];
}

// Without `options`, renderMenu() adds what there is to choose from
function makeMenu({ name, label, options, byDefault, unset }, onChange) {
  const line = document.createElement('label');
  line.className = 'line menu';
  const select = document.createElement('select');
  select.name = name;
  select.tabIndex = 0; // like the switches
  if (options) select.append(...Object.entries(options).map(([value, title]) => new Option(title, value)));
  else select.append(new Option(unset, ''));
  select.addEventListener('change', () => onChange(withoutDefault(select.value, byDefault)));
  line.append(label, select);
  return [line];
}

// Choosing the default is the same as having none set
const withoutDefault = (value, byDefault = '') => (value === byDefault ? undefined : value);

// A dot per color
function makeColors({ name, label, options, byDefault }, onChange) {
  const line = document.createElement('div');
  line.className = 'line colors';
  line.setAttribute('role', 'radiogroup');
  line.setAttribute('aria-label', label);
  line.append(label, ...Object.entries(options).map(([color, title]) => {
    const input = document.createElement('input');
    input.type = 'radio';
    input.className = 'widget'; // the design's colors only exist in a widget
    input.name = name;
    input.value = color;
    input.title = title;
    input.ariaLabel = title;
    input.tabIndex = 0; // like the switches
    input.style.backgroundColor = `var(--${color})`;
    input.addEventListener('change', () => onChange(withoutDefault(color, byDefault)));
    return input;
  }));
  return [line];
}

// A button to choose one, and one to go back to having none. The widget itself shows which one it is.
function makeImage({ name, label }, onChange) {
  const line = document.createElement('div');
  line.className = 'line image';
  line.dataset.name = name;
  line.setAttribute('role', 'group');
  line.setAttribute('aria-label', label);
  const problem = makeHint('');
  problem.setAttribute('role', 'status');
  const input = document.createElement('input');
  input.type = 'file';
  input.accept = 'image/*';
  input.hidden = true; // the button opens it
  input.addEventListener('change', async () => {
    const [file] = input.files;
    input.value = ''; // or choosing the same file again would do nothing
    problem.textContent = '';
    try {
      onChange(await keepImage(file));
    } catch (error) {
      problem.textContent = error.message;
    }
  });
  const choose = makeButton('Choose…', () => input.click());
  choose.classList.add('choose');
  const remove = makeButton('Remove', () => {
    choose.focus(); // the one with the focus is about to be gone
    onChange();
  });
  remove.classList.add('remove');
  line.append(label, input, remove, choose);
  return [line, problem];
}

function renderImage(line, name) {
  line.querySelector('.choose').textContent = name ? 'Change…' : 'Choose…';
  line.querySelector('.remove').hidden = !name;
}

function makeButton(label, onClick) {
  const button = document.createElement('button');
  button.className = 'tool';
  button.tabIndex = 0; // like the switches
  button.append(label);
  button.addEventListener('click', onClick);
  return button;
}

function makeHint(text) {
  const hint = document.createElement('p');
  hint.textContent = text;
  return hint;
}
