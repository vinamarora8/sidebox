// GitHub: how many notifications are in the inbox, as two badges on a button that opens it. What
// each one counts and its color are in the settings: the unread ones, the ones that are read but not done,
// both, or nothing, and then it's gone. At first, the top one is red for unread, and the bottom one yellow
// for read.

'use strict';

const NOTIFICATIONS = { unread: 2, read: 6, all: 8, off: null };
const GITHUB_BADGES = { top: NOTIFICATIONS.unread, top_color: 'red', bottom: NOTIFICATIONS.read, bottom_color: 'yellow' };
const BADGE_COLORS = {
  red: 'Red', orange: 'Orange', yellow: 'Yellow', green: 'Green', teal: 'Teal', blue: 'Blue', purple: 'Purple', pink: 'Pink',
};

// How many a badge shows with this option of its menu. One that there isn't is the default, like in the helper.
function notificationsIn(option, byDefault) {
  return NOTIFICATIONS[Object.hasOwn(NOTIFICATIONS, option?.value) ? option.value : byDefault];
}

CATALOG.github = {
  title: 'GitHub',
  states: {
    badges: [{ type: 'github' }],
    'no badges': [{ type: 'github', state: { ...GITHUB_BADGES, top: 0, bottom: 0 } }],
    '99+': [{ type: 'github', state: { ...GITHUB_BADGES, top: 128, bottom: 42 } }],
    'orange, green': [{ type: 'github', state: { ...GITHUB_BADGES, top_color: 'orange', bottom_color: 'green' } }],
    'teal, blue': [{ type: 'github', state: { ...GITHUB_BADGES, top_color: 'teal', bottom_color: 'blue' } }],
    'purple, pink': [{ type: 'github', state: { ...GITHUB_BADGES, top_color: 'purple', bottom_color: 'pink' } }],
  },
};

EDITOR.github = {
  name: 'GitHub', about: 'Your notifications',
  settings: [ // what else the menus have is in provider.py
    {
      title: 'Top right',
      rows: [
        { kind: 'menu', name: 'top_shows', label: 'Show', unset: 'Unread' },
        { kind: 'color', name: 'top_color', label: 'Color', colors: BADGE_COLORS, byDefault: 'red' },
      ],
    },
    {
      title: 'Bottom right',
      rows: [
        { kind: 'menu', name: 'bottom_shows', label: 'Show', unset: 'Read' },
        { kind: 'color', name: 'bottom_color', label: 'Color', colors: BADGE_COLORS, byDefault: 'yellow' },
      ],
    },
  ],
  stateOf: ({ top_shows, top_color, bottom_shows, bottom_color }) => ({
    top: notificationsIn(top_shows, 'unread'),
    top_color,
    bottom: notificationsIn(bottom_shows, 'read'),
    bottom_color,
  }),
};

// Font Awesome 5 brands, 46px tall
const GITHUB_ICON = '<svg width="44.56" height="46" viewBox="0 0 496 512" fill="currentColor" aria-hidden="true"><path d="M166 397Q166 401 161 401Q155 402 155 397Q155 394 160 394Q166 393 166 397ZM141 391Q146 392 145 396Q144 400 139 398Q133 397 134.5 393Q136 389 141 391ZM179 391Q184 391 184.5 394Q185 397 180 399Q175 400 174.5 396Q174 392 179 391ZM245 8Q313 8 371 40Q429 72 462.5 128Q496 184 496 252Q496 335 449.5 400.5Q403 466 328 491Q320 493 315.5 489Q311 485 311 479Q311 478 311 446.5Q311 415 311 395Q311 363 294 349Q316 346 328 344Q340 342 358 335Q376 328 385.5 317Q395 306 402 286Q409 266 409 238Q409 219 403 207Q397 195 383 180Q395 149 381 112Q371 109 354 115.5Q337 122 324 130L312 139Q281 130 248.5 130Q216 130 186 139Q181 135 172 129.5Q163 124 144.5 116.5Q126 109 117 112Q102 149 114 180Q91 205 91 238Q91 266 98 286Q105 306 114 317Q123 328 140 335Q157 342 169.5 344.5Q182 347 203 349Q190 361 187 383Q177 387 166.5 389Q156 391 140 385Q124 379 114 362Q108 351 98.5 344.5Q89 338 82 337L76 336Q54 336 74 351Q81 355 88 364Q95 373 98 380L102 388Q106 400 116 408Q126 416 138 418Q150 420 161 420Q172 420 179 419L186 418Q186 430 186.5 454Q187 478 187 479Q187 485 182.5 489Q178 493 170 491Q94 466 47 400.5Q0 335 0 252Q0 148 70.5 78Q141 8 245 8ZM97 353Q99 351 102 354Q105 357 103 359Q101 361 98 358Q95 355 97 353ZM86 345Q88 343 91 344Q94 346 93 348Q92 351 89 349Q85 347 86 345ZM119 380Q121 377 125 381Q129 385 127 388Q124 391 120 387Q116 383 119 380ZM107 366Q110 363 113 368Q116 372 113 374Q110 376 107.5 371.5Q105 367 107 366Z"/></svg>';

WIDGETS.github = (element, { state = { ...GITHUB_BADGES }, send }) => {
  element.innerHTML = `
    <button class="btn glass" aria-label="GitHub notifications">
      ${GITHUB_ICON}<span class="badge" data-corner="top"></span><span class="badge" data-corner="bottom"></span>
    </button>`;
  onTap(element.querySelector('.btn'), () => send('github.open'));

  return function render() {
    for (const badge of element.querySelectorAll('.badge')) {
      const { corner } = badge.dataset;
      showCount(badge, state[corner]);
      badge.dataset.color = state[`${corner}_color`];
    }
  };
};
