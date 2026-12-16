// Tests for room.js: every widget, dropped everywhere, from many layouts. No matter what, all
// widgets have to be on the grid afterwards, without overlaps.
//
//   osascript -l JavaScript configurator/tests/room.js     (from the top of the repo)
//
// macOS runs this by itself, so it needs no Node.

'use strict';

ObjC.import('Foundation');

function readFile(path) {
  const text = $.NSString.stringWithContentsOfFileEncodingError(path, $.NSUTF8StringEncoding, null);
  if (text.isNil()) throw new Error(`can't read ${path}: run this from the top of the repo`);
  return text.js;
}
// What a page script defines, by name
const load = (path, names) => new Function(`${readFile(path)}\nreturn { ${names} };`)();
const widgetsIn = (path) => JSON.parse(readFile(path)).widgets;

const { mover } = load('configurator/room.js', 'mover');
const { LAYOUT } = load('configurator/sample-layout.js', 'LAYOUT');
const DEFAULT = widgetsIn('host/sidebox_host/default_layout.json');

const STEPS = [[-1, 0], [1, 0], [0, -1], [0, 1]];

function assert(ok, what, ...details) {
  if (!ok) throw new Error([what, ...details.map((detail) => JSON.stringify(detail))].join('\n  '));
}

/* --- Layouts to start from ------------------------------------------------------------------ */

// Always the same "random" numbers, 0 to 1
function makeRandom(seed) {
  let state = seed;
  return () => {
    state = (state * 16807) % 2147483647;
    return state / 2147483647;
  };
}

// Layouts you get by moving things around for a while
function shuffled(widgets, moves) {
  const random = makeRandom(1);
  let now = widgets;
  for (let i = 0; i < moves; i++) {
    const index = Math.floor(random() * now.length);
    now = mover(now, index).near(random() * 720, random() * 720) ?? now;
  }
  return now;
}

const box = (type, x, y, w, h, more) => ({ type, x, y, w, h, ...more });
const round = (n, x, y) => box('macro', x, y, 112, 112, { id: `m${n}` });

const LAYOUTS = {
  default: DEFAULT,
  flipped: widgetsIn('sim/layouts/flipped.json'),
  few: widgetsIn('sim/layouts/few.json'),
  unknown: widgetsIn('sim/layouts/unknown.json'),
  'shuffled 10': shuffled(DEFAULT, 10),
  'shuffled 50': shuffled(DEFAULT, 50),
  'shuffled 200': shuffled(DEFAULT, 200),
  'alone': [box('clock', 24, 24, 252, 182)],
  'two halves': [box('left', 24, 24, 322, 672), box('right', 374, 24, 322, 672)],
  // Nothing here is on the grid
  'by hand': [
    box('player', 3, 7, 532, 322, { note: 'keep me', muted: false, level: 3, gone: null }),
    box('clock', 11, 347, 252, 182), box('rail', 600, 1, 112, 532), box('mute', 301, 608, 112, 112),
  ],
  // Sizes that aren't on the grid, and small ones
  'odd sizes': [
    box('a', 0, 0, 100, 43), box('b', 101, 0, 253, 181), box('c', 0, 300, 1, 1), box('d', 24, 584, 42, 42),
    box('e', 400, 400, 182, 42), round(1, 600, 600),
  ],
};

const rowsOfButtons = (count, pitch, margin) => Array.from({ length: count * count }, (_, i) =>
  round(i, margin + pitch * (i % count), margin + pitch * Math.floor(i / count)));
const FULL_OF_BUTTONS = rowsOfButtons(5, 140, 24);
// These are fine in the file, but can't be on the grid
const OFF_THE_GRID = {
  'too many': rowsOfButtons(6, 120, 0),
  'too big': [box('all', 0, 0, 720, 700), box('tiny', 0, 710, 10, 10)],
};

/* --- What has to hold ----------------------------------------------------------------------- */

