// Applies the saved colour theme and mode. Loaded on pages without script.js,
// such as /privacy, so they follow the choice made on the calculator.
(function () {
  const html = document.documentElement;
  html.setAttribute("data-theme", localStorage.getItem("theme") || "blueprint");
  html.setAttribute("data-mode", localStorage.getItem("mode") || "dark");
})();
