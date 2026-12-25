// The layout: changing it, undo, and keeping it in step with the file on the Mac.
//
// It talks to the Mac only through `sidebox` (see README.md). No page code in here: it says when
// there's something new to show, and editor.js shows it.

'use strict';

const UPDATING_MS = 450; // how long `updating` stays at least, so that it can be read

class Store {
  // Layouts are never changed, only replaced: the same one can be shown, saved, and in #undo
  layout = null;        // null until we have one
  defaultLayout = null; // null until the first answer
  connected = true;
  helper = { kind: 'sidebox' };
  firmware = null;
  choices = {};         // what the menus in the settings offer (see README.md)
  accounts = {};        // the ones that the Mac has for the helper, by name
  setup = null;         // of a new board (see setup.js)
  saveError = '';
  fileError = '';       // what's wrong with the file. Only a reset is possible until it's fixed

  #undo = [];
  #onFile = null;       // what's in the file, as far as we know. Null if that's not a layout
  #unsaved = false;     // `layout` is still on its way to the file, or didn't get there
  #updatingTimer = null;
  #queue = Promise.resolve();
  #reads = 0;           // how many answers from the Mac are still on their way
  #mac;
  #onReplaced;
  #onUpdate;

  // onReplaced()   the layout is another one now, and not because of a change from here. Or it can't
  //                be read anymore
  // onUpdate()     anything in here may be different
  constructor(mac, { onReplaced, onUpdate }) {
    this.#mac = mac;
    this.#onReplaced = onReplaced;
    this.#onUpdate = onUpdate;
  }

  get canChange() { return this.layout !== null && !this.fileError; }
  get canUndo() { return this.#undo.length > 0 && !this.fileError; }
  // With a mistake in the file it's always possible, since it replaces the file
  get canReset() { return this.defaultLayout !== null && (this.fileError !== '' || !same(this.#afterReset(), this.layout)); }
  get updating() { return this.#updatingTimer !== null || (this.#unsaved && !this.saveError); }

  /* --- Changing it --- */

  change(next) {
    const isNew = !same(next, this.layout);
    if (isNew && this.layout) this.#undo.push(this.layout);
    this.layout = next;
    if (isNew || this.fileError) this.save();
    else this.#onUpdate();
  }

  undo() {
    if (!this.canUndo) return;
    this.layout = this.#undo.pop();
    this.save();
  }

  reset() {
    if (this.canReset) this.change(this.#afterReset());
  }

  // The default layout, with the fields that it doesn't have kept from the current one
  #afterReset() {
    const now = new Map(this.layout?.widgets.map((widget) => [keyOf(widget), widget]));
    const widgets = this.defaultLayout.widgets.map((widget) =>
      onPage({ ...now.get(keyOf(widget)), ...widget }, pageOf(widget))); // no `page` means the first one
    return { ...this.defaultLayout, ...this.layout, widgets };
  }

  /* --- To and from the Mac --- */

  // Both wait for their turn, so that an answer is never older than what was saved last. Resolves once
  // it's read.
  read() {
    this.#reads += 1;
    return this.#enqueue(() => this.#read().finally(() => { this.#reads -= 1; }));
  }

  // Do something to the layout that's in the file now, not to one that an answer is about to replace
  afterReading(action) {
    if (this.#reads === 0) action();
    else this.#enqueue(() => this.afterReading(action));
  }

  save() {
    this.#unsaved = true;
    clearTimeout(this.#updatingTimer);
    this.#updatingTimer = setTimeout(() => {
      this.#updatingTimer = null;
      this.#onUpdate();
    }, UPDATING_MS);
    this.#enqueue(() => this.#write());
    this.#onUpdate();
  }

  #enqueue(task) {
    this.#queue = this.#queue.then(task).catch(reportError);
    return this.#queue;
  }

  async #read() {
    let state;
    try {
      state = await this.#mac.get();
    } catch (error) {
      const { connected, helper, firmware, defaultLayout, choices, accounts, setup } = this;
      state = { connected, helper, firmware, defaultLayout, choices, accounts, setup, error: error.message };
    }
    this.connected = state.connected;
    this.helper = state.helper;
    this.firmware = state.firmware;
    this.defaultLayout = state.defaultLayout;
    this.choices = state.choices;
    this.accounts = state.accounts;
    this.setup = state.setup;
    this.fileError = state.error ?? '';
    if (this.fileError) {
      this.#onFile = null;
      this.#onReplaced();
    } else if (same(state.layout, this.layout)) {
      this.#onFile = this.layout;
      this.#unsaved = false;
      this.saveError = '';
    } else if (!same(state.layout, this.#onFile)) {
      this.#adopt(state.layout);
    }
    this.#onUpdate();
  }

  // The file has a layout that isn't from here. Going back past it would throw that one away, so undo
  // starts over. Only what never got saved can still be brought back.
  #adopt(next) {
    this.#undo = this.#unsaved ? [this.layout] : [];
    this.layout = this.#onFile = next;
    this.#unsaved = false;
    this.saveError = '';
    this.#onReplaced();
  }

  async #write() {
    if (!this.#unsaved) return; // an earlier write already had it
    const next = this.layout;
    try {
      await this.#mac.save(next);
      this.#onFile = next;
      this.#unsaved = this.layout !== next;
      this.saveError = this.fileError = '';
    } catch (error) {
      this.saveError = error.message;
    }
    this.#onUpdate();
  }
}

// Two layouts with the same content. The order of the fields doesn't matter, but that of the
// widgets does.
function same(a, b) {
  const sorted = (_, value) => (value && typeof value === 'object' && !Array.isArray(value)
    ? Object.fromEntries(Object.entries(value).sort(([x], [y]) => (x < y ? -1 : 1)))
    : value);
  return JSON.stringify(a, sorted) === JSON.stringify(b, sorted);
}
