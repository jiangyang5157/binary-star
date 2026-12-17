/* BinaryStar dashboard — Live: every symbol at once (no switching). */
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
  var gateState = null;
  var healthState = null;
  var busy = false;
  var notice = "";

  function positionKind(sym) {
    var pos = (sym && sym.position) || {};
    var qty = Number(pos.net_qty || 0);
    var orders = Number(pos.active_orders || 0);
    if (qty !== 0) return "position";
    if (orders > 0 || pos.entry_price != null) return "pending";
    return "flat";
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


  /* ── Per-symbol card：实时监控（市场 / 连接 / pulse / 持仓 / 上次决策）── */
  function macroCls(m) {
    return m === "TREND_UP" ? "bull" : m === "TREND_DOWN" ? "bear"
      : (m === "RANGE" || m === "COILING") ? "warn" : "neutral";
  }
  function microCls(m) {
    m = String(m || "").toUpperCase();
    return m.indexOf("LONG") === 0 ? "bull" : m.indexOf("SHORT") === 0 ? "bear" : "neutral";
  }
  function fmtAge(iso) {
    if (!iso) return "—";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return "—";
    var s = Math.max(0, Math.round((Date.now() - d.getTime()) / 1000));
    if (s < 60) return s + "s ago";
    if (s < 3600) return Math.round(s / 60) + "m ago";
    return (s / 3600).toFixed(1) + "h ago";
  }
  function fmtClock(iso) {
    if (!iso) return "—";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return "—";
    return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }
  function connState(sym) {
    var err = sym.loop_error || "";
    if (!sym.loop_running) return { cls: "neutral", text: "loop 停止", dot: "neutral" };
    if (err) return { cls: "bear", text: "异常: " + String(err).slice(0, 40), dot: "bad" };
    var age = sym.loop_updated_at ? (Date.now() - new Date(sym.loop_updated_at).getTime()) / 1000 : null;
    if (age == null) return { cls: "warn", text: "启动中", dot: "warn" };
    if (age > 180) return { cls: "warn", text: "tick 超时 (" + fmtAge(sym.loop_updated_at) + ")", dot: "warn" };
    return { cls: "bull", text: "连接正常", dot: "ok" };
  }
  function decisionLine(sym) {
    var chosen = sym.chosen;
    if (chosen && chosen.order) {
      return '<span class="badge ' + microCls(chosen.direction) + '">' +
        esc(chosen.strategy_id + " " + chosen.direction + " " + (chosen.order.kind || "")) + "</span>" +
        ' <span class="mono small">e=' + esc(chosen.order.entry) + " tp=" + esc(chosen.order.tp) +
        " sl=" + esc(chosen.order.sl) + " rr=" + esc(chosen.order.rr) + "</span>";
    }
    var holds = (sym.actions || []).filter(function (a) { return a.hold && a.reason; })
      .map(function (a) { return a.strategy_id + ": " + a.reason; });
    return '<span class="badge neutral">HOLD</span>' +
      (holds.length ? ' <span class="small muted">' + esc(holds.join(" · ")) + "</span>" : "");
  }

  function gateCardHtml(sym) {
    var conn = connState(sym);
    var interval = (healthState && healthState.pulse && healthState.pulse.interval_minutes) || 15;
    var lastDec = sym.generated_at;                    // 决策 bar 的 open_time
    var lastMs = lastDec ? new Date(lastDec).getTime() : null;
    var decidedMs = lastMs != null ? lastMs + interval * 60000 : null;   // 决策在 bar 收盘时做出
    var decidedIso = decidedMs != null ? new Date(decidedMs).toISOString() : null;
    var nextDec = (decidedMs != null && sym.loop_running)
      ? new Date(decidedMs + interval * 60000).toISOString() : null;
    return '<section class="card symbol-card">' +
      '<div class="card-head">' +
        '<span class="sym-name">' + esc(sym.symbol) + "</span>" +
        '<span class="sym-price">$' + price(sym.price) + "</span>" +
        '<span class="badge ' + macroCls(sym.macro) + '">' + esc(sym.macro || "—") + "</span>" +
        '<span class="badge ' + microCls(sym.micro) + '">' + esc(sym.micro || "—") + "</span>" +
        (sym.confidence ? '<span class="badge gold">conf ' + esc(sym.confidence) + "</span>" : "") +
        '<span class="spacer"></span>' +
        '<span class="conn"><span class="conn-dot ' + conn.dot + '"></span>' + esc(conn.text) + "</span>" +
      "</div>" +
      '<div class="pulse-strip">' +
        '<span title="决策在该 bar 收盘时做出（+' + esc(interval) + 'm）">上次决策 <b>' + esc(fmtClock(decidedIso || lastDec)) + "</b> " +
          "<span class='muted'>(bar " + esc(fmtClock(lastDec)) + " · " + esc(fmtAge(decidedIso || lastDec)) + ")</span></span>" +
        '<span class="sep">·</span>' +
        '<span>节奏 <b>' + esc(interval) + "m</b>" +
          (nextDec ? " · 下次 <b>~" + esc(fmtClock(nextDec)) + "</b>" : " · loop 停止") + "</span>" +
        '<span class="sep">·</span>' +
        '<span>最后 tick <b>' + esc(fmtClock(sym.loop_updated_at)) + "</b> <span class='muted'>(" + esc(fmtAge(sym.loop_updated_at)) + ")</span></span>" +
      "</div>" +
      positionSection(sym) +
      '<div class="divider"></div>' +
      '<div class="decision-line"><span class="small muted">上次决策</span> ' +
        '<b>' + esc((sym.macro || "—") + " / " + (sym.micro || "—")) + "</b> → " + decisionLine(sym) +
      "</div>" +
      resultLine(sym) +
      lastTradeLine(sym) +
      eventsHtml(sym) +
      '<div class="row" style="margin-top:8px">' +
        (sym.key ? '<a class="btn sm" href="/decisions/' + encodeURIComponent(sym.key) + '">查看决策</a>' : "") +
        '<a class="btn sm" href="/logs?symbol=' + encodeURIComponent(sym.symbol || "") + '">查看日志</a>' +
      "</div>" +
    "</section>";
  }

  function positionSection(sym) {
    var kind = positionKind(sym);
    var pos = sym.position || {};
    var interval = (healthState && healthState.pulse && healthState.pulse.interval_minutes) || 15;
    var decKey = pos.decision_key || "";
    var strat = pos.strategy_id || "";
    var decBtn = decKey
      ? '<a class="btn sm" href="/decisions/' + encodeURIComponent(decKey) + '">开仓决策</a>'
      : "";
    if (kind === "flat") {
      return '<div class="pos-in-card"><span class="badge neutral">FLAT</span> ' +
        '<span class="small muted">无持仓 / 无挂单</span></div>';
    }
    if (kind === "pending") {
      var waitTxt = "—";
      if (pos.decision_ts != null && Number(pos.decision_ts) > 0) {
        var placed = Number(pos.decision_ts) + interval * 60000;
        var refT = sym.loop_updated_at ? new Date(sym.loop_updated_at).getTime() : Date.now();
        var waited = Math.max(0, Math.round((refT - placed) / 60000));
        waitTxt = "已等 " + waited + "m（超时 2h）";
      }
      return '<div class="pos-in-card">' +
        '<div class="kv"><span><span class="badge warn">PENDING</span> ' +
          esc(String(pos.direction || "").toUpperCase()) + " limit" +
          (strat ? ' <span class="small muted">· ' + esc(strat) + "</span>" : "") + "</span>" +
          '<b class="mono">@ ' + fmtPriceOrDash(pos.entry_price) + "</b></div>" +
        positionLane(sym, pos, 0) +
        '<div class="kv"><span>SL / TP</span><b class="mono">' +
          fmtPriceOrDash(pos.sl_price) + " / " + fmtPriceOrDash(pos.tp_price) + "</b></div>" +
        '<div class="kv"><span>挂单</span><b class="small muted">' + esc(waitTxt) + "</b></div>" +
        (decBtn ? '<div class="row" style="margin-top:6px">' + decBtn + "</div>" : "") +
      "</div>";
    }
    var qty = Number(pos.net_qty || 0);
    var sideCls = qty > 0 ? "bull" : "bear";
    return '<div class="pos-in-card">' +
      '<div class="kv"><span><span class="badge ' + sideCls + '">' + (qty > 0 ? "LONG" : "SHORT") + "</span>" +
        (strat ? ' <span class="small muted">· ' + esc(strat) + "</span>" : "") + "</span>" +
        '<b class="mono">' + Math.abs(qty) + "</b></div>" +
      positionLane(sym, pos, qty) +
      (decBtn ? '<div class="row" style="margin-top:6px">' + decBtn + "</div>" : "") +
    "</div>";
  }

  /* 上次决策的结果（audit 当前版本） */
  function resultLine(sym) {
    var kind = sym && sym.kind ? sym.kind : (sym && sym.chosen ? "open" : "hold");
    if (!kind || kind === "hold") return "";
    var res = sym.result || {};
    var labels = {
      tp: ["TP 止盈", "bull"], sl: ["SL 止损", "bear"],
      no_fill: ["未成交 no_fill", "neutral"], open: ["未定 open/pending", "warn"],
    };
    var m = labels[kind] || [String(kind).toUpperCase(), "neutral"];
    var pnl = res.pnl_r;
    var h = '<div class="decision-line" style="margin-top:4px"><span class="small muted">结果</span> ' +
      '<span class="badge ' + m[1] + '">' + esc(m[0]) + "</span>";
    if (pnl != null && isFinite(pnl)) {
      h += ' <b class="mono ' + (pnl >= 0 ? "text-ok" : "text-bad") + '">' +
        (pnl >= 0 ? "+" : "") + Number(pnl).toFixed(2) + "R</b>";
    }
    if (kind === "open") {
      h += ' <span class="small muted">audit 未落盘（等后续 bar / 去补数据）</span>';
    }
    h += "</div>";
    return h;
  }

  /* 最近一笔 live 真实平仓 */
  function lastTradeLine(sym) {
    var t = sym.last_trade;
    if (!t || t.pnl_r == null) return "";
    var cls = t.exit_reason === "tp" ? "bull" : t.exit_reason === "sl" ? "bear" : "neutral";
    return '<div class="decision-line" style="margin-top:4px"><span class="small muted">最近平仓（live）</span> ' +
      '<span class="badge ' + cls + '">' + esc(String(t.exit_reason || "").toUpperCase() || "—") + "</span> " +
      '<b class="mono ' + (t.pnl_r >= 0 ? "text-ok" : "text-bad") + '">' +
      (t.pnl_r >= 0 ? "+" : "") + Number(t.pnl_r).toFixed(2) + "R</b>" +
      (t.decision_key ? ' <a class="small" href="/decisions/' + encodeURIComponent(t.decision_key) + '">查看决策</a>' : "") +
      "</div>";
  }

  /* loop 最近事件（最多 4 条） */
  function eventsHtml(sym) {
    var evs = (sym.loop_events || []).slice(-4);
    if (!evs.length) return "";
    var cls = {
      hold: "neutral", enter: "warn", fill: "neutral", exit: "bull", move_sl: "neutral",
      partial: "neutral", entry_timeout: "warn", entry_rejected: "warn", error: "bear",
      stop: "neutral", start: "neutral",
    };
    return '<div class="live-events">' + evs.map(function (e) {
      var d = e.detail || {};
      var bits = [];
      if (d.reason) bits.push(d.reason);
      if (d.entry != null && e.event === "enter") bits.push("e=" + d.entry);
      if (d.qty != null) bits.push("qty " + d.qty);
      if (d.pnl_r != null) bits.push((d.pnl_r >= 0 ? "+" : "") + Number(d.pnl_r).toFixed(2) + "R");
      var txt = String(bits.join(" · ")).slice(0, 110);
      return '<div class="live-ev">' +
        '<span class="ev-name">#' + esc(e.tick != null ? e.tick : "—") + "</span>" +
        '<span class="badge ' + (cls[e.event] || "neutral") + '">' + esc(e.event) + "</span>" +
        '<span class="ev-px">' + esc(e.price != null ? "$" + price(e.price) : "—") + "</span>" +
        (txt ? '<span class="muted small">' + esc(txt) + "</span>" : "") +
        "</div>";
    }).join("") + "</div>";
  }

  function renderSymbols() {
    var box = document.getElementById("live-symbols");
    if (!box) return;
    var list = (gateState && gateState.symbols) || [];
    if (!list.length) {
      box.innerHTML = '<div class="empty">暂无决策数据 — loop 未运行或尚未产生决策。</div>';
      return;
    }
    box.innerHTML = list.map(gateCardHtml).join("");
  }

  /* ── Pulse sparkline (one per symbol card) ───────────── */
  function strategyList() {
    return (healthState && healthState.strategies) || ["vp_trend", "vp_range"];
  }
  var controlStrategies = strategyList().slice(0, 1);   // P2d 单策略：一次 live run 只选一个策略
  try {
    var savedStr = JSON.parse(sessionStorage.getItem("loop-strategies") || "null");
    if (Array.isArray(savedStr) && savedStr.length) controlStrategies = [savedStr[0]];
  } catch (e) { /* ignore */ }

  function strategyChoices() {
    return strategyList().map(function (name, i) {
      var checked = controlStrategies[0] === name || (!controlStrategies.length && i === 0) ? " checked" : "";
      return '<label class="chk"><input type="radio" name="ctl-strategy" value="' + esc(name) + '"' + checked + ">" +
        esc(name) + "</label>";
    }).join("");
  }

  function symbolChoices() {
    var configured = (healthState && healthState.supported_symbols) || [];
    if (!configured.length) return '<span class="small muted">—</span>';
    var saved = null;
    try { saved = JSON.parse(sessionStorage.getItem("loop-symbols") || "null"); } catch (e) { /* ignore */ }
    if (!Array.isArray(saved) || !saved.length) saved = configured.slice();
    // 多 symbol：每个 symbol 一个 runner（checkbox 多选，默认全选）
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
    ["loop-start", "loop-stop"].forEach(function (id) {
      var btn = document.getElementById(id);
      if (btn) btn.disabled = disabled;
    });
  }

  /* In-flight session banner: the daemon writes active_session while it runs
     the classify + deterministic chain, so the page shows progress instead of
     looking frozen for ~10-60s. */
  function renderSessionBanner() {
    var box = document.getElementById("live-session");
    if (!box) return;
    var daemon = (healthState && healthState.daemon) || {};
    var s = daemon.active_session;
    if (!s) {
      box.style.display = "none";
      box.innerHTML = "";
      return;
    }
    var label = s.stage_label || s.activity || "running";
    box.style.display = "";
    box.innerHTML =
      '<span class="pulse-dot"></span>' +
      '<b class="mono">' + esc(s.symbol || "—") + "</b> session" +
      ' <span class="small muted">· ' + esc(label) + "</span>" +
      (s.elapsed_seconds != null
        ? ' <span class="small muted">· ' + duration(s.elapsed_seconds) + "</span>"
        : "");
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
          '<button class="btn danger" id="loop-stop">⏹ Stop</button>' +
        "</div>" +
        '<div class="notice" id="ctl-notice" style="display:none"></div>';
      var stopBtn = document.getElementById("loop-stop");
      if (stopBtn) stopBtn.onclick = stopLoop;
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
        '<div class="field tight grow"><span class="lbl">Strategies</span>' +
          '<div class="chk-group" id="ctl-strategies">' + strategyChoices() + "</div></div>" +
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
          '<button class="btn primary" id="loop-start">▶ Start loop</button></div>' +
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

    var startBtn = document.getElementById("loop-start");
    if (startBtn) {
      startBtn.onclick = function () {
        controlRisk = (document.getElementById("ctl-risk").value || "").trim();
        controlCap = (document.getElementById("ctl-cap").value || "").trim();
        var symbols = Array.prototype.map.call(
          document.querySelectorAll("#ctl-symbols input:checked"),
          function (b) { return b.value; }
        ).join(",");
        controlStrategies = Array.prototype.map.call(
          document.querySelectorAll("#ctl-strategies input:checked"),
          function (b) { return b.value; }
        ).slice(0, 1);   // P2d 单策略
        var riskPct = parseFloat(controlRisk);
        var cap = controlCap ? parseFloat(controlCap) : null;
        if (!symbols) { setNotice("请至少选择一个交易对。"); return; }
        if (!controlStrategies.length) { setNotice("请选择一个策略。"); return; }
        sessionStorage.setItem("loop-strategies", JSON.stringify(controlStrategies));
        if (!isFinite(riskPct) || riskPct <= 0 || riskPct > 100) {
          setNotice("风险 % 必须在 0–100 之间。");
          return;
        }
        sessionStorage.setItem("loop-symbols", JSON.stringify(symbols.split(",")));
        startLoop(symbols, controlMode === "trade", riskPct / 100, cap);
      };
    }
    setNotice(notice);
    setButtonsDisabled(busy);
  }

  function startLoop(symbols, trade, risk, cap) {
    var modeLabel = trade ? "TRADE（真实下单）" : "OBSERVE（只观察，不产生订单）";
    var lines = ["启动 Live loop？", "符号: " + symbols,
                 "策略: " + controlStrategies.join(", "), "模式: " + modeLabel];
    if (trade) {
      lines.push("风险: " + (risk * 100).toFixed(2) + "%");
      lines.push("资金上限: " + (cap ? "$" + cap : "未设置（使用交易所实际权益）"));
    }
    if (!window.confirm(lines.join("\n"))) return;
    busy = true;
    setButtonsDisabled(true);
    setNotice("");
    fetch("/api/loop/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        symbol_prefix: symbols, trade: trade, balance: cap, risk_per_trade: risk, llm: trade,
        strategy: controlStrategies[0],
      }),
    }).then(function (r) {
      return r.json().then(function (d) { return { ok: r.ok, status: r.status, body: d }; });
    }).then(function (res) {
      busy = false;
      setButtonsDisabled(false);
      if (!res.ok) setNotice("启动失败: " + (res.body.detail || res.status));
    }).catch(function (e) {
      busy = false;
      setButtonsDisabled(false);
      setNotice("启动失败: " + e);
    });
  }

  function stopLoop() {
    if (!window.confirm(
      "停止 loop？\n\n" +
      "Guardian 会随 daemon 一起停止：持仓仅由交易所上已有的 OCO（TP/SL）保护，" +
      "不再有 breakeven / trailing / 自动重挂。"
    )) return;
    busy = true;
    setButtonsDisabled(true);
    setNotice("");
    fetch("/api/loop/stop", { method: "POST" })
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


  /* ── State wiring ───────────────────────────────────── */
  function onState(state) {
    gateState = state.gate || gateState;
    healthState = state.health || healthState;
    renderSymbols();
    renderSessionBanner();
    renderControl();
    updateControlStats();
  }

  if (BS.onState) BS.onState(onState);
})();
