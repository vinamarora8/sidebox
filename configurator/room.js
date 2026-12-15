// Making room: where a widget lands when it's moved, and where the others go so that it fits.
//
// This is the only place that knows about the grid. Widgets come in and go out as they are in the
// layout (docs/protocol.md), in board pixels. No page code in here: tests/room.js runs it without a
// browser.

'use strict';

// 10x10 cells of 42px, with 28px between them and 24px around them
const CELLS = 10;
const PITCH_PX = 70;
const GAP_PX = 28;
const MARGIN_PX = 24;

const REACH = 3.2;      // a widget lands at most this far from where it's dropped, in cells
const MAX_TRIES = 60000; // stop looking for something better after this many

// What an arrangement costs. The cheapest one wins.
const COST_MOVED = 4;     // for each widget that moves at all...
const COST_PER_CELL = 1.5; // ...and for how far. Less for the round buttons: they matter less
const COST_PER_CELL_ROUND = 1;
const COST_ROW = 18;      // for each different y, so that things stay lined up in rows
const COST_OFF_TARGET = 12; // for each cell between the drop and where the widget lands

// A widget that isn't on the grid has an x and y in between cells, and takes up every cell it needs
const toCells = (widget) => ({
  x: (widget.x - MARGIN_PX) / PITCH_PX,
  y: (widget.y - MARGIN_PX) / PITCH_PX,
  w: Math.ceil((widget.w + GAP_PX) / PITCH_PX),
  h: Math.ceil((widget.h + GAP_PX) / PITCH_PX),
});
const toPx = (cell) => MARGIN_PX + cell * PITCH_PX;

const isRound = (box) => box.w === 2 && box.h === 2;

// Where a widget may start. Only at even columns, so that things line up (half the screen: 0 or 5).
function columns(box) {
  const step = box.w === CELLS / 2 ? box.w : 2;
  const all = [];
  for (let x = 0; x + box.w <= CELLS; x += step) all.push(x);
  return all;
}
function rows(box) {
  const all = [];
  for (let y = 0; y + box.h <= CELLS; y++) all.push(y);
  return all;
}

// Every place for a widget, nearest to (x, y) first. `distance(dx, dy)` says what near means.
function places(box, x, y, distance) {
  return columns(box)
    .flatMap((column) => rows(box).map((row) => ({ x: column, y: row, far: distance(column - x, row - y) })))
    .sort((a, b) => a.far - b.far);
}

// Moving the widget at `index`. The others make room, starting from where they are in `widgets`. Its
// own x and y only matter for step(), so it can also be a new one that isn't anywhere yet.
// All functions return all widgets again, in the same order, with a new x and y and everything else
// as it was. Or null, if there's no room.
function mover(widgets, index) {
  const boxes = widgets.map(toCells);
  const moved = boxes[index];
  const found = new Map(); // a drag asks for the same places again and again

  function arrangementAt(x, y) {
    const key = `${x},${y}`;
    if (!found.has(key)) found.set(key, arrange(boxes, index, x, y));
    return found.get(key);
  }
  // The cheapest arrangement with the widget at most `reach` cells from (x, y), which is in cells too.
  // Each cell between the two costs `costPerCell`.
  function cheapest(x, y, reach, costPerCell) {
    let best = null;
    let bestCost = Infinity;
    for (const place of places(moved, x, y, Math.hypot)) {
      const off = place.far * costPerCell;
      if (place.far > reach || off >= bestCost) break;
      const arrangement = arrangementAt(place.x, place.y);
      if (!arrangement || arrangement.cost + off >= bestCost) continue;
      best = arrangement;
      bestCost = arrangement.cost + off;
    }
    return best && result(best);
  }
  const result = ({ spots }) => widgets.map((widget, i) => ({ ...widget, x: toPx(spots[i].x), y: toPx(spots[i].y) }));

  return {
    // Dropped with its top left corner at (x, y), in board pixels. It lands close to that, but a
    // tidier arrangement may win over a closer one.
    near(x, y) {
      return cheapest((x - MARGIN_PX) / PITCH_PX, (y - MARGIN_PX) / PITCH_PX, REACH, COST_OFF_TARGET);
    },

    // Wherever it's the least trouble for the others
    anywhere() {
      return cheapest(0, 0, Infinity, 0);
    },

    // One step in a direction, (±1, 0) or (0, ±1): the first place that way where it fits
    step(dx, dy) {
      const along = (x, y) => (dx ? x : y);
      const across = (x, y) => (dx ? y : x);
      const ahead = places(moved, moved.x, moved.y, (x, y) => Math.hypot(along(x, y), across(x, y) * CELLS * CELLS))
        .filter(({ x, y }) => Math.sign(along(x - moved.x, y - moved.y)) === dx + dy);
      for (const { x, y } of ahead) {
        if (across(x, y) !== across(ahead[0].x, ahead[0].y)) break; // only straight ahead
        const arrangement = arrangementAt(x, y);
        if (arrangement) return result(arrangement);
      }
      return null;
    },
  };
}

