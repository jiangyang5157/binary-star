/* BinaryStar dashboard — Decisions list: 服务端过滤 + 统计 + URL 状态 + 数据集新鲜度. */
(function () {
  "use strict";

  var BS = window.BSv2 || {};
  var U = BS.util || {};
  var esc = U.esc || function (v) { return String(v == null ? "" : v); };
  var getJSON = BS.getJSON;
  var kindBadge = BS.kindBadge || function (k, p) {
    return '<span class="badge neutral">' + esc(k || "—") + "</span>" +
      (p != null ? " " + Number(p).toFixed(2) + "R" : "");
  };
  var parseDate = U.parseDate || function (v) { return new Date(v); };

  var state = { symbol: "", result: "", strategy: "", direction: "", q: "", limit: 50, offset: 0 };
  var total = 0;
  var summary = null;
  var symbols = [];
  var strategies = [];

  function $(id) { return document.getElementById(id); }

  function fmtTime(iso) {
    if (!iso) return "—";
    var d = parseDate(iso);
    return !d || isNaN(d.getTime()) ? "—" : d.toLocaleString([], {
      month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
    });
  }
  function dirBadge(direction) {
    var d = String(direction || "NEUTRAL").toUpperCase();
    var cls = d === "LONG" ? "bull" : d === "SHORT" ? "bear" : "neutral";
    return '<span class="badge ' + cls + '">' + esc(d) + "</span>";
  }
  function macroBadge(macro) {
    var cls = macro === "TREND_UP" ? "bull" : macro === "TREND_DOWN" ? "bear"
      : (macro === "RANGE" || macro === "COILING") ? "warn" : "neutral";
    return '<span class="badge ' + cls + '">' + esc(macro || "—") + "</span>";
  }
  function microBadge(micro) {
    var m = String(micro || "").toUpperCase();
    var cls = m.indexOf("LONG") === 0 ? "bull" : m.indexOf("SHORT") === 0 ? "bear" : "neutral";
    return '<span class="badge ' + cls + '">' + esc(m || "—") + "</span>";
  }
  function confBadge(c) {
    c = String(c || "").toLowerCase();
    if (!c) return '<span class="badge neutral">—</span>';
    return '<span class="badge ' + (c === "high" ? "gold" : "neutral") + '">' + esc(c) + "</span>";
  }

  /* ── URL state ──────────────────────────────────────── */
  function readUrl() {
    var p = new URLSearchParams(location.search);
    state.symbol = (p.get("symbol") || "").toUpperCase();
    state.result = (p.get("result") || "").toLowerCase();
    state.strategy = p.get("strategy") || "";
    state.direction = (p.get("direction") || "").toUpperCase();
    state.q = p.get("q") || "";
    var lim = parseInt(p.get("limit"), 10);
    state.limit = (lim === 25 || lim === 50 || lim === 100) ? lim : 50;
    state.offset = Math.max(0, parseInt(p.get("offset"), 10) || 0);
  }
  function writeUrl() {
    var p = new URLSearchParams();
    if (state.symbol) p.set("symbol", state.symbol);
    if (state.result) p.set("result", state.result);
    if (state.strategy) p.set("strategy", state.strategy);
    if (state.direction) p.set("direction", state.direction);
    if (state.q) p.set("q", state.q);
    if (state.limit !== 50) p.set("limit", String(state.limit));
    if (state.offset) p.set("offset", String(state.offset));
    var qs = p.toString();
    try { history.replaceState(null, "", "/decisions" + (qs ? "?" + qs : "")); } catch (e) { /* ignore */ }
  }
  function syncControls() {
    if ($("f-symbol")) $("f-symbol").value = state.symbol;
    if ($("f-result")) $("f-result").value = state.result;
    if ($("f-strategy")) $("f-strategy").value = state.strategy;
    if ($("f-direction")) $("f-direction").value = state.direction;
    if ($("f-search")) $("f-search").value = state.q;
    if ($("f-limit")) $("f-limit").value = String(state.limit);
  }
  function fillSelect(id, values, current) {
    var sel = $(id);
    if (!sel) return;
    sel.innerHTML = '<option value="">全部</option>' + values.map(function (v) {
      return '<option value="' + esc(v) + '">' + esc(v) + "</option>";
    }).join("");
    sel.value = current || "";
  }

  /* ── summary strip ──────────────────────────────────── */
  function renderSummary() {
    var box = $("d-summary");
    if (!box) return;
    if (!summary) { box.innerHTML = ""; return; }
    var s = summary;
    var b = [];
    b.push('<span class="badge neutral">共 ' + s.total + "</span>");
    b.push('<span class="badge neutral">orders ' + s.orders + "</span>");
    b.push('<span class="badge ' + (s.resolved ? "bull" : "neutral") + '">resolved ' + s.resolved + "</span>");
    b.push('<span class="badge ' + (s.tp ? "bull" : "neutral") + '">TP ' + s.tp + "</span>");
    b.push('<span class="badge ' + (s.sl ? "bear" : "neutral") + '">SL ' + s.sl + "</span>");
    b.push('<span class="badge neutral">NO_FILL ' + s.no_fill + "</span>");
    b.push('<span class="badge ' + (s.open ? "warn" : "neutral") + '" title="未定：open（已成交未触 TP/SL）或 pending（forward 数据不够）">OPEN ' + s.open + "</span>");
    b.push('<span class="badge neutral">HOLD ' + s.hold + "</span>");
    if (s.win_rate != null) {
      b.push('<span class="badge ' + (s.win_rate >= 50 ? "bull" : "neutral") + '">胜率 ' + s.win_rate.toFixed(1) + "%</span>");
    }
    if (s.net_r != null) {
      b.push('<span class="badge ' + (s.net_r >= 0 ? "bull" : "bear") + '">净 ' +
        (s.net_r >= 0 ? "+" : "") + Number(s.net_r).toFixed(2) + "R</span>");
    }
    box.innerHTML = '<div class="row wrap" style="gap:6px">' + b.join("") + "</div>";
  }

  /* ── table ──────────────────────────────────────────── */
  function render(rows) {
    var body = $("d-body");
    var count = $("d-count");
    if (count) {
      count.textContent = rows.length
        ? "本页 " + rows.length + " 条 · 共 " + total + " 条" + (total > state.limit ? "（筛选后）" : "")
        : (total ? "共 " + total + " 条" : "暂无数据");
    }
    if (!rows.length) {
      var filtered = state.symbol || state.result || state.strategy || state.direction || state.q;
      if (total === 0 && !filtered) {
        body.innerHTML = '<tr><td colspan="9" class="muted" style="padding:24px;text-align:center">' +
          '还没有决策 —— 去 <a href="/run">Run 页</a> 跑一次 1→4（先 history / read），或先跑 <code class="mono">src.stages.run</code>。</td></tr>';
      } else if (total === 0) {
        body.innerHTML = '<tr><td colspan="9" class="muted" style="padding:24px;text-align:center">' +
          '没有匹配的决策。 <button class="btn sm" id="d-reset2">重置筛选</button></td></tr>';
      } else {
        body.innerHTML = '<tr><td colspan="9" class="muted" style="padding:24px;text-align:center">本页没有数据（offset 超出范围）。</td></tr>';
      }
      var r2 = $("d-reset2");
      if (r2) r2.onclick = resetFilters;
      return;
    }
    body.innerHTML = rows.map(function (s) {
      return '<tr style="cursor:pointer" data-key="' + esc(s.filename) + '">' +
        '<td class="num" data-label="Time">' + esc(fmtTime(s.observed_at)) + "</td>" +
        '<td class="sym" data-label="Symbol">' + esc(s.symbol || "—") + "</td>" +
        '<td data-label="Macro / Micro">' + macroBadge(s.macro) + " " + microBadge(s.micro) + "</td>" +
        '<td data-label="Conf">' + confBadge(s.confidence) + "</td>" +
        '<td data-label="Strategy">' + (s.strategy ? esc(s.strategy) : '<span class="muted">—</span>') + "</td>" +
        '<td data-label="Direction">' + dirBadge(s.opinion) + "</td>" +
        '<td class="num" data-label="RR">' + (s.rr != null ? Number(s.rr).toFixed(2) : "—") + "</td>" +
        '<td data-label="Result">' + kindBadge(s.kind, s.pnl_r) + "</td>" +
        '<td><a class="btn sm" href="/decisions/' + encodeURIComponent(s.filename) + '">查看</a></td>' +
        "</tr>";
    }).join("");
    body.querySelectorAll("tr[data-key]").forEach(function (tr) {
      tr.onclick = function () {
        location.href = "/decisions/" + encodeURIComponent(tr.getAttribute("data-key"));
      };
    });
  }

  function renderPager() {
    var box = $("d-pager");
    if (!box) return;
    var first = total ? state.offset + 1 : 0;
    var last = Math.min(total, state.offset + state.limit);
    var prevDisabled = state.offset <= 0;
    var nextDisabled = state.offset + state.limit >= total;
    box.innerHTML =
      '<button class="btn sm" id="d-prev"' + (prevDisabled ? " disabled" : "") + ">← 上一页</button>" +
      '<span class="small muted">' + first + "–" + last + " / " + total + " · 第 " +
        (Math.floor(state.offset / state.limit) + 1) + " 页</span>" +
      '<button class="btn sm" id="d-next"' + (nextDisabled ? " disabled" : "") + ">下一页 →</button>";
    var prev = $("d-prev");
    var next = $("d-next");
    if (prev) prev.onclick = function () {
      if (state.offset > 0) { state.offset = Math.max(0, state.offset - state.limit); writeUrl(); load(); }
    };
    if (next) next.onclick = function () {
      if (state.offset + state.limit < total) { state.offset += state.limit; writeUrl(); load(); }
    };
  }

  /* ── load ───────────────────────────────────────────── */
  function queryString() {
    var p = new URLSearchParams();
    p.set("limit", String(state.limit));
    p.set("offset", String(state.offset));
    if (state.symbol) p.set("symbol", state.symbol);
    if (state.result) p.set("result", state.result);
    if (state.strategy) p.set("strategy", state.strategy);
    if (state.direction) p.set("direction", state.direction);
    if (state.q) p.set("q", state.q);
    return p.toString();
  }
  function load() {
    return getJSON("/api/sessions?" + queryString()).then(function (d) {
      total = d.total || 0;
      summary = d.summary || null;
      renderSummary();
      render(d.sessions || []);
      renderPager();
    }).catch(function () {
      $("d-body").innerHTML = '<tr><td colspan="9" class="muted">加载失败（server 是否在运行？）</td></tr>';
    });
  }

  function applyFilters() {
    state.symbol = ($("f-symbol") || {}).value || "";
    state.result = ($("f-result") || {}).value || "";
    state.strategy = ($("f-strategy") || {}).value || "";
    state.direction = ($("f-direction") || {}).value || "";
    state.q = (($("f-search") || {}).value || "").trim();
    state.limit = parseInt(($("f-limit") || {}).value, 10) || 50;
    state.offset = 0;
    writeUrl();
    load();
  }
  function resetFilters() {
    state.symbol = ""; state.result = ""; state.strategy = ""; state.direction = ""; state.q = ""; state.offset = 0;
    syncControls();
    writeUrl();
    load();
  }

  /* ── init ───────────────────────────────────────────── */
  readUrl();
  getJSON("/api/health").then(function (h) {
    symbols = h.supported_symbols || [];
    strategies = h.strategies || [];
    fillSelect("f-symbol", symbols, state.symbol);
    fillSelect("f-strategy", strategies, state.strategy);
    if (BS.datasetBanner) BS.datasetBanner("d-banner", symbols);
    syncControls();
  }).catch(function () {}).then(function () {
    ["f-symbol", "f-result", "f-strategy", "f-direction", "f-limit"].forEach(function (id) {
      var el = $(id);
      if (el) el.addEventListener("change", applyFilters);
    });
    var search = $("f-search");
    if (search) {
      var timer = null;
      search.addEventListener("input", function () {
        clearTimeout(timer);
        timer = setTimeout(applyFilters, 250);
      });
      search.addEventListener("keydown", function (e) {
        if (e.key === "Enter") { clearTimeout(timer); applyFilters(); }
      });
    }
    var reset = $("f-reset");
    if (reset) reset.onclick = resetFilters;
    load();
  });
})();
