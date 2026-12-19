/* Batman Belediyesi Yalın Web Portalı — Minimal Vanilla JS Yardımcıları */

document.addEventListener("DOMContentLoaded", function () {
  const copyButtons = document.querySelectorAll("[data-copy-target]");
  copyButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      const targetId = button.getAttribute("data-copy-target");
      const targetEl = document.getElementById(targetId);
      if (!targetEl) return;

      const textToCopy = targetEl.textContent.trim();
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(textToCopy).then(function () {
          const original = button.textContent;
          button.textContent = "Kopyalandı";
          setTimeout(function () {
            button.textContent = original;
          }, 1800);
        });
      }
    });
  });

  const printButtons = document.querySelectorAll("[data-print-summary]");
  printButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      window.print();
    });
  });
});
