/* Footer links to the staff pages, only those the signed-in person may open (GET /api/me/links).
   Include on any page with <script src="/staff/links.js" defer></script> and an element with
   id="stafflinks"; the page's language is taken from <html lang>. The server refuses each page to
   anyone without the right, so hiding a link here is convenience, not protection. */
(function () {
  function run() {
    var box = document.getElementById("stafflinks");
    if (!box) return;
    var lang = (document.documentElement.lang || "en").slice(0, 2);
    fetch("/api/me/links?lang=" + encodeURIComponent(lang), { credentials: "same-origin", cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : { links: [] }; })
      .then(function (d) {
        while (box.firstChild) box.removeChild(box.firstChild);
        if (!d.links || !d.links.length) { box.hidden = true; return; }
        var head = document.createElement("span");
        head.className = "staffhead";
        head.textContent = d.label;
        box.appendChild(head);
        d.links.forEach(function (l) {
          var a = document.createElement("a");
          a.href = l.href;
          a.textContent = l.label;
          if (location.pathname + location.hash === l.href) a.setAttribute("aria-current", "page");
          box.appendChild(a);
        });
        box.hidden = false;
      })
      .catch(function () { box.hidden = true; });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", run); else run();
  window.sxStaffLinks = run;   /* call again after a language change */
})();
