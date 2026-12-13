/* BinaryStar dashboard v2 — data wiring (vanilla, no build step). */
(function () {
  "use strict";

  var POLL_MS = 5000;

  function esc(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function money(v) {
    if (v == null || !isFinite(v)) return "—";
    return "$" + Number(v).toLocaleString(undefined, { maximumFractionDigits: 2 });
  }

  function price(v) {
    if (v == null || !isFinite(v)) return "—";
    var n = Number(v);
    var dp = n >= 1000 ? 1 : n >= 1 ? 2 : 4;
    return n.toLocaleString(undefined, { minimumFractionDigits: dp, maximumFractionDigits: dp });
  }

  function duration(sec) {
    if (sec == null || !isFinite(sec)) return "—";
    sec = Math.max(0, Math.round(sec));
    if (sec < 60) return sec + "s";
    var m = Math.floor(sec / 60);
    if (m < 60) return m + "m";
    var h = Math.floor(m / 60);
    if (h < 24) return h + "h" + (m % 60 ? " " + (m % 60) + "m" : "");
    return Math.floor(h / 24) + "d " + (h % 24) + "h";
  }

  function getJSON(url) {
    return fetch(url, { headers: { Accept: "application/json" } }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }

  function setText(id, text, cls) {
    var el = document.getElementById(id);
    if (!el) return;
    el.textContent = text;
    if (cls !== undefined) el.className = "value " + cls;
  }

  /* ── Health ─────────────────────────────────────────── */
  function renderHealth(h) {
    var daemon = h.daemon || {};
    var pulse = h.pulse || {};
    var running = !!daemon.running;
    var interval = pulse.interval_minutes || 2;
    var age = pulse.age_seconds;

    // topbar
    setText("v2-mode", running ? (daemon.trade_enabled ? "TRADE" : "OBSERVE") : "STOPPED");
    setText("v2-pulse", age == null ? "—" : duration(age) + " ago");
    setText("v2-equity", money(daemon.balance));

    // sidebar foot
    var footDaemon = document.getElementById("v2-foot-daemon");
    if (footDaemon) {
      footDaemon.innerHTML =
        '<span class="dot ' + (running ? "ok" : "bad") + '"></span> ' +
        (running ? "RUNNING · " + duration(daemon.uptime_seconds) : "STOPPED");
    }
    var footPulse = document.getElementById("v2-foot-pulse");
    if (footPulse) footPulse.textContent = "pulse " + (age == null ? "—" : duration(age) + " ago");
    var footRisk = document.getElementById("v2-foot-risk");
    if (footRisk) {
      footRisk.textContent =
        (running ? (daemon.trade_enabled ? "TRADE" : "OBSERVE") : "OFF") +
        " · " + money(daemon.balance);
    }

    // tiles
    var daemonEl = document.getElementById("h-daemon");
    if (daemonEl) {
      daemonEl.textContent = running ? "RUNNING" : "STOPPED";
      daemonEl.className = "value " + (running ? "ok" : "bad");
    }
    var daemonMeta = document.getElementById("h-daemon-meta");
    if (daemonMeta) {
      daemonMeta.textContent = running
        ? "pid " + (daemon.pid || "—") + " · up " + duration(daemon.uptime_seconds)
        : "no daemon";
    }

    var marketFresh = age != null && age <= Math.max(180, interval * 60 * 1.5);
    var freshness = document.getElementById("gate-freshness");
    if (freshness) {
      if (age == null) {
        freshness.style.display = "none";
      } else if (!marketFresh) {
        freshness.style.display = "";
        freshness.textContent = "脉冲 " + duration(age) + " 前 · 数据可能已过期";
      } else {
        freshness.style.display = "none";
      }
    }
    var marketEl = document.getElementById("h-market");
    if (marketEl) {
      marketEl.textContent = age == null ? "NO DATA" : marketFresh ? "CONNECTED" : "STALE";
      marketEl.className = "value " + (age == null ? "" : marketFresh ? "ok" : "warn");
    }
    var marketMeta = document.getElementById("h-market-meta");
    if (marketMeta) marketMeta.textContent = "interval " + interval + "m · " + ((daemon.symbols || []).length || "—") + " symbols";

    var riskEl = document.getElementById("h-risk");
    if (riskEl) {
      riskEl.textContent = running ? (daemon.trade_enabled ? "TRADE" : "OBSERVE") : "IDLE";
      riskEl.className = "value " + (daemon.trade_enabled ? "warn" : "");
    }
    var riskMeta = document.getElementById("h-risk-meta");
    if (riskMeta) {
      var rp = daemon.risk_per_trade;
      riskMeta.textContent =
        (rp != null ? (rp * 100).toFixed(2) + "% risk" : "risk —") +
        " · " + (daemon.balance != null ? money(daemon.balance) + " cap" : "no cap");
    }

    setText("h-equity", money(daemon.balance));
    var eqMeta = document.getElementById("h-equity-meta");
    if (eqMeta) eqMeta.textContent = "data root " + (h.data_root || "—") + " · v" + (h.version || "—");

    var env = document.getElementById("v2-env");
    if (env) env.textContent = h.data_root || "data/prod";
  }

  /* ── Gate board ─────────────────────────────────────── */
  var SOURCES = ["flow", "size", "energy", "structure", "positioning"];

  function verdictOf(sym) {
    if (sym.gate_result === "PASS" || sym.triggered) return { cls: "woke", text: "WOKE" };
    if (sym.gate_result === "FAIL") return { cls: "blocked", text: "BLOCKED" };
    return { cls: "sleeping", text: "SLEEPING" };
  }

  var expanded = {};

  function gateCard(sym) {
    var conf = sym.confluence_score;
    var thr = sym.threshold;
    var pct = conf != null && thr ? Math.max(0, Math.min(100, (conf / thr) * 100)) : 0;
    var v = verdictOf(sym);
    var active = {};
    (sym.sources || []).forEach(function (s) { active[s] = true; });

    var chips = SOURCES.map(function (src) {
      return '<span class="chip' + (active[src] ? " on" : "") + '">' + esc(src) + "</span>";
    }).join("");

    var cooldown = "";
    if (sym.cooldown_active && sym.cooldown_remaining_seconds != null) {
      cooldown = " · cooldown " + duration(sym.cooldown_remaining_seconds);
    }

    var signalRows = (sym.signals || []).filter(function (sig) { return sig.is_active; });
    var why = signalRows.length
      ? '<table class="table why-table"><thead><tr><th>Detector</th><th>Source</th>' +
        '<th>Direction</th><th class="num">Strength</th></tr></thead><tbody>' +
        signalRows.map(function (sig) {
          var cls = sig.direction === "BULLISH" ? "bull" : sig.direction === "BEARISH" ? "bear" : "neutral";
          return "<tr>" +
            '<td class="sym">' + esc(sig.type) + "</td>" +
            '<td class="muted">' + esc(sig.source || "—") + "</td>" +
            '<td><span class="badge ' + cls + '">' + esc(sig.direction) + "</span></td>" +
            '<td class="num">' + (sig.strength != null ? Number(sig.strength).toFixed(2) : "—") + "</td>" +
          "</tr>";
        }).join("") + "</tbody></table>"
      : '<div class="small muted">no active signals</div>';

    return (
      '<div class="card">' +
        '<div class="sym-head">' +
          '<span class="sym-name">' + esc(sym.symbol) + "</span>" +
          '<span class="sym-price">$' + price(sym.price) + "</span>" +
          (sym.regime ? '<span class="sym-regime">' + esc(String(sym.regime).toUpperCase()) + "</span>" : "") +
        "</div>" +
        '<div class="gate-row"><span>confluence</span>' +
          '<span class="num">' + (conf != null ? Number(conf).toFixed(2) : "—") + "</span>" +
          '<span> / threshold </span>' +
          '<span class="num">' + (thr != null ? Number(thr).toFixed(2) : "—") + "</span>" +
          (sym.direction ? '<span class="badge ' + (sym.direction === "BULLISH" ? "bull" : sym.direction === "BEARISH" ? "bear" : "neutral") + '">' + esc(sym.direction) + "</span>" : "") +
        "</div>" +
        '<div class="meter"><div class="meter-fill" style="width:' + pct.toFixed(1) + '%"></div>' +
          '<div class="meter-thr" style="left:' + Math.min(99, pct).toFixed(1) + '%"></div></div>' +
        '<div class="row" style="margin-top:8px">' +
          '<span class="verdict ' + v.cls + '">● ' + v.text + "</span>" +
          '<span class="small muted" style="flex:1">' + esc(sym.gate_reason || "") + cooldown + "</span>" +
          '<button class="btn sm" data-why="' + esc(sym.symbol) + '">Why?</button>' +
        "</div>" +
        '<div class="why" data-why-panel="' + esc(sym.symbol) + '"' +
          (expanded[sym.symbol] ? "" : ' style="display:none"') + ">" + why + "</div>" +
        '<div class="chips">' + chips + "</div>" +
      "</div>"
    );
  }

  function renderGate(g) {
    var board = document.getElementById("gate-board");
    if (!board) return;
    var list = g.symbols || [];
    if (!list.length) {
      board.innerHTML = '<div class="empty">暂无脉冲数据 — sniper 未运行或尚未产生脉冲。</div>';
      return;
    }
    board.innerHTML = list.map(gateCard).join("");

    board.onclick = function (ev) {
      var btn = ev.target.closest ? ev.target.closest("[data-why]") : null;
      if (!btn) return;
      var sym = btn.getAttribute("data-why");
      var panel = board.querySelector('[data-why-panel="' + sym + '"]');
      if (!panel) return;
      var isOpen = panel.style.display !== "none";
      panel.style.display = isOpen ? "none" : "";
      expanded[sym] = !isOpen;
    };
  }

  /* ── Recent decisions ───────────────────────────────── */
  function fmtTime(iso) {
    if (!iso) return "—";
    var d = new Date(iso.endsWith("Z") ? iso : iso + "Z");
    if (isNaN(d.getTime())) return "—";
    return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function dirBadge(opinion) {
    var cls = opinion === "BULLISH" ? "bull" : opinion === "BEARISH" ? "bear" : "neutral";
    return '<span class="badge ' + cls + '">' + esc(opinion) + "</span>";
  }

  function verdictBadge(verdict) {
    var map = { TRADED: "bull", NO_ENTRY: "warn", NEUTRAL: "neutral", SKIPPED: "neutral" };
    return '<span class="badge ' + (map[verdict] || "neutral") + '">' + esc(verdict) + "</span>";
  }

  function renderDecisions(data) {
    var body = document.getElementById("decisions-body");
    if (!body) return;
    var list = data.sessions || [];
    if (!list.length) {
      body.innerHTML = '<tr><td colspan="7" class="muted">暂无决策记录。</td></tr>';
      return;
    }
    body.innerHTML = list.map(function (s) {
      return (
        "<tr>" +
          '<td class="num" data-label="Time">' + esc(fmtTime(s.observed_at)) + "</td>" +
          '<td class="sym" data-label="Symbol">' + esc(s.symbol || "—") + "</td>" +
          "<td data-label=\"Direction\">" + dirBadge(s.opinion || "NEUTRAL") + "</td>" +
          '<td class="num" data-label="Conf">' + (s.confidence != null ? Math.round(s.confidence) : "—") + "</td>" +
          "<td data-label=\"Verdict\">" + verdictBadge(s.verdict) + "</td>" +
          '<td class="num" data-label="Entry">' + (s.entry != null ? price(s.entry) : "—") + "</td>" +
          '<td><a class="btn sm" href="/v2/decisions/' + encodeURIComponent(s.filename) + '">查看</a></td>' +
        "</tr>"
      );
    }).join("");
  }

  /* ── Nav active state ───────────────────────────────── */
  (function markNav() {
    var path = location.pathname.replace(/\/$/, "");
    document.querySelectorAll("#v2-nav a").forEach(function (a) {
      var target = a.getAttribute("data-nav");
      var match = target === "/v2"
        ? path === target
        : (path === target || path.indexOf(target + "/") === 0);
      if (match) a.classList.add("active");
    });
  })();

  /* ── State bus (SSE with polling fallback) ──────────── */
  var handlers = [];
  var lastState = null;
  var stream = null;
  var failures = 0;
  var polling = false;

  function dispatch(state) {
    lastState = state;
    try { renderHealth(state.health || {}); } catch (e) { /* noop */ }
    try { renderGate(state.gate || {}); } catch (e) { /* noop */ }
    handlers.forEach(function (fn) {
      try { fn(state); } catch (e) { /* isolate page handlers */ }
    });
  }

  window.BSv2 = {
    onState: function (fn) {
      handlers.push(fn);
      if (lastState) fn(lastState);
    },
    getState: function () { return lastState; },
    getJSON: getJSON,
    util: { esc: esc, money: money, price: price, duration: duration },
  };

  function pollOnce() {
    Promise.all([getJSON("/api/v2/health"), getJSON("/api/v2/gate")])
      .then(function (r) { dispatch({ health: r[0], gate: r[1] }); })
      .catch(function () {});
  }

  function startPolling() {
    if (polling) return;
    polling = true;
    pollOnce();
    setInterval(pollOnce, POLL_MS);
  }

  function startStream() {
    if (!("EventSource" in window)) { startPolling(); return; }
    try {
      stream = new EventSource("/api/v2/stream?interval=2");
    } catch (e) { startPolling(); return; }

    stream.addEventListener("state", function (ev) {
      failures = 0;
      try { dispatch(JSON.parse(ev.data)); } catch (e) { /* ignore bad frame */ }
    });
    stream.onerror = function () {
      if (stream) { stream.close(); stream = null; }
      failures += 1;
      if (failures >= 2) startPolling();
      else setTimeout(startStream, 3000);
    };
  }

  function refreshDecisions() {
    getJSON("/api/v2/sessions?limit=8").then(renderDecisions).catch(function () {});
  }

  window.addEventListener("pagehide", function () {
    if (stream) { stream.close(); stream = null; }
  });
  document.addEventListener("visibilitychange", function () {
    if (document.hidden) {
      if (stream) { stream.close(); stream = null; }
    } else if (!stream && !polling) {
      startStream();
    }
  });

  /* ── Mobile drawer ──────────────────────────────────── */
  (function mobileNav() {
    var burger = document.getElementById("v2-burger");
    var sidebar = document.getElementById("v2-sidebar");
    var overlay = document.getElementById("v2-overlay");
    if (!burger || !sidebar) return;
    function setOpen(open) {
      sidebar.classList.toggle("open", open);
      if (overlay) overlay.classList.toggle("show", open);
    }
    burger.onclick = function () { setOpen(!sidebar.classList.contains("open")); };
    if (overlay) overlay.onclick = function () { setOpen(false); };
    sidebar.addEventListener("click", function (ev) {
      if (ev.target.closest && ev.target.closest("a")) setOpen(false);
    });
  })();

  /* ── Today P&L (topbar) ─────────────────────────────── */
  function dayKey(d) {
    return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
  }
  function refreshToday() {
    getJSON("/api/trades").then(function (d) {
      var el = document.getElementById("v2-today");
      if (!el) return;
      var today = dayKey(new Date());
      var trades = (d.trades || []).filter(function (t) {
        if (!t.is_filled || t.pnl_pct == null) return false;
        var d2 = new Date(t.time.endsWith("Z") ? t.time : t.time + "Z");
        return !isNaN(d2.getTime()) && dayKey(d2) === today;
      });
      if (!trades.length) { el.textContent = "—"; return; }
      var eq = 1;
      trades.forEach(function (t) { eq *= 1 + t.pnl_pct / 100; });
      var pct = (eq - 1) * 100;
      el.textContent = (pct >= 0 ? "+" : "") + pct.toFixed(2) + "% (" + trades.length + ")";
      el.className = "v " + (pct >= 0 ? "ok" : "bad");
    }).catch(function () {});
  }

  /* ── Command palette (⌘K) ───────────────────────────── */
  (function commandPalette() {
    var overlay = document.getElementById("v2-cmdk");
    var input = document.getElementById("v2-cmdk-input");
    var list = document.getElementById("v2-cmdk-list");
    var trigger = document.getElementById("v2-cmdk-btn");
    if (!overlay || !input || !list) return;

    var commands = [
      { label: "Overview", hint: "页面", run: function () { location.href = "/v2"; } },
      { label: "Live", hint: "页面", run: function () { location.href = "/v2/live"; } },
      { label: "Decisions", hint: "页面", run: function () { location.href = "/v2/decisions"; } },
      { label: "Performance", hint: "页面", run: function () { location.href = "/v2/performance"; } },
      { label: "Tools", hint: "页面", run: function () { location.href = "/v2/tools"; } },
      { label: "Run", hint: "页面 · 会话/回测/审计", run: function () { location.href = "/v2/run"; } },
      { label: "刷新数据", hint: "动作", run: function () { location.reload(); } },
      { label: "刷新 Overview", hint: "动作", run: function () { location.href = "/v2"; } },
    ];
    var filtered = commands;
    var cursor = 0;

    function render() {
      var q = (input.value || "").trim().toLowerCase();
      filtered = commands.filter(function (c) {
        return !q || c.label.toLowerCase().indexOf(q) !== -1 || c.hint.toLowerCase().indexOf(q) !== -1;
      });
      if (cursor >= filtered.length) cursor = Math.max(0, filtered.length - 1);
      list.innerHTML = filtered.length
        ? filtered.map(function (c, i) {
          return '<div class="cmdk-item' + (i === cursor ? " active" : "") + '" data-i="' + i + '">' +
            "<span>" + esc(c.label) + '</span><span class="cmdk-hint">' + esc(c.hint) + "</span></div>";
        }).join("")
        : '<div class="cmdk-empty">无匹配</div>';
    }

    function open() { overlay.hidden = false; input.value = ""; cursor = 0; render(); input.focus(); }
    function close() { overlay.hidden = true; }
    function choose(i) {
      var c = filtered[i];
      if (!c) return;
      close();
      c.run();
    }

    input.addEventListener("input", function () { cursor = 0; render(); });
    input.addEventListener("keydown", function (e) {
      if (e.key === "Escape") close();
      else if (e.key === "ArrowDown") { e.preventDefault(); cursor = Math.min(filtered.length - 1, cursor + 1); render(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); cursor = Math.max(0, cursor - 1); render(); }
      else if (e.key === "Enter") { e.preventDefault(); choose(cursor); }
    });
    list.addEventListener("click", function (e) {
      var item = e.target.closest ? e.target.closest("[data-i]") : null;
      if (item) choose(parseInt(item.getAttribute("data-i"), 10));
    });
    overlay.addEventListener("click", function (e) {
      if (e.target === overlay) close();
    });
    document.addEventListener("keydown", function (e) {
      if ((e.metaKey || e.ctrlKey) && (e.key === "k" || e.key === "K")) {
        e.preventDefault();
        if (overlay.hidden) open(); else close();
      } else if (e.key === "Escape" && !overlay.hidden) {
        close();
      }
    });
    if (trigger) trigger.addEventListener("click", open);
  })();

  startStream();
  refreshDecisions();
  refreshToday();
  setInterval(refreshDecisions, POLL_MS * 4);
  setInterval(refreshToday, 60000);
})();
