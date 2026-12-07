// Expandable student rows (templates/students/_rows.html). The server decides which row is
// open; this only adds comfort on top of plain links and forms:
// - a click anywhere on a summary row acts like its open/close chevron link;
// - before something replaces an open form with unsaved changes, ask first (texts come from
//   the form's data-confirm-discard / data-confirm-discard-label attributes);
// - opening and closing slide the panel (CSS .is-opening / .is-closing): the arrow flips as
//   soon as it's clicked, and a closing panel finishes sliding before the new rows go in;
// - after the rows are swapped, bring the open row (or the one just saved) into view.
(() => {
  "use strict";

  const ROWS_ID = "student-rows";
  const CLOSE_MS = 200; // matches the row-close animation in app.css
  const openRow = () => document.querySelector("tbody.student.is-open");
  const dirtyForm = () => document.querySelector("form[data-row-form][data-dirty]");

  document.addEventListener("click", (event) => {
    const row = event.target.closest("tr[data-row-toggle]");
    if (!row || event.target.closest("a, button, input, label, select, textarea")) return;
    if (window.getSelection()?.toString()) return; // selecting text, not clicking
    row.querySelector("[data-toggle]")?.click();
  });

  function markDirty(event) {
    const form = event.target.closest?.("form[data-row-form]");
    if (form) form.dataset.dirty = "true";
  }
  document.addEventListener("input", markDirty);
  document.addEventListener("change", markDirty);

  document.addEventListener("htmx:confirm", (event) => {
    const form = dirtyForm();
    const { elt, target, question } = event.detail;
    if (!form || question) return; // nothing to lose, or confirm.js asks its own question
    if (target?.id !== ROWS_ID) return; // e.g. the live comment preview
    if (elt === form) return; // saving the form itself
    event.preventDefault();
    const ask = window.appConfirm;
    const proceed = ask
      ? ask(form.dataset.confirmDiscard, form.dataset.confirmDiscardLabel)
      : Promise.resolve(window.confirm(form.dataset.confirmDiscard));
    proceed.then((ok) => ok && event.detail.issueRequest(true));
  });

  // Leaving the page (term switch, menu, reload) with unsaved changes: the browser asks.
  window.addEventListener("beforeunload", (event) => {
    if (dirtyForm()) event.preventDefault();
  });

  // The arrow flips right away, while the request runs.
  document.body.addEventListener("htmx:beforeRequest", (event) => {
    const link = event.detail.elt;
    if (!link.matches?.("[data-toggle]")) return;
    link.setAttribute("aria-expanded", link.getAttribute("aria-expanded") === "true" ? "false" : "true");
  });

  let openBefore = null; // id of the row that was open before the swap

  document.body.addEventListener("htmx:beforeSwap", (event) => {
    if (event.detail.target?.id !== ROWS_ID || !event.detail.shouldSwap) return;
    const row = openRow();
    openBefore = row?.id ?? null;
    if (!row) return;
    const next = document.createElement("template");
    next.innerHTML = event.detail.serverResponse;
    if (next.content.getElementById(row.id)?.classList.contains("is-open")) return; // stays open
    row.classList.add("is-closing");
    event.detail.swapOverride = `innerHTML swap:${CLOSE_MS}ms`;
  });

  document.body.addEventListener("htmx:afterSwap", (event) => {
    if (event.detail.target?.id !== ROWS_ID) return;
    const open = openRow();
    if (open && open.id !== openBefore) {
      // Newly opened: slide it in, then make sure the whole panel is in view.
      open.classList.add("is-opening");
      const done = (e) => {
        if (!e.target.classList.contains("edit-slide")) return; // another animation inside
        open.removeEventListener("animationend", done);
        open.classList.remove("is-opening");
        open.scrollIntoView({ block: "nearest", behavior: "smooth" });
      };
      open.addEventListener("animationend", done);
      return;
    }
    (open || document.querySelector("tbody.student.is-saved"))?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  });
})();
