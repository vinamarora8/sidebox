// Sample data: the default layout, for sample.js.
//
// It's a copy of the helper's, host/sidebox_host/default_layout.json, since a page that was opened with
// a double click can't read that. tools/check.sh compares them.

'use strict';

// Where each widget goes: its top left corner, in board pixels. Its size is in its
// stylesheet, in design/widgets/.
//
//   x:  24 .. 136 | 164 .............. 416 | 444 .............. 696           (720 wide)
//       rail        clock                    claude                           y  24..206
//       (y 24..556) player                                                    y 234..556
//
//   x:  24 .. 136 | 164 .. 276 | 304 .. 416 | 444 .. 556 | 584 .. 696
//       mute        macro        macro        macro        github             y 584..696
const LAYOUT = [
  { type: 'rail', x: 24, y: 24 },
  { type: 'mute', x: 24, y: 584 },
  { type: 'clock', x: 164, y: 24 },
  { type: 'claude', x: 444, y: 24 },
  { type: 'player', x: 164, y: 234 },
  { type: 'macro', id: 'mic', x: 164, y: 584 },
  { type: 'macro', id: 'awake', x: 304, y: 584 },
  { type: 'macro', id: 'screenshot', x: 444, y: 584 },
  { type: 'github', x: 584, y: 584 },
];
