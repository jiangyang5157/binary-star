/* BinaryStar dashboard — shell: shared helpers, state bus (SSE + polling), nav. */
(function () {
  "use strict";

  var POLL_MS = 5000;

  /* ── Helpers ────────────────────────────────────────── */
  function parseDate(value) {
    if (!value) return null;
    var str = String(value).trim();
    if (!str) return null;
    // Already carries a timezone (Z or +HH:MM) — parse as-is.
    if (/[zZ]$/.test(str) || /[+-]\d{2}:\d{2}$/.test(str)) return new Date(str);
    return new Date(str + "Z");
  }

  function esc(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function money(v) {
    if (v == null || !isFinite(v)) return "—";
    return "$" + Number(v).toLocaleString(undefined, { maximumFractionDigits: 2 });
  }

  function price(v) {
    if (v == null || !isFinite(v)) return "—";
    var n = Number(v);
    var dp = n >= 1000 ? 1 : n >= 1 ? 2 : 4;
    return n.toLocaleString(undefined, { minimumFractionDigits: dp, maximumFractionDigits: dp });
  }

  function duration(sec) {
    if (sec == null || !isFinite(sec)) return "—";
    sec = Math.max(0, Math.round(sec));
    if (sec < 60) return sec + "s";
    var m = Math.floor(sec / 60);
    if (m < 60) return m + "m";
    var h = Math.floor(m / 60);
    if (h < 24) return h + "h" + (m % 60 ? " " + (m % 60) + "m" : "");
    return Math.floor(h / 24) + "d " + (h % 24) + "h";
  }

  function getJSON(url) {
    return fetch(url, { headers: { Accept: "application/json" } }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }

  /* ── Shell (sidebar env/version) ────────────────────── */
  function renderShell(health) {
    var env = document.getElementById("app-env");
    if (env) env.textContent = (health && health.data_root) || "data/prod";
    var version = document.getElementById("app-version");
    if (version) version.textContent = "v" + ((health && health.version) || "—");
  }

  /* ── State bus (SSE with polling fallback) ──────────── */
  var handlers = [];
  var lastState = null;
  var stream = null;
  var failures = 0;
  var polling = false;

  function dispatch(state) {
    lastState = state;
    try { renderShell(state.health || {}); } catch (e) { /* noop */ }
    handlers.forEach(function (fn) {
      try { fn(state); } catch (e) { /* isolate page handlers */ }
    });
  }

  window.BSv2 = {
    onState: function (fn) {
      handlers.push(fn);
      if (lastState) fn(lastState);
    },
    getState: function () { return lastState; },
    getJSON: getJSON,
    util: { esc: esc, money: money, price: price, duration: duration, parseDate: parseDate },
  };

  function pollOnce() {
    Promise.all([getJSON("/api/health"), getJSON("/api/gate")])
      .then(function (r) { dispatch({ health: r[0], gate: r[1] }); })
      .catch(function () {});
  }

  function startPolling() {
    if (polling) return;
    polling = true;
    pollOnce();
    setInterval(pollOnce, POLL_MS);
  }

  function startStream() {
    if (!("EventSource" in window)) { startPolling(); return; }
    try {
      stream = new EventSource("/api/stream?interval=2");
    } catch (e) { startPolling(); return; }

    stream.addEventListener("state", function (ev) {
      failures = 0;
      try { dispatch(JSON.parse(ev.data)); } catch (e) { /* ignore bad frame */ }
    });
    stream.onerror = function () {
      if (stream) { stream.close(); stream = null; }
      failures += 1;
      if (failures >= 2) startPolling();
      else setTimeout(startStream, 3000);
    };
  }

  window.addEventListener("pagehide", function () {
    if (stream) { stream.close(); stream = null; }
  });
  document.addEventListener("visibilitychange", function () {
    if (document.hidden) {
      if (stream) { stream.close(); stream = null; }
    } else if (!stream && !polling) {
      startStream();
    }
  });

  /* ── Mobile drawer ──────────────────────────────────── */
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

  /* ── Nav active state ───────────────────────────────── */
  (function markNav() {
    var path = location.pathname.replace(/\/$/, "");
    document.querySelectorAll("#app-nav a").forEach(function (a) {
      var target = a.getAttribute("data-nav");
      if (!target) return;
      var match = path === target || path.indexOf(target + "/") === 0;
      if (match) a.classList.add("active");
    });
  })();

  /* ── Init ───────────────────────────────────────────── */
  startStream();
})();
