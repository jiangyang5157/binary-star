/* BinaryStar dashboard — Logs (runs / events / LLM / jobs). */
(function () {
  "use strict";

  var BS = window.BSv2 || {};
  var U = BS.util || {};
  var esc = U.esc || function (v) { return String(v == null ? "" : v); };
  var getJSON = BS.getJSON;
  var parseDate = U.parseDate || function (v) { return new Date(v); };

  function fmtTime(iso) {
    if (!iso) return "—";
    var d = parseDate(iso);
    return !d || isNaN(d.getTime()) ? "—" : d.toLocaleString([], {
      month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit",
    });
  }
  function age(iso) {
    if (!iso) return "—";
    var d = parseDate(iso);
    if (!d || isNaN(d.getTime())) return "—";
    return Math.max(0, Math.round((Date.now() - d.getTime()) / 1000)) + "s ago";
  }
  function compBadge(c) {
    var cls = c === "live" ? "bull" : c === "llm" ? "gold" : c === "job" ? "warn" : "neutral";
    return '<span class="badge ' + cls + '">' + esc(c || "—") + "</span>";
  }
  function summaryHtml(s) {
    var last = s.last || {};
    var rows = ["live", "llm", "job", "server"].map(function (c) {
      var r = last[c];
      return '<div class="kv"><span>' + compBadge(c) + "</span><b>" +
        (r ? esc(r.event) + ' <span class="small muted">' + esc(age(r.ts)) + "</span>"
           : '<span class="muted">—</span>') + "</b></div>";
    }).join("");
    return rows +
      '<div class="kv"><span>Errors</span><b class="' + (s.errors ? "bad" : "ok") + '">' +
      esc(s.errors || 0) + ' <span class="small muted">last ' + esc(s.window_minutes || 60) + "m</span></b></div>";
  }
  function detailText(rec) {
    var o = {};
    Object.keys(rec).forEach(function (k) {
      if (["ts", "component", "event"].indexOf(k) === -1) o[k] = rec[k];
    });
    try { return JSON.stringify(o); } catch (e) { return String(o); }
  }
  function fillSymbols(logs) {
    var sel = document.getElementById("l-symbol");
    if (!sel) return;
    var seen = {};
    logs.forEach(function (r) { if (r.symbol) seen[String(r.symbol).toUpperCase()] = true; });
    Object.keys(seen).sort().forEach(function (sym) {
      if (sel.querySelector('option[value="' + sym + '"]')) return;
      var opt = document.createElement("option");
      opt.value = sym; opt.textContent = sym;
      sel.appendChild(opt);
    });
  }
  function load() {
    var comp = (document.getElementById("l-component") || {}).value || "";
    var sym = (document.getElementById("l-symbol") || {}).value || "";
    var limit = (document.getElementById("l-limit") || {}).value || "200";
    var q = "?limit=" + encodeURIComponent(limit);
    if (comp) q += "&component=" + encodeURIComponent(comp);
    if (sym) q += "&symbol=" + encodeURIComponent(sym);
    getJSON("/api/logs" + q).then(function (d) {
      var sum = document.getElementById("log-summary");
      if (sum) sum.innerHTML = summaryHtml(d.summary || {});
      var body = document.getElementById("l-body");
      var logs = d.logs || [];
      if (!body) return;
      if (!logs.length) {
        body.innerHTML = '<tr><td colspan="4" class="muted">还没有日志。</td></tr>';
        return;
      }
      body.innerHTML = logs.map(function (r) {
        return "<tr>" +
          '<td class="num small" data-label="Time">' + esc(fmtTime(r.ts)) + "</td>" +
          "<td>" + compBadge(r.component) + "</td>" +
          '<td class="mono small">' + esc(r.event || "") + "</td>" +
          '<td class="mono small muted" data-label="Details">' + esc(detailText(r)) + "</td>" +
        "</tr>";
      }).join("");
      fillSymbols(logs);
    }).catch(function () {});
  }
  ["l-component", "l-symbol", "l-limit"].forEach(function (id) {
    var el = document.getElementById(id);
    if (el) el.addEventListener("change", load);
  });
  var rf = document.getElementById("l-refresh");
  if (rf) rf.onclick = load;
  load();
  setInterval(load, 3000);
})();