function countBits(bits) {
  let count = 0;
  for (let rest = bits; rest; rest &= rest - 1) count++;
  return count;
}

// Put one box at (x, y), and find the cheapest way to place all the others around it. Tries their
// places one box after the other, biggest first, and gives up on a branch as soon as it costs more
// than the best one so far. Returns { spots: [{x, y}, ...], cost }, or null.
function arrange(boxes, pinned, pinnedX, pinnedY) {
  if (boxes.reduce((cells, { w, h }) => cells + w * h, 0) > CELLS * CELLS) return null;
  const taken = new Uint16Array(CELLS); // per row, one bit per column
  const spots = [];
  const bits = (box, x) => ((1 << box.w) - 1) << x;

  function isFree(box, x, y) {
    for (let row = y; row < y + box.h; row++) if (taken[row] & bits(box, x)) return false;
    return true;
  }
  // Takes the cells, or gives them back
  function flip(box, x, y) {
    for (let row = y; row < y + box.h; row++) taken[row] ^= bits(box, x);
  }
  // How many round buttons still fit. They only start at even columns, so this is exact.
  function roomForRound() {
    let count = 0;
    for (let x = 0; x < CELLS; x += 2) {
      let run = 0;
      for (let y = 0; y < CELLS; y++) {
        run = taken[y] & (0b11 << x) ? 0 : run + 1;
        if (run === 2) {
          count++;
          run = 0;
        }
      }
    }
    return count;
  }

  const queue = boxes
    .map((box, i) => {
      const perCell = isRound(box) ? COST_PER_CELL_ROUND : COST_PER_CELL;
      const options = places(box, box.x, box.y, (dx, dy) => Math.abs(dx) + Math.abs(dy))
        .map(({ x, y, far }) => ({ x, y, cost: far ? COST_MOVED + far * perCell : 0 }));
      return { i, box, options };
    })
    .filter(({ i }) => i !== pinned)
    .sort((a, b) => b.box.w * b.box.h - a.box.w * a.box.h);
  const roundFrom = queue.map((_, n) => queue.slice(n).filter(({ box }) => isRound(box)).length);

  let best = null;
  let bestCost = Infinity;
  let tries = MAX_TRIES;

  // `ys` has a bit for each different y so far. There will only be more of them, so their cost counts
  // from the start: that ends most of the bad branches early.
  function place(n, moves, ys) {
    const cost = moves + COST_ROW * countBits(ys);
    if (cost >= bestCost || --tries < 0) return;
    if (n === queue.length) {
      best = [...spots];
      bestCost = cost;
      return;
    }
    if (roomForRound() < roundFrom[n]) return;
    const { i, box, options } = queue[n];
    for (const option of options) {
      if (cost + option.cost >= bestCost) break;
      if (!isFree(box, option.x, option.y)) continue;
      flip(box, option.x, option.y);
      spots[i] = option;
      place(n + 1, moves + option.cost, ys | (1 << option.y));
      flip(box, option.x, option.y);
    }
  }

  spots[pinned] = { x: pinnedX, y: pinnedY };
  flip(boxes[pinned], pinnedX, pinnedY);
  place(0, 0, 1 << pinnedY);
  return best && { spots: best, cost: bestCost };
}
