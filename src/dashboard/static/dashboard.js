/* Dashboard v2 entry router + Logs page controller. */
(function () {
  "use strict";
  var C = window.BSDash || {};
  var esc = C.esc, fmtTs = C.fmtTs, fmt = C.fmt, fmtFileTs = C.fmtFileTs, rowNum = C.rowNum,
      badge = C.badge, sideBadge = C.sideBadge, actionBadge = C.actionBadge,
      isLlmLive = C.isLlmLive, sourceBadge = C.sourceBadge, outcomeBadge = C.outcomeBadge,
      actualBadge = C.actualBadge, api = C.api, banner = C.banner, bindingsHtml = C.bindingsHtml,
      decisionRows = C.decisionRows, decisionTable = C.decisionTable,
      auditRows = C.auditRows, auditTable = C.auditTable, tableRows = C.tableRows;

  async function initLogs() {
    var autoTimer = null, activeComp = "", page = 0, pageSize = 100, qTimer = null, logsInFlight = false;
    var cachedLogs = [], cachedWinMin = 60;
    try {
      var b = await (C.getBindings ? C.getBindings() : api("/api/bindings"));
      window.__knownSymbols = (b && b.symbols) || [];
    } catch (e) { window.__knownSymbols = []; }
    var fbox = document.querySelector(".filters");
    if (fbox) fbox.classList.add("lg-filters");   // backward compatible with cached old template
    if (typeof URLSearchParams === "function" && location && location.search) {
      var sp = new URLSearchParams(location.search);
      var initSym = (sp.get("symbol") || "").trim().toUpperCase();
      var initQ = (sp.get("q") || "").trim();
      var symSelInit = document.getElementById("lg-symbol");
      if (initSym && symSelInit) {
        var found = Array.prototype.some.call(symSelInit.options, function (o) { return o.value === initSym; });
        if (!found) {
          var opt = document.createElement("option"); opt.value = initSym; opt.textContent = initSym;
          symSelInit.appendChild(opt);
        }
        symSelInit.value = initSym;
      }
      var qInit = document.getElementById("lg-q");
      if (initQ && qInit) qInit.value = initQ;
    }
    function parseLog(rec) {
      var s = rec.ts || rec.time || ""; var t = Date.parse(s); return isNaN(t) ? 0 : t;
    }
    function levelBadge(l) { return l === "error" ? badge("ERROR", "bear") : l === "warn" ? badge("WARN", "warn") : badge("INFO", "neutral"); }
    function filterRows(all, win, symSel) {
      var now = Date.now(); var lvl = document.getElementById("lg-level").value;
      var sym = symSel ? symSel.value : ""; var q = (document.getElementById("lg-q").value || "").toLowerCase();
      return all.filter(function (r) {
        if (parseLog(r) < now - win) return false;
        if (activeComp && r.component !== activeComp) return false;
        if (lvl === "warn+" && !(r.level === "warn" || r.level === "error")) return false;
        if (lvl && lvl !== "warn+" && r.level !== lvl) return false;
        if (sym && String(r.symbol || "").toUpperCase() !== sym) return false;
        if (q && JSON.stringify(r).toLowerCase().indexOf(q) < 0) return false;
        return true;
      });
    }
    function renderPager(total) {
      var pager = document.getElementById("lg-pager");
      if (!pager) {
        var body = document.getElementById("lg-body");
        var card = document.getElementById("lg-table-card") || (body && body.closest ? body.closest(".card") : null);
        if (card) { pager = document.createElement("div"); pager.id = "lg-pager"; pager.className = "pager"; card.appendChild(pager); }
      }
      if (!pager) return;
      var pages = Math.max(1, Math.ceil(total / pageSize));
      if (page >= pages) page = pages - 1;
      if (page < 0) page = 0;
      var from = total ? page * pageSize + 1 : 0, to = Math.min(total, (page + 1) * pageSize);
      pager.innerHTML = '<button class="btn sm" id="lg-first"' + (page <= 0 ? ' disabled' : '') + '>« First</button>' +
        '<button class="btn sm" id="lg-prev"' + (page <= 0 ? ' disabled' : '') + '>← Prev</button>' +
        '<span class="small muted" id="lg-range">' + (total ? from + '–' + to + ' / ' + total : '0 / 0') + ' · page ' + (page + 1) + ' / ' + pages + '</span>' +
        '<button class="btn sm" id="lg-next"' + (page + 1 >= pages ? ' disabled' : '') + '>Next →</button>' +
        '<button class="btn sm" id="lg-last"' + (page + 1 >= pages ? ' disabled' : '') + '>Last »</button>' +
        '<span class="spacer"></span><label class="small muted" for="lg-pagesize">Per page</label>' +
        '<select class="input" id="lg-pagesize" aria-label="Rows per page"><option value="50"' + (pageSize === 50 ? ' selected' : '') + '>50</option><option value="100"' + (pageSize === 100 ? ' selected' : '') + '>100</option><option value="250"' + (pageSize === 250 ? ' selected' : '') + '>250</option></select>' +
        '<span class="small muted">latest first</span>';
      document.getElementById("lg-first").onclick = function () { page = 0; renderLogs(); };
      document.getElementById("lg-prev").onclick = function () { page = Math.max(0, page - 1); renderLogs(); };
      document.getElementById("lg-next").onclick = function () { page += 1; renderLogs(); };
      document.getElementById("lg-last").onclick = function () { page = pages - 1; renderLogs(); };
      document.getElementById("lg-pagesize").onchange = function (e) { pageSize = Number(e.target.value || 100); page = 0; renderLogs(); };
    }
    function renderLogs() {
      var all = cachedLogs;
      var win = cachedWinMin * 60000;
      var now = Date.now();
      var inWin = all.filter(function (r) { return parseLog(r) >= now - win; });
      var symbols = {};
      (window.__knownSymbols || []).forEach(function (s) { symbols[s] = 1; });
      inWin.forEach(function (r) { if (r.symbol) { var s = String(r.symbol).toUpperCase(); if (s !== "ALL") symbols[s] = 1; } });
      var symSel = document.getElementById("lg-symbol");
      if (symSel) {
        var existing = {};
        Array.prototype.forEach.call(symSel.options, function (o) { existing[o.value] = 1; });
        Object.keys(symbols).sort().forEach(function (s) { if (!existing[s]) { var o = document.createElement("option"); o.value = s; o.textContent = s; symSel.appendChild(o); } });
      }
      var comps = {}; inWin.forEach(function (r) { comps[r.component || "—"] = (comps[r.component || "—"] || 0) + 1; });
      var chips = document.getElementById("lg-chips");
      chips.innerHTML = '<button class="chip' + (activeComp === "" ? " on" : "") + '" data-comp="">All ' + inWin.length + '</button>' + Object.keys(comps).sort().map(function (c) { return '<button class="chip' + (activeComp === c ? " on" : "") + '" data-comp="' + esc(c) + '">' + esc(c) + ' ' + comps[c] + '</button>'; }).join("");
      chips.querySelectorAll("button[data-comp]").forEach(function (b) { b.onclick = function () { activeComp = b.getAttribute("data-comp") || ""; page = 0; renderLogs(); }; });
      var rows = filterRows(all, win, symSel);
      var errs = inWin.filter(function (r) { return r.level === "error"; }).length; var warns = inWin.filter(function (r) { return r.level === "warn"; }).length;
      var last = inWin.length ? inWin[0].ts : "—";
      var k = [["Events in window", inWin.length], ["Errors", errs], ["Warnings", warns], ["Last event", last && last !== "—" ? fmtTs(Date.parse(last)) : "—"]];
      document.getElementById("lg-kpis").innerHTML = k.map(function (x) { return '<section class="card"><div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value mono" style="font-size:16px">' + esc(x[1]) + '</span></div></section>'; }).join("");
      var pages = Math.max(1, Math.ceil(rows.length / pageSize));
      if (page >= pages) page = pages - 1;
      if (page < 0) page = 0;
      var paged = rows.slice(page * pageSize, (page + 1) * pageSize);
      var from = rows.length ? page * pageSize + 1 : 0, to = Math.min(rows.length, (page + 1) * pageSize);
      document.getElementById("lg-count").textContent = rows.length + " events" + (activeComp ? " · " + activeComp : "") + (rows.length ? " · showing " + from + "–" + to : "");
      function logMsg(r) {
        if (r.message) return String(r.message);
        if (r.error) return String(r.error);
        if (r.detail) return String(r.detail);
        var skip = {ts: 1, time: 1, level: 1, component: 1, symbol: 1, event: 1};
        return Object.keys(r).filter(function (k) { return !skip[k] && r[k] != null && r[k] !== ""; }).map(function (k) {
          var v = r[k]; if (typeof v === "object") v = JSON.stringify(v);
          return k + "=" + v;
        }).join(" · ");
      }
      document.getElementById("lg-body").innerHTML = paged.length ? paged.map(function (r) {
        var flow = r.flow_id || r.run_id || r.request_id || "—";
        return '<tr><td class="mono" data-label="Time">' + esc(fmtTs(parseLog(r))) + '</td><td data-label="Level">' + levelBadge(r.level) + '</td><td data-label="Component"><span class="badge neutral">' + esc(r.component || "—") + '</span></td><td class="mono" data-label="Symbol">' + esc(r.symbol || "—") + '</td><td data-label="Event">' + esc(r.event || "—") + '</td><td class="mono small" data-label="Flow / Run">' + esc(flow) + '</td><td data-label="Message" style="white-space:normal;line-height:1.5">' + esc(logMsg(r).slice(0, 420)) + '</td></tr>';
      }).join("") : '<tr><td colspan="7" class="muted" style="padding:24px;text-align:center">No events in this window/filter.</td></tr>';
      renderPager(rows.length);
    }
    async function fetchLogs(isAuto) {
      if (isAuto && (document.hidden || logsInFlight)) return;
      logsInFlight = true;
      try {
        cachedWinMin = Number((document.getElementById("lg-window") || {}).value || 60);
        var d = await api("/api/logs?limit=20000&window=" + encodeURIComponent(cachedWinMin));
        var bEl = document.getElementById("v2-banner");
        if (bEl) bEl.innerHTML = "";
        cachedLogs = d.logs || [];
        renderLogs();
      } catch (e) {
        banner("v2-banner", "Load failed: " + (e && e.message ? e.message : String(e)), "warn");
      } finally {
        logsInFlight = false;
      }
    }
    document.getElementById("lg-refresh").onclick = function () { fetchLogs(false); };
    document.getElementById("lg-window").onchange = function () { page = 0; fetchLogs(false); };
    function resetAndRender() { page = 0; renderLogs(); }
    ["lg-level", "lg-symbol"].forEach(function (id) { document.getElementById(id).onchange = resetAndRender; });
    document.getElementById("lg-q").oninput = function () { page = 0; clearTimeout(qTimer); qTimer = setTimeout(renderLogs, 180); };
    document.getElementById("lg-auto").onchange = function () {
      var checked = document.getElementById("lg-auto").checked;
      if (checked) {
        if (!autoTimer) autoTimer = setInterval(function () { fetchLogs(true); }, 10000);
        fetchLogs(false);
      } else if (autoTimer) {
        clearInterval(autoTimer);
        autoTimer = null;
      }
    };
    await fetchLogs(false);
  }

  window.BSDashPages = window.BSDashPages || {};
  window.BSDashPages.logs = initLogs;

  document.addEventListener("DOMContentLoaded", function () {
    var p = location.pathname.replace(/\/$/, "");
    var pages = window.BSDashPages || {};
    try {
      if ((p === "/overview" || p === "") && pages.overview) pages.overview();
      else if (p === "/decisions" && pages.decisions) pages.decisions();
      else if (p === "/audits" && pages.audits) pages.audits();
      else if (p === "/performance" && pages.performance) pages.performance();
      else if (p === "/data" && pages.data) pages.data();
      else if (p === "/live" && pages.live) pages.live();
      else if (p === "/logs" && pages.logs) pages.logs();
    } catch (e) { console.error(e); }
  });
})();
