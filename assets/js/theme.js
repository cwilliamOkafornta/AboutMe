/* Colour theme, applied before the page is drawn so it never flashes.
   Loaded as a small blocking script in <head>: the Content Security Policy only
   allows scripts from this site, so it cannot be inline. The visitor's choice
   (saved by the header button in site.js) wins; otherwise the system setting. */
(function () {
  "use strict";
  var theme = null;
  try {
    theme = window.localStorage.getItem("theme");
  } catch (e) {
    theme = null; // storage blocked (private mode, strict settings): follow the system
  }
  if (theme !== "light" && theme !== "dark") {
    theme = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  document.documentElement.setAttribute("data-theme", theme);
  // The browser's address bar on phones matches the header colour of the theme.
  var bar = document.querySelector('meta[name="theme-color"]');
  if (bar) bar.setAttribute("content", theme === "dark" ? "#20292C" : "#EAF2EF");
})();
