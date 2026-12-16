// The settings: the sidebar for the widget that was clicked. Changing the layout is up to editor.js.

'use strict';

const settings = document.getElementById('settings');

// The widget that the sidebar was made for, by keyOf(). It's only made again for another one, so that
// a switch keeps the focus after it was pressed.
let madeFor = null;
let groups = []; // what's in it for that widget, as { element, appliesTo }

// Without a widget, it says how to get here. `choices` is what the Mac says there is to choose from, for
// all widgets. `actions` is what the user can do:
//   onChange(widget, name, value)   change a setting. Without a value, it goes back to not being set
//   onTakeOff(widget)               take the widget off the screen
function renderSettings(widget, choices, canChange, actions) {
  const key = widget ? keyOf(widget) : '';
  if (key !== madeFor) settings.replaceChildren(...makeSettings(widget, actions));
  madeFor = key;
  for (const { element, appliesTo } of groups) element.hidden = !(appliesTo?.(widget) ?? true);
  for (const input of settings.querySelectorAll('[role=switch]')) input.checked = isOn(widget, input.name);
  for (const select of settings.querySelectorAll('select')) {
    renderMenu(select, choices[widget.type]?.[select.name] ?? [], widget.settings?.[select.name]);
  }
  for (const group of settings.querySelectorAll('.image')) renderImage(group, widget.settings?.[group.name]);
  for (const control of settings.querySelectorAll('input, select, button')) control.disabled = !canChange;
}

// The first option is always the one for no value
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

// Never one that's hidden: the first group always applies
function focusSettings() {
  settings.querySelector('input, select')?.focus();
}

function makeSettings(widget, { onChange, onTakeOff }) {
  groups = [];
  if (!widget) return [makeHint('Click a widget to see its settings.')];
  const title = document.createElement('h2');
  title.textContent = nameOf(widget);
  if (!isKnown(widget)) return [title, makeHint('This one has no settings.')];
  groups = (KNOWN[widget.type].settings ?? [])
    .map((group) => ({
      element: makeControls(group, (name, value) => onChange(widget, name, value)),
      appliesTo: group.appliesTo,
    }));
  return [
    title,
    ...(groups.length ? groups.map(({ element }) => element) : [makeHint('This one has no settings.')]),
    makeTakeOff(() => onTakeOff(widget)),
  ];
}

function makeControls(group, onChange) {
  if (group.menu) return makeMenu(group, onChange);
  return group.image ? makeImage(group, onChange) : makeSwitches(group, onChange);
}

// renderMenu() adds what there is to choose from
function makeMenu({ title, menu }, onChange) {
  const row = document.createElement('label');
  row.className = 'menu';
  const select = document.createElement('select');
  select.name = menu.name;
  select.tabIndex = 0; // like the switches
  select.append(new Option(menu.unset, ''));
  select.addEventListener('change', () => onChange(menu.name, select.value || undefined));
  row.append(title, select);
  return row;
}

// A button to choose one, and one to go back to having none. The widget itself shows which one it is.
function makeImage({ title, image }, onChange) {
  const group = makeGroup(title);
  group.className = 'image';
  group.name = image.name;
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
      onChange(image.name, await keepImage(file));
    } catch (error) {
      problem.textContent = error.message;
    }
  });
  const choose = makeButton('Choose image…', () => input.click());
  choose.classList.add('choose');
  const remove = makeButton('Remove image', () => {
    choose.focus(); // the one with the focus is about to be gone
    onChange(image.name);
  });
  remove.classList.add('remove');
  group.append(input, choose, remove, problem);
  return group;
}

function renderImage(group, name) {
  group.querySelector('.choose').textContent = name ? 'Change image…' : 'Choose image…';
  group.querySelector('.remove').hidden = !name;
}

// The title is optional: a single switch can say it all itself
function makeGroup(title) {
  const group = document.createElement('fieldset');
  if (title) {
    const legend = document.createElement('legend');
    legend.textContent = title;
    group.append(legend);
  }
  return group;
}

function makeSwitches({ title, switches }, onChange) {
  const group = makeGroup(title);
  group.append(...switches.flatMap((each) => makeSwitch(each, onChange)));
  return group;
}

function makeButton(label, onClick) {
  const button = document.createElement('button');
  button.className = 'tool';
  button.tabIndex = 0; // like the switches
  button.append(label);
  button.addEventListener('click', onClick);
  return button;
}

function makeTakeOff(onClick) {
  const button = makeButton('Take off the screen', onClick);
  button.classList.add('take-off');
  const key = document.createElement('span');
  key.textContent = '⌫'; // it does the same
  key.setAttribute('aria-hidden', 'true');
  button.append(key);
  return button;
}

// The row with the switch, and its details if it has any
function makeSwitch({ name, label, color, details }, onChange) {
  const row = document.createElement('label');
  const input = document.createElement('input');
  input.type = 'checkbox';
  input.setAttribute('role', 'switch');
  input.name = name;
  input.tabIndex = 0; // without it, WebKit skips it when tabbing
  input.addEventListener('change', () => onChange(name, input.checked));
  if (color) row.append(makeDot(color));
  row.append(label, input);
  if (!details) return [row];
  const text = makeHint(details); // not in the row, or it would be part of the switch's name
  text.id = `${name}-details`;
  input.setAttribute('aria-describedby', text.id);
  return [row, text];
}

function makeDot(color) {
  const dot = document.createElement('span');
  dot.className = 'widget dot'; // the design's colors only exist in a widget
  dot.style.backgroundColor = `var(${color})`;
  return dot;
}

function makeHint(text) {
  const hint = document.createElement('p');
  hint.textContent = text;
  return hint;
}
