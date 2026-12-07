// The Claro/Oscuro switch in the header (base.html). Without JS each option is a link to
// /theme, which sets the cookie and comes back; with JS the theme changes in place, so an open
// row with unsaved changes is kept. CSS shows the theme from data-theme on <html>.
// Where the browser supports View Transitions, the old look cross-fades into the new one
// (timing in app.css); with reduced motion, or without support, it switches at once.
(() => {
  "use strict";

  const YEAR = 60 * 60 * 24 * 365;
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

  document.addEventListener("click", (event) => {
    const option = event.target.closest("[data-theme-set]");
    if (!option) return;
    event.preventDefault();
    const theme = option.dataset.themeSet;
    const root = document.documentElement;
    document.cookie = `theme=${theme}; path=/; max-age=${YEAR}; samesite=lax`;
    if (root.dataset.theme === theme) return;
    const apply = () => { root.dataset.theme = theme; };
    if (document.startViewTransition && !reducedMotion.matches) {
      document.startViewTransition(apply);
    } else {
      apply();
    }
  });
})();
