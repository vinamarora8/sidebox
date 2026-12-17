// Clock: the time, and the date under it. It shows the real time, as of the last render().

'use strict';

CATALOG.clock = { title: 'Clock', states: { now: [{ type: 'clock' }] } };

EDITOR.clock = { name: 'Clock', about: 'Time and date' };

WIDGETS.clock = (element) => {
  element.innerHTML = `
    <section class="tile" aria-label="Clock">
      <div class="clock-time"></div>
      <div class="clock-date"></div>
    </section>`;
  const box = element.querySelector('.clock-time');
  const date = element.querySelector('.clock-date');

  // 12-hour time with no leading zero and no AM/PM. Only the digits that changed roll in.
  return function render() {
    const now = new Date();
    const time = `${now.getHours() % 12 || 12}:${String(now.getMinutes()).padStart(2, '0')}`;
    while (box.children.length > time.length) box.lastElementChild.remove();
    [...time].forEach((char, i) => {
      const span = box.children[i] ?? box.appendChild(document.createElement('span'));
      if (span.textContent === char) return;
      span.textContent = char;
      span.classList.toggle('colon', char === ':');
      span.style.animationDelay = `${i * 45}ms`;
      replay(span, 'roll');
    });
    date.textContent = now.toLocaleDateString('en-US', { weekday: 'long', month: 'short', day: 'numeric' });
  };
};
