// Setting up a new board: the sheet that walks the user from plugging it in to seeing the widgets on it.
// Settings opens it too, to install the firmware again.
//
// The Mac says what's plugged in and how the installation goes, and this works out which step that is. So
// it doesn't matter in which order things happen. editor.js passes on what the user does.

'use strict';

const setupSheet = document.getElementById('setup');
const setupBar = setupSheet.querySelector('.bar');
const setupMark = setupSheet.querySelector('.mark');
const setupCable = setupSheet.querySelector('#setup-cable');
const [setupHelp, setupCancel, setupMain] = setupSheet.querySelectorAll('button');

const HELP_PAGE = 'https://github.com/vinamarora8/sidebox/blob/main/docs/troubleshooting.md';
const UART_X = 31;   // how far USB TO UART is from USB OTG, in the picture
const LIFTED = -30;  // the cable above a port
const MOVE_MS = 300; // the cable, one way

const ALLOW = 'If macOS asks to connect an accessory, click Allow.';
const LOOKING = { mark: 'wait', now: 'Looking for your sidebox…', details: ALLOW };
const WAITING = { mark: 'wait', now: 'Waiting for your sidebox…', details: '' };

// What the sheet shows in each step. `port` is the one that's pointed out, with the cable at it, and
// `screen` is what's on the sidebox. `main` and `cancel` are its buttons, and `help` is the link next to
// them, which opens a part of the help page unless it has something else in `onHelp`. Without `onMain`,
// the button installs. **This** is bold.
const STEPS = {
  plug: {
    title: 'Set up your sidebox', port: 'uart', screen: '', ...LOOKING,
    lead: 'Connect your sidebox to this Mac with a USB-C data cable. Use the port marked **USB TO UART**.',
    help: 'It isn’t showing up', onHelp: showTips, cancel: 'Not now', main: 'Install',
  },
  missing: {
    title: 'Can’t find your sidebox?', port: 'uart', screen: 'demo', ...LOOKING, now: 'Still looking…',
    lead: 'Check that the cable is in **USB TO UART**, not USB OTG. If it is, try another cable: some only charge.',
    help: 'Get help…', helpPart: 'the-mac-cant-find-it', cancel: 'Not now', main: 'Install',
  },
  found: {
    title: 'Set up your sidebox', port: 'uart', screen: 'demo',
    lead: 'Installing Sidebox replaces the software that’s on it. This takes about 30 seconds.',
    mark: 'found', now: 'USB device found', details: 'Make sure it’s your Waveshare ESP32-P4-WIFI6-Touch-LCD-4B.',
    cancel: 'Not now', main: 'Install',
  },
  two: {
    title: 'Set up your sidebox', port: 'uart', screen: 'demo',
    lead: 'Another device uses the same kind of USB chip, so Sidebox can’t tell which one is yours.',
    mark: 'bad', now: 'More than one USB device found', details: 'Unplug the others to continue.',
    cancel: 'Not now', main: 'Install',
  },
  installing: {
    title: 'Installing Sidebox', port: 'uart', screen: '',
    lead: 'The screen may go black during installation.', details: 'Keep the cable plugged in.',
  },
  other: {
    title: 'This isn’t a supported display', port: 'uart', screen: '',
    lead: 'The device you connected has another chip. No firmware was written to it.',
    mark: 'bad', details: 'Unplug it, then connect your sidebox.', cancel: 'Not now', main: 'Install',
  },
  newer: {
    title: 'This sidebox isn’t supported yet', port: 'uart', screen: 'demo',
    lead: 'It has a newer version of the chip than Sidebox was made for. No firmware was written to it.',
    mark: 'bad', details: 'Sidebox needs v1.x.',
    help: 'Get help…', helpPart: 'its-chip-isnt-supported', main: 'Close', onMain: closeSetup,
  },
  boot: {
    title: 'Start install mode', port: 'uart', screen: 'demo', buttons: true,
    lead: 'Hold **BOOT**, press and release **RESET**, then release **BOOT**. They’re next to the USB ports.',
    mark: 'bad', now: 'No answer from the sidebox', details: 'Press the buttons, then click Try again.',
    cancel: 'Close', main: 'Try again',
  },
  pulled: {
    title: 'The installation was interrupted', port: 'uart', screen: '',
    lead: 'Reconnect the cable to **USB TO UART**, then click Install again. It’s safe to start over.',
    mark: 'bad', now: 'Lost the connection', details: '', cancel: 'Close', main: 'Install',
  },
  failed: {
    title: 'Couldn’t install Sidebox', port: 'uart', screen: '',
    lead: 'It’s safe to try again. If it keeps failing, try another cable.',
    mark: 'bad', now: 'Installation didn’t finish', details: 'The sidebox may not work until this is done.',
    help: 'Copy details', onHelp: copyDetails, cancel: 'Close', main: 'Try again',
  },
  move: {
    title: 'Now move the cable', port: 'otg', screen: 'waiting', ...WAITING,
    lead: 'Sidebox is installed. Move the cable from **USB TO UART** to **USB OTG**, and leave it there for everyday use.',
    help: 'It isn’t connecting', onHelp: showTips, cancel: 'Finish later',
  },
  connecting: {
    title: 'Connecting to your sidebox', port: 'otg', screen: 'waiting',
    lead: 'Keep the cable in **USB OTG**. This is the port you’ll use every day.',
    mark: 'found', now: 'Connecting…', details: 'This takes a few seconds.',
    help: 'It isn’t connecting', onHelp: showTips, cancel: 'Finish later',
  },
  stuck: {
    title: 'Not connecting?', port: 'otg', screen: '', ...WAITING,
    lead: 'Check that the cable is in **USB OTG**, and that it isn’t only for charging. If the screen stays black, your display may need different firmware.',
    help: 'Get help…', helpPart: 'it-doesnt-connect', cancel: 'Finish later',
  },
  approval: {
    title: 'Let Sidebox run in the background', port: 'otg', screen: 'waiting',
    lead: 'Its helper sends your widgets to the sidebox, but it’s turned off in System Settings.',
    mark: 'wait', now: 'Turn on Sidebox', details: 'It’s in General → Login Items. This continues by itself.',
    cancel: 'Finish later', main: 'Open Login Items', onMain: () => setupCalls.onOpenLoginItems(),
  },
  done: {
    title: 'Your sidebox is ready', port: 'otg', screen: 'widgets',
    lead: 'Drag widgets onto the screen to customize it. The helper keeps running when you quit Sidebox.',
    mark: 'ok', now: 'Connected', details: 'Your changes show up on the sidebox right away.',
    help: 'The screen is black…', helpPart: 'the-screen-stays-black', main: 'Choose widgets', onMain: closeSetup,
  },
};
// What's different when it was opened from Settings
const REINSTALL_STEPS = {
  plug: {
    title: 'Reinstall Sidebox', cancel: 'Cancel', main: 'Reinstall',
    lead: 'Connect the cable to **USB TO UART**. Your widgets and settings are saved on this Mac, so they won’t change.',
  },
  missing: { cancel: 'Cancel', main: 'Reinstall', screen: '' },
  found: {
    title: 'Reinstall Sidebox', cancel: 'Cancel', main: 'Reinstall', screen: '',
    lead: 'This replaces the software that’s on it, and takes about 30 seconds. Your widgets and settings are saved on this Mac, so they won’t change.',
  },
  two: { title: 'Reinstall Sidebox', cancel: 'Cancel', main: 'Reinstall', screen: '' },
  other: { cancel: 'Cancel', main: 'Reinstall' },
  boot: { screen: '' },
  pulled: {
    main: 'Reinstall',
    lead: 'Reconnect the cable to **USB TO UART**, then click Reinstall. It’s safe to start over.',
  },
  done: { lead: 'Your widgets and settings are the same as before.', main: 'Done' },
};
const FAILURES = { other_chip: 'other', version: 'newer', no_answer: 'boot', lost: 'pulled' }; // or 'failed'
const TIPS = { plug: 'missing', move: 'stuck', connecting: 'stuck' }; // what showTips() leads to

