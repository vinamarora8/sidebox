// sidebox design: the list of widgets. Every page that shows them loads them from here: the catalog
// (index.html) and the editor (in configurator/). Both have them in this order, so related ones are next to
// each other.

'use strict';

// Each is the name of two files in widgets/: a script and a stylesheet
const WIDGET_FILES = [
  'player',
  'volume',
  'clock',
  'claude',
  'github',
  'slack',
  'macro',
];

// Writes their tags into the page, right after the one of this script. So they're loaded as if the page had
// them itself: in this order, and before everything below. Scripts that are added in any other way would
// only run after the page's own.
{
  const folder = new URL('widgets/', document.currentScript.src);
  for (const name of WIDGET_FILES) {
    document.write(`<link rel="stylesheet" href="${folder}${name}.css"><script src="${folder}${name}.js"></script>`);
  }
}
