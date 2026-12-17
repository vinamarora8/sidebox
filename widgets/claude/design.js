// Claude plan usage: the percent left of each limit, one row per limit. Or the percent used: the widget
// shows the numbers that it gets, and only they are different.

'use strict';

// The percent of each Claude limit, and its pace: where the percent would be if usage were spread evenly
// over the limit's window. At this rate, the limit runs out before it resets if the fill ends before the
// pace bar (left), or goes past it (used).
const USAGE = {
  left: { percent: { session: 58, weekly: 39, fable: 72 }, pace: { session: 40, weekly: 52, fable: 52 } },
  used: { percent: { session: 42, weekly: 61, fable: 28 }, pace: { session: 60, weekly: 48, fable: 48 } },
};

CATALOG.claude = {
  title: 'Claude',
  states: {
    'percent left': [{ type: 'claude' }],
    'percent used': [{ type: 'claude', state: USAGE.used }],
  },
};

EDITOR.claude = {
  name: 'Claude usage', about: 'What’s left to use',
  settings: [{
    rows: [{
      kind: 'switch', name: 'show_used', label: 'Show usage consumed', offByDefault: true,
      details: 'Fill usage limit bars from 0% to 100% used instead of draining the remaining allowance.',
    }],
  }],
  stateOf: ({ show_used }) => (show_used ? USAGE.used : USAGE.left),
};

WIDGETS.claude = (element, { state = USAGE.left }) => {
  const row = (limit, label) => `
    <div class="usage-row" data-limit="${limit}">
      <div class="usage-head"><span class="usage-label">${label}</span><span class="usage-value"></span></div>
      <div class="usage-bar" aria-hidden="true"><div class="usage-fill"></div></div>
      <div class="usage-pace" aria-hidden="true"></div>
    </div>`;
  element.innerHTML = `
    <section class="tile" aria-label="Claude usage">
      ${row('session', 'Session')}${row('weekly', 'Weekly')}${row('fable', 'Fable')}
    </section>`;

  return function render() {
    for (const row of element.querySelectorAll('.usage-row')) {
      const percent = state.percent[row.dataset.limit];
      const pace = state.pace[row.dataset.limit];
      row.querySelector('.usage-value').textContent = `${percent}%`;
      row.querySelector('.usage-fill').style.width = `${percent}%`;
      row.querySelector('.usage-pace').style.left = `${pace}%`;
      row.querySelector('.usage-pace').style.transform = `translateX(-${pace}%)`; // stays on the bar at 0 and 100
    }
  };
};