let setupCalls;         // what makeSetup() got
let setup = null;       // as the Mac has it (see README.md)
let setupStep = null;   // the one that's shown
let tipsFor = null;     // the step where the user asked for tips. Over once that step is
let wasOffered = false; // it opens by itself only once
let isDone = false;     // stays that way, also if the sidebox is unplugged
let isReinstall = false; // it was opened from Settings
let hasStarted = false;  // an installation, since the sheet was opened

// `onInstall(port)` puts the firmware on the board there. `onOpenLoginItems()` opens System Settings, and
// `onOpen(url)` a web page. `onClose()` is also called after Esc.
function makeSetup(calls) {
  setupCalls = calls;
  setupMain.addEventListener('click', () => {
    const { onMain } = stepOf(setupStep);
    if (onMain) onMain();
    else calls.onInstall(setup.boards[0]);
  });
  setupCancel.addEventListener('click', closeSetup);
  setupHelp.addEventListener('click', () => {
    const { onHelp, helpPart } = stepOf(setupStep);
    if (onHelp) onHelp();
    else calls.onOpen(`${HELP_PAGE}#${helpPart}`);
  });
  // Not in `cancel`: that can only be stopped once, and the second Esc would close it
  setupSheet.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && setupStep === 'installing') event.preventDefault();
  });
  setupSheet.addEventListener('close', () => {
    if (isReinstall) preferences.showModal(); // where it was opened
    calls.onClose();
  });
}

function openSetup() {
  setupStep = null;
  isDone = hasStarted = false;
  setupSheet.showModal();
}

// In place of Settings, until it closes: one sheet at a time (see account.js)
function openReinstall() {
  isReinstall = true;
  preferences.close();
  openSetup();
}

function closeSetup() {
  setupSheet.close();
}

