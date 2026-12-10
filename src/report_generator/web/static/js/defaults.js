// "Restablecer" on each standard comment (templates/settings/comments.html): puts the band's
// default text (from <template data-default-text="<level>">) back in its box, on screen only;
// "Guardar cambios" stores it. The button is off while the box already holds the default.
// Without JS the button posts reset=<level> instead. No UI text here.
(() => {
  "use strict";

  // Compare like the server does: CRLF counts as one line break, outer whitespace is ignored.
  const clean = (text) => text.replace(/\r\n/g, "\n").trim();

  function parts(level) {
    return {
      button: document.querySelector(`[data-text-reset="${CSS.escape(level)}"]`),
      box: document.querySelector(`textarea[name="text:${CSS.escape(level)}"]`),
      fallback: document.querySelector(`template[data-default-text="${CSS.escape(level)}"]`),
    };
  }

  function sync(level) {
    const { button, box, fallback } = parts(level);
    if (button && box && fallback) button.disabled = clean(box.value) === clean(fallback.content.textContent);
  }

  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-text-reset]");
    if (!button) return;
    event.preventDefault();
    const { box, fallback } = parts(button.dataset.textReset);
    if (!box || !fallback) return;
    box.value = clean(fallback.content.textContent);
    // Counter (counter.js), unsaved-changes warning (unsaved.js) and this button all follow.
    box.dispatchEvent(new Event("input", { bubbles: true }));
    box.focus();
  });

  document.addEventListener("input", (event) => {
    const name = event.target.name ?? "";
    if (event.target instanceof HTMLTextAreaElement && name.startsWith("text:")) sync(name.slice(5));
  });

  document.querySelectorAll("[data-text-reset]").forEach((b) => sync(b.dataset.textReset));
})();
