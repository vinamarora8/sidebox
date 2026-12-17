// How the page draws its part of the window: in the app's colors, below its title bar, and dimmed while
// another window is in front.
//
// It runs before the page is drawn, so that it never shows up in other colors first.

'use strict';

function applyLook() {
  const { titleBar, left, right, active, colors } = sidebox.look;
  const root = document.documentElement;
  const variables = {
    '--title-bar': `${titleBar}px`,
    '--left': `${left}px`,
    '--right': `${right}px`,
    '--window': colors.window,
    '--separator': colors.separator,
    '--accent': colors.accent,
    '--sidebar': active ? colors.sidebar : colors.sidebarInactive,
  };
  for (const [name, value] of Object.entries(variables)) root.style.setProperty(name, value);
  root.classList.toggle('inactive', !active);
}

if (window.sidebox) {
  sidebox.onlook = applyLook;
  applyLook();
}
