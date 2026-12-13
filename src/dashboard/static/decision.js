/* BinaryStar dashboard v2 — Decision detail. */
(function () {
  "use strict";

  var BS = window.BSv2 || {};
  var U = BS.util || {};
  var esc = U.esc || function (v) { return String(v == null ? "" : v); };
  var price = U.price || function (v) { return v == null ? "—" : String(v); };
  var getJSON = BS.getJSON;
  var parseDate = U.parseDate || function (v) { return new Date(v); };

  var root = document.getElementById("decision-root");
  if (!root || !getJSON) return;
  var filename = root.getAttribute("data-filename");

  function fmtPrice(v) { return v == null || !isFinite(v) ? "—" : price(v); }
  function fmtNum(v, dp) { return v == null || !isFinite(v) ? "—" : Number(v).toFixed(dp == null ? 2 : dp); }
  function fmtTime(iso) {
    if (!iso) return "—";
    var d = parseDate(iso);
    return !d || isNaN(d.getTime()) ? iso : d.toLocaleString([], { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  }
  function dirBadge(opinion) {
    var cls = opinion === "BULLISH" ? "bull" : opinion === "BEARISH" ? "bear" : "neutral";
    return '<span class="badge ' + cls + '">' + esc(opinion) + "</span>";
  }
  function verdictBadge(v) {
    var map = { TRADED: "bull", NO_ENTRY: "warn", NEUTRAL: "neutral", SKIPPED: "neutral" };
    return '<span class="badge ' + (map[v] || "neutral") + '">' + esc(v) + "</span>";
  }

  function tile(label, value, meta) {
    return '<div class="card tight"><div class="stat">' +
      '<span class="label">' + esc(label) + "</span>" +
      '<span class="value" style="font-size:17px">' + value + "</span>" +
      (meta ? '<span class="meta">' + meta + "</span>" : "") +
      "</div></div>";
  }

  var TEMPLATE_DESC = {
    pullback: "强趋势但价格过伸：等回踩结构节点后顺势进场",
    dle_mean_reversion: "震荡/无强趋势：从价值区边界回归 POC",
    hit_and_run: "Chaos 行情：从清算簇附近快速进出",
  };
  function templateTitle(t) {
    var d = TEMPLATE_DESC[t];
    return t + (d ? " — " + d : "");
  }

  function render(d, outcome) {
    /* header */
    var outcomeBadges = "";
    if (outcome) {
      var r = String(outcome.tp_sl_result || "").toUpperCase();
      var kind = r.indexOf("TP") === 0 ? "bull" : r.indexOf("SL") === 0 ? "bear" : "neutral";
      var label = !outcome.is_filled ? "UNFILLED" : r.indexOf("TP") === 0 ? "TP" : r.indexOf("SL") === 0 ? "SL" : "NEITHER";
      outcomeBadges += '<span class="badge ' + kind + '">' + label + "</span>";
      if (outcome.pnl_pct != null) {
        outcomeBadges += '<span class="badge ' + (outcome.pnl_pct >= 0 ? "bull" : "bear") + '">' +
          (outcome.pnl_pct > 0 ? "+" : "") + outcome.pnl_pct.toFixed(2) + "%</span>";
      }
    }
    var header = document.getElementById("d-header");
    header.innerHTML =
      '<div class="row wrap" style="gap:10px">' +
        '<span class="sym-name" style="font-size:18px">' + esc(d.symbol || "—") + "</span>" +
        '<span class="mono small muted">' + esc(fmtTime(d.observed_at)) + "</span>" +
        dirBadge(d.opinion) +
        (d.template ? '<span class="badge gold tpl" title="' + esc(templateTitle(d.template)) + '">' + esc(d.template) + "</span>" : "") +
        (d.confidence != null
          ? '<span class="badge neutral" title="' +
            (d.source === "audit"
              ? "旧会话的 LLM 置信度（0–100），不是胜率"
              : "确定性质量分（0–100）：RR 45 + 锚点 30 + 数据完整 15 + 时间合理 10，不是胜率") +
            '">quality ' + Math.round(d.confidence) + "</span>"
          : "") +
        outcomeBadges +
        verdictBadge(d.verdict) +
        (d.source === "audit"
          ? '<span class="badge neutral" title="session 文件已不存在，内容来自审计快照">audit snapshot</span>'
          : "") +
      "</div>" +
      (d.critic_impact ? '<p class="small muted" style="margin-top:8px">' + esc(d.critic_impact) + "</p>" : "");

    /* tactical */
    var t = d.tactical || {};
    document.getElementById("d-tactical").innerHTML =
      tile("Entry", fmtPrice(t.entry), t.current_price != null ? "现价 " + fmtPrice(t.current_price) : "") +
      tile("Take profit", '<span style="color:var(--bull)">' + fmtPrice(t.take_profit) + "</span>") +
      tile("Stop loss", '<span style="color:var(--bear)">' + fmtPrice(t.stop_loss) + "</span>") +
      tile("RR", fmtNum(t.rr), t.projected_holding_hours != null ? "预计持有 " + t.projected_holding_hours + "h" : "");

    /* trace */
    var traceBox = document.getElementById("d-trace");
    var steps = d.trace || [];
    if (!steps.length) {
      traceBox.innerHTML = '<div class="empty">无 trace 数据</div>';
    } else {
      traceBox.innerHTML = steps.map(function (s, i) {
        var cls = s.status === "ok" ? "ok" : s.status === "bad" ? "bad" : s.status === "skip" ? "" : "warn";
        var tag = s.status === "ok" ? "OK" : s.status === "bad" ? "FAIL" : s.status === "skip" ? "—" : "WARN";
        return '<div class="pipe-step ' + cls + '">' +
          '<span class="idx">' + (i + 1) + "</span>" +
          '<span class="name">' + esc(s.step) + "</span>" +
          '<span class="detail">' + esc(s.detail) + "</span>" +
          '<span class="state">' + tag + "</span>" +
        "</div>";
      }).join("");
    }

    /* charts */
    var visual = d.visual || {};
    var charts = document.getElementById("d-charts");
    function chartCard(title, url) {
      return '<div class="card tight"><div class="card-head"><h3>' + esc(title) + "</h3></div>" +
        (url
          ? '<img class="kline-img" src="' + esc(url) + '" alt="' + esc(title) + '" loading="lazy">'
          : '<div class="empty">无图表</div>') +
        "</div>";
    }
    charts.innerHTML = chartCard("Macro (1h)", visual.macro) + chartCard("Micro (15m)", visual.micro);

    /* context */
    var q = d.quantitative || {};
    var rows = [
      ["现价", fmtPrice(q.price)],
      ["ATR (macro)", fmtNum(q.atr, 4)],
      ["ATR (micro)", fmtNum(q.atr_micro, 4)],
      ["波动扩张指数", fmtNum(q.volatility_expansion_index, 3)],
      ["POC", fmtPrice(q.poc)],
      ["VAH", fmtPrice(q.vah)],
      ["VAL", fmtPrice(q.val)],
      ["POC 距价 (ATR)", fmtNum(q.poc_dist_atr, 2)],
      ["VAH 距价 (ATR)", fmtNum(q.vah_dist_atr, 2)],
      ["VAL 距价 (ATR)", fmtNum(q.val_dist_atr, 2)],
      ["Squeeze factor", fmtNum(q.squeeze_factor, 3)],
      ["Trend intensity", fmtNum(q.trend_intensity, 3)],
      ["Volume participation", fmtNum(q.volume_participation_ratio, 3)],
      ["Funding rate", fmtNum(q.funding_rate, 6)],
      ["Long/Short ratio", fmtNum(q.ls_ratio, 3)],
    ];
    document.getElementById("d-context").innerHTML = rows.map(function (r) {
      return '<div class="kv"><span>' + esc(r[0]) + "</span><b>" + esc(r[1]) + "</b></div>";
    }).join("");

    /* raw */
    document.getElementById("d-raw").textContent = JSON.stringify(d, null, 2);
  }

  Promise.all([
    getJSON("/api/v2/decisions/" + encodeURIComponent(filename)),
    getJSON("/api/trades").catch(function () { return { trades: [] }; }),
  ]).then(function (results) {
    var outcome = (results[1].trades || []).filter(function (t) {
      return t.session_filename === filename;
    })[0] || null;
    render(results[0], outcome);
  })
    .catch(function (e) {
      document.getElementById("d-header").innerHTML =
        '<div class="empty">加载失败：' + esc(String(e)) + "</div>";
    });
})();
