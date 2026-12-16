// Claude plan usage: the percent left of each limit, one row per limit

'use strict';

const USAGE_LEFT = { session: 58, weekly: 39, fable: 72 }; // percent of each Claude limit left
// Percent of each limit's window left: what would be left if usage were spread evenly. A fill that
// ends before the pace bar means that at this rate the limit runs out before it resets.
const PACE = { session: 40, weekly: 52, fable: 52 };

CATALOG.claude = { title: 'Claude', states: { usage: [{ type: 'claude' }] } };

WIDGETS.claude = (element, { state = { left: USAGE_LEFT, pace: PACE } }) => {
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
      const percent = state.left[row.dataset.limit];
      const pace = state.pace[row.dataset.limit];
      row.querySelector('.usage-value').textContent = `${percent}%`;
      row.querySelector('.usage-fill').style.width = `${percent}%`;
      row.querySelector('.usage-pace').style.left = `${pace}%`;
      row.querySelector('.usage-pace').style.transform = `translateX(-${pace}%)`; // stays on the bar at 0 and 100
    }
  };
};
