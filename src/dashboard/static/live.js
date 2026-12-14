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


  /* ── Per-symbol card（新架构：read / actions / chosen / position / loop）── */
  function macroCls(m) {
    return m === "TREND_UP" ? "bull" : m === "TREND_DOWN" ? "bear"
      : (m === "RANGE" || m === "COILING") ? "warn" : "neutral";
  }
  function microCls(m) {
    m = String(m || "").toUpperCase();
    return m.indexOf("LONG") === 0 ? "bull" : m.indexOf("SHORT") === 0 ? "bear" : "neutral";
  }
  function actionRow(a) {
    var order = a.order;
    var act = a.hold || !order
      ? '<span class="badge neutral">HOLD</span> <span class="small muted">' + esc(a.reason || "") + "</span>"
      : '<span class="badge ' + microCls(a.direction) + '">' + esc(a.direction) + " " + esc(order.kind || "") + "</span>" +
        ' <span class="mono small">e=' + esc(order.entry) + " tp=" + esc(order.tp) +
        " sl=" + esc(order.sl) + " rr=" + esc(order.rr) + "</span>";
    return '<tr><td class="sym">' + esc(a.strategy_id) + "</td><td>" + act + "</td></tr>";
  }
  function eventsHtml(evts) {
    if (!evts || !evts.length) return '<div class="small muted">尚无 loop 事件</div>';
    return evts.map(function (e) {
      var d = e.detail ? " " + JSON.stringify(e.detail) : "";
      return '<div class="small mono muted">#' + esc(e.tick) + " " + esc(e.price) + " " +
        esc(e.event) + esc(d) + "</div>";
    }).join("");
  }

  function gateCardHtml(sym) {
    var chosen = sym.chosen;
    var actions = sym.actions || [];
    var loopCls = sym.loop_running ? "bull" : "neutral";
    return '<section class="card symbol-card">' +
      '<div class="card-head">' +
        '<span class="sym-name">' + esc(sym.symbol) + "</span>" +
        '<span class="sym-price">$' + price(sym.price) + "</span>" +
        '<span class="badge ' + macroCls(sym.macro) + '">' + esc(sym.macro || "—") + "</span>" +
        '<span class="badge ' + microCls(sym.micro) + '">' + esc(sym.micro || "—") + "</span>" +
        (sym.confidence ? '<span class="badge gold">conf ' + esc(sym.confidence) + "</span>" : "") +
        '<span class="spacer"></span>' +
        '<span class="badge ' + loopCls + '">' + (sym.loop_running ? "loop 运行中" : "loop 停止") + "</span>" +
      "</div>" +
      '<div class="small muted" style="margin-top:6px">read: ' + esc(sym.reasoning || "—") + "</div>" +
      '<div class="divider"></div>' +
      '<table class="table"><thead><tr><th>Strategy</th><th>Action</th></tr></thead><tbody>' +
        (actions.length ? actions.map(actionRow).join("") : '<tr><td colspan="2" class="muted">尚无决策</td></tr>') +
      "</tbody></table>" +
      '<div class="kv" style="margin-top:8px"><span>Chosen</span><b>' +
        (chosen ? esc(chosen.strategy_id + " " + chosen.direction + " " + ((chosen.order || {}).kind || ""))
                : "HOLD") + "</b></div>" +
      (chosen && chosen.order
        ? '<div class="kv"><span>Order</span><b class="mono">e=' + esc(chosen.order.entry) +
          " tp=" + esc(chosen.order.tp) + " sl=" + esc(chosen.order.sl) +
          " rr=" + esc(chosen.order.rr) + "</b></div>"
        : "") +
      positionSection(sym) +
      '<div class="divider"></div>' +
      '<div class="small muted">loop 事件</div>' + eventsHtml(sym.loop_events) +
      (sym.run_id
        ? '<div class="row" style="margin-top:8px"><span class="small muted mono">run ' + esc(sym.run_id) + "</span>" +
          '<a class="btn sm" href="/decisions/' + encodeURIComponent(sym.run_id) + '">查看</a></div>'
        : "") +
    "</section>";
  }

  function positionSection(sym) {
    var kind = positionKind(sym);
    if (kind === "flat") return "";
    var pos = sym.position || {};

    if (kind === "pending") {
      return '<div class="pos-in-card">' +
        '<div class="kv"><span><span class="badge warn">PENDING</span></span>' +
          '<b class="mono">limit @ ' + fmtPriceOrDash(pos.entry_price) + "</b></div>" +
        positionLane(sym, pos, 0) +
        '<div class="kv"><span>Open orders</span><b>' +
          esc(pos.active_orders != null ? pos.active_orders : 0) + "</b></div>" +
      "</div>";
    }

    var qty = Number(pos.net_qty || 0);
    var sideCls = qty > 0 ? "bull" : "bear";
    return '<div class="pos-in-card">' +
      '<div class="kv"><span><span class="badge ' + sideCls + '">' +
        (qty > 0 ? "LONG" : "SHORT") + "</span></span>" +
        '<b class="mono">' + Math.abs(qty) + "</b></div>" +
      positionLane(sym, pos, qty) +
      '<div class="kv"><span>Entry / TP / SL</span><b>' +
        fmtPriceOrDash(pos.entry_price) + " / " + fmtPriceOrDash(pos.tp_price) +
        " / " + fmtPriceOrDash(pos.sl_price) + "</b></div>" +
      '<div class="kv"><span>Protective orders</span><b>' +
        esc(pos.active_orders != null ? pos.active_orders : 0) + "</b></div>" +
    "</div>";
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
  var STRATEGIES = ["vp_trend", "vp_range"];
  var controlStrategies = STRATEGIES.slice();
  try {
    var savedStr = JSON.parse(sessionStorage.getItem("loop-strategies") || "null");
    if (Array.isArray(savedStr) && savedStr.length) controlStrategies = savedStr;
  } catch (e) { /* ignore */ }

  function strategyChoices() {
    return STRATEGIES.map(function (name) {
      var checked = controlStrategies.indexOf(name) !== -1 ? " checked" : "";
      return '<label class="chk"><input type="checkbox" value="' + esc(name) + '"' + checked + ">" +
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
      (s.stage != null ? ' <span class="small muted">S' + esc(s.stage) + "</span>" : "") +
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
        );
        var riskPct = parseFloat(controlRisk);
        var cap = controlCap ? parseFloat(controlCap) : null;
        if (!symbols) { setNotice("请至少选择一个交易对。"); return; }
        if (!controlStrategies.length) { setNotice("请至少选择一个策略。"); return; }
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
        strategies: controlStrategies.join(","),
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
