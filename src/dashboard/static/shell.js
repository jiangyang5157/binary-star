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
  var _bindingsPromise = null;
  function getBindings() {
    if (!_bindingsPromise) {
      _bindingsPromise = getJSON("/api/bindings").catch(function (e) {
        _bindingsPromise = null;
        throw e;
      });
    }
    return _bindingsPromise;
  }
  window.BSv2 = { getJSON: getJSON, getBindings: getBindings, util: { esc: esc }, getState: function () { return null; }, onState: function () {}, onConn: function () {}, datasetBanner: function () {} };

  // sidebar env/version/commit/timeframe from the small meta endpoint (no old health/gate/SSE)
  getJSON("/api/meta").then(function (m) {
    var env = document.getElementById("app-env"); if (env) env.textContent = m.data_root || "data";
    var version = document.getElementById("app-version"); if (version) version.textContent = "v" + (m.version || "—");
    var prof = m.profile || "";
    var tf = m.timeframe || "";
    if (!tf && m.data_root) {
      var dm = String(m.data_root).match(/(15m_1h|1h_4h|4h_1d)/);
      if (dm) { prof = prof || dm[1]; tf = dm[1].replace("_", "/"); }
    }
    var tfEl = document.getElementById("app-tf");
    var tfMob = document.getElementById("app-tf-mobile");
    if (tf) {
      [tfEl, tfMob].forEach(function (el) {
        if (!el) return;
        el.textContent = tf;
        if (prof) el.setAttribute("data-profile", prof);
        el.title = "Active timeframe profile: " + (prof || tf) + " (read-only; set via --timeframe / --data-root at server start)";
      });
    }
    var tfRow = tfEl ? tfEl.parentElement : null;
    if (tfRow && Array.isArray(m.peers) && m.peers.length) {
      tfRow.querySelectorAll(".tf-peer-link").forEach(function (n) { n.remove(); });
      var curPath = (location.pathname || "/overview") + (location.search || "");
      m.peers.forEach(function (p) {
        if (!p || !p.url) return;
        var a = document.createElement("a");
        a.className = "tf-badge tf-peer-link";
        a.href = String(p.url).replace(/\/+$/, "") + curPath;
        a.textContent = (p.timeframe || p.profile || "peer") + " ↗";
        a.title = "Open sibling " + (p.timeframe || p.profile) + " dashboard workspace";
        tfRow.appendChild(a);
      });
    }
    if (tf && document.title && document.title.indexOf("[" + tf + "]") !== 0) {
      document.title = "[" + tf + "] " + document.title;
    }
    var commitEl = document.getElementById("app-commit");
    if (commitEl) {
      var commit = m.commit || "";
      commitEl.textContent = commit ? commit.slice(0, 8) : "—";
      commitEl.title = commit ? "当前运行代码 commit " + commit + " · 版本 v" + (m.version || "—") : "当前运行代码 commit（未知）";
    }
    var tzEl = document.getElementById("app-tz");
    if (tzEl && typeof Intl === "object" && Intl.DateTimeFormat) {
      try {
        var tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
        if (tz) { tzEl.textContent = tz; tzEl.title = "Display timezone: " + tz + "; API inputs use UTC ISO"; }
      } catch (e) { /* ignore */ }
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

  // Click-only mobile-friendly info-tip popovers (?)
  (function infoTipPopovers() {
    var pop = null;
    var activeBtn = null;

    var openedAt = 0;

    function hydrateTips(root) {
      (root || document).querySelectorAll(".info-tip").forEach(function (el) {
        if (el.hasAttribute("title")) {
          if (!el.getAttribute("data-tip")) el.setAttribute("data-tip", el.getAttribute("title") || "");
          el.removeAttribute("title");
        }
        if (el.tagName !== "BUTTON") {
          if (!el.hasAttribute("role")) el.setAttribute("role", "button");
          if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "0");
        }
        if (!el.__bsTipBound) {
          el.__bsTipBound = true;
          el.addEventListener("click", function (ev) {
            ev.preventDefault();
            ev.stopPropagation();
            openTip(el);
          });
        }
      });
    }

    function ensurePopover() {
      if (pop) return pop;
      pop = document.createElement("div");
      pop.className = "info-tip-popover";
      pop.setAttribute("role", "dialog");
      pop.hidden = true;
      document.body.appendChild(pop);
      return pop;
    }

    function closeTip() {
      if (pop) pop.hidden = true;
      if (activeBtn) {
        activeBtn.classList.remove("is-open");
        activeBtn.setAttribute("aria-expanded", "false");
        activeBtn = null;
      }
    }

    function openTip(btn) {
      hydrateTips(btn.parentElement || document);
      var text = btn.getAttribute("data-tip") || btn.getAttribute("title") || "";
      if (!text) return;
      if (activeBtn === btn) {
        closeTip();
        return;
      }
      closeTip();
      var box = ensurePopover();
      box.textContent = text;
      box.hidden = false;
      box.style.left = "-9999px";
      box.style.top = "0px";

      var rect = btn.getBoundingClientRect();
      var bw = box.offsetWidth;
      var bh = box.offsetHeight;
      var vw = window.innerWidth || document.documentElement.clientWidth || 360;
      var vh = window.innerHeight || document.documentElement.clientHeight || 640;
      var pad = 12;

      var left = rect.left + rect.width / 2 - bw / 2;
      if (left < pad) left = pad;
      if (left + bw > vw - pad) left = Math.max(pad, vw - bw - pad);

      var top = rect.bottom + 8;
      if (top + bh > vh - pad && rect.top - bh - 8 >= pad) {
        top = rect.top - bh - 8;
      }
      box.style.left = Math.round(left) + "px";
      box.style.top = Math.round(top) + "px";

      activeBtn = btn;
      openedAt = Date.now();
      btn.classList.add("is-open");
      btn.setAttribute("aria-expanded", "true");
    }

    hydrateTips(document);
    // Strip native title on dynamically injected .info-tip badges (e.g. /live cards)
    if (window.MutationObserver) {
      new MutationObserver(function () { hydrateTips(document); }).observe(document.body, { childList: true, subtree: true });
    }

    document.addEventListener("click", function (ev) {
      var btn = ev.target && ev.target.closest ? ev.target.closest(".info-tip") : null;
      if (btn) {
        if (!btn.__bsTipBound) {
          ev.preventDefault();
          ev.stopPropagation();
          openTip(btn);
        }
        return;
      }
      if (pop && !pop.hidden && !(ev.target && ev.target.closest && ev.target.closest(".info-tip-popover"))) {
        closeTip();
      }
    });

    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape") { closeTip(); return; }
      if ((ev.key === "Enter" || ev.key === " ") && ev.target && ev.target.classList && ev.target.classList.contains("info-tip")) {
        ev.preventDefault();
        openTip(ev.target);
      }
    });
    window.addEventListener("resize", closeTip);
    window.addEventListener("scroll", function () {
      if (Date.now() - openedAt > 250) closeTip();
    }, true);
  })();
})();
