// Slack: a button that opens Slack, in the workspace that's in its settings. The badge is how many
// mentions and direct messages are unread there, or in all workspaces if it has none.
//
// A button with a workspace shows that one's own icon, and the others Slack's logo. So does one whose
// icon the Mac doesn't have (it's offline, or the icon is gone).
//
// The user's own image takes the place of either. It's as big as fits, and otherwise shown as it is.
//
// An icon or image has a small Slack logo in a corner, since nothing else says that the button is for Slack.

'use strict';

const SLACK_UNREAD = { all: 5, one: 2 }; // in all workspaces, and in one of them

// Made-up icons, standing in for what the Mac sends: two circles in a 68x68 box
const WORKSPACE_ICONS = {
  robots: { bg: '#f2c14e', circles: [[22, 34, 9, '#27303f'], [46, 34, 9, '#27303f']] },
  bakery: { bg: '#2b2f6b', circles: [[34, 34, 20, '#f6e7c8'], [43, 28, 17, '#2b2f6b']] },
};

// Stands in for an image that the user chose, which can have any shape
const OWN_IMAGE = svgUrl('0 0 90 60', '<path d="M0 0H90V60H0Z" fill="#e8956d"/><path d="M0 60 30 18 50 44 62 30 90 60Z" fill="#27303f"/>');

CATALOG.slack = {
  title: 'Slack',
  states: {
    badge: [{ type: 'slack' }],
    'no badge': [{ type: 'slack', state: { count: 0 } }],
    '99+': [{ type: 'slack', state: { count: 128 } }],
    icon: [{ type: 'slack', state: { count: SLACK_UNREAD.one, icon: 'robots' } }],
    'icon, no badge': [{ type: 'slack', state: { count: 0, icon: 'robots' } }],
    'another icon': [{ type: 'slack', state: { count: SLACK_UNREAD.one, icon: 'bakery' } }],
    'your own image': [{ type: 'slack', state: { count: SLACK_UNREAD.one, image: OWN_IMAGE } }],
  },
};

EDITOR.slack = {
  name: 'Slack', about: 'Opens a workspace',
  settings: [{
    rows: [
      {
        kind: 'menu', name: 'workspace', label: 'Workspace', unset: 'All workspaces',
        details: 'Choose one to count only its notifications, and to open it with a tap.',
      },
      { kind: 'image', name: 'image', label: 'Icon' },
    ],
  }],
  // Without a workspace, the badge counts all of them. One has no `icon` if the Mac doesn't have it.
  stateOf: ({ workspace, image }) => ({
    count: workspace ? SLACK_UNREAD.one : SLACK_UNREAD.all,
    image: image ?? workspace?.icon,
  }),
};

// Font Awesome 5 brands, 46px tall
const SLACK_LOGO = '<svg width="40.25" height="46" viewBox="0 0 448 512" fill="currentColor" aria-hidden="true"><path d="M94 315Q94 335 80 348.5Q66 362 47 362Q28 362 14 348.5Q0 335 0 315.5Q0 296 14 282Q28 268 47 268H94ZM118 315Q118 296 131.5 282Q145 268 164.5 268Q184 268 198 282Q212 296 212 315V433Q212 452 198 466Q184 480 164.5 480Q145 480 131.5 466Q118 452 118 433ZM165 126Q145 126 131.5 112Q118 98 118 79Q118 60 131.5 46Q145 32 164.5 32Q184 32 198 46Q212 60 212 79V126ZM165 150Q184 150 198 163.5Q212 177 212 196.5Q212 216 198 230Q184 244 165 244H47Q28 244 14 230Q0 216 0 197Q0 184 6.5 173Q13 162 23.5 156Q34 150 47 150ZM354 197Q354 177 368 163.5Q382 150 401 150Q420 150 434 163.5Q448 177 448 196.5Q448 216 434 230Q420 244 401 244H354ZM330 197Q330 216 316.5 230Q303 244 283.5 244Q264 244 250 230Q236 216 236 197V79Q236 60 250 46Q264 32 283 32Q296 32 307 38.5Q318 45 324 55.5Q330 66 330 79ZM283 386Q303 386 316.5 400Q330 414 330 433Q330 452 316.5 466Q303 480 283.5 480Q264 480 250 466Q236 452 236 433V386ZM283 362Q264 362 250 348.5Q236 335 236 315.5Q236 296 250 282Q264 268 283 268H401Q420 268 434 282Q448 296 448 315.5Q448 335 434 348.5Q420 362 401 362Z"/></svg>';

function workspaceIconUrl({ bg, circles }) {
  return svgUrl('0 0 68 68', `<rect width="68" height="68" fill="${bg}"/>` +
    circles.map(([x, y, r, color]) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${color}"/>`).join(''));
}

function svgUrl(viewBox, content) {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${viewBox}">${content}</svg>`;
  return `data:image/svg+xml,${encodeURIComponent(svg)}`;
}

WIDGETS.slack = (element, { state = { count: SLACK_UNREAD.all }, send }) => {
  element.innerHTML = `
    <button class="btn glass" aria-label="Slack">
      ${SLACK_LOGO}<span class="workspace-icon"></span><span class="slack-mark">${SLACK_LOGO}</span><span class="badge"></span>
    </button>`;
  onTap(element.querySelector('.btn'), () => send('slack.open'));
  return function render() {
    const icon = WORKSPACE_ICONS[state.icon];
    const image = state.image ?? (icon && workspaceIconUrl(icon));
    element.classList.toggle('has-icon', Boolean(image));
    element.querySelector('.workspace-icon').style.backgroundImage = image ? `url("${image}")` : '';
    showCount(element.querySelector('.badge'), state.count);
  };
};
