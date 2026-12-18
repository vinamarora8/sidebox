// The Spotify account that the helper likes songs with: its row in the player's settings, and the sheet that
// connects it. The Mac logs in and keeps it, and editor.js passes that on.

'use strict';

const spotifySheet = document.getElementById('spotify');
const clientIdField = spotifySheet.querySelector('[name=client_id]');
const sheetProblem = spotifySheet.querySelector('.problem');
const connectButton = spotifySheet.querySelector('.done');
const cancelButton = spotifySheet.querySelector('.cancel');
const copyButton = spotifySheet.querySelector('.copy');
const newApp = spotifySheet.querySelector('.new-app');

// What Spotify's dashboard shows: 32 hex digits
const CLIENT_ID = /^[0-9a-f]{32}$/i;

let account = null;     // as the Mac has it: null, or { name, clientId, expired }
let connecting = false; // while Spotify's login is open
let accountActions;     // what makeAccounts() got

// `onConnect(clientId)` resolves once it's connected, or rejects with what to tell the user.
// `onOpen(url)` opens a web page. `onSheet()` is called when the sheet opens or closes.
function makeAccounts({ onConnect, onDisconnect, onOpen, onSheet }) {
  accountActions = { onConnect, onDisconnect, onSheet };
  spotifySheet.addEventListener('close', onSheet);
  spotifySheet.querySelector('form').addEventListener('submit', (event) => {
    event.preventDefault(); // or it would close
    connectSpotify();
  });
  cancelButton.addEventListener('click', () => spotifySheet.close());
  newApp.querySelector('button').addEventListener('click', startOver);
  spotifySheet.addEventListener('cancel', (event) => {
    if (connecting) event.preventDefault(); // Esc. The login has a Cancel of its own
  });
  copyButton.addEventListener('click', async () => {
    await navigator.clipboard.writeText(spotifySheet.querySelector('code').textContent);
    copyButton.textContent = 'Copied';
  });
  for (const link of spotifySheet.querySelectorAll('[data-url], a')) {
    link.addEventListener('click', (event) => {
      event.preventDefault(); // the page never goes anywhere else
      onOpen(link.dataset.url ?? link.href);
    });
  }
}

// A row in the settings: the button, and what the account is up to below it
function makeAccount({ label }) {
  const line = document.createElement('div');
  line.className = 'line account';
  const details = makeHint('');
  details.id = 'account-details';
  const button = makeButton('', () => (account && !account.expired ? accountActions.onDisconnect() : openSpotifySheet()));
  button.setAttribute('aria-describedby', details.id);
  line.append(label, button);
  return [line, details];
}

// `accounts` are the ones that the Mac has, by name
function renderAccounts(accounts) {
  account = accounts.spotify ?? null;
  renderAccountRows();
}

function renderAccountRows() {
  const [action, details] = accountText();
  for (const line of settings.querySelectorAll('.account')) {
    const button = line.querySelector('button');
    button.textContent = action;
    button.disabled = connecting;
    line.nextElementSibling.textContent = details;
  }
}

function accountText() {
  if (connecting) return ['Connecting…', 'Finish signing in with Spotify.'];
  if (!account) return ['Connect…', 'Like songs from the sidebox.'];
  if (account.expired) return ['Reconnect…', 'Your Spotify login has expired.'];
  return ['Disconnect', `Connected as ${account.name}`];
}

// Once it expired, the Mac still has the Client ID. So the sheet only asks to log in again. It doesn't say
// why: after 180 days, or because access was removed on Spotify's site.
function openSpotifySheet() {
  showSteps(Boolean(account));
  if (account) clientIdField.value = account.clientId;
  copyButton.textContent = 'Copy';
  sheetProblem.textContent = '';
  spotifySheet.showModal();
  accountActions.onSheet();
}

// `again`: only the Client ID, to log in to the same Spotify app. Without it, all the steps to make one.
function showSteps(again) {
  const verb = again ? 'Reconnect' : 'Connect';
  spotifySheet.querySelector('h2').textContent = `${verb} to Spotify`;
  spotifySheet.querySelector('.intro').textContent = again
    ? 'Your Spotify login has ended. Your Client ID is saved.'
    : 'To like songs from the sidebox, you’ll need to create a Spotify app once.';
  for (const step of spotifySheet.querySelectorAll('.first-time')) step.hidden = again;
  newApp.hidden = !again;
  spotifySheet.querySelector('.next').replaceChildren('Click ', bold(verb), ', then ', bold('Agree'), ' in the Spotify window.');
  connectButton.textContent = verb;
}

// The Client ID that the Mac kept is no good once its app is gone, so start over
function startOver() {
  showSteps(false);
  clientIdField.value = '';
  sheetProblem.textContent = '';
  spotifySheet.querySelector('[data-url]').focus();
}

function bold(text) {
  const b = document.createElement('b');
  b.textContent = text;
  return b;
}

async function connectSpotify() {
  const clientId = clientIdField.value.trim();
  if (!CLIENT_ID.test(clientId)) {
    sheetProblem.textContent = 'Check the Client ID in your app’s settings and paste it again.';
    return clientIdField.focus();
  }
  sheetProblem.textContent = '';
  const verb = connectButton.textContent;
  setConnecting(true);
  connectButton.textContent = 'Connecting…';
  try {
    await accountActions.onConnect(clientId);
    spotifySheet.close();
  } catch (error) {
    sheetProblem.textContent = error.message;
  } finally {
    connectButton.textContent = verb;
    setConnecting(false);
  }
}

function setConnecting(on) {
  connecting = on;
  for (const control of [connectButton, cancelButton, clientIdField]) control.disabled = on;
  renderAccountRows();
}
