// Live character count under comment textareas (textarea[data-counter] + an element with
// data-counter-for="<textarea id>"). Texts come from its data-label-count / data-label-over
// attributes ({n} is the count); without JS the element keeps its static "Máximo…" text.
// The server re-checks the limit, and CRLF line breaks count as one character there too.
(() => {
  "use strict";

  function update(textarea) {
    const counter = document.querySelector(`[data-counter-for="${CSS.escape(textarea.id)}"]`);
    if (!counter) return;
    const max = Number(textarea.getAttribute("maxlength"));
    const n = textarea.value.replace(/\r\n/g, "\n").trim().length;
    const over = max > 0 && n > max;
    const label = over ? counter.dataset.labelOver : counter.dataset.labelCount;
    if (label) counter.textContent = label.replace("{n}", String(n));
    counter.classList.toggle("is-over", over);
  }

  function updateAll(root) {
    root.querySelectorAll("textarea[data-counter]").forEach(update);
  }

  document.addEventListener("input", (event) => {
    if (event.target instanceof HTMLTextAreaElement && event.target.matches("[data-counter]")) {
      update(event.target);
    }
  });
  // The comment block is swapped in by HTMX when switching to a custom comment.
  document.body.addEventListener("htmx:afterSwap", () => updateAll(document));
  updateAll(document);
})();
