/* BinaryStar dashboard — minimal shell helpers: nav/mobile + BSv2 helpers used by tools.
 * (Old app.js SSE/polling of /api/health|gate|stream retired.) */
(function () {
  "use strict";

  function esc(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function getJSON(url) {
    return fetch(url, { headers: { Accept: "application/json" } }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }
  window.BSv2 = { getJSON: getJSON, util: { esc: esc }, getState: function () { return null; }, onState: function () {}, onConn: function () {}, datasetBanner: function () {} };

  // sidebar env/version/commit from the small meta endpoint (no old health/gate/SSE)
  getJSON("/api/step4/meta").then(function (m) {
    var env = document.getElementById("app-env"); if (env) env.textContent = m.data_root || "data";
    var version = document.getElementById("app-version"); if (version) version.textContent = "v" + (m.version || "—");
    var commitEl = document.getElementById("app-commit");
    if (commitEl) {
      var commit = m.commit || "";
      commitEl.textContent = commit ? commit.slice(0, 8) : "—";
      commitEl.title = commit ? "当前运行代码 commit " + commit + " · 版本 v" + (m.version || "—") : "当前运行代码 commit（未知）";
    }
  }).catch(function () {});

  // Mobile drawer
  (function mobileNav() {
    var burger = document.getElementById("app-burger");
    var sidebar = document.getElementById("app-sidebar");
    var overlay = document.getElementById("app-overlay");
    if (!burger || !sidebar) return;
    function setOpen(open) {
      sidebar.classList.toggle("open", open);
      if (overlay) overlay.classList.toggle("show", open);
    }
    burger.onclick = function () { setOpen(!sidebar.classList.contains("open")); };
    if (overlay) overlay.onclick = function () { setOpen(false); };
    sidebar.addEventListener("click", function (ev) {
      if (ev.target.closest && ev.target.closest("a")) setOpen(false);
    });
  })();

  // Nav active state
  (function markNav() {
    var path = location.pathname.replace(/\/$/, "");
    document.querySelectorAll("#app-nav a").forEach(function (a) {
      var target = a.getAttribute("data-nav");
      if (!target) return;
      if (path === target || path.indexOf(target + "/") === 0) {
        a.classList.add("active");
        a.setAttribute("aria-current", "page");
      }
    });
  })();
})();