function overlap(a, b) {
  return a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
}

function checkResult(before, after, what) {
  assert(after.length === before.length, 'a widget is missing', what, after);
  after.forEach((widget, i) => {
    const { x, y } = widget;
    assert(JSON.stringify({ ...before[i], x, y }) === JSON.stringify(widget), 'a widget changed', what, before[i], widget);
    assert(x >= 24 && y >= 24 && x + widget.w <= 696 && y + widget.h <= 696, 'off the screen', what, widget);
    const step = widget.w > 252 && widget.w <= 322 ? 350 : 140; // half the screen, or every second column
    assert((x - 24) % step === 0 && (y - 24) % 70 === 0, 'not on the grid', what, widget);
    for (const other of after.slice(0, i)) assert(!overlap(widget, other), 'overlap', what, widget, other);
  });
}

// Is there any way to place them all, with the one at `index` at (x, y)? The slow and obvious way,
// to check that "no room" is really true.
function isPossible(widgets, index, x, y) {
  const at = (widget, left, top) => ({ ...widget, x: left, y: top });
  const rest = widgets.filter((_, i) => i !== index).sort((a, b) => b.w * b.h - a.w * a.h);
  const placed = [at(widgets[index], x, y)];
  function place(n, from) {
    if (n === rest.length) return true;
    const widget = rest[n];
    const spots = [];
    const step = widget.w > 252 && widget.w <= 322 ? 350 : 140;
    for (let top = 24; top + widget.h <= 696; top += 70) {
      for (let left = 24; left + widget.w <= 696; left += step) spots.push([left, top]);
    }
    // Of two with the same size, the second one never has to go before the first
    const same = n > 0 && rest[n - 1].w === widget.w && rest[n - 1].h === widget.h;
    for (let i = same ? from : 0; i < spots.length; i++) {
      const next = at(widget, ...spots[i]);
      if (placed.some((other) => overlap(next, other))) continue;
      placed.push(next);
      if (place(n + 1, i + 1)) return true;
      placed.pop();
    }
    return false;
  }
  return place(0, 0);
}

/* --- Tests ---------------------------------------------------------------------------------- */