// `state` is null if this app can't set one up. `firmware` says what the board runs, once it has answered.
function renderSetup(state, firmware) {
  setup = state;
  if (setup?.first && !wasOffered) {
    wasOffered = true;
    openSetup();
  }
  if (!setup || !setupSheet.open) return;
  if (setup.installing) hasStarted = true;
  if (firmware?.available !== undefined && !isBeforeInstall()) isDone = true;
  const step = findStep();
  if (tipsFor !== step) tipsFor = null;
  showStep(tipsFor ? TIPS[step] : step);
}

// What's on the board already only counts for the first setup
function isBeforeInstall() {
  return isReinstall && (!hasStarted || Boolean(setup.installing || setup.failure));
}

function stepOf(name) {
  return isReinstall ? { ...STEPS[name], ...REINSTALL_STEPS[name] } : STEPS[name];
}

function findStep() {
  const { boards, failure, sidebox, installed, installing, helperOff } = setup;
  if (installing) return 'installing';
  if (isDone) return 'done';
  if (!isBeforeInstall()) {
    if (sidebox) return helperOff ? 'approval' : 'connecting';
    if (installed) return 'move';
  }
  if (boards.length > 1) return 'two';
  const isOld = isReinstall && !hasStarted; // from before the sheet was opened
  const failed = failure && !isOld && (FAILURES[failure.reason] ?? 'failed');
  // These two are about the device, so they are over once it's unplugged
  if (failed && (!['other', 'newer'].includes(failed) || boards.includes(failure.port))) return failed;
  return boards.length ? 'found' : 'plug';
}

function showStep(name) {
  const step = stepOf(name);
  const isNew = name !== setupStep;
  setupStep = name;
  const { now, details } = nowOf(name);
  setupSheet.querySelector('#setup-now').textContent = now;
  setupSheet.querySelector('#setup-details').textContent = details;
  showProgress();
  const pluggedIn = step.port === 'uart' ? setup.boards.length > 0 : setup.sidebox || isDone;
  moveCable(step.port === 'uart' ? UART_X : 0, pluggedIn ? 0 : LIFTED);
  if (!step.onMain) setupMain.disabled = setup.boards.length !== 1 || name === 'other';
  if (!isNew) return;

  setupSheet.querySelector('#setup-title').textContent = step.title;
  setupSheet.querySelector('#setup-lead').replaceChildren(...withBold(step.lead));
  setupMark.className = `mark ${step.mark ?? ''}`;
  setupMark.hidden = !step.mark;
  for (const part of setupSheet.querySelectorAll('[data-port]')) part.classList.toggle('on', part.dataset.port === step.port);
  for (const screen of setupSheet.querySelectorAll('[data-screen]')) show(screen, screen.dataset.screen === step.screen);
  show(setupSheet.querySelector('#setup-buttons'), step.buttons);
  show(setupSheet.querySelector('.label[data-port=otg]'), !step.buttons); // BOOT and RESET are in its place
  for (const [button, text] of [[setupHelp, step.help], [setupCancel, step.cancel], [setupMain, step.main]]) {
    button.textContent = text ?? '';
    button.hidden = !text;
  }
  if (step.onMain) setupMain.disabled = false;
  (step.main && !setupMain.disabled ? setupMain : setupSheet).focus();
}

// SVG has no `hidden`
function show(element, isShown) {
  element.style.display = isShown ? '' : 'none';
}

function nowOf(name) {
  const { failure, installing } = setup;
  const step = stepOf(name);
  if (name === 'installing') {
    const { percent } = installing;
    const now = percent === null ? 'Checking the sidebox…' : percent < 100 ? `Installing… ${percent}%` : 'Starting it up…';
    return { ...step, now };
  }
  if (name === 'other' || name === 'newer') return { ...step, now: `Found an ${failure.found}` };
  if (failure?.reason === 'not_intact' && name === 'failed') return { ...step, now: 'The firmware didn’t arrive intact' };
  return step;
}

function showProgress() {
  setupBar.hidden = !setup.installing;
  const percent = setup.installing?.percent ?? 0;
  setupBar.style.setProperty('--done', `${percent}%`);
  setupBar.setAttribute('aria-valuenow', percent);
}

// It comes out of one port before it goes to the other
let cable = null;
function moveCable(x, y) {
  if (cable?.x === x && cable.y === y) return;
  const from = cable ?? { x, y };
  cable = { x, y };
  const at = (x, y) => `translate(${x}px, ${y}px)`;
  setupCable.style.transform = at(x, y);
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const stops = from.x === x ? [] : [at(from.x, LIFTED), at(x, LIFTED)];
  const transform = [at(from.x, from.y), ...stops, at(x, y)];
  setupCable.animate({ transform }, { duration: MOVE_MS * (transform.length - 1), easing: 'ease-in-out' });
}

function withBold(text) {
  return text.split('**').map((part, i) => (i % 2 ? bold(part) : part));
}

function showTips() {
  tipsFor = setupStep;
  showStep(TIPS[setupStep]);
}

async function copyDetails() {
  const { error, details } = setup.failure;
  await navigator.clipboard.writeText(`${details}\n${error}`.trim());
  setupHelp.textContent = 'Copied';
}
