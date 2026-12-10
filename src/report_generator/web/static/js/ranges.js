// Grade range editor on the Comentarios page (templates/settings/comments.html).
// Each handle is a plain <input type="range"> holding where a band starts (the first band always
// starts at 0). This keeps handles from crossing (every band keeps at least one point) and
// updates the coloured segments and every range number on the page while dragging.
// The server validates again on save. No UI text here: only numbers are written.
(() => {
  "use strict";

  const editor = document.querySelector("[data-range-editor]");
  if (!editor) return;
  const handles = [...editor.querySelectorAll("[data-handle]")];
  const segments = [...editor.querySelectorAll("[data-seg]")]; // lowest band first
  const reset = editor.querySelector("[data-range-reset]");

  function setText(selector, value) {
    document.querySelectorAll(selector).forEach((el) => { el.textContent = value; });
  }

  function update(moved) {
    if (moved >= 0) {
      const handle = handles[moved];
      const low = (moved === 0 ? 0 : Number(handles[moved - 1].value)) + 1;
      const high = moved === handles.length - 1 ? 100 : Number(handles[moved + 1].value) - 1;
      handle.value = String(Math.min(high, Math.max(low, Number(handle.value))));
    }
    const starts = [0, ...handles.map((h) => Number(h.value))];
    segments.forEach((segment, i) => {
      const from = starts[i];
      const next = i + 1 < starts.length ? starts[i + 1] : 101; // last band ends at 100
      segment.style.setProperty("--from", from);
      segment.style.setProperty("--to", Math.min(next, 100));
      const key = segment.dataset.seg;
      setText(`[data-range-min="${key}"]`, from);
      setText(`[data-range-max="${key}"]`, next - 1);
    });
    // "Restablecer rangos" has something to do only while a handle is off its default.
    if (reset) reset.disabled = handles.every((h) => h.value === h.dataset.default);
  }

  // "Restablecer rangos": back to the defaults on screen only; "Guardar cambios" stores it.
  // All handles move at once (no clamping against neighbours that are still moving).
  reset?.addEventListener("click", (event) => {
    event.preventDefault();
    for (const handle of handles) handle.value = handle.dataset.default;
    update(-1);
    // Tell the page there's an unsaved change (unsaved.js), as if a handle had been dragged.
    handles[0]?.dispatchEvent(new Event("input", { bubbles: true }));
  });

  editor.addEventListener("input", (event) => {
    const index = handles.indexOf(event.target);
    if (index >= 0) update(index);
  });
  update(-1);
})();
