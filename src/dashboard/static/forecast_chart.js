/* Runtime-only Forecast chart: 1h candles + VP/levels/liquidation + risk forecast. */
(function () {
  "use strict";

  var HOUR = 3600000;
  var C = {
    text: "#e6edf5", secondary: "#9fb0c4", muted: "#7f90a8",
    grid: "rgba(159,176,196,.10)", border: "rgba(159,176,196,.20)",
    bull: "#3fb968", bear: "#e96a5e", gold: "#d4a348", info: "#4a8fe0",
    vah: "#c6a95c", val: "#b68452", poc: "#d8b45c",
    liqLong: "233,106,94", liqShort: "74,143,224"
  };
  var SHORT = {
    range_24h: "24h 幅度", volatility_24h: "24h 波动",
    volatility_72h: "72h 波动", range_72h: "72h 幅度",
    volatility_96h: "96h 波动", range_96h: "96h 幅度"
  };
  var LEVEL_TAG = { support: "SUP", resistance: "RES", vah: "VAH", val: "VAL", poc: "POC" };
  var state = { host: null, chart: null, view: null, targetId: null, pending: false };

  function esc(v) {
    if (window.BSv2 && window.BSv2.util && typeof window.BSv2.util.esc === "function") {
      return window.BSv2.util.esc(v);
    }
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function num(v) {
    if (v == null || v === "") return null;
    var n = Number(v);
    return isFinite(n) ? n : null;
  }
  function fmtPrice(v) {
    var n = num(v);
    return n == null ? "—" : n.toFixed(2);
  }
  function fmtPct(v, digits) {
    var n = num(v);
    return n == null ? "—" : n.toFixed(digits == null ? 2 : digits) + "%";
  }
  function fmtTs(v) {
    if (!v) return "—";
    return new Date(Number(v)).toISOString().replace("T", " ").slice(0, 16) + " UTC";
  }
  function fmtAxis(v) {
    return new Date(Number(v)).toISOString().slice(5, 16).replace("T", " ");
  }
  function fmtVol(v) {
    var n = num(v);
    if (n == null) return "—";
    if (Math.abs(n) >= 1e9) return (n / 1e9).toFixed(2) + "B";
    if (Math.abs(n) >= 1e6) return (n / 1e6).toFixed(2) + "M";
    if (Math.abs(n) >= 1e3) return (n / 1e3).toFixed(1) + "k";
    return n.toFixed(0);
  }
  function targetOf(view, id) {
    var xs = (view && view.targets) || [];
    for (var i = 0; i < xs.length; i++) if (xs[i].target_id === id) return xs[i];
    return null;
  }
  function defaultTarget(view) {
    var xs = (view && view.targets) || [];
    var preferred = targetOf(view, "range_24h");
    if (preferred) return preferred.target_id;
    for (var i = 0; i < xs.length; i++) if (xs[i].available) return xs[i].target_id;
    return xs.length ? xs[0].target_id : null;
  }
  function targetShort(t) {
    return SHORT[t.target_id] || t.label || t.target_id;
  }
  function unitText(t) {
    return t.display && t.display.unit === "high_low_span_pct"
      ? "高低幅度（%）" : "每小时 RMS 波动率（%）";
  }
  function targetStats(t) {
    if (!t.available || !t.display) return "暂无可用预测";
    return "q10 " + fmtPct(t.display.q10) + " · q50 " + fmtPct(t.display.q50) +
      " · q90 " + fmtPct(t.display.q90);
  }
  function timeDomain(chart, view, target) {
    var bars = chart.bars || [];
    if (!bars.length) return null;
    var last = Number(bars[bars.length - 1].ts);
    var cutoff = num(target && target.information_cutoff_ms);
    if (cutoff == null) cutoff = num(view.freshness && view.freshness.forecast_information_cutoff_ms);
    if (cutoff == null) cutoff = last + HOUR;
    var horizon = num(target && target.horizon_hours) || 24;
    var tEnd = cutoff + horizon * HOUR;
    var ctxAsOf = num(view.context && view.context.as_of_ts) || 0;
    return {
      t0: Number(bars[0].ts), tEnd: tEnd, cutoff: cutoff, horizon: horizon,
      tMax: Math.max(tEnd + HOUR, last + HOUR, ctxAsOf + HOUR)
    };
  }
  function makeX(w, td) {
    var left = 8, right = 60;
    var plotW = w - left - right;
    return {
      left: left, right: left + plotW, plotW: plotW,
      xOf: function (ts) { return left + (Number(ts) - td.t0) / (td.tMax - td.t0) * plotW; }
    };
  }
  function priceDomain(chart, view) {
    var bars = chart.bars || [];
    var lo = Infinity, hi = -Infinity;
    bars.forEach(function (b) {
      lo = Math.min(lo, Number(b.low)); hi = Math.max(hi, Number(b.high));
    });
    (chart.levels || []).forEach(function (l) {
      if (num(l.price) != null) { lo = Math.min(lo, l.price); hi = Math.max(hi, l.price); }
      if (num(l.low) != null) lo = Math.min(lo, l.low);
      if (num(l.high) != null) hi = Math.max(hi, l.high);
    });
    var ctx = view.context || {};
    var ctxPrice = num(ctx.last_price);
    if (ctxPrice != null) { lo = Math.min(lo, ctxPrice); hi = Math.max(hi, ctxPrice); }
    var liq = ctx.liquidation_estimates || {};
    var atr = num(ctx.atr_micro) || 0;
    var last = bars.length ? Number(bars[bars.length - 1].close) : 0;
    var band = Math.max(atr * 0.45, last * 0.001);
    ["long_liquidation", "short_liquidation"].forEach(function (side) {
      (liq[side] || []).forEach(function (x0) {
        var p = num(x0.price);
        if (p != null) { lo = Math.min(lo, p - band); hi = Math.max(hi, p + band); }
      });
    });
    var span = (hi - lo) || Math.max(last * 0.005, 1);
    return { lo: lo - span * 0.055, hi: hi + span * 0.055 };
  }

  function setup(canvas, wantedH) {
    var rect = canvas.getBoundingClientRect();
    var w = Math.max(300, Math.round(rect.width || 800));
    var h = Math.round(rect.height || wantedH);
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    var ctx = canvas.getContext("2d");
    if (!ctx) return null;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    return { ctx: ctx, w: w, h: h };
  }
  function hline(ctx, x0, x1, y) {
    ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(x1, y); ctx.stroke();
  }
  function vline(ctx, x, y0, y1) {
    ctx.beginPath(); ctx.moveTo(x, y0); ctx.lineTo(x, y1); ctx.stroke();
  }
  function rect(ctx, x, y, w, h, fill) {
    ctx.fillStyle = fill; ctx.fillRect(x, y, w, h);
  }
  function drawPrice(canvas, chart, view, target) {
    var s = setup(canvas, 380);
    if (!s) return;
    var ctx = s.ctx, w = s.w, h = s.h;
    var bars = chart.bars || [];
    if (!bars.length) return;
    var td = timeDomain(chart, view, target);
    var xm = makeX(w, td);
    var xOf = xm.xOf, left = xm.left, right = xm.right, plotW = xm.plotW;
    var top = 18, axisH = 22, volH = 48, gap = 8;
    var priceBottom = h - axisH - volH - gap, priceTop = top;
    var volTop = priceBottom + gap, volBottom = h - axisH;
    var pd = priceDomain(chart, view);
    var Y = function (p) { return priceTop + (pd.hi - p) / (pd.hi - pd.lo) * (priceBottom - priceTop); };
    var n = bars.length;
    var slot = (right - left) / ((td.tMax - td.t0) / HOUR);
    var bodyW = Math.max(1, Math.min(8, slot * 0.64));
    var last = bars[n - 1];
    var lastPrice = num((view.context || {}).last_price);
    if (lastPrice == null) lastPrice = Number(last.close);
    var xCut = xOf(td.cutoff), xEnd = xOf(td.tEnd);

    ctx.font = "11px " + (window.getComputedStyle ? getComputedStyle(document.body).fontFamily : "sans-serif");
    ctx.lineWidth = 1;
    ctx.strokeStyle = C.grid;
    for (var i = 0; i <= 4; i++) {
      var gy = priceTop + (priceBottom - priceTop) * i / 4;
      hline(ctx, left, right, gy);
    }
    ctx.fillStyle = C.muted;
    ctx.font = "10px " + (window.getComputedStyle ? getComputedStyle(document.body).fontFamily : "sans-serif");
    ctx.textAlign = "right";
    for (i = 0; i <= 4; i++) {
      var py = priceTop + (priceBottom - priceTop) * i / 4;
      var pv = pd.hi - (pd.hi - pd.lo) * i / 4;
      ctx.fillText(fmtPrice(pv), w - 4, py + 3);
    }

    // Future horizon: shaded, but never confused with a price range.
    if (xEnd > xCut) {
      rect(ctx, xCut, top, xEnd - xCut, volBottom - top, "rgba(212,163,72,.055)");
      ctx.strokeStyle = "rgba(212,163,72,.42)";
      ctx.setLineDash([5, 4]);
      vline(ctx, xCut, top, volBottom);
      ctx.setLineDash([]);
      ctx.fillStyle = "rgba(212,163,78,.85)";
      ctx.textAlign = "left";
      ctx.fillText(td.horizon + "h 预测窗口", xCut + 5, 12);
    }

    // Re-weighted volume profile from the displayed 1h bars (not Step2 VP).
    var vp = chart.volume_profile || {};
    var bins = vp.bins || [];
    var maxShare = 0;
    bins.forEach(function (b) { maxShare = Math.max(maxShare, Number(b.share) || 0); });
    if (maxShare > 0 && vp.price_high > vp.price_low) {
      var binSize = (vp.price_high - vp.price_low) / bins.length;
      var maxW = Math.min(plotW * 0.17, 140);
      bins.forEach(function (b) {
        var share = Number(b.share) || 0;
        if (!share) return;
        var bw = share / maxShare * maxW;
        var yt = Y(b.price + binSize / 2), yb = Y(b.price - binSize / 2);
        rect(ctx, right - bw, yt, bw, Math.max(1, yb - yt), "rgba(74,143,224,.16)");
      });
      ctx.fillStyle = "rgba(159,176,196,.58)";
      ctx.textAlign = "left";
      ctx.fillText("VP 7d · Volume Profile 引擎", left + 4, 12);
    }

    // Estimated liquidation bands. Width is a visual aid, not an interval estimate.
    var lctx = view.context || {};
    var liq = lctx.liquidation_estimates || {};
    var atr = num(lctx.atr_micro) || 0;
    var bandHalf = Math.max(atr * 0.45, lastPrice * 0.001);
    if (liq.available) {
      ["long_liquidation", "short_liquidation"].forEach(function (side) {
        var rgb = side === "long_liquidation" ? C.liqLong : C.liqShort;
        (liq[side] || []).forEach(function (q) {
          var lp = num(q.price);
          if (lp == null) return;
          var yt = Y(lp + bandHalf), yb = Y(lp - bandHalf);
          rect(ctx, left, yt, plotW, Math.max(1, yb - yt), "rgba(" + rgb + ",.065)");
          ctx.strokeStyle = "rgba(" + rgb + ",.35)";
          ctx.setLineDash([2, 4]);
          ctx.strokeRect(left, yt, plotW, Math.max(1, yb - yt));
          ctx.setLineDash([]);
          ctx.fillStyle = "rgba(" + rgb + ",.86)";
          ctx.font = "10px sans-serif";
          ctx.textAlign = "right";
          ctx.fillText((side === "long_liquidation" ? "long liq est " : "short liq est ") + fmtPrice(lp),
                       right - 4, Y(lp) + 3);
        });
      });
    }

    // Step2 context levels, drawn as dashed lines.
    var levelY = [];
    (chart.levels || []).forEach(function (lv) {
      var lp = num(lv.price);
      if (lp == null) return;
      var y = Y(lp);
      if (y < priceTop || y > priceBottom) return;
      var color = lv.kind === "support" ? C.bull : lv.kind === "resistance" ? C.bear :
        lv.kind === "poc" ? C.poc : lv.kind === "vah" ? C.vah : C.val;
      ctx.strokeStyle = color;
      ctx.globalAlpha = 0.62;
      ctx.setLineDash(lv.kind === "poc" ? [1, 4] : [5, 4]);
      hline(ctx, left, right, y);
      ctx.setLineDash([]);
      ctx.globalAlpha = 1;
      levelY.push({
        y: y, tag: LEVEL_TAG[lv.kind] || lv.kind, price: lp, color: color
      });
    });

    // Candles.
    bars.forEach(function (b) {
      var x = xOf(b.ts), yO = Y(b.open), yC = Y(b.close), yH = Y(b.high), yL = Y(b.low);
      var up = b.close >= b.open;
      var color = up ? C.bull : C.bear;
      ctx.strokeStyle = color;
      ctx.fillStyle = color;
      ctx.lineWidth = 1;
      vline(ctx, x, yH, yL);
      var yTop = Math.min(yO, yC), bh = Math.max(1, Math.abs(yC - yO));
      ctx.fillRect(x - bodyW / 2, yTop, bodyW, bh);
    });

    // Level labels: merge nearly coincident levels instead of silently dropping one.
    levelY.sort(function (a, b) { return a.y - b.y; });
    var groups = [];
    levelY.forEach(function (z) {
      var last = groups[groups.length - 1];
      if (last && Math.abs(z.y - last.y) < 12) last.items.push(z);
      else groups.push({ y: z.y, items: [z] });
    });
    ctx.font = "10px sans-serif";
    ctx.textAlign = "left";
    groups.forEach(function (g) {
      var tags = [];
      g.items.forEach(function (z) { if (tags.indexOf(z.tag) < 0) tags.push(z.tag); });
      var avg = g.items.reduce(function (s, z) { return s + z.price; }, 0) / g.items.length;
      var text = tags.join("/") + " " + fmtPrice(avg);
      var tw = ctx.measureText(text).width + 6;
      ctx.fillStyle = "rgba(11,15,22,.78)";
      ctx.fillRect(left + 3, g.y - 12, tw, 12);
      ctx.fillStyle = g.items[0].color;
      ctx.fillText(text, left + 6, g.y - 3);
    });

    // Detail-context price (same reference Step2 levels use), falling back to the 1h close.
    var lastY = Y(lastPrice);
    ctx.strokeStyle = "rgba(230,237,245,.32)";
    ctx.setLineDash([2, 3]);
    hline(ctx, left, right, lastY);
    ctx.setLineDash([]);
    var lastTxt = fmtPrice(lastPrice);
    ctx.font = "10px monospace";
    var ltw = ctx.measureText(lastTxt).width + 7;
    rect(ctx, right + 3, lastY - 9, ltw, 16, C.gold);
    ctx.fillStyle = "#0b0f16";
    ctx.textAlign = "left";
    ctx.fillText(lastTxt, right + 6, lastY + 3);

    // Volume bars.
    var maxVol = 0;
    bars.forEach(function (b) { maxVol = Math.max(maxVol, Number(b.volume) || 0); });
    if (maxVol > 0) {
      bars.forEach(function (b) {
        var v = Number(b.volume) || 0;
        var vh = Math.max(0, v / maxVol * (volBottom - volTop));
        ctx.fillStyle = b.close >= b.open ? "rgba(63,185,104,.28)" : "rgba(233,106,94,.28)";
        ctx.fillRect(xOf(b.ts) - bodyW / 2, volBottom - vh, bodyW, vh);
      });
    }
    ctx.strokeStyle = C.border;
    hline(ctx, left, right, volBottom);
    ctx.fillStyle = C.muted;
    ctx.font = "10px sans-serif";
    ctx.textAlign = "left";
    ctx.fillText("VOL 1h", left + 4, volTop + 10);

    // X axis.
    ctx.font = "10px sans-serif";
    ctx.fillStyle = C.muted;
    var ticks = Math.max(3, Math.floor(plotW / 130));
    for (i = 0; i <= ticks; i++) {
      var tx = left + plotW * i / ticks;
      var tms = td.t0 + (td.tMax - td.t0) * i / ticks;
      ctx.strokeStyle = C.border;
      vline(ctx, tx, volBottom, volBottom + 3);
      ctx.fillStyle = C.muted;
      ctx.textAlign = i === 0 ? "left" : i === ticks ? "right" : "center";
      ctx.fillText(fmtAxis(tms), tx, h - 5);
    }
    ctx.textAlign = "right";
    ctx.fillText("UTC", w - 4, h - 5);

    // "as of" marker text.
    ctx.fillStyle = "rgba(212,163,72,.85)";
    ctx.font = "10px sans-serif";
    ctx.textAlign = "left";
    ctx.textAlign = "right";
    ctx.fillText("as of", xCut - 5, 12);

    // Hover readout: invert cursor X -> timestamp and binary-search nearest bar (gap-safe for XAUT weekends).
    var tip = state.host && state.host.querySelector("#fv-price-tip");
    canvas.onmousemove = function (ev) {
      if (!tip || !n) return;
      var r = canvas.getBoundingClientRect();
      var px = ev.clientX - r.left;
      if (px < left - slot || px > right + slot) { tip.hidden = true; return; }
      var tHover = td.t0 + ((px - left) / Math.max(1, plotW)) * (td.tMax - td.t0);
      var loI = 0, hiI = n - 1;
      while (loI < hiI) {
        var mid = (loI + hiI) >> 1;
        if (bars[mid].ts < tHover) loI = mid + 1;
        else hiI = mid;
      }
      var best = loI;
      if (loI > 0 && Math.abs(bars[loI - 1].ts - tHover) < Math.abs(bars[loI].ts - tHover)) best = loI - 1;
      var b = bars[best];
      if (Math.abs(xOf(b.ts) - px) > Math.max(slot * 0.75, 8)) { tip.hidden = true; return; }
      tip.innerHTML = "<b>" + esc(fmtTs(b.ts)) + "</b>" +
        "<div>O " + fmtPrice(b.open) + " &nbsp; H " + fmtPrice(b.high) + "</div>" +
        "<div>L " + fmtPrice(b.low) + " &nbsp; C " + fmtPrice(b.close) + "</div>" +
        "<div class=muted>VOL " + esc(fmtVol(b.volume)) + "</div>";
      tip.hidden = false;
      tip.style.left = Math.min(w - 210, Math.max(8, px + 14)) + "px";
      tip.style.top = "10px";
    };
    canvas.onmouseleave = function () { if (tip) tip.hidden = true; };
  }

  function drawRisk(canvas, chart, view, target) {
    var s = setup(canvas, 170);
    if (!s) return;
    var ctx = s.ctx, w = s.w, h = s.h;
    var bars = chart.bars || [];
    if (!bars.length) return;
    var td = timeDomain(chart, view, target);
    var xm = makeX(w, td);
    var xOf = xm.xOf, left = xm.left, right = xm.right, plotW = xm.plotW;
    var top = 14, bottom = h - 20;
    var hist = (chart.target_history || {})[target.target_id];
    var vals = hist ? hist.values || [] : [];
    var fin = vals.filter(function (v) { return v != null && isFinite(Number(v)); }).map(Number);
    var q10 = target.available ? num(target.display.q10) : null;
    var q50 = target.available ? num(target.display.q50) : null;
    var q90 = target.available ? num(target.display.q90) : null;
    [q10, q50, q90].forEach(function (qv) { if (qv != null) fin.push(qv); });
    if (!fin.length) {
      ctx.fillStyle = C.muted;
      ctx.font = "12px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("该目标暂无可视化数据", w / 2, h / 2);
      return;
    }
    var lo = Math.min.apply(null, fin), hi = Math.max.apply(null, fin);
    var span = (hi - lo) || Math.abs(hi) * 0.1 || 1;
    lo -= span * 0.12; hi += span * 0.12;
    lo = Math.max(0, lo);
    var Y = function (v) { return top + (hi - v) / (hi - lo) * (bottom - top); };
    var unit = (target.display && target.display.unit) || (hist && hist.unit) || "";
    var isRange = unit === "high_low_span_pct";

    ctx.strokeStyle = C.grid;
    ctx.font = "10px sans-serif";
    ctx.fillStyle = C.muted;
    ctx.textAlign = "right";
    for (var i = 0; i <= 3; i++) {
      var gy = top + (bottom - top) * i / 3;
      hline(ctx, left, right, gy);
      ctx.fillText(fmtPct(hi - (hi - lo) * i / 3), w - 4, gy + 3);
    }
    var xCut = xOf(td.cutoff), xEnd = xOf(td.tEnd);
    if (xEnd > xCut) {
      rect(ctx, xCut, top, xEnd - xCut, bottom - top, "rgba(212,163,72,.055)");
      ctx.strokeStyle = "rgba(212,163,72,.42)";
      ctx.setLineDash([5, 4]);
      vline(ctx, xCut, top, bottom);
      ctx.setLineDash([]);
    }

    // Realized trailing-target history (split contiguous runs so interior nulls break cleanly).
    var color = isRange ? C.gold : C.info;
    var runs = [], curRun = [];
    for (i = 0; i < vals.length && i < bars.length; i++) {
      if (vals[i] == null || !isFinite(Number(vals[i]))) {
        if (curRun.length) { runs.push(curRun); curRun = []; }
        continue;
      }
      curRun.push([xOf(bars[i].ts), Y(Number(vals[i]))]);
    }
    if (curRun.length) runs.push(curRun);
    if (runs.length) {
      var grad = ctx.createLinearGradient(0, top, 0, bottom);
      grad.addColorStop(0, isRange ? "rgba(212,163,72,.17)" : "rgba(74,143,224,.17)");
      grad.addColorStop(1, "rgba(11,15,22,0)");
      runs.forEach(function (pts) {
        if (pts.length > 1) {
          ctx.beginPath();
          ctx.moveTo(pts[0][0], bottom);
          pts.forEach(function (p) { ctx.lineTo(p[0], p[1]); });
          ctx.lineTo(pts[pts.length - 1][0], bottom);
          ctx.closePath(); ctx.fillStyle = grad; ctx.fill();
          ctx.beginPath();
          pts.forEach(function (p, k) { if (k) ctx.lineTo(p[0], p[1]); else ctx.moveTo(p[0], p[1]); });
          ctx.strokeStyle = color; ctx.lineWidth = 1.5; ctx.stroke(); ctx.lineWidth = 1;
        } else {
          ctx.fillStyle = color;
          ctx.beginPath(); ctx.arc(pts[0][0], pts[0][1], 2, 0, Math.PI * 2); ctx.fill();
        }
      });
    }

    // Forecast at its true horizon endpoint: a quantile bar, not a price path.
    if (q10 != null && q50 != null && q90 != null) {
      var y10 = Y(q10), y90 = Y(q90), y50 = Y(q50);
      ctx.strokeStyle = C.gold; ctx.fillStyle = C.gold; ctx.lineWidth = 2;
      vline(ctx, xEnd, y10, y90);
      hline(ctx, xEnd - 7, xEnd + 7, y10);
      hline(ctx, xEnd - 7, xEnd + 7, y90);
      ctx.beginPath(); ctx.arc(xEnd, y50, 3.5, 0, Math.PI * 2); ctx.fill();
      ctx.lineWidth = 1;
      ctx.font = "10px sans-serif";
      ctx.textAlign = "right";
      ctx.fillStyle = C.gold;
      ctx.fillText("预测 +" + target.horizon_hours + "h", xEnd - 9, top + 10);
      ctx.textAlign = "left";
      ctx.fillStyle = C.muted;
      ctx.fillText("历史 realized（rolling " + target.horizon_hours + "h）", left + 4, top + 10);
    }
  }

  function updateRiskHeader(host, view, target) {
    var name = host.querySelector("#fv-risk-name");
    var sub = host.querySelector("#fv-risk-sub");
    var values = host.querySelector("#fv-risk-values");
    if (name) name.textContent = target ? target.label : "TimesFM";
    if (sub) sub.textContent = target && target.available
      ? "X = UTC 时间；历史 = trailing " + target.horizon_hours + "h 已实现；右侧 = cutoff +" +
        target.horizon_hours + "h 的单点预测 · 金线 q10–q90 · 黄点 q50（中位数） · 单位：" + unitText(target)
      : "X = UTC 时间；历史 = 已实现值 · 该目标暂无可用预测";
    if (values) {
      values.textContent = target ? targetStats(target) : "";
      if (target && target.available && target.display &&
          target.display.unit === "high_low_span_pct") {
        var px = num((state.view.context || {}).last_price);
        if (px != null) values.textContent += " · q50 价差≈$" + (px * target.display.q50 / 100).toFixed(1);
      }
    }
  }

  function drawCharts() {
    if (!state.chart || !state.host) return;
    var target = targetOf(state.view, state.targetId);
    if (!target) return;
    var p = state.host.querySelector("#fv-price-canvas");
    var r = state.host.querySelector("#fv-risk-canvas");
    if (p) drawPrice(p, state.chart, state.view, target);
    if (r) drawRisk(r, state.chart, state.view, target);
  }

  function render(host, chart) {
    if (!host || !chart || !chart.view || !(chart.bars || []).length) {
      clear(host, "暂无图表数据。");
      return;
    }
    state.host = host;
    state.chart = chart;
    state.view = chart.view;
    var targets = chart.view.targets || [];
    if (!state.targetId || !targetOf(chart.view, state.targetId)) {
      state.targetId = defaultTarget(chart.view);
    }
    var f = chart.view.freshness || {};
    var contextAsOf = (chart.view.context || {}).as_of_ts;
    var stale = f.is_latest === false
      ? ' · <b class="fv-stale">不是最新 1h bar</b>' : "";
    var tabs = targets.map(function (t) {
      return '<button type="button" class="fv-target' + (t.target_id === state.targetId ? " on" : "") +
        (t.available ? "" : " unavailable") + '" data-fv-target="' + esc(t.target_id) + '"' +
        ' title="' + esc((t.research && t.research.verdict_label) || "") + '">' + esc(targetShort(t)) + "</button>";
    }).join("");
    host.innerHTML =
      '<div class="fv-chart-head">' +
        '<div class="fv-chart-title"><b>1h 图景</b><span> · 1h K线 · 最近 ' + esc(chart.bar_count) +
        'h · 预测基准 ' + esc(fmtTs(f.forecast_information_cutoff_ms)) +
        (contextAsOf ? " · 市场背景 " + esc(fmtTs(contextAsOf)) : "") + stale + "</span></div>" +
        '<div class="fv-targets" role="tablist" aria-label="TimesFM 目标">' + tabs + "</div>" +
      "</div>" +
      '<div class="fv-chart-frame">' +
        '<canvas id="fv-price-canvas" class="fv-canvas-price" role="img" ' +
        'aria-label="1h K线、成交量分布、关键位、估算清算带和预测窗口"></canvas>' +
        '<div class="fv-chart-tip" id="fv-price-tip" hidden></div>' +
      "</div>" +
      '<div class="fv-risk-head"><div><b id="fv-risk-name"></b><span id="fv-risk-sub"></span></div>' +
        '<div class="fv-risk-values" id="fv-risk-values"></div></div>' +
      '<div class="fv-chart-frame"><canvas id="fv-risk-canvas" class="fv-canvas-risk" role="img" ' +
        'aria-label="历史已实现值和 TimesFM 风险预测分位数"></canvas></div>' +
      '<div class="fv-chart-footnote">' +
        '来源：1h K 线/成交量 = 原始行情；SUP/RES、清算簇 = 市场蒸馏快照；预测 = TimesFM 风险预测。' +
        'SUP/RES 是混合 timeframe 的市场结构位（micro/macro/prior-day 等），不是这条窗口 VP 的 S/R；' +
        '蓝色 VP 柱及 VAH/VAL/POC 线 = 系统 Volume Profile 引擎在可见 168 根 1h bars 上重算（300档→60档显示）；' +
        '下方 context 的 prior-day VP 仍是另一个窗口。' +
        '淡色带宽度仅示意；预测是高低幅度/波动率，不是方向，也不是价格通道。' +
      "</div>";
    Array.prototype.forEach.call(host.querySelectorAll("[data-fv-target]"), function (b) {
      b.onclick = function () {
        state.targetId = b.getAttribute("data-fv-target");
        Array.prototype.forEach.call(host.querySelectorAll("[data-fv-target]"), function (x) {
          x.classList.toggle("on", x === b);
        });
        updateRiskHeader(host, state.view, targetOf(state.view, state.targetId));
        drawCharts();
      };
    });
    updateRiskHeader(host, state.view, targetOf(chart.view, state.targetId));
    drawCharts();
  }

  function clear(host, message) {
    state.host = host || null;
    state.chart = null; state.view = null;
    if (host) host.innerHTML = '<div class="fv-chart-empty">' + esc(message || "") + "</div>";
  }

  window.addEventListener("resize", function () {
    if (state.pending || !state.chart) return;
    state.pending = true;
    window.requestAnimationFrame(function () {
      state.pending = false;
      if (state.chart && state.host) drawCharts();
    });
  });

  window.BSv2ForecastChart = { render: render, clear: clear };
})();
