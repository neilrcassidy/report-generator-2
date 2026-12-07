// Browser "leave this page?" warning for full-page forms marked data-warn-unsaved
// (the Comentarios page). Any input marks the form data-dirty (the server also renders it
// dirty when it re-shows a form with errors, since those values aren't saved); while one is
// dirty, leaving the page (links, reload, closing the tab) makes the browser ask, with its own
// text. Submitting the form clears it. Student rows have their own handling in rows.js.
(() => {
  "use strict";

  const SELECTOR = "form[data-warn-unsaved]";

  function markDirty(event) {
    const form = event.target.closest?.(SELECTOR);
    if (form) form.dataset.dirty = "true";
  }
  document.addEventListener("input", markDirty);
  document.addEventListener("change", markDirty);

  // On window, so it runs after confirm.js (on document): a submit it holds back for a
  // confirmation isn't really leaving, and if the question is cancelled the warning stays.
  window.addEventListener("submit", (event) => {
    if (!event.defaultPrevented && event.target.matches(SELECTOR)) delete event.target.dataset.dirty;
  });

  window.addEventListener("beforeunload", (event) => {
    if (document.querySelector(`${SELECTOR}[data-dirty]`)) event.preventDefault();
  });
})();
