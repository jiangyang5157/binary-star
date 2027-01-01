/* BinaryStar Overview HUD visual helpers: Precision Telemetry Rail & Ambient Starfield. */
(function () {
  "use strict";
  var C = window.BSDash || {};
  var esc = C.esc || function (s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  };

  function clamp(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v));
  }

  function pctDiff(target, mark) {
    var t = Number(target), m = Number(mark);
    if (!isFinite(t) || !isFinite(m) || m <= 0) return "";
    var p = ((t - m) / m) * 100;
    var digits = Math.abs(p) >= 10 ? 1 : 2;
    return (p >= 0 ? "+" : "") + p.toFixed(digits) + "%";
  }

  function fmtExpiryLeft(expiresTs) {
    var ts = Number(expiresTs || 0);
    if (!isFinite(ts) || ts <= 0) return "";
    var diffMin = Math.round((ts - Date.now()) / 60000);
    if (diffMin <= 0) return "expiring";
    if (diffMin >= 60) {
      var hrs = Math.floor(diffMin / 60);
      var rem = diffMin % 60;
      return hrs >= 6 || rem === 0 ? (hrs + "h left") : (hrs + "h" + rem + "m");
    }
    return diffMin + "m left";
  }

  function buildPrecisionRail(n, rx, ry, rw, fmtPrice, glowId) {
    var fp = fmtPrice || function (v) { return String(v); };
    var gUrl = "url(#" + (glowId || "nf-glow") + ")";

    if (n.kind === "open" && n.pos) {
      var pos = n.pos;
      var os = n.os || {};
      var isLong = String(pos.side || "").toUpperCase() !== "SHORT";
      var entry = Number(pos.entry || 0);
      var curSl = Number(pos.stop_loss || 0);
      var origSl = Number(pos.orig_sl || curSl || 0);
      var tp = Number(pos.take_profit || 0);
      var mark = Number(n.mark || entry || 0);
      var osTrig = Number(os.trigger_price || 0);
      var osDone = !!os.triggered;

      var lo = isLong ? origSl : tp;
      var hi = isLong ? tp : origSl;
      var span = (tp > 0 && origSl > 0 && hi > lo) ? (hi - lo) : 0;
      if (!(span > 1e-12)) {
        var fallbackX = rx + Math.round(rw * 0.5);
        return '<g>' +
          '<line x1="' + rx + '" y1="' + ry + '" x2="' + (rx + rw) + '" y2="' + ry + '" stroke="#334155" stroke-width="3" stroke-linecap="round"/>' +
          '<circle cx="' + fallbackX + '" cy="' + ry + '" r="4.2" fill="' + n.stroke + '" filter="' + gUrl + '"/>' +
          '<text x="' + rx + '" y="' + (ry + 16) + '" font-size="9.5" fill="#7c93b2" class="mono">' + esc(n.line2.slice(0, 42)) + '</text>' +
        '</g>';
      }

      var posX = function (px) {
        var frac = (px - lo) / span;
        return rx + Math.round(clamp(frac, 0.02, 0.98) * rw);
      };
      var entX = posX(entry);
      var curX = posX(mark);
      var slCapX = isLong ? rx : (rx + rw);
      var slX = curSl > 0 ? posX(curSl) : slCapX;
      var osX = osTrig > 0 ? posX(osTrig) : null;
      var rightX = rx + rw;
      var beamCol = n.tone === "bear" ? "#f87171" : (osDone ? "#2dd4bf" : "#34d399");
      var rewardCol = osDone ? "#2dd4bf" : "#34d399";

      var slDist = curSl > 0 && mark > 0 ? pctDiff(curSl, mark) : "";
      var tpDist = tp > 0 && mark > 0 ? pctDiff(tp, mark) : "";
      var osDist = (!osDone && osTrig > 0 && mark > 0) ? pctDiff(osTrig, mark) : "";

      var slLbl = (osDone ? "BE " : "SL ") + (slDist || fp(curSl));
      var trigR = Number(os.trigger_r || 1);
      var midLbl = osDone ? ("1S +" + trigR + "R ✓") : (osTrig > 0 ? ("1S " + (osDist || fp(osTrig))) : ("Ent " + fp(entry)));
      var tpLbl = isLong ? ("TP " + (tpDist || fp(tp)) + " →") : ("← TP " + (tpDist || fp(tp)));
      var slCol = osDone ? "#2dd4bf" : "#f87171";

      var leftZoneCol = isLong ? "#f87171" : rewardCol;
      var rightZoneCol = isLong ? rewardCol : "#f87171";
      var leftLbl = isLong ? slLbl : tpLbl;
      var leftCol = isLong ? slCol : "#34d399";
      var rightLbl = isLong ? tpLbl : slLbl;
      var rightCol = isLong ? "#34d399" : slCol;

      return '<g>' +
        '<rect x="' + rx + '" y="' + (ry - 2.5) + '" width="' + Math.max(4, entX - rx) + '" height="5" rx="2.5" fill="' + leftZoneCol + '" opacity="0.28"/>' +
        '<rect x="' + entX + '" y="' + (ry - 2.5) + '" width="' + Math.max(4, rightX - entX) + '" height="5" rx="2.5" fill="' + rightZoneCol + '" opacity="0.28"/>' +
        (osDone
          ? '<line x1="' + slX + '" y1="' + (ry - 6) + '" x2="' + slX + '" y2="' + (ry + 6) + '" stroke="#2dd4bf" stroke-width="2.2" stroke-linecap="round"/>'
          : '<line x1="' + slCapX + '" y1="' + (ry - 5) + '" x2="' + slCapX + '" y2="' + (ry + 5) + '" stroke="#f87171" stroke-width="1.6"/>') +
        '<line x1="' + entX + '" y1="' + (ry - 5.5) + '" x2="' + entX + '" y2="' + (ry + 5.5) + '" stroke="#e2e8f0" stroke-width="1.4" opacity="0.82"/>' +
        (osX != null
          ? '<line x1="' + osX + '" y1="' + (ry - 6) + '" x2="' + osX + '" y2="' + (ry + 6) + '" stroke="' + (osDone ? "#2dd4bf" : "#38bdf8") + '" stroke-width="1.6"' + (osDone ? '' : ' stroke-dasharray="2 2"') + '/>'
          : '') +
        '<line x1="' + entX + '" y1="' + ry + '" x2="' + curX + '" y2="' + ry + '" stroke="' + beamCol + '" stroke-width="3.8" stroke-linecap="round" filter="' + gUrl + '"/>' +
        '<circle cx="' + curX + '" cy="' + ry + '" r="4.8" fill="' + beamCol + '" filter="' + gUrl + '"/>' +
        '<circle cx="' + curX + '" cy="' + ry + '" r="2" fill="#ffffff"/>' +
        '<text x="' + rx + '" y="' + (ry + 17) + '" font-size="10" font-weight="600" fill="' + leftCol + '" class="mono">' + esc(leftLbl) + '</text>' +
        '<text x="' + Math.round(rx + rw * 0.5) + '" y="' + (ry + 17) + '" text-anchor="middle" font-size="10" font-weight="700" fill="' + (osDone ? "#5eead4" : "#7dd3fc") + '" class="mono">' + esc(midLbl) + '</text>' +
        '<text x="' + rightX + '" y="' + (ry + 17) + '" text-anchor="end" font-size="10" font-weight="600" fill="' + rightCol + '" class="mono">' + esc(rightLbl) + '</text>' +
      '</g>';
    }

    if (n.kind === "limit" && n.pend) {
      var pend = n.pend;
      var isL = String(pend.side || "").toUpperCase() !== "SHORT";
      var lim = Number(pend.limit_price != null ? pend.limit_price : pend.entry_ref || 0);
      var pSl = Number(pend.stop_loss || 0);
      var pTp = Number(pend.take_profit || 0);
      var mk = Number(n.mark || 0);
      var loL = isL ? pSl : pTp;
      var hiL = isL ? pTp : pSl;
      var spanL = (pTp > 0 && pSl > 0 && hiL > loL) ? (hiL - loL) : 0;
      var limX = rx + Math.round(rw * (isL ? 0.36 : 0.64));
      var mkX = null;
      if (spanL > 1e-12 && lim > 0) {
        var posL = function (px) {
          var frac = (px - loL) / spanL;
          return rx + Math.round(clamp(frac, 0.03, 0.97) * rw);
        };
        limX = posL(lim);
        if (mk > 0) mkX = posL(mk);
      }
      var toFill = (mk > 0 && lim > 0) ? (Math.abs(((lim - mk) / mk) * 100).toFixed(2) + "% to fill") : "Armed";
      var expStr = fmtExpiryLeft(pend.expires_ts);
      var midTxt = "◆ " + toFill + (expStr ? " · " + expStr : "");
      var pLeftCol = isL ? "#f87171" : "#34d399";
      var pRightCol = isL ? "#34d399" : "#f87171";
      var pLeftTxt = isL ? ("SL " + fp(pSl)) : ("← TP " + fp(pTp));
      var pRightTxt = isL ? ("TP " + fp(pTp) + " →") : ("SL " + fp(pSl));
      return '<g>' +
        '<rect x="' + rx + '" y="' + (ry - 2) + '" width="' + Math.max(4, limX - rx) + '" height="4" rx="2" fill="' + pLeftCol + '" opacity="' + (isL ? "0.24" : "0.22") + '"/>' +
        '<rect x="' + limX + '" y="' + (ry - 2) + '" width="' + Math.max(4, (rx + rw) - limX) + '" height="4" rx="2" fill="' + pRightCol + '" opacity="' + (isL ? "0.22" : "0.24") + '"/>' +
        (mkX != null
          ? '<line x1="' + Math.min(limX, mkX) + '" y1="' + ry + '" x2="' + Math.max(limX, mkX) + '" y2="' + ry + '" stroke="#f59e0b" stroke-width="2" stroke-dasharray="3 3" opacity="0.88"/>'
          : '') +
        '<polygon points="' + limX + ',' + (ry - 5.2) + ' ' + (limX + 5.2) + ',' + ry + ' ' + limX + ',' + (ry + 5.2) + ' ' + (limX - 5.2) + ',' + ry + '" fill="#f59e0b" filter="' + gUrl + '"/>' +
        (mkX != null
          ? '<circle cx="' + mkX + '" cy="' + ry + '" r="4.2" fill="#070d18" stroke="#f8fafc" stroke-width="1.7"/>' +
            '<circle cx="' + mkX + '" cy="' + ry + '" r="7" fill="none" stroke="#f59e0b" stroke-width="1" opacity="0.55" class="nf-beacon"/>'
          : '') +
        '<text x="' + rx + '" y="' + (ry + 16) + '" font-size="9.5" fill="' + pLeftCol + '" class="mono">' + esc(pLeftTxt) + '</text>' +
        '<text x="' + Math.round(rx + rw * 0.5) + '" y="' + (ry + 16) + '" text-anchor="middle" font-size="9.5" font-weight="700" fill="#fbbf24" class="mono">' + esc(midTxt) + '</text>' +
        '<text x="' + (rx + rw) + '" y="' + (ry + 16) + '" text-anchor="end" font-size="9.5" fill="' + pRightCol + '" class="mono">' + esc(pRightTxt) + '</text>' +
      '</g>';
    }

    // Flat cruise: Light Gate Volatility Energy Rail (ATR% 0 -> 100 with minAtr & expAtr thresholds)
    var gCfg = n.gateCfg || {};
    var minAtr = clamp(Number(gCfg.minAtr != null ? gCfg.minAtr : 30), 5, 80);
    var expAtr = clamp(Number(gCfg.expAtr != null ? gCfg.expAtr : 75), minAtr + 5, 95);
    var vaThresh = Number(gCfg.vaAtr != null ? gCfg.vaAtr : 0.4);
    var tr = n.tr || {};
    var gate = tr.gate || null;
    var gm = (gate && gate.metrics) || {};
    var rawAtr = gm.micro_atr_pct != null ? Number(gm.micro_atr_pct) : NaN;
    var hasAtr = isFinite(rawAtr);
    var minX = rx + Math.round((minAtr / 100) * rw);
    var expX = rx + Math.round((expAtr / 100) * rw);
    var baseZones =
      '<rect x="' + rx + '" y="' + (ry - 2.2) + '" width="' + Math.max(4, minX - rx) + '" height="4.4" rx="2.2" fill="#475569" opacity="0.45"/>' +
      '<rect x="' + minX + '" y="' + (ry - 2.2) + '" width="' + Math.max(4, expX - minX) + '" height="4.4" fill="#38bdf8" opacity="0.22"/>' +
      '<rect x="' + expX + '" y="' + (ry - 2.2) + '" width="' + Math.max(4, (rx + rw) - expX) + '" height="4.4" rx="2.2" fill="#2dd4bf" opacity="0.28"/>' +
      '<line x1="' + minX + '" y1="' + (ry - 5) + '" x2="' + minX + '" y2="' + (ry + 5) + '" stroke="#94a3b8" stroke-width="1.3" opacity="0.8"/>' +
      '<line x1="' + expX + '" y1="' + (ry - 5) + '" x2="' + expX + '" y2="' + (ry + 5) + '" stroke="#2dd4bf" stroke-width="1.3" stroke-dasharray="2 2" opacity="0.85"/>';

    if (!hasAtr) {
      return '<g>' + baseZones +
        '<text x="' + rx + '" y="' + (ry + 16) + '" font-size="9.5" fill="#64748b" class="mono">ATR —</text>' +
        '<text x="' + Math.round(rx + rw * 0.5) + '" y="' + (ry + 16) + '" text-anchor="middle" font-size="9.5" fill="#64748b" class="mono">Gate ' + Math.round(minAtr) + '–' + Math.round(expAtr) + '%</text>' +
        '<text x="' + (rx + rw) + '" y="' + (ry + 16) + '" text-anchor="end" font-size="9.5" fill="#7c93b2" class="mono">Standby</text>' +
      '</g>';
    }

    var atrClamped = clamp(rawAtr, 1, 99);
    var atrX = rx + Math.round((atrClamped / 100) * rw);
    var isLow = rawAtr < minAtr;
    var isExp = rawAtr >= expAtr;
    var barCol = n.activeStage === "llm" ? "#f59e0b" : (isLow ? "#64748b" : (isExp ? "#2dd4bf" : "#38bdf8"));
    var leftLbl = "ATR " + Math.round(rawAtr) + "%";
    var midLbl = "";
    var midCol = "#7c93b2";
    var vaDist = gm.prior_day_va_dist_atr != null ? Number(gm.prior_day_va_dist_atr) : NaN;
    var vaAnc = gm.prior_day_va_anchor ? String(gm.prior_day_va_anchor).toUpperCase() : "VA";
    if (isLow) {
      midLbl = "< " + Math.round(minAtr) + "% Gate";
      midCol = "#64748b";
    } else if (gate && gate.triggered && gate.reasons && gate.reasons.length) {
      var r0 = String(gate.reasons[0]).replace(/_/g, " ");
      midLbl = r0.charAt(0).toUpperCase() + r0.slice(1);
      midCol = "#5eead4";
    } else if (isFinite(vaDist)) {
      var nearVa = vaDist <= vaThresh;
      midLbl = vaAnc + " " + vaDist.toFixed(2) + " ATR" + (nearVa ? " ✓" : "");
      midCol = nearVa ? "#5eead4" : "#7dd3fc";
    } else {
      midLbl = "Gate " + Math.round(minAtr) + "% ✓";
      midCol = "#7dd3fc";
    }
    var rightLbl = isLow ? "Quiet" : (isExp ? "Expanding" : "Armed");
    var rightCol = isLow ? "#64748b" : (isExp ? "#2dd4bf" : "#38bdf8");
    if (tr.llm && tr.llm.raw_action && gate && gate.triggered) {
      var act = String(tr.llm.raw_action).toUpperCase();
      var cf = tr.llm.confidence != null && isFinite(Number(tr.llm.confidence)) ? (" " + Number(tr.llm.confidence).toFixed(2)) : "";
      rightLbl = act + cf;
      rightCol = act === "HOLD" ? "#94a3b8" : "#2dd4bf";
    }
    return '<g>' + baseZones +
      '<line x1="' + rx + '" y1="' + ry + '" x2="' + atrX + '" y2="' + ry + '" stroke="' + barCol + '" stroke-width="3.6" stroke-linecap="round"' + (isLow ? ' opacity="0.85"' : ' filter="' + gUrl + '"') + '/>' +
      '<circle cx="' + atrX + '" cy="' + ry + '" r="4.2" fill="' + barCol + '"' + (isLow ? '' : ' filter="' + gUrl + '"') + '/>' +
      '<circle cx="' + atrX + '" cy="' + ry + '" r="1.7" fill="#ffffff"/>' +
      '<text x="' + rx + '" y="' + (ry + 16) + '" font-size="9.5" font-weight="700" fill="' + barCol + '" class="mono">' + esc(leftLbl) + '</text>' +
      '<text x="' + Math.round(rx + rw * 0.5) + '" y="' + (ry + 16) + '" text-anchor="middle" font-size="9.5" font-weight="600" fill="' + midCol + '" class="mono">' + esc(midLbl.slice(0, 22)) + '</text>' +
      '<text x="' + (rx + rw) + '" y="' + (ry + 16) + '" text-anchor="end" font-size="9.5" font-weight="600" fill="' + rightCol + '" class="mono">' + esc(rightLbl) + '</text>' +
    '</g>';
  }

  function createStarfield(canvas) {
    var noop = { setMode: function () {}, destroy: function () {} };
    if (!canvas || !canvas.getContext) return noop;
    var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduceMotion) return noop;
    var ctx = canvas.getContext("2d");
    if (!ctx) return noop;

    var raf = 0;
    var destroyed = false;
    var mode = "idle";
    var stars = [];
    var w = 0, h = 0;

    function resize() {
      if (destroyed) return;
      var rect = canvas.getBoundingClientRect();
      w = Math.max(1, rect.width || 0);
      h = Math.max(1, rect.height || 0);
      var dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.floor(w * dpr);
      canvas.height = Math.floor(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (!stars.length) {
        for (var i = 0; i < 46; i++) {
          var fg = i < 18;
          stars.push({
            x: Math.random() * w,
            y: Math.random() * h,
            r: fg ? (1.35 + Math.random() * 1.05) : (0.8 + Math.random() * 0.65),
            vx: fg ? (0.22 + Math.random() * 0.34) : (0.09 + Math.random() * 0.16),
            a: fg ? (0.42 + Math.random() * 0.34) : (0.20 + Math.random() * 0.22),
            phase: Math.random() * Math.PI * 2,
            fg: fg,
            accent: fg || Math.random() < 0.45
          });
        }
      }
    }

    var tFrame = 0;
    function tick() {
      if (destroyed || document.hidden) { raf = 0; return; }
      tFrame += 0.025;
      var speed = mode === "infer" ? 2.1 : (mode === "active" ? 1.35 : 0.78);
      var tint = mode === "infer" ? "rgba(245,158,11," : (mode === "active" ? "rgba(45,212,191," : "rgba(56,189,248,");
      ctx.clearRect(0, 0, w, h);
      for (var i = 0; i < stars.length; i++) {
        var s = stars[i];
        s.x += s.vx * speed;
        if (s.x > w + 10) {
          s.x = -10;
          s.y = Math.random() * h;
        }
        var tw = 0.78 + 0.22 * Math.sin(tFrame + s.phase);
        var alpha = Math.min(0.88, s.a * tw);
        var colBase = s.accent ? tint : "rgba(196,222,252,";
        if (s.fg) {
          // Soft luminous halo + delicate velocity tail for foreground orbital motes
          ctx.beginPath();
          ctx.arc(s.x, s.y, s.r * 2.8, 0, Math.PI * 2);
          ctx.fillStyle = colBase + (alpha * 0.18).toFixed(3) + ")";
          ctx.fill();
          if (mode !== "idle") {
            ctx.beginPath();
            ctx.moveTo(s.x - (s.vx * speed * 12), s.y);
            ctx.lineTo(s.x, s.y);
            ctx.strokeStyle = colBase + (alpha * 0.35).toFixed(3) + ")";
            ctx.lineWidth = Math.max(0.8, s.r * 0.65);
            ctx.stroke();
          }
        }
        ctx.beginPath();
        ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
        ctx.fillStyle = colBase + alpha.toFixed(3) + ")";
        ctx.fill();
      }
      raf = window.requestAnimationFrame(tick);
    }

    function start() {
      if (!destroyed && !document.hidden && !raf) {
        resize();
        raf = window.requestAnimationFrame(tick);
      }
    }

    function onVis() {
      if (document.hidden) {
        if (raf) { window.cancelAnimationFrame(raf); raf = 0; }
      } else {
        start();
      }
    }

    resize();
    start();
    window.addEventListener("resize", resize);
    document.addEventListener("visibilitychange", onVis);

    return {
      setMode: function (next) {
        mode = next || "idle";
        resize();
        start();
      },
      destroy: function () {
        destroyed = true;
        if (raf) window.cancelAnimationFrame(raf);
        window.removeEventListener("resize", resize);
        document.removeEventListener("visibilitychange", onVis);
      }
    };
  }

  function chamferPath(x, y, w, h, c) {
    return "M " + (x + c) + " " + y + " L " + (x + w - c) + " " + y + " L " + (x + w) + " " + (y + c) +
      " L " + (x + w) + " " + (y + h - c) + " L " + (x + w - c) + " " + (y + h) + " L " + (x + c) + " " + (y + h) +
      " L " + x + " " + (y + h - c) + " L " + x + " " + (y + c) + " Z";
  }

  function buildPodSparkline(vals, x, y, w, h, idx) {
    if (!vals || vals.length < 2) {
      var my = (y + h / 2).toFixed(1);
      return '<line x1="' + x + '" y1="' + my + '" x2="' + (x + w) + '" y2="' + my + '" stroke="#475569" stroke-opacity="0.35" stroke-width="1" stroke-dasharray="2 3"/>';
    }
    var minV = Math.min.apply(null, vals), maxV = Math.max.apply(null, vals), span = Math.max(0.2, maxV - minV);
    var col = vals[vals.length - 1] >= 0 ? "#34d399" : "#f87171", gid = "nf-spg-" + idx;
    var pts = vals.map(function (v, i) { return (x + (i / (vals.length - 1)) * w).toFixed(1) + "," + (y + h - ((v - minV) / span) * (h - 2) - 1).toFixed(1); });
    var lastPt = pts[pts.length - 1].split(",");
    var areaD = "M " + x.toFixed(1) + " " + (y + h).toFixed(1) + " L " + pts.join(" L ") + " L " + (x + w).toFixed(1) + " " + (y + h).toFixed(1) + " Z";
    return '<g><defs><linearGradient id="' + gid + '" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="' + col + '" stop-opacity="0.28"/><stop offset="100%" stop-color="' + col + '" stop-opacity="0"/></linearGradient></defs>' +
      '<path d="' + areaD + '" fill="url(#' + gid + ')"/><polyline points="' + pts.join(" ") + '" fill="none" stroke="' + col + '" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>' +
      '<circle cx="' + lastPt[0] + '" cy="' + lastPt[1] + '" r="2.1" fill="' + col + '"/></g>';
  }

  function buildMobileFlow(model, fmtPrice) {
    if (!model.nodes.length) {
      return '<div class="ov-mflow"><div class="empty">No running symbols. <a href="/live">Open Live →</a></div></div>';
    }
    var circ = 2 * Math.PI * 19;
    var feedCol = model.anyFeedSync ? "#2dd4bf" : "#34d399";
    var fmCol = model.anyForecastRun ? "#7dd3fc" : "#38bdf8";
    var gateCol = model.anyGateCheck ? "#2dd4bf" : (model.anyGateBlocked ? "#f59e0b" : "#34d399");
    var llmCol = model.anyLlmInfer ? "#f59e0b" : (model.anyFastTick ? "#2dd4bf" : "#38bdf8");
    var spineCls = model.anyLlmInfer ? "nf-wire nf-wire-fast" : "nf-wire nf-wire-flow";
    var dur = model.anyLlmInfer ? "0.9s" : ((model.anyFastTick || model.anyInFlight) ? "1.35s" : "2.1s");
    var dropCol = model.anyLlmInfer ? "#f59e0b" : (model.anyFastTick ? "#2dd4bf" : "#38bdf8");

    var spineSvg =
      '<svg class="ov-mflow-spine-svg" viewBox="0 0 360 98" role="img" aria-label="Live Neural Pipeline">' +
        '<defs>' +
          '<filter id="nf-mglow" x="-50%" y="-50%" width="200%" height="200%">' +
            '<feGaussianBlur stdDeviation="2.4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>' +
          '</filter>' +
          '<linearGradient id="nf-mpod" x1="0" y1="0" x2="1" y2="1">' +
            '<stop offset="0%" stop-color="rgba(13,22,38,0.95)"/><stop offset="100%" stop-color="rgba(7,12,21,0.94)"/>' +
          '</linearGradient>' +
        '</defs>' +
        // Horizontal photonic conduits (FEED -> GATE -> TIMESFM -> LLM)
        '<path id="mf-w1" d="M 76 39 L 96 39" stroke="' + feedCol + '" stroke-width="1.6" class="' + spineCls + '"/>' +
        '<path id="mf-w2" d="M 166 39 L 186 39" stroke="' + gateCol + '" stroke-width="1.6" class="' + spineCls + '"/>' +
        '<path id="mf-w3" d="M 256 39 L 281 39" stroke="' + llmCol + '" stroke-width="1.6" class="' + spineCls + '"/>' +
        // Traveling photons along spine
        '<circle r="2.3" fill="#ffffff" filter="url(#nf-mglow)"><animateMotion dur="' + dur + '" repeatCount="indefinite"><mpath href="#mf-w1"/></animateMotion></circle>' +
        '<circle r="2.3" fill="#ffffff" filter="url(#nf-mglow)"><animateMotion dur="' + dur + '" repeatCount="indefinite" begin="0.35s"><mpath href="#mf-w2"/></animateMotion></circle>' +
        '<circle r="2.5" fill="#ffffff" filter="url(#nf-mglow)"><animateMotion dur="' + dur + '" repeatCount="indefinite" begin="0.7s"><mpath href="#mf-w3"/></animateMotion></circle>' +
        // 1) FEED (mini candlesticks)
        '<path d="' + chamferPath(6, 11, 70, 56, 7) + '" fill="url(#nf-mpod)" stroke="' + feedCol + '" stroke-opacity="' + (model.anyFeedSync ? "0.95" : "0.6") + '" stroke-width="' + (model.anyFeedSync ? "1.7" : "1.15") + '"' + (model.anyFeedSync ? ' filter="url(#nf-mglow)"' : '') + '/>' +
        '<text x="41" y="24" text-anchor="middle" font-size="9" font-weight="700" fill="#eaf3ff" class="mono">FEED</text>' +
        '<g class="nf-candles">' +
          '<line x1="25" y1="36" x2="25" y2="45" stroke="' + feedCol + '" stroke-width="1" opacity="0.5"/>' +
          '<rect x="23" y="38.5" width="4" height="4" rx="0.8" fill="none" stroke="' + feedCol + '" stroke-width="1" opacity="0.6"/>' +
          '<line x1="33" y1="34" x2="33" y2="44" stroke="' + feedCol + '" stroke-width="1" opacity="0.72"/>' +
          '<rect x="31" y="36.5" width="4" height="5" rx="0.8" fill="' + feedCol + '" opacity="0.65"/>' +
          '<line x1="41" y1="35" x2="41" y2="44.5" stroke="' + feedCol + '" stroke-width="1" opacity="0.68"/>' +
          '<rect x="39" y="38" width="4" height="4" rx="0.8" fill="none" stroke="' + feedCol + '" stroke-width="1" opacity="0.8"/>' +
          '<line x1="49" y1="32.5" x2="49" y2="42" stroke="' + feedCol + '" stroke-width="1.05" opacity="0.86"/>' +
          '<rect x="47" y="35" width="4" height="5" rx="0.8" fill="' + feedCol + '" opacity="0.84"/>' +
          '<line x1="57" y1="31" x2="57" y2="40" stroke="' + feedCol + '" stroke-width="1.15"/>' +
          '<rect x="55" y="33.5" width="4" height="4.8" rx="0.8" fill="' + feedCol + '" class="nf-breathe"/>' +
        '</g>' +
        '<text x="41" y="59" text-anchor="middle" font-size="8.4" fill="' + feedCol + '" class="mono">' + esc(model.anyFeedSync ? "SYNC" : ((model.tfInfo && model.tfInfo.feedLabel) || "15M/1H")) + '</text>' +
        // 2) LIGHT GATE (dynamic aperture/shutter)
        '<path d="' + chamferPath(96, 11, 70, 56, 7) + '" fill="url(#nf-mpod)" stroke="' + gateCol + '" stroke-opacity="' + (model.anyGateCheck ? "0.95" : "0.62") + '" stroke-width="' + (model.anyGateCheck ? "1.7" : "1.15") + '"' + (model.anyGateCheck ? ' filter="url(#nf-mglow)"' : '') + '/>' +
        '<text x="131" y="24" text-anchor="middle" font-size="9" font-weight="700" fill="#eaf3ff" class="mono">GATE</text>' +
        ((model.anyGateBlocked && !model.anyGateCheck)
          ? ('<g class="nf-gate-shut">' +
              '<line x1="110" y1="39" x2="124" y2="39" stroke="' + gateCol + '" stroke-width="1.4" opacity="0.85"/>' +
              '<path d="M 127 32 L 131 32 L 131 46 L 127 46" fill="none" stroke="' + gateCol + '" stroke-width="1.4" stroke-linecap="round"/>' +
              '<line x1="134.5" y1="33" x2="134.5" y2="45" stroke="' + gateCol + '" stroke-width="1.25" stroke-dasharray="2 2" opacity="0.8" class="nf-breathe"/>' +
              '<line x1="138" y1="39" x2="152" y2="39" stroke="' + gateCol + '" stroke-width="1.1" stroke-dasharray="2 2.5" opacity="0.34"/>' +
            '</g>')
          : ('<g class="nf-gate-open">' +
              '<line x1="110" y1="39" x2="152" y2="39" stroke="' + gateCol + '" stroke-width="1.45" opacity="0.9"/>' +
              '<path d="M 126 32 L 131 35.5 L 136 32" fill="none" stroke="' + gateCol + '" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/>' +
              '<path d="M 126 46 L 131 42.5 L 136 46" fill="none" stroke="' + gateCol + '" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/>' +
              '<circle cx="131" cy="39" r="2.2" fill="' + gateCol + '" class="nf-breathe"/>' +
            '</g>')) +
        '<text x="131" y="59" text-anchor="middle" font-size="8.4" fill="' + gateCol + '" class="mono">' + (model.anyGateCheck ? "CHECK" : (model.anyGateBlocked ? "GUARD" : "OPEN")) + '</text>' +
        // 3) TIMESFM 3.0 (mini fan chart + t=0 anchor)
        '<path d="' + chamferPath(186, 11, 70, 56, 7) + '" fill="url(#nf-mpod)" stroke="' + fmCol + '" stroke-opacity="' + (model.anyForecastRun ? "0.95" : "0.6") + '" stroke-width="' + (model.anyForecastRun ? "1.7" : "1.15") + '"' + (model.anyForecastRun ? ' filter="url(#nf-mglow)"' : '') + '/>' +
        '<text x="221" y="24" text-anchor="middle" font-size="8.8" font-weight="700" fill="#eaf3ff" class="mono">TIMESFM</text>' +
        '<path d="M 200 41 Q 220 31 243 32 L 243 45 Q 220 42 200 41 Z" fill="#38bdf8" opacity="0.22"/>' +
        '<path d="M 200 41 Q 220 31 243 32" fill="none" stroke="#38bdf8" stroke-width="0.85" stroke-dasharray="1.8 1.8" opacity="0.65"/>' +
        '<path d="M 200 41 Q 220 42 243 45" fill="none" stroke="#38bdf8" stroke-width="0.85" stroke-dasharray="1.8 1.8" opacity="0.65"/>' +
        '<path d="M 200 41 Q 220 36.5 243 37.5" fill="none" stroke="#7dd3fc" stroke-width="1.35"/>' +
        '<circle cx="200" cy="41" r="1.9" fill="#e0f2fe" stroke="#38bdf8" stroke-width="0.9"/>' +
        '<text x="221" y="59" text-anchor="middle" font-size="8.4" fill="' + fmCol + '" class="mono">' + (model.anyForecastRun ? "CALC" : "P10–90") + '</text>' +
        // 4) LLM mini reactor core (matching desktop orbital rings)
        '<circle cx="316" cy="39" r="34" fill="none" stroke="' + llmCol + '" stroke-opacity="0.28" stroke-width="1" stroke-dasharray="12 6 3 6" class="nf-spin-slow"/>' +
        '<circle cx="316" cy="39" r="29" fill="rgba(7,14,26,0.96)" stroke="' + llmCol + '" stroke-opacity="' + (model.anyLlmInfer ? "0.95" : "0.75") + '" stroke-width="' + (model.anyLlmInfer ? "1.9" : "1.5") + '" stroke-dasharray="18 6 7 6" filter="url(#nf-mglow)" class="nf-spin-rev"/>' +
        '<circle cx="316" cy="39" r="22" fill="' + llmCol + '" fill-opacity="0.14" class="nf-breathe"/>' +
        '<text x="316" y="36" text-anchor="middle" font-size="8.8" font-weight="800" fill="#f4f9ff" class="mono">' + esc((model.llmProvider || "LLM").slice(0, 8)) + '</text>' +
        (function () {
          var sub = model.anyLlmInfer ? "THINK" : String(model.llmModel || "LLM").slice(0, 10);
          var fs = sub.length > 7 ? "7.4" : "8.2";
          return '<text x="316" y="48" text-anchor="middle" font-size="' + fs + '" font-weight="700" fill="' + llmCol + '" class="mono">' + esc(sub) + '</text>';
        })() +
        '<circle cx="316" cy="68" r="2.8" fill="' + dropCol + '" filter="url(#nf-mglow)"/>' +
        // Downward photonic distribution conduit from CORE to symbol cards
        '<path id="mf-drop" d="M 316 68 C 316 84, 180 78, 180 97" fill="none" stroke="' + dropCol + '" stroke-width="1.8" class="' + spineCls + '"/>' +
        '<path d="M 316 68 C 316 84, 180 78, 180 97" fill="none" stroke="' + dropCol + '" stroke-width="6" opacity="0.16"/>' +
        '<circle r="2.8" fill="#ffffff" filter="url(#nf-mglow)"><animateMotion dur="' + dur + '" repeatCount="indefinite" begin="0.2s"><mpath href="#mf-drop"/></animateMotion></circle>' +
      '</svg>';

    var cards = model.nodes.map(function (n, idx) {
      var dash = Math.max(8, Math.round(n.ringPct * circ));
      var cdAttr = n.kind === "flat" ? ' data-cd-mring="' + esc(n.sym) + '"' : '';
      var cdTxtAttr = n.kind === "flat" ? ' data-cd-mtxt="' + esc(n.sym) + '"' : '';
      var isHot = (n.kind === "open" || n.kind === "limit" || n.activeStage === "llm");
      var perfCls = n.perf.n === 0 ? "" : (n.perf.net_usdt >= 0 ? " ok" : " bad");
      var railSvg =
        '<svg class="ov-mflow-rail" viewBox="0 0 280 34" aria-hidden="true">' +
          buildPrecisionRail(n, 4, 11, 272, fmtPrice, "nf-mglow") +
        '</svg>';
      var spkSvg =
        '<svg viewBox="0 0 58 18" width="58" height="18" class="ov-mflow-spk" aria-hidden="true">' +
          buildPodSparkline(n.spark, 2, 1, 54, 15, "m" + idx) +
        '</svg>';
      return '<a class="ov-mflow-node tone-' + esc(n.tone) + (isHot ? ' is-hot' : '') + '" href="/live#sym-' + encodeURIComponent(n.sym) + '">' +
        '<div class="ov-mflow-row">' +
          '<svg viewBox="0 0 52 52" width="50" height="50" style="flex-shrink:0">' +
            '<circle cx="26" cy="26" r="19" fill="rgba(5,10,18,0.8)" stroke="rgba(50,68,94,0.65)" stroke-width="3"/>' +
            '<circle cx="26" cy="26" r="19" fill="none" stroke="' + n.stroke + '" stroke-width="3.2" stroke-dasharray="' + dash + ' ' + Math.round(circ) + '" stroke-linecap="round" transform="rotate(-90 26 26)" filter="url(#nf-mglow)"' + cdAttr + '/>' +
            (isHot ? '<circle cx="26" cy="26" r="11" fill="' + n.stroke + '" opacity="0.2" class="nf-beacon"/>' : '') +
            '<text x="26" y="29.5" text-anchor="middle" font-size="9.5" font-weight="700" fill="' + n.stroke + '" class="mono"' + cdTxtAttr + '>' + esc(n.ringLabel) + '</text>' +
          '</svg>' +
          '<div class="ov-mflow-body">' +
            '<div class="ov-mflow-top"><span class="ov-mflow-sym mono">' + esc(n.sym) + '</span><span class="badge ' + (n.tone === "bull" ? "bull" : n.tone === "bear" ? "bear" : n.tone === "teal" ? "teal" : n.tone === "warn" ? "warn" : "neutral") + '">' + esc(n.headTag) + '</span></div>' +
            '<div class="ov-mflow-mid mono">' + esc(n.line1) + '</div>' +
          '</div>' +
        '</div>' +
        railSvg +
        '<div class="ov-mflow-foot-row">' +
          '<span class="ov-mflow-foot mono' + perfCls + '">' + esc(n.perfLine) + '</span>' +
          spkSvg +
        '</div>' +
      '</a>';
    }).join("");

    return '<div class="ov-mflow">' + spineSvg + '<div class="ov-mflow-list">' + cards + '</div></div>';
  }

  function fmtR2(v) {
    var n = Number(v || 0);
    if (!isFinite(n)) return "0.00R";
    return (n > 0 ? "+" : (n < 0 ? "-" : "")) + Math.abs(n).toFixed(2) + "R";
  }

  function fmtR1(v) {
    var n = Number(v || 0);
    if (!isFinite(n) || Math.abs(n) < 0.05) return "0R";
    return (n > 0 ? "+" : "-") + Math.abs(n).toFixed(1) + "R";
  }

  function buildPulseCurveHtml(model, focusSym, scope, fmtSignedUsd) {
    var scopeLbl = scope === "all" ? "ALL" : (scope === "7d" ? "7D" : "SESSION");
    var focusNode = focusSym ? model.nodes.filter(function (x) { return x.sym === focusSym; })[0] : null;
    var pts = focusNode ? ((model.symCurves && model.symCurves[focusSym]) || []) : (model.curvePoints || []);
    var nCnt = focusNode ? Number(focusNode.perf.n || 0) : model.totN;
    var netR = focusNode ? Number(focusNode.perf.net_r || 0) : model.totNetR;
    var netUsd = focusNode ? Number(focusNode.perf.net_usdt || 0) : model.totNetUsd;
    var ttlTxt = focusNode ? (focusNode.sym.replace(/USDT$/, "") + " CURVE") : "RUNNING CURVE";
    var endR = pts.length > 1 ? pts[pts.length - 1].cumR : 0;
    var col = endR >= 0 ? "#34d399" : "#f87171", curveSvg = "";
    if (pts.length <= 1) {
      var emptyTxt = focusNode ? ("No closed trades · " + focusNode.sym) : ("Waiting for closed trades · " + scopeLbl);
      curveSvg = '<svg class="ov-curve-svg" viewBox="0 0 860 112" role="img" aria-label="Running Cumulative Curve">' +
        '<line x1="42" y1="56" x2="846" y2="56" stroke="#334155" stroke-width="1" stroke-dasharray="3 5"/>' +
        '<text x="34" y="59" text-anchor="end" font-size="9.5" fill="#64748b" class="mono">0R</text>' +
        '<text x="444" y="47" text-anchor="middle" font-size="11.5" fill="#64748b" class="mono">' + esc(emptyTxt) + '</text></svg>';
    } else {
      var W = 860, H = 112, L = 44, R = 16, T = 14, B = 14, pW = W - L - R, pH = H - T - B;
      var ys = pts.map(function (p) { return p.cumR; });
      var peakR = Math.max.apply(null, ys);
      var minY = Math.min(0, Math.min.apply(null, ys)), maxY = Math.max(0, peakR);
      var pad = Math.max(0.25, (maxY - minY) * 0.16); minY -= pad; maxY += pad;
      var yFn = function (v) { return T + pH - ((v - minY) / (maxY - minY)) * pH; };
      var xFn = function (i) { return L + (i / (pts.length - 1)) * pW; };
      var y0 = yFn(0);
      var xy = pts.map(function (p, i) { return [xFn(i), yFn(p.cumR)]; });
      var pathD = "M " + xy.map(function (p) { return p[0].toFixed(1) + " " + p[1].toFixed(1); }).join(" L ");
      var areaD = pathD + " L " + xy[xy.length - 1][0].toFixed(1) + " " + y0.toFixed(1) + " L " + xy[0][0].toFixed(1) + " " + y0.toFixed(1) + " Z";
      var lastPtC = pts[pts.length - 1];
      var lastXc = xFn(pts.length - 1).toFixed(1), lastYc = yFn(lastPtC.cumR).toFixed(1);
      var hwmHtml = "";
      if (peakR > 0.08 && peakR - endR > 0.08) {
        var yPeak = yFn(peakR).toFixed(1);
        hwmHtml = '<line x1="' + L + '" y1="' + yPeak + '" x2="' + (W - R) + '" y2="' + yPeak + '" stroke="#38bdf8" stroke-opacity="0.34" stroke-width="1" stroke-dasharray="3 4"/>' +
          '<text x="' + (W - R) + '" y="' + (Number(yPeak) - 3).toFixed(1) + '" text-anchor="end" font-size="9" fill="#7dd3fc" opacity="0.85" class="mono">HWM ' + esc(fmtR1(peakR)) + '</text>';
      }
      var laserHtml =
        '<line x1="' + lastXc + '" y1="' + T + '" x2="' + lastXc + '" y2="' + (H - B) + '" stroke="' + col + '" stroke-opacity="0.32" stroke-width="1" stroke-dasharray="2 3"/>' +
        '<circle cx="' + lastXc + '" cy="' + lastYc + '" r="8.5" fill="' + col + '" opacity="0.24" class="nf-beacon"/>';
      var dots = pts.slice(1).map(function (p, idx) {
        var i = idx + 1, isLast = i === pts.length - 1;
        var dc = p.reason === "tp" ? "#34d399" : (p.reason === "be" ? "#2dd4bf" : (p.reason === "sl" ? "#f87171" : "#fbbf24"));
        var tip = p.sym + " " + p.side + " · " + (p.reason || "closed").toUpperCase() + " · " + fmtR2(p.r) + " (" + fmtSignedUsd(p.u) + ") · Cum " + fmtR2(p.cumR);
        return '<circle cx="' + xFn(i).toFixed(1) + '" cy="' + yFn(p.cumR).toFixed(1) + '" r="' + (isLast ? "4.2" : "2.6") + '" fill="' + dc + '"' + (isLast ? ' filter="url(#ov-cglow)"' : ' opacity="0.86"') + '><title>' + esc(tip) + '</title></circle>' +
          (isLast ? '<circle cx="' + xFn(i).toFixed(1) + '" cy="' + yFn(p.cumR).toFixed(1) + '" r="1.6" fill="#ffffff" pointer-events="none"/>' : '');
      }).join("");
      curveSvg = '<svg class="ov-curve-svg" viewBox="0 0 860 112" role="img" aria-label="Running Cumulative Curve"><defs>' +
        '<filter id="ov-cglow" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="2.6" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>' +
        '<linearGradient id="ov-cfill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="' + col + '" stop-opacity="0.30"/><stop offset="100%" stop-color="' + col + '" stop-opacity="0.01"/></linearGradient></defs>' +
        '<line x1="' + L + '" y1="' + y0.toFixed(1) + '" x2="' + (W - R) + '" y2="' + y0.toFixed(1) + '" stroke="#475569" stroke-opacity="0.52" stroke-width="1" stroke-dasharray="3 4"/>' +
        hwmHtml +
        '<text x="' + (L - 6) + '" y="' + (T + 4) + '" text-anchor="end" font-size="9" fill="#64748b" class="mono">' + esc(fmtR1(maxY)) + '</text>' +
        '<text x="' + (L - 6) + '" y="' + (y0 + 3).toFixed(1) + '" text-anchor="end" font-size="9" fill="#94a3b8" class="mono">0R</text>' +
        '<text x="' + (L - 6) + '" y="' + (H - B + 3) + '" text-anchor="end" font-size="9" fill="#64748b" class="mono">' + esc(fmtR1(minY)) + '</text>' +
        '<path d="' + areaD + '" fill="url(#ov-cfill)"/>' +
        '<path d="' + pathD + '" fill="none" stroke="' + col + '" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" filter="url(#ov-cglow)"/>' +
        laserHtml + dots + '</svg>';
    }
    var heroMetric = nCnt > 0
      ? ('<div class="ov-pulse-hero mono"><span class="ov-pulse-big ' + (netR >= 0 ? 'ov-pos' : 'ov-neg') + '">' + esc(fmtR2(netR)) + '</span><span class="ov-pulse-sub">' + esc(fmtSignedUsd(netUsd) + ' · ' + nCnt + ' closed') + '</span></div>')
      : '<div class="ov-pulse-hero mono"><span class="ov-pulse-big muted">0.00R</span><span class="ov-pulse-sub">0 closed</span></div>';

    // Compact inline symbol-switcher pills (replaces the redundant Attribution card)
    var allPillCls = !focusSym ? " is-active" : "";
    var allTone = model.totN === 0 ? "" : (model.totNetR >= 0 ? " pos" : " neg");
    var pills = ['<button type="button" class="ov-curve-pill mono' + allPillCls + '" data-curve-sym="">All <span class="ov-cp-val' + allTone + '">' + esc(model.totN > 0 ? fmtR2(model.totNetR) : "0.00R") + '</span></button>'];
    (model.nodes || []).forEach(function (n) {
      var rVal = Number(n.perf.net_r || 0);
      var pTone = n.perf.n === 0 ? "" : (rVal >= 0 ? " pos" : " neg");
      var isAct = focusSym === n.sym;
      pills.push(
        '<button type="button" class="ov-curve-pill mono' + (isAct ? ' is-active' : '') + '" data-curve-sym="' + esc(n.sym) + '">' +
          '<i class="ov-attr-dot" style="background:' + n.stroke + ';box-shadow:0 0 6px ' + n.stroke + '"></i>' +
          esc(n.sym.replace(/USDT$/, "")) +
          ' <span class="ov-cp-val' + pTone + '">' + esc(n.perf.n > 0 ? fmtR2(rVal) : "0.00R") + '</span>' +
        '</button>'
      );
    });

    return '<div class="ov-pulse-head">' +
        '<span class="ov-pulse-ttl-wrap"><span class="ov-pulse-dot ' + (nCnt === 0 ? 'flat' : (netR >= 0 ? 'pos' : 'neg')) + '"></span><span class="ov-pulse-ttl' + (focusNode ? ' is-focus' : '') + '">' + esc(ttlTxt) + '</span><span class="ov-pulse-chip mono">' + esc(scopeLbl) + '</span></span>' +
        '<a class="live-logs-link" href="/performance">Performance ↗</a>' +
      '</div>' +
      '<div class="ov-pulse-bar">' + heroMetric + '<div class="ov-curve-pills" role="group" aria-label="Filter running curve by symbol">' + pills.join("") + '</div></div>' +
      curveSvg;
  }

  function resolveTimeframe(live) {
    var tf = (live && live.timeframe) || {};
    var micro = String(tf.micro || "15m");
    var macro = String(tf.macro || "1h");
    var microMs = Number(tf.micro_ms || 900000);
    var macroMs = Number(tf.macro_ms || 3600000);
    if (!(macroMs > 0)) macroMs = 3600000;
    if (!(microMs > 0) || microMs > macroMs) microMs = macroMs;
    var subTicks = Math.max(0, Math.min(8, Math.round(macroMs / microMs) - 1));
    return {
      micro: micro, macro: macro, microMs: microMs, macroMs: macroMs,
      subTicks: subTicks, feedLabel: micro.toUpperCase() + "/" + macro.toUpperCase()
    };
  }

  function nextMacroInfo(tf) {
    var now = Date.now();
    var barMs = (tf && tf.macroMs > 0) ? tf.macroMs : 3600000;
    var elapsed = now % barMs;
    var totalSec = Math.max(0, Math.floor((barMs - elapsed) / 1000));
    var txt;
    if (totalSec >= 3600) {
      var hh = Math.floor(totalSec / 3600);
      var rm = Math.floor((totalSec % 3600) / 60);
      txt = hh + "h " + (rm < 10 ? "0" : "") + rm + "m";
    } else {
      var mm = Math.floor(totalSec / 60);
      var ss = totalSec % 60;
      txt = (mm < 10 ? "0" : "") + mm + ":" + (ss < 10 ? "0" : "") + ss;
    }
    return { text: txt, pct: Math.max(0.04, Math.min(1, elapsed / barMs)) };
  }

  window.BSOverviewFx = {
    resolveTimeframe: resolveTimeframe,
    nextMacroInfo: nextMacroInfo,
    pctDiff: pctDiff,
    fmtExpiryLeft: fmtExpiryLeft,
    fmtR2: fmtR2,
    fmtR1: fmtR1,
    chamferPath: chamferPath,
    buildPodSparkline: buildPodSparkline,
    buildPrecisionRail: buildPrecisionRail,
    buildMobileFlow: buildMobileFlow,
    buildPulseCurveHtml: buildPulseCurveHtml,
    createStarfield: createStarfield
  };
})();
