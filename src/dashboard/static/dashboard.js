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
    var lastResp = null, expandedIdx = {};
    try {
      var b = await (C.getBindings ? C.getBindings() : api("/api/bindings"));
      window.__knownSymbols = (b && b.symbols) || [];
    } catch (e) { window.__knownSymbols = []; }
    var fbox = document.querySelector(".filters");
    if (fbox) fbox.classList.add("lg-filters");

    function syncLogUrl() {
      try {
        if (typeof URLSearchParams !== "function" || !window.history || !history.replaceState) return;
        var sp = new URLSearchParams();
        var winVal = (document.getElementById("lg-window") || {}).value || "60";
        var lvlVal = (document.getElementById("lg-level") || {}).value || "";
        var symVal = (document.getElementById("lg-symbol") || {}).value || "";
        var qVal = ((document.getElementById("lg-q") || {}).value || "").trim();
        var hn = !!((document.getElementById("lg-hide-noisy") || {}).checked);
        if (winVal && winVal !== "60") sp.set("window", winVal);
        if (lvlVal) sp.set("level", lvlVal);
        if (symVal) sp.set("symbol", symVal);
        if (activeComp) sp.set("component", activeComp);
        if (qVal) sp.set("q", qVal);
        if (hn) sp.set("hide_noisy", "1");
        var qs = sp.toString();
        history.replaceState(null, "", location.pathname + (qs ? "?" + qs : ""));
      } catch (e) { /* ignore */ }
    }

    if (typeof URLSearchParams === "function" && location && location.search) {
      var sp0 = new URLSearchParams(location.search);
      var initWin = (sp0.get("window") || "").trim();
      var initLvl = (sp0.get("level") || "").trim();
      var initSym = (sp0.get("symbol") || "").trim().toUpperCase();
      var initComp = (sp0.get("component") || "").trim();
      var initQ = (sp0.get("q") || "").trim();
      var initHn = sp0.get("hide_noisy") === "1" || sp0.get("hide_noisy") === "true";
      var winSel0 = document.getElementById("lg-window");
      if (initWin && winSel0) winSel0.value = initWin;
      var lvlSel0 = document.getElementById("lg-level");
      if (initLvl && lvlSel0) lvlSel0.value = initLvl;
      var symSelInit = document.getElementById("lg-symbol");
      if (initSym && symSelInit) {
        var found = Array.prototype.some.call(symSelInit.options, function (o) { return o.value === initSym; });
        if (!found) {
          var opt = document.createElement("option"); opt.value = initSym; opt.textContent = initSym;
          symSelInit.appendChild(opt);
        }
        symSelInit.value = initSym;
      }
      if (initComp) activeComp = initComp;
      var qInit = document.getElementById("lg-q");
      if (initQ && qInit) qInit.value = initQ;
      var hnInit = document.getElementById("lg-hide-noisy");
      if (initHn && hnInit) hnInit.checked = true;
    }

    function parseLog(rec) {
      var s = rec.ts || rec.time || ""; var t = Date.parse(s); return isNaN(t) ? 0 : t;
    }
    function levelBadge(l) { return l === "error" ? badge("ERROR", "bear") : l === "warn" ? badge("WARN", "warn") : badge("INFO", "neutral"); }
    function logMsg(r) {
      var head = [];
      if (r.message) head.push(String(r.message));
      if (r.error && String(r.error) !== String(r.message || "")) head.push("error=" + String(r.error));
      if (r.detail && String(r.detail) !== String(r.error || "")) head.push("detail=" + String(r.detail));
      var skip = {ts: 1, time: 1, level: 1, component: 1, symbol: 1, event: 1, message: 1, error: 1, detail: 1, flow_id: 1, run_id: 1, request_id: 1};
      var extras = Object.keys(r).filter(function (k) { return !skip[k] && r[k] != null && r[k] !== ""; }).map(function (k) {
        var v = r[k]; if (typeof v === "object") v = JSON.stringify(v);
        return k + "=" + v;
      });
      return head.concat(extras).join(" · ");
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
      document.getElementById("lg-first").onclick = function () { page = 0; fetchLogs(false); };
      document.getElementById("lg-prev").onclick = function () { page = Math.max(0, page - 1); fetchLogs(false); };
      document.getElementById("lg-next").onclick = function () { page += 1; fetchLogs(false); };
      document.getElementById("lg-last").onclick = function () { page = pages - 1; fetchLogs(false); };
      document.getElementById("lg-pagesize").onchange = function (e) { pageSize = Number(e.target.value || 100); page = 0; fetchLogs(false); };
    }

    function renderResponse(d) {
      lastResp = d || {};
      expandedIdx = {};
      var serverFiltered = typeof d.total === "number" && d.window_counts != null;
      var paged = d.logs || [];
      var total = serverFiltered ? Number(d.total) : paged.length;
      var wc = d.window_counts || null;
      var comps = d.component_counts || null;
      var symList = d.symbols || [];
      if (!serverFiltered) {
        // Defensive fallback if talking to pre-restart backend without server-side pagination/counts
        var winMs = Number((document.getElementById("lg-window") || {}).value || 60) * 60000;
        var now = Date.now();
        var inWin = paged.filter(function (r) { return parseLog(r) >= now - winMs; });
        wc = {
          total: inWin.length,
          errors: inWin.filter(function (r) { return r.level === "error"; }).length,
          warnings: inWin.filter(function (r) { return r.level === "warn"; }).length
        };
        comps = {};
        inWin.forEach(function (r) { comps[r.component || "—"] = (comps[r.component || "—"] || 0) + 1; });
        var lvl = (document.getElementById("lg-level") || {}).value || "";
        var symF = (document.getElementById("lg-symbol") || {}).value || "";
        var qF = ((document.getElementById("lg-q") || {}).value || "").toLowerCase();
        var hn = !!((document.getElementById("lg-hide-noisy") || {}).checked);
        var filtered = inWin.filter(function (r) {
          if (hn && r.event === "account_equity") return false;
          if (activeComp && r.component !== activeComp) return false;
          if (lvl === "warn+" && !(r.level === "warn" || r.level === "error")) return false;
          if (lvl && lvl !== "warn+" && r.level !== lvl) return false;
          if (symF && String(r.symbol || "").toUpperCase() !== symF) return false;
          if (qF && JSON.stringify(r).toLowerCase().indexOf(qF) < 0) return false;
          return true;
        });
        total = filtered.length;
        paged = filtered.slice(page * pageSize, (page + 1) * pageSize);
      }

      var symbols = {};
      (window.__knownSymbols || []).forEach(function (s) { symbols[s] = 1; });
      symList.forEach(function (s) { if (s && s !== "ALL") symbols[String(s).toUpperCase()] = 1; });
      paged.forEach(function (r) { if (r.symbol) { var s = String(r.symbol).toUpperCase(); if (s !== "ALL") symbols[s] = 1; } });
      var symSel = document.getElementById("lg-symbol");
      if (symSel) {
        var existing = {};
        Array.prototype.forEach.call(symSel.options, function (o) { existing[o.value] = 1; });
        Object.keys(symbols).sort().forEach(function (s) { if (!existing[s]) { var o = document.createElement("option"); o.value = s; o.textContent = s; symSel.appendChild(o); } });
      }

      // Preserve activeComp chip even if count dropped to 0 in a narrower window (prevents invisible trap)
      var compKeys = Object.keys(comps || {}).sort();
      if (activeComp && compKeys.indexOf(activeComp) < 0) compKeys.unshift(activeComp);
      var chips = document.getElementById("lg-chips");
      chips.innerHTML = '<button class="chip' + (activeComp === "" ? " on" : "") + '" data-comp="">All ' + (wc.total || 0) + '</button>' +
        compKeys.map(function (c) { return '<button class="chip' + (activeComp === c ? " on" : "") + '" data-comp="' + esc(c) + '">' + esc(c) + ' ' + ((comps && comps[c]) || 0) + '</button>'; }).join("");
      chips.querySelectorAll("button[data-comp]").forEach(function (b) {
        b.onclick = function () { activeComp = b.getAttribute("data-comp") || ""; page = 0; fetchLogs(false); };
      });

      var curLvl = (document.getElementById("lg-level") || {}).value || "";
      var lastTs = d.last_ts || (paged.length ? paged[0].ts : null);
      var kpis = [
        ["Events in window", wc.total || 0, "", "", curLvl === ""],
        ["Errors", wc.errors || 0, (wc.errors || 0) > 0 ? " bad" : "", "error", curLvl === "error"],
        ["Warnings", wc.warnings || 0, (wc.warnings || 0) > 0 ? " warn" : "", "warn", curLvl === "warn"],
        ["Last event", lastTs ? fmtTs(Date.parse(lastTs)) : "—", "", null, false]
      ];
      var kpiEl = document.getElementById("lg-kpis");
      kpiEl.innerHTML = kpis.map(function (x) {
        var clickable = x[3] !== null;
        return '<section class="card' + (clickable ? ' kpi-click' : '') + (x[4] ? ' is-active' : '') + '"' +
          (clickable ? ' data-kpi-lvl="' + esc(x[3]) + '" title="Click to filter by level"' : '') +
          '><div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value mono' + x[2] + '" style="font-size:16px">' + esc(x[1]) + '</span></div></section>';
      }).join("");
      kpiEl.querySelectorAll("[data-kpi-lvl]").forEach(function (card) {
        card.onclick = function () {
          var targetLvl = card.getAttribute("data-kpi-lvl") || "";
          var lvlEl = document.getElementById("lg-level");
          if (!lvlEl) return;
          lvlEl.value = (lvlEl.value === targetLvl && targetLvl !== "") ? "" : targetLvl;
          page = 0;
          fetchLogs(false);
        };
      });

      var from = total ? page * pageSize + 1 : 0, to = Math.min(total, page * pageSize + paged.length);
      var countParts = [total + " events"];
      if (activeComp) countParts.push(activeComp);
      if (total) countParts.push("showing " + from + "–" + to);
      if (d.files_scanned && d.files_scanned > 1) countParts.push(d.files_scanned + " log files");
      if (d.truncated) countParts.push("⚠ scan cap reached");
      document.getElementById("lg-count").textContent = countParts.join(" · ");

      var bodyEl = document.getElementById("lg-body");
      bodyEl.innerHTML = paged.length ? paged.map(function (r, idx) {
        var flow = r.flow_id || r.run_id || r.request_id || "";
        var lvCls = r.level === "error" ? " lv-error" : (r.level === "warn" ? " lv-warn" : "");
        var flowHtml = flow
          ? '<button type="button" class="flow-link" data-flow-q="' + esc(flow) + '" title="Filter logs by this Flow / Run ID">' + esc(flow) + '</button>'
          : '<span class="muted">—</span>';
        var msg = logMsg(r);
        var clipped = msg.length > 360 ? (msg.slice(0, 360) + " …") : msg;
        return '<tr class="log-row' + lvCls + '" data-log-idx="' + idx + '" title="Click row to expand full structured payload">' +
          '<td class="mono" data-label="Time">' + esc(fmtTs(parseLog(r))) + '</td>' +
          '<td data-label="Level">' + levelBadge(r.level) + '</td>' +
          '<td data-label="Component"><span class="badge neutral">' + esc(r.component || "—") + '</span></td>' +
          '<td class="mono" data-label="Symbol">' + esc(r.symbol || "—") + '</td>' +
          '<td data-label="Event">' + esc(r.event || "—") + '</td>' +
          '<td class="mono small" data-label="Flow / Run">' + flowHtml + '</td>' +
          '<td data-label="Message" style="white-space:normal;line-height:1.5"><span class="td-val">' + esc(clipped || "—") + '</span></td></tr>';
      }).join("") : '<tr><td colspan="7" class="muted" style="padding:24px;text-align:center">No events in this window/filter.</td></tr>';

      bodyEl.querySelectorAll("[data-flow-q]").forEach(function (btn) {
        btn.onclick = function (ev) {
          if (ev && ev.stopPropagation) ev.stopPropagation();
          var qEl = document.getElementById("lg-q");
          if (qEl) { qEl.value = btn.getAttribute("data-flow-q") || ""; page = 0; fetchLogs(false); }
        };
      });
      bodyEl.querySelectorAll("tr[data-log-idx]").forEach(function (tr) {
        tr.onclick = function () {
          var idx = Number(tr.getAttribute("data-log-idx"));
          var next = tr.nextElementSibling;
          if (next && next.classList && next.classList.contains("log-detail-row")) {
            next.remove();
            delete expandedIdx[idx];
            return;
          }
          var rec = paged[idx];
          if (!rec) return;
          var dtr = document.createElement("tr");
          dtr.className = "log-detail-row";
          dtr.innerHTML = '<td colspan="7"><pre class="raw" style="margin:0;max-height:260px">' + esc(JSON.stringify(rec, null, 2)) + '</pre></td>';
          if (tr.parentNode) tr.parentNode.insertBefore(dtr, tr.nextSibling);
          expandedIdx[idx] = true;
        };
      });
      renderPager(total);
    }

    var logReqId = 0;
    async function fetchLogs(isAuto) {
      if (isAuto && (document.hidden || logsInFlight)) return;
      logsInFlight = true;
      var myId = ++logReqId;
      try {
        var winMin = Number((document.getElementById("lg-window") || {}).value || 60);
        var lvl = (document.getElementById("lg-level") || {}).value || "";
        var sym = (document.getElementById("lg-symbol") || {}).value || "";
        var q = ((document.getElementById("lg-q") || {}).value || "").trim();
        var hn = !!((document.getElementById("lg-hide-noisy") || {}).checked);
        syncLogUrl();
        var url = "/api/logs?limit=" + pageSize + "&offset=" + (page * pageSize) + "&window=" + encodeURIComponent(winMin) +
          (lvl ? "&level=" + encodeURIComponent(lvl) : "") +
          (sym ? "&symbol=" + encodeURIComponent(sym) : "") +
          (activeComp ? "&component=" + encodeURIComponent(activeComp) : "") +
          (q ? "&q=" + encodeURIComponent(q) : "") +
          (hn ? "&hide_noisy=true" : "");
        var d = await api(url);
        if (myId !== logReqId) return;
        if (typeof d.total === "number" && page > 0 && page * pageSize >= d.total && d.total > 0) {
          page = Math.max(0, Math.floor((d.total - 1) / pageSize));
          logsInFlight = false;
          return fetchLogs(false);
        }
        var bEl = document.getElementById("v2-banner");
        if (bEl) bEl.innerHTML = "";
        renderResponse(d);
      } catch (e) {
        if (myId !== logReqId) return;
        banner("v2-banner", "Load failed: " + (e && e.message ? e.message : String(e)), "warn");
        var bodyEl = document.getElementById("lg-body");
        if (bodyEl && bodyEl.innerHTML.indexOf("Loading") >= 0) {
          bodyEl.innerHTML = '<tr><td colspan="7" class="muted" style="padding:20px;text-align:center">Failed to load logs. Click Refresh to retry.</td></tr>';
        }
      } finally {
        if (myId === logReqId) logsInFlight = false;
      }
    }

    document.getElementById("lg-refresh").onclick = function () { return fetchLogs(false); };
    function resetAndFetch() { page = 0; return fetchLogs(false); }
    ["lg-window", "lg-level", "lg-symbol"].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.onchange = resetAndFetch;
    });
    var hnEl = document.getElementById("lg-hide-noisy");
    if (hnEl) hnEl.onchange = resetAndFetch;
    document.getElementById("lg-q").oninput = function () { page = 0; clearTimeout(qTimer); qTimer = setTimeout(function () { fetchLogs(false); }, 220); };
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