const TESTS = {
  'the sample data and the helper have the same default layout'() {
    const places = DEFAULT.map(({ w, h, ...place }) => place);
    const sorted = (list) => list.map(({ type, id, x, y }) => JSON.stringify({ type, id, x, y })).sort().join();
    assert(sorted(LAYOUT) === sorted(places), 'sample-layout.js and default_layout.json differ', LAYOUT, places);
  },

  'every widget, dropped everywhere'() {
    let drops = 0;
    for (const [name, widgets] of Object.entries(LAYOUTS)) {
      const original = JSON.stringify(widgets);
      widgets.forEach((widget, index) => {
        const { near } = mover(widgets, index);
        // Also in between cells, and off the screen
        for (let x = -116; x <= 724; x += 35) {
          for (let y = -116; y <= 724; y += 35) {
            const after = near(x, y);
            drops++;
            if (!after) continue;
            const what = { name, widget, x, y };
            checkResult(widgets, after, what);
            const far = Math.hypot(after[index].x - x, after[index].y - y) / 70;
            assert(far <= 3.2, 'it lands too far away', what, after[index]);
          }
        }
      });
      assert(JSON.stringify(widgets) === original, 'the layout from before was changed', name);
    }
    return `${drops} drops`;
  },

  'every widget, one step in every direction'() {
    for (const [name, widgets] of Object.entries(LAYOUTS)) {
      widgets.forEach((widget, index) => {
        for (const [dx, dy] of STEPS) {
          const after = mover(widgets, index).step(dx, dy);
          if (!after) continue;
          const what = { name, widget, dx, dy };
          checkResult(widgets, after, what);
          const { x, y } = after[index];
          const [along, across] = dx ? [x - widget.x, y - widget.y] : [y - widget.y, x - widget.x];
          assert(Math.sign(along) === dx + dy, 'the wrong way', what, after[index]);
          assert(Math.abs(across) <= (dx ? 70 : 140), 'sideways', what, after[index]);
        }
      });
    }
  },

  'it says that there is no room only if there is none'() {
    let without = 0;
    for (const [name, widgets] of Object.entries(LAYOUTS)) {
      widgets.forEach((widget, index) => {
        const { near } = mover(widgets, index);
        for (let x = 24; x <= 696; x += 70) {
          for (let y = 24; y <= 696; y += 70) {
            if (near(x, y)) continue;
            without++;
            for (let left = 24; left + widget.w <= 696; left += 140) {
              for (let top = 24; top + widget.h <= 696; top += 70) {
                if (Math.hypot(left - x, top - y) > 3.2 * 70) continue;
                assert(!isPossible(widgets, index, left, top), 'there is room', { name, widget, x, y, left, top });
              }
            }
          }
        }
      });
    }
    return `${without} times`;
  },

  'dropped where it was, nothing moves'() {
    for (const name of ['default', 'flipped', 'shuffled 200', 'two halves']) {
      const widgets = LAYOUTS[name];
      widgets.forEach((widget, index) => {
        const after = mover(widgets, index).near(widget.x + 10, widget.y - 10);
        assert(JSON.stringify(after) === JSON.stringify(widgets), 'something moved', name, widget);
      });
    }
  },

  'a button dropped on another one swaps with it'() {
    const index = (id) => DEFAULT.findIndex((widget) => widget.id === id);
    const [mic, screenshot] = [index('mic'), index('screenshot')];
    const after = mover(DEFAULT, mic).near(DEFAULT[screenshot].x, DEFAULT[screenshot].y);
    const want = DEFAULT.map((widget, i) => ({ ...widget, x: DEFAULT[{ [mic]: screenshot, [screenshot]: mic }[i] ?? i].x }));
    assert(JSON.stringify(after) === JSON.stringify(want), 'not a swap', after);
  },

  'a new widget goes wherever there is room'() {
    for (const widget of DEFAULT) {
      const others = DEFAULT.filter((each) => each !== widget);
      const { x, y, ...added } = widget;
      const after = mover([...others, added], others.length).anywhere();
      assert(JSON.stringify(after) === JSON.stringify([...others, { ...added, x, y }]), 'not in the only gap', widget, after);
    }
    const button = { type: 'macro', id: 'new', w: 112, h: 112 };
    const full = mover([...DEFAULT, button], DEFAULT.length);
    assert(full.anywhere() === null && full.near(24, 24) === null, 'the screen is full');
    const [first] = mover([button], 0).anywhere();
    assert(first.x === 24 && first.y === 24, 'not at the top left of an empty screen', first);
  },

  'a screen full of buttons'() {
    const [from, to] = [12, 24]; // only one: this takes ~1s
    const { x, y } = FULL_OF_BUTTONS[to];
    const after = mover(FULL_OF_BUTTONS, from).near(x, y);
    assert(after, 'there is room');
    checkResult(FULL_OF_BUTTONS, after, 'full of buttons');
    assert(after[from].x === x && after[from].y === y, 'not where it was dropped', after[from]);
  },

  'with no way to put everything on the grid, nothing moves'() {
    for (const [name, widgets] of Object.entries(OFF_THE_GRID)) {
      assert(mover(widgets, 0).near(24, 24) === null, 'it moved', name);
      for (const [dx, dy] of STEPS) assert(mover(widgets, 0).step(dx, dy) === null, 'it moved', name);
    }
  },
};

for (const [name, test] of Object.entries(TESTS)) {
  let result;
  try {
    result = test();
  } catch (error) {
    throw new Error(`FAIL: ${name}: ${error.message}`);
  }
  console.log(`  ok: ${name}${result ? ` (${result})` : ''}`);
}
