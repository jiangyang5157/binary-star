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

  var SOURCES = ["flow", "size", "energy", "structure", "positioning"];
  var selected = sessionStorage.getItem("v2-live-symbol") || null;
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
    return { cls: "sleeping", text: "SLEEPING" };
  }

  /* ── Tabs ───────────────────────────────────────────── */
  function renderTabs() {
    var el = document.getElementById("live-tabs");
    if (!el) return;
    var list = (gateState && gateState.symbols) || [];
    if (!list.length) { el.innerHTML = ""; return; }
    el.innerHTML = list.map(function (s) {
      return '<button class="tab' + (s.symbol === selected ? " active" : "") +
        '" data-sym="' + esc(s.symbol) + '">' + esc(s.symbol) + "</button>";
    }).join("");
    Array.prototype.forEach.call(el.querySelectorAll(".tab"), function (b) {
      b.onclick = function () {
        selected = b.getAttribute("data-sym");
        sessionStorage.setItem("v2-live-symbol", selected);
        renderTabs(); renderGateDetail(); renderPosition(); renderPulse();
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
    var conf = sym.confluence_score;
    var thr = sym.threshold;
    var pct = conf != null && thr ? Math.max(0, Math.min(100, (conf / thr) * 100)) : 0;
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

    var chips = SOURCES.map(function (src) {
      return '<span class="chip' + (active[src] ? " on" : "") + '">' + esc(src) + "</span>";
    }).join("");

    var cooldown = "";
    if (sym.cooldown_active && sym.cooldown_remaining_seconds != null) {
      cooldown = " · cooldown " + duration(sym.cooldown_remaining_seconds);
    }

    box.innerHTML =
      '<div class="sym-head">' +
        '<span class="sym-name" style="font-size:17px">' + esc(sym.symbol) + "</span>" +
        '<span class="sym-price">$' + price(sym.price) + "</span>" +
        (sym.atr != null ? '<span class="small muted">· ATR ' + price(sym.atr) + "</span>" : "") +
        (sym.regime ? '<span class="sym-regime">' + esc(String(sym.regime).toUpperCase()) + "</span>" : "") +
      "</div>" +
      '<div class="gate-row" style="margin-top:12px"><span>confluence</span>' +
        '<span class="num">' + (conf != null ? Number(conf).toFixed(2) : "—") + "</span>" +
        "<span> / threshold </span>" +
        '<span class="num">' + (thr != null ? Number(thr).toFixed(2) : "—") + "</span>" +
        (sym.direction ? '<span class="badge ' + (sym.direction === "BULLISH" ? "bull" : sym.direction === "BEARISH" ? "bear" : "neutral") + '">' + esc(sym.direction) + "</span>" : "") +
      "</div>" +
      '<div class="meter"><div class="meter-fill" style="width:' + pct.toFixed(1) + '%"></div>' +
        '<div class="meter-thr" style="left:' + Math.min(99, pct).toFixed(1) + '%"></div></div>' +
      '<div class="row" style="margin-top:8px">' +
        '<span class="verdict ' + v.cls + '">● ' + v.text + "</span>" +
        '<span class="small muted">' + esc(sym.gate_reason || "") + cooldown + "</span>" +
      "</div>" +
      '<div class="chips">' + chips + "</div>" +
      '<div class="divider"></div>' +
      '<table class="table"><thead><tr>' +
        "<th>Detector</th><th>Source</th><th>Direction</th>" +
        '<th class="num">Strength</th><th>State</th></tr></thead><tbody>' +
        (signals || '<tr><td colspan="5" class="muted">no signals</td></tr>') +
      "</tbody></table>";
  }

  /* ── Pulse history ──────────────────────────────────── */
  function renderPulse() {
    var box = document.getElementById("live-pulse");
    if (!box) return;
    var series = (pulseSeries && pulseSeries[selected]) || [];
    if (!series.length) {
      box.innerHTML = '<div class="empty">暂无 pulse 历史。</div>';
      return;
    }

    var tail = series.slice(-60);
    var values = tail.map(function (p) { return p.confluence_score || 0; });
    var thresholds = tail.map(function (p) { return p.threshold || 1; });
    var maxV = Math.max.apply(null, values.concat(thresholds)) || 1;
    var maxV2 = maxV * 1.15;
    var w = 600, h = 90;
    var pts = values.map(function (v, i) {
      var x = tail.length === 1 ? 0 : (i / (tail.length - 1)) * w;
      var y = h - (v / maxV2) * h;
      return x.toFixed(1) + "," + y.toFixed(1);
    }).join(" ");
    var lastThr = thresholds[thresholds.length - 1] || 0;
    var thrY = h - (lastThr / maxV2) * h;

    var rows = tail.slice(-8).reverse().map(function (p) {
      return "<tr>" +
        '<td class="muted small">' + esc(formatTime(p.at)) + "</td>" +
        '<td class="num">' + (p.confluence_score != null ? Number(p.confluence_score).toFixed(2) : "—") + "</td>" +
        '<td class="num muted">' + (p.threshold != null ? Number(p.threshold).toFixed(2) : "—") + "</td>" +
        '<td><span class="badge ' + (p.direction === "BULLISH" ? "bull" : p.direction === "BEARISH" ? "bear" : "neutral") + '">' + esc(p.direction || "—") + "</span></td>" +
      "</tr>";
    }).join("");

    box.innerHTML =
      '<div class="card-head"><h3>Pulse history</h3>' +
        '<span class="small muted">近 ' + tail.length + " 个脉冲 · confluence vs threshold</span></div>" +
      '<svg class="spark" viewBox="0 0 ' + w + " " + h + '" preserveAspectRatio="none">' +
        '<line x1="0" y1="' + thrY.toFixed(1) + '" x2="' + w + '" y2="' + thrY.toFixed(1) +
          '" stroke="#d4a348" stroke-opacity="0.55" stroke-dasharray="4 4"/>' +
        '<polyline fill="none" stroke="#4a8fe0" stroke-width="1.6" points="' + pts + '"/>' +
      "</svg>" +
      '<table class="table" style="margin-top:8px"><thead><tr>' +
        "<th>Time</th><th class=\"num\">Conf</th><th class=\"num\">Thr</th><th>Dir</th>" +
        "</tr></thead><tbody>" + rows + "</tbody></table>";
  }

  function formatTime(iso) {
    var d = parseDate(iso);
    return !d || isNaN(d.getTime()) ? "—" : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function loadPulse() {
    getJSON("/api/v2/pulse-history?limit=80").then(function (d) {
      pulseSeries = d.series || {};
      renderPulse();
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

    if (running) {
      box.innerHTML =
        '<div class="card-head"><h3>Sniper control</h3>' +
          '<span class="badge bull" style="margin-left:auto">RUNNING</span></div>' +
        '<div class="kv"><span>Symbols</span><b>' + esc((daemon.symbols || []).join(", ")) + "</b></div>" +
        '<div class="kv"><span>Mode</span><b>' + (daemon.trade_enabled ? "TRADE" : "OBSERVE") + "</b></div>" +
        '<div class="kv"><span>Risk</span><b>' + (daemon.risk_per_trade != null ? (daemon.risk_per_trade * 100).toFixed(2) + "%" : "—") + "</b></div>" +
        (daemon.trade_enabled && daemon.balance != null
          ? '<div class="kv"><span>Cap</span><b>' + money(daemon.balance) + "</b></div>"
          : "") +
        '<div class="kv"><span>Uptime</span><b>' + duration(daemon.uptime_seconds) + "</b></div>" +
        '<div class="row" style="margin-top:12px">' +
          '<button class="btn danger" id="sniper-stop">⏹ Stop sniper</button>' +
        "</div>" +
        '<div class="notice" id="ctl-notice" style="display:none"></div>';
      var stopBtn = document.getElementById("sniper-stop");
      if (stopBtn) stopBtn.onclick = stopSniper;
      setNotice(notice);
      setButtonsDisabled(busy);
      return;
    }

    box.innerHTML =
      '<div class="card-head"><h3>Sniper control</h3>' +
        '<span class="badge neutral" style="margin-left:auto">STOPPED</span></div>' +
      '<div class="field"><span class="lbl">Symbols（一个 daemon 可同时盯多个）</span>' +
        '<div class="chk-group" id="ctl-symbols">' + symbolChoices() + "</div></div>" +
      '<div class="field"><span class="lbl">Mode</span>' +
        '<div class="seg" id="ctl-mode">' +
          '<button data-mode="observe"' + (controlMode === "observe" ? ' class="on"' : "") + ">Observe</button>" +
          '<button data-mode="trade"' + (controlMode === "trade" ? ' class="on"' : "") + ">Trade</button>" +
        "</div></div>" +
      '<div class="field"><span class="lbl">Risk %</span>' +
        '<input class="input" id="ctl-risk" value="' + esc(controlRisk) + '"></div>' +
      '<div class="field"><span class="lbl">Cap USDT (optional)</span>' +
        '<input class="input" id="ctl-cap" value="' + esc(controlCap) + '"></div>' +
      '<div class="row" style="margin-top:12px">' +
        '<button class="btn primary" id="sniper-start">▶ Start sniper</button>' +
      "</div>" +
      '<p class="small muted" style="margin-top:8px">切换模式会重启 daemon；有持仓时 Guardian 继续保护。</p>' +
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

  /* ── Events feed ────────────────────────────────────── */
  function renderEvents(data) {
    var box = document.getElementById("live-events");
    if (!box) return;
    var list = (data && data.events) || [];
    var cls = { wake: "gold", decision: "neutral", audit: "bull" };
    box.innerHTML =
      '<div class="card-head"><h3>Events</h3>' +
        '<span class="small muted" style="margin-left:auto">wake / 决策 / 审计</span></div>' +
      (list.length
        ? list.map(function (e) {
          return '<div class="kv"><span>' +
            '<span class="badge ' + (cls[e.type] || "neutral") + '">' + esc(String(e.type || "").toUpperCase()) + "</span> " +
            '<b>' + esc(e.symbol || "") + "</b> " +
            '<span class="muted small">' + esc(e.title || "") + " · " + esc(formatTime(e.at)) + "</span>" +
            "</span>" +
            (e.href ? '<a class="btn sm" href="' + esc(e.href) + '">查看</a>' : "") +
          "</div>";
        }).join("")
        : '<div class="empty">暂无事件。</div>');
  }

  function loadEvents() {
    getJSON("/api/v2/events?limit=8").then(renderEvents).catch(function () {});
  }

  /* ── Position card ──────────────────────────────────── */
  function renderPosition() {
    var box = document.getElementById("live-position");
    if (!box) return;
    var sym = currentSymbol();
    if (!sym) { box.innerHTML = ""; return; }
    var pos = sym.position || {};
    var qty = pos.net_qty || 0;
    var flat = !qty;
    box.innerHTML =
      '<div class="card-head"><h3>Position</h3>' +
        '<span class="badge ' + (flat ? "neutral" : "gold") + '" style="margin-left:auto">' +
        (flat ? "FLAT" : (qty > 0 ? "LONG " + qty : "SHORT " + Math.abs(qty))) + "</span></div>" +
      '<div class="kv"><span>Entry</span><b>' + (pos.entry_price != null ? "$" + price(pos.entry_price) : "—") + "</b></div>" +
      '<div class="kv"><span>Take profit</span><b>' + (pos.tp_price != null ? "$" + price(pos.tp_price) : "—") + "</b></div>" +
      '<div class="kv"><span>Stop loss</span><b>' + (pos.sl_price != null ? "$" + price(pos.sl_price) : "—") + "</b></div>" +
      '<div class="kv"><span>Active orders</span><b>' + esc(pos.active_orders != null ? pos.active_orders : 0) + "</b></div>" +
      '<div class="kv"><span>Cooldown</span><b>' +
        (sym.cooldown_active ? duration(sym.cooldown_remaining_seconds) : "—") + "</b></div>";
  }

  /* ── Health card ────────────────────────────────────── */
  function renderHealthCard() {
    var box = document.getElementById("live-health");
    if (!box || !healthState) return;
    var d = healthState.daemon || {};
    var p = healthState.pulse || {};
    box.innerHTML =
      '<div class="card-head"><h3>Health</h3></div>' +
      '<div class="kv"><span>Daemon</span><b>' + (d.running ? "RUNNING" : "STOPPED") + "</b></div>" +
      '<div class="kv"><span>Uptime</span><b>' + duration(d.uptime_seconds) + "</b></div>" +
      '<div class="kv"><span>Pulse age</span><b>' + (p.age_seconds != null ? duration(p.age_seconds) + " ago" : "—") + "</b></div>" +
      '<div class="kv"><span>Interval</span><b>' + (p.interval_minutes != null ? p.interval_minutes + "m" : "—") + "</b></div>" +
      '<div class="kv"><span>Data root</span><b>' + esc(healthState.data_root || "—") + "</b></div>" +
      '<div class="kv"><span>Version</span><b>v' + esc(healthState.version || "—") + "</b></div>";
  }

  /* ── State wiring ───────────────────────────────────── */
  function onState(state) {
    gateState = state.gate || gateState;
    healthState = state.health || healthState;
    if (!selected) {
      var list = (gateState && gateState.symbols) || [];
      if (list.length) selected = list[0].symbol;
    }
    renderTabs(); renderGateDetail(); renderPosition(); renderControl(); renderHealthCard();
  }

  if (BS.onState) BS.onState(onState);
  loadPulse();
  loadEvents();
  setInterval(loadPulse, 10000);
  setInterval(loadEvents, 15000);
})();
