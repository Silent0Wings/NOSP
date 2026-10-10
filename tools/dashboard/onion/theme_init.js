// Loaded in <head>: apply the saved or OS theme before first paint.

// Apply saved theme (or the OS preference) before first paint.
(function () {
  var theme = null;
  try { theme = localStorage.getItem("nosp-theme"); } catch (e) {}
  if (theme !== "light" && theme !== "dark") {
    theme = (window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches) ? "light" : "dark";
  }
  document.documentElement.setAttribute("data-theme", theme);
})();
