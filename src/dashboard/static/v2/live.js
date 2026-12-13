/* BinaryStar dashboard v2 — Live page (gate detail + control). */
(function () {
  "use strict";

  var BS = window.BSv2 || {};
  var U = BS.util || {};
  var esc = U.esc || function (v) { return String(v == null ? "" : v); };
  var price = U.price || function (v) { return v == null ? "—" : String(v); };
  var duration = U.duration || function (v) { return v == null ? "—" : String(v) + "s"; };
  var money = U.money || function (v) { return v == null ? "—" : "$" + v; };
  var getJSON = BS.getJSON;
  var parseDate = U.parseDate || function (v) { return new Date(v); };

  var SOURCE_DESC = BS.sourceDesc || {};
  var selected = sessionStorage.getItem("v2-live-symbol") || null;
  var PULSE_WINDOW = 60;   // chart window: last N pulses (~2h at a 2m cadence)

  var gateState = null;
  var healthState = null;
  var pulseSeries = {};
  var busy = false;
  var notice = "";

  function currentSymbol() {
    var list = (gateState && gateState.symbols) || [];
    if (!selected && list.length) selected = list[0].symbol;
    return list.filter(function (s) { return s.symbol === selected; })[0] || null;
  }

  function verdictOf(sym) {
    if (!sym) return { cls: "sleeping", text: "NO DATA" };
    if (sym.gate_result === "PASS" || sym.triggered) return { cls: "woke", text: "WOKE" };
    if (sym.gate_result === "FAIL") return { cls: "blocked", text: "BLOCKED" };
    if (sym.cooldown_active &&
        String(sym.gate_reason || "").toUpperCase().indexOf("COOLDOWN") === 0) {
      return { cls: "cooldown", text: "COOLDOWN" };
    }
    return { cls: "sleeping", text: "SLEEPING" };
  }

  /* ── Tabs ───────────────────────────────────────────── */
  function hasPosition(sym) {
    var pos = (sym && sym.position) || {};
    return Number(pos.net_qty || 0) !== 0;
  }

  function positionKind(sym) {
    var pos = (sym && sym.position) || {};
    var qty = Number(pos.net_qty || 0);
    var orders = Number(pos.active_orders || 0);
    if (qty !== 0) return "position";
    if (orders > 0 || pos.entry_price != null) return "pending";
    return "flat";
  }

  function symbolSeg() {
    var list = (gateState && gateState.symbols) || [];
    return '<div class="seg seg-sm" id="live-symbol-seg">' + list.map(function (s) {
      return '<button data-sym="' + esc(s.symbol) + '"' +
        (s.symbol === selected ? ' class="on"' : "") + ">" + esc(s.symbol) +
        (hasPosition(s) ? '<span class="seg-dot" title="有持仓"></span>' : "") + "</button>";
    }).join("") + "</div>";
  }

  function bindSymbolSeg(box) {
    var seg = box.querySelector("#live-symbol-seg");
    if (!seg) return;
    Array.prototype.forEach.call(seg.querySelectorAll("button"), function (b) {
      b.onclick = function () {
        selected = b.getAttribute("data-sym");
        sessionStorage.setItem("v2-live-symbol", selected);
        renderGateDetail();
        renderPosition();
        renderSpark();
      };
    });
  }

  /* ── Gate detail ────────────────────────────────────── */
  function renderGateDetail() {
    var box = document.getElementById("live-gate");
    if (!box) return;
    var sym = currentSymbol();
    if (!sym) {
      box.innerHTML = '<div class="empty">暂无脉冲数据 — sniper 未运行或尚未产生脉冲。</div>';
      return;
    }
    var v = verdictOf(sym);
    var reason = { summary: reasonSummary(sym) };
    var conf = sym.confluence_score;
    var thr = sym.threshold;
    var confPct = Math.max(0, Math.min(100, (Number(conf) || 0) * 100));
    var thrPct = Math.max(0, Math.min(100, (Number(thr) || 0) * 100));
    var active = {};
    (sym.sources || []).forEach(function (s) { active[s] = true; });

    var signals = (sym.signals || []).map(function (sig) {
      var dirCls = sig.direction === "BULLISH" ? "bull" : sig.direction === "BEARISH" ? "bear" : "neutral";
      return "<tr>" +
        '<td class="sym" data-label="Detector">' + esc(sig.type) + "</td>" +
        '<td class="muted" data-label="Source">' + esc(sig.source || "—") + "</td>" +
        '<td data-label="Direction"><span class="badge ' + dirCls + '">' + esc(sig.direction || "—") + "</span></td>" +
        '<td class="num" data-label="Strength">' + (sig.strength != null ? Number(sig.strength).toFixed(2) : "—") + "</td>" +
        "<td data-label=\"State\">" + (sig.is_active
          ? '<span class="badge warn">active</span>'
          : '<span class="badge neutral">idle</span>') + "</td>" +
        "</tr>";
    }).join("");

    var sourceList = (gateState && gateState.all_sources && gateState.all_sources.length)
      ? gateState.all_sources
      : Object.keys(SOURCE_DESC);
    var chips = sourceList.map(function (src) {
      var desc = SOURCE_DESC[src] ? " — " + SOURCE_DESC[src] : "";
      return '<span class="chip' + (active[src] ? " on" : "") + '" title="' +
        esc(src + desc) + '">' + esc(src) + "</span>";
    }).join("");

    var cooldown = "";
    if (sym.cooldown_active && sym.cooldown_remaining_seconds != null) {
      cooldown = " · cooldown " + duration(sym.cooldown_remaining_seconds);
    }

    box.innerHTML =
      '<div class="card-head">' +
        symbolSeg() +
        '<span class="sym-price">$' + price(sym.price) + "</span>" +
        (sym.atr != null ? '<span class="small muted">ATR ' + price(sym.atr) + "</span>" : "") +
        (sym.direction ? '<span class="badge ' + (sym.direction === "BULLISH" ? "bull" : sym.direction === "BEARISH" ? "bear" : "neutral") + '">' + esc(sym.direction) + "</span>" : "") +
        (sym.regime ? '<span class="sym-regime">' + esc(String(sym.regime).toUpperCase()) + "</span>" : "") +
      "</div>" +
      '<div class="meter-wrap" title="confluence ' +
        (conf != null ? Number(conf).toFixed(2) : "—") + " / threshold " +
        (thr != null ? Number(thr).toFixed(2) : "—") + '">' +
        '<div class="meter">' +
          '<div class="meter-fill' + (confPct >= thrPct ? " over" : "") + '" style="width:' +
            confPct.toFixed(1) + '%"></div>' +
          '<div class="meter-thr" style="left:' + Math.min(99.5, thrPct).toFixed(1) + '%"></div>' +
        "</div>" +
      "</div>" +
      '<div class="sparkline"><svg id="live-spark"></svg></div>' +
      '<div class="row gate-verdict-row">' +
        '<span class="gate-state ' + v.cls + '"><span class="gate-dot"></span>' + v.text + "</span>" +
        '<span class="gate-reason" title="' + esc(reason.summary.full) + '">' +
          esc(reason.summary.short) + cooldown + "</span>" +
      "</div>" +
      '<div class="chips">' + chips + "</div>" +
      '<div class="divider"></div>' +
      '<table class="table"><thead><tr>' +
        "<th>Detector</th><th>Source</th><th>Direction</th>" +
        '<th class="num">Strength</th><th>State</th></tr></thead><tbody>' +
        (signals || '<tr><td colspan="5" class="muted">no signals</td></tr>') +
      "</tbody></table>";
    renderSpark();
    bindSymbolSeg(box);
  }

  /* ── Pulse history ──────────────────────────────────── */
  function svgEl(name, attrs) {
    var node = document.createElementNS("http://www.w3.org/2000/svg", name);
    Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]); });
    return node;
  }

  /* Confluence over the last PULSE_WINDOW pulses, on the same 0–1 scale as
     the meter above it. */
  function renderSpark() {
    var svg = document.getElementById("live-spark");
    if (!svg) return;
    while (svg.firstChild) svg.removeChild(svg.firstChild);

    var series = (pulseSeries && pulseSeries[selected]) || [];
    var w = Math.max(160, Math.round(svg.clientWidth || (svg.parentElement && svg.parentElement.clientWidth) || 600));
    var h = 44;
    svg.setAttribute("viewBox", "0 0 " + w + " " + h);
    svg.setAttribute("preserveAspectRatio", "xMidYMid meet");

    var tail = series.slice(-PULSE_WINDOW);
    if (tail.length < 2) {
      var msg = svgEl("text", {
        x: w / 2, y: h / 2 + 3, "text-anchor": "middle",
        fill: "#6f8098", "font-size": "10",
      });
      msg.textContent = "pulse 历史不足";
      svg.appendChild(msg);
      return;
    }

    var thr = Number(tail[tail.length - 1].threshold) || 0.3;
    function x(i) { return (i / (tail.length - 1)) * w; }
    function y(v) { return h - Math.max(0, Math.min(1, Number(v) || 0)) * h; }

    // threshold line (same gold as the meter's tick)
    svg.appendChild(svgEl("line", {
      x1: 0, x2: w, y1: y(thr).toFixed(1), y2: y(thr).toFixed(1),
      stroke: "#d4a348", "stroke-opacity": "0.55", "stroke-dasharray": "4 4",
    }));
    var pts = tail.map(function (p, i) {
      return x(i).toFixed(1) + "," + y(p.confluence_score).toFixed(1);
    }).join(" ");
    svg.appendChild(svgEl("polyline", {
      fill: "none", stroke: "#4a8fe0", "stroke-width": "1.6",
      "stroke-linejoin": "round", points: pts,
    }));
  }

  function loadPulse() {
    getJSON("/api/v2/pulse-history?limit=" + PULSE_WINDOW).then(function (d) {
      pulseSeries = d.series || {};
      renderSpark();
    }).catch(function () {});
  }

  /* ── Control ────────────────────────────────────────── */
  function symbolChoices() {
    var configured = (healthState && healthState.supported_symbols) || [];
    if (!configured.length) return '<span class="small muted">—</span>';
    var saved = null;
    try { saved = JSON.parse(sessionStorage.getItem("v2-sniper-symbols") || "null"); } catch (e) { /* ignore */ }
    if (!Array.isArray(saved) || !saved.length) saved = configured.slice();
    return configured.map(function (sym) {
      var checked = saved.indexOf(sym) !== -1 ? " checked" : "";
      return '<label class="chk"><input type="checkbox" value="' + esc(sym) + '"' + checked + ">" +
        esc(sym) + "</label>";
    }).join("");
  }

  var controlSig = null;      // only rebuild when running/config changes
  var controlMode = "observe"; // preserved across rebuilds
  var controlRisk = "1";
  var controlCap = "500";

  function updateControlStats() {
    if (!healthState) return;
    var d = healthState.daemon || {};
    var p = healthState.pulse || {};
    var interval = p.interval_minutes || 2;
    var age = p.age_seconds;
    var fresh = age != null && age <= Math.max(180, interval * 60 * 1.5);

    var up = document.getElementById("ctl-uptime");
    if (up) up.textContent = "up " + duration(d.uptime_seconds);
    var pulseEl = document.getElementById("ctl-pulse");
    if (pulseEl) pulseEl.textContent = age != null ? duration(age) + " ago" : "—";
    var freshEl = document.getElementById("ctl-fresh");
    if (freshEl) freshEl.className = "dot " + (fresh ? "ok" : "warn");
  }

  function setNotice(msg) {
    notice = msg || "";
    var el = document.getElementById("ctl-notice");
    if (!el) return;
    el.textContent = notice;
    el.style.display = notice ? "" : "none";
  }

  function setButtonsDisabled(disabled) {
    ["sniper-start", "sniper-stop"].forEach(function (id) {
      var btn = document.getElementById(id);
      if (btn) btn.disabled = disabled;
    });
  }

  function renderControl() {
    var box = document.getElementById("live-control");
    if (!box) return;
    var daemon = (healthState && healthState.daemon) || {};
    var running = !!daemon.running;
    var configured = (healthState && healthState.supported_symbols) || [];

    // Rebuilding on every SSE tick reset the checkboxes/mode the user just
    // picked. Rebuild only when the structural state actually changes.
    var sig = (running ? "run" : "stop") + "|" + configured.join(",");
    if (sig === controlSig) return;
    controlSig = sig;

    var pulse = (healthState && healthState.pulse) || {};
    var interval = pulse.interval_minutes || 2;
    var age = pulse.age_seconds;
    var fresh = age != null && age <= Math.max(180, interval * 60 * 1.5);

    if (running) {
      var symbolBadges = (daemon.symbols || []).map(function (sym) {
        return '<span class="badge neutral">' + esc(sym) + "</span>";
      }).join("");
      box.innerHTML =
        '<div class="ctl-bar">' +
          '<div class="ctl-status">' +
            '<span class="dot ok"></span>' +
            '<span class="ctl-state">RUNNING</span>' +
            '<span class="ctl-sub" id="ctl-uptime">up ' + duration(daemon.uptime_seconds) + "</span>" +
          "</div>" +
          '<span class="ctl-sep"></span>' +
          '<div class="ctl-group">' + (symbolBadges || '<span class="ctl-meta">—</span>') + "</div>" +
          '<div class="ctl-group">' +
            '<span class="mode-badge ' + (daemon.trade_enabled ? "trade" : "observe") + '">' +
              (daemon.trade_enabled ? "TRADE" : "OBSERVE") + "</span>" +
            (daemon.risk_per_trade != null
              ? '<span class="ctl-meta">risk ' + (daemon.risk_per_trade * 100).toFixed(2) + "%</span>"
              : "") +
            (daemon.trade_enabled && daemon.balance != null
              ? '<span class="ctl-meta">cap ' + money(daemon.balance) + "</span>"
              : "") +
          "</div>" +
          '<span class="ctl-sep"></span>' +
          '<div class="ctl-group">' +
            '<span class="dot ' + (fresh ? "ok" : "warn") + '" id="ctl-fresh"></span>' +
            '<span class="ctl-meta">pulse <span id="ctl-pulse">' +
              (age != null ? duration(age) + " ago" : "—") + "</span></span>" +
            '<span class="ctl-hint">every ' + interval + "m</span>" +
          "</div>" +
          '<span class="spacer"></span>' +
          '<button class="btn danger" id="sniper-stop">⏹ Stop</button>' +
        "</div>" +
        '<div class="notice" id="ctl-notice" style="display:none"></div>';
      var stopBtn = document.getElementById("sniper-stop");
      if (stopBtn) stopBtn.onclick = stopSniper;
      setNotice(notice);
      setButtonsDisabled(busy);
      return;
    }

    box.innerHTML =
      '<div class="ctl-bar">' +
        '<div class="ctl-status">' +
          '<span class="dot"></span>' +
          '<span class="ctl-state">STOPPED</span>' +
        "</div>" +
      "</div>" +
      '<div class="filters" style="margin-top:12px">' +
        '<div class="field tight grow"><span class="lbl">Symbols</span>' +
          '<div class="chk-group" id="ctl-symbols">' + symbolChoices() + "</div></div>" +
        '<div class="field tight"><span class="lbl">Mode</span>' +
          '<div class="seg" id="ctl-mode">' +
            '<button data-mode="observe"' + (controlMode === "observe" ? ' class="on"' : "") + ">Observe</button>" +
            '<button data-mode="trade"' + (controlMode === "trade" ? ' class="on"' : "") + ">Trade</button>" +
          "</div></div>" +
        '<div class="field tight" style="min-width:90px"><span class="lbl">Risk %</span>' +
          '<input class="input" id="ctl-risk" value="' + esc(controlRisk) + '"></div>' +
        '<div class="field tight" style="min-width:110px"><span class="lbl">Cap USDT</span>' +
          '<input class="input" id="ctl-cap" value="' + esc(controlCap) + '"></div>' +
        '<div class="field tight"><span class="lbl">&nbsp;</span>' +
          '<button class="btn primary" id="sniper-start">▶ Start sniper</button></div>' +
      "</div>" +
      '<div class="notice" id="ctl-notice" style="display:none"></div>';

    Array.prototype.forEach.call(box.querySelectorAll("#ctl-mode button"), function (b) {
      b.onclick = function () {
        controlMode = b.getAttribute("data-mode");
        Array.prototype.forEach.call(box.querySelectorAll("#ctl-mode button"), function (x) {
          x.classList.toggle("on", x === b);
        });
      };
    });

    var startBtn = document.getElementById("sniper-start");
    if (startBtn) {
      startBtn.onclick = function () {
        controlRisk = (document.getElementById("ctl-risk").value || "").trim();
        controlCap = (document.getElementById("ctl-cap").value || "").trim();
        var symbols = Array.prototype.map.call(
          document.querySelectorAll("#ctl-symbols input:checked"),
          function (b) { return b.value; }
        ).join(",");
        var riskPct = parseFloat(controlRisk);
        var cap = controlCap ? parseFloat(controlCap) : null;
        if (!symbols) { setNotice("请至少选择一个交易对。"); return; }
        if (!isFinite(riskPct) || riskPct <= 0 || riskPct > 100) {
          setNotice("风险 % 必须在 0–100 之间。");
          return;
        }
        sessionStorage.setItem("v2-sniper-symbols", JSON.stringify(symbols.split(",")));
        startSniper(symbols, controlMode === "trade", riskPct / 100, cap);
      };
    }
    setNotice(notice);
    setButtonsDisabled(busy);
  }

  function startSniper(symbols, trade, risk, cap) {
    var modeLabel = trade ? "TRADE（真实下单）" : "OBSERVE（只观察）";
    if (!window.confirm("启动 sniper？\n符号: " + symbols + "\n模式: " + modeLabel + "\n风险: " + (risk * 100).toFixed(2) + "%")) return;
    busy = true;
    setButtonsDisabled(true);
    setNotice("");
    fetch("/api/sniper/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        symbol_prefix: symbols, trade: trade, balance: cap, risk_per_trade: risk, llm: trade,
      }),
    }).then(function (r) {
      return r.json().then(function (d) { return { ok: r.ok, status: r.status, body: d }; });
    }).then(function (res) {
      busy = false;
      setButtonsDisabled(false);
      if (!res.ok) setNotice("启动失败: " + (res.body.detail || res.status));
      else setTimeout(loadPulse, 500);
    }).catch(function (e) {
      busy = false;
      setButtonsDisabled(false);
      setNotice("启动失败: " + e);
    });
  }

  function stopSniper() {
    if (!window.confirm("停止 sniper？有持仓时 Guardian 仍会保护仓位。")) return;
    busy = true;
    setButtonsDisabled(true);
    setNotice("");
    fetch("/api/sniper/stop", { method: "POST" })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, status: r.status, body: d }; }); })
      .then(function (res) {
        busy = false;
        setButtonsDisabled(false);
        if (!res.ok) setNotice("停止失败: " + (res.body.detail || res.status));
      })
      .catch(function (e) {
        busy = false;
        setButtonsDisabled(false);
        setNotice("停止失败: " + e);
      });
  }

  /* ── Position card ──────────────────────────────────── */
  function reasonSummary(sym) {
    var raw = String(sym.gate_reason || "");
    var short = raw;
    var m;
    if (raw.indexOf("BELOW_THRESHOLD") === 0) {
      short = "未达阈值";
    } else if ((m = raw.match(/MIN_ACTIVE_SIGNALS:.*requires ≥(\d+).*got (\d+)/))) {
      short = "同向信号 " + m[2] + "/" + m[1] + " 不足";
    } else if (raw.indexOf("MIN_ACTIVE_TREND") === 0) {
      short = "趋势信号不足";
    } else if (raw.indexOf("MIN_SOURCES") === 0) {
      short = "独立来源不足";
    } else if (raw.indexOf("DIRECTIONAL_SANITY") === 0) {
      short = "逆势且无 CVD 确认";
    } else if (raw.indexOf("CHAOS_SURVIVAL") === 0) {
      short = "Chaos 行情禁止动量入场";
    } else if (raw.indexOf("COOLDOWN") === 0) {
      short = "冷却中";
    } else if (raw.indexOf("gate_crashed") === 0) {
      short = "gate 异常";
    } else if (raw.indexOf("no evaluation") === 0) {
      short = "本脉冲未评估";
    }
    if (short === raw && raw.length > 46) short = raw.slice(0, 46) + "…";
    return { short: short, full: raw };
  }

  function fmtPriceOrDash(v) {
    return v == null || !isFinite(v) ? "—" : "$" + price(v);
  }

  function num(v) {
    var n = Number(v);
    return isFinite(n) && n > 0 ? n : null;
  }

  /* Price lane, modelled on the legacy dashboard's _calcPriceLane:
     - protected: track spans SL..TP, entry/current sit inside, segment between
       them is coloured by profit, entry hides when it falls off-screen;
     - naked (no TP/SL orders): track spans entry..current only;
     - pending: same geometry but amber, since nothing is filled yet. */
  function positionLane(sym, pos, qty) {
    var entry = num(pos.entry_price);
    var tp = num(pos.tp_price);
    var sl = num(pos.sl_price);
    var cur = num(sym.price);
    if (!entry || !cur) return "";

    var isPending = qty === 0;
    var longSide = qty > 0 || (isPending && tp && entry && tp > entry);
    var profitable = !isPending && (longSide ? cur > entry : cur < entry);
    var tone = isPending ? "pending" : profitable ? "ok" : "bad";

    var hasRange = tp && sl && Math.abs(tp - sl) > 1e-9;
    var lo, hi, labels = "";
    if (hasRange) {
      lo = longSide ? sl : tp;
      hi = longSide ? tp : sl;
      labels = '<span class="lane-lbl ' + (longSide ? "sl" : "tp") + '">' + price(lo) + "</span>" +
               '<span class="lane-lbl ' + (longSide ? "tp" : "sl") + '">' + price(hi) + "</span>";
    } else {
      lo = Math.min(entry, cur);
      hi = Math.max(entry, cur);
      var pad = (hi - lo) * 0.12 || entry * 0.001 || 1;
      lo -= pad;
      hi += pad;
    }
    if (hi <= lo) return "";

    function pct(v) { return ((v - lo) / (hi - lo)) * 100; }
    function clampPct(v) { return Math.max(0, Math.min(100, pct(v))); }

    var entryPct = pct(entry);
    var curPct = clampPct(cur);
    var entryOnScreen = entryPct >= 0 && entryPct <= 100;

    var seg = "";
    if (hasRange && entryOnScreen) {
      var from = Math.min(entryPct, curPct);
      var width = Math.abs(curPct - entryPct);
      seg = '<span class="lane-seg ' + tone + '" style="left:' + from.toFixed(2) +
            "%;width:" + width.toFixed(2) + '%"></span>';
    }

    var rText = "";
    var rCls = "";
    if (!isPending && entry !== sl) {
      var risk = Math.abs(entry - sl);
      var r = longSide ? (cur - entry) / risk : (entry - cur) / risk;
      if (isFinite(r)) {
        rText = (r >= 0 ? "+" : "") + r.toFixed(2) + "R";
        rCls = r >= 0 ? "ok" : "bad";
      }
    }

    var loLabel = "";
    var restLabels = "";
    if (labels) {
      var splitAt = labels.indexOf("</span>") + "</span>".length;
      loLabel = labels.slice(0, splitAt);
      restLabels = labels.slice(splitAt);
    }

    return '<div class="lane-row">' +
      loLabel +
      '<div class="lane">' +
        '<div class="lane-track"></div>' +
        seg +
        (entryOnScreen
          ? '<span class="lane-dot entry" style="left:' + entryPct.toFixed(2) + '%" title="Entry ' +
            price(entry) + '"></span>'
          : "") +
        '<span class="lane-dot cur ' + tone + '" style="left:' + curPct.toFixed(2) +
          '%" title="Price ' + price(cur) + '"></span>' +
      "</div>" +
      restLabels +
      (rText ? '<span class="lane-r ' + rCls + '">' + rText + "</span>" : "") +
    "</div>";
  }

  function renderPosition() {
    var box = document.getElementById("live-position");
    if (!box) return;
    var list = (gateState && gateState.symbols) || [];
    var positions = list.filter(function (s) { return positionKind(s) === "position"; });
    var pendings = list.filter(function (s) { return positionKind(s) === "pending"; });

    var badge = positions.length
      ? '<span class="badge gold" style="margin-left:auto">' + positions.length + " open</span>"
      : (pendings.length
        ? '<span class="badge warn" style="margin-left:auto">FLAT · ' + pendings.length + " pending</span>"
        : '<span class="badge neutral" style="margin-left:auto">FLAT</span>');
    var head = '<div class="card-head"><h3>Open positions</h3>' + badge + "</div>";

    if (!positions.length && !pendings.length) {
      box.innerHTML = head + '<div class="small muted">无持仓，无挂单。</div>';
      return;
    }

    var html = positions.map(function (sym) {
      var pos = sym.position || {};
      var qty = Number(pos.net_qty || 0);
      var sideCls = qty > 0 ? "bull" : "bear";
      return '<div class="pos-block">' +
        '<div class="kv"><span><b class="mono">' + esc(sym.symbol) + "</b> " +
          '<span class="badge ' + sideCls + '">' + (qty > 0 ? "LONG" : "SHORT") + "</span></span>" +
          '<b class="mono">' + Math.abs(qty) + "</b></div>" +
        positionLane(sym, pos, qty) +
        '<div class="kv"><span>Entry / TP / SL</span><b>' +
          fmtPriceOrDash(pos.entry_price) + " / " + fmtPriceOrDash(pos.tp_price) +
          " / " + fmtPriceOrDash(pos.sl_price) + "</b></div>" +
        '<div class="kv"><span>Protective orders</span><b>' +
          esc(pos.active_orders != null ? pos.active_orders : 0) + "</b></div>" +
      "</div>";
    }).join("");

    if (pendings.length) {
      html += '<div class="pos-group">Pending orders</div>' + pendings.map(function (sym) {
        var pos = sym.position || {};
        return '<div class="pos-block">' +
          '<div class="kv"><span><b class="mono">' + esc(sym.symbol) + "</b> " +
            '<span class="badge warn">PENDING</span></span>' +
            '<b class="mono">limit @ ' + fmtPriceOrDash(pos.entry_price) + "</b></div>" +
          positionLane(sym, pos, 0) +
          '<div class="kv"><span>Open orders</span><b>' +
            esc(pos.active_orders != null ? pos.active_orders : 0) + "</b></div>" +
        "</div>";
      }).join("");
    }

    box.innerHTML = head + html;
  }

  /* ── State wiring ───────────────────────────────────── */
  function onState(state) {
    gateState = state.gate || gateState;
    healthState = state.health || healthState;
    if (!selected) {
      var list = (gateState && gateState.symbols) || [];
      if (list.length) selected = list[0].symbol;
    }
    renderGateDetail(); renderPosition(); renderControl(); updateControlStats();
  }

  if (BS.onState) BS.onState(onState);
  loadPulse();
  setInterval(loadPulse, 10000);
})();
