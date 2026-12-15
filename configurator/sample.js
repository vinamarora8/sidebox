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
  return {
    get: async () => ({ layout, defaultLayout, connected: true }),
    save: async (next) => { layout = next; },
  };
})();
