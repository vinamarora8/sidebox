// Stands in for the Mac when nothing else does, so that the page also works in a plain browser.
// It starts with the default layout, and forgets everything when the page is closed.
//
// What each function is for is in README.md.

'use strict';

window.sidebox ??= (() => {
  // LAYOUT has no sizes: those are in the stylesheets, so measure them there
  function withSize(widget) {
    const { element } = createWidget(widget.type, { id: widget.id });
    document.body.append(element);
    const { offsetWidth: w, offsetHeight: h } = element;
    element.remove();
    return { ...widget, w, h };
  }
  const defaultLayout = { widgets: LAYOUT.map(withSize) };
  let layout = defaultLayout;
  const { robots, bakery, garden } = WORKSPACE_ICONS;
  const choices = {
    slack: {
      workspace: [
        { value: 'T0SAMPLE1', label: 'Robot Club', icon: workspaceIconUrl(robots) },
        { value: 'T0SAMPLE2', label: 'Night Bakery', icon: workspaceIconUrl(bakery) },
        {
          value: 'T0SAMPLE3', label: 'Roof Garden', icon: workspaceIconUrl(garden),
          icon_with_white: workspaceIconUrl({ ...garden, bg: '#fff' }),
        },
      ],
    },
  };
  const images = new Map(); // by name
  return {
    get: async () => ({ layout, defaultLayout, choices, connected: true }),
    save: async (next) => { layout = next; },
    saveImage: async (png) => {
      const name = `${images.size + 1}.png`;
      images.set(name, png);
      return name;
    },
    image: async (name) => images.get(name) ?? null,
  };
})();
