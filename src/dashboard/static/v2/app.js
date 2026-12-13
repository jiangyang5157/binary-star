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
      cooldown = ' · cooldown ' + duration(sym.cooldown_remaining_seconds);
    }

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
          '<span class="small muted">' + esc(sym.gate_reason || "") + cooldown + "</span>" +
        "</div>" +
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
          '<td class="num">' + esc(fmtTime(s.observed_at)) + "</td>" +
          '<td class="sym">' + esc(s.symbol || "—") + "</td>" +
          "<td>" + dirBadge(s.opinion || "NEUTRAL") + "</td>" +
          '<td class="num">' + (s.confidence != null ? Math.round(s.confidence) : "—") + "</td>" +
          "<td>" + verdictBadge(s.verdict) + "</td>" +
          '<td class="num">' + (s.entry != null ? price(s.entry) : "—") + "</td>" +
          '<td><a class="btn sm" href="/sessions/' + encodeURIComponent(s.filename) + '">查看</a></td>' +
        "</tr>"
      );
    }).join("");
  }

  /* ── Nav active state ───────────────────────────────── */
  (function markNav() {
    var path = location.pathname.replace(/\/$/, "");
    document.querySelectorAll("#v2-nav a").forEach(function (a) {
      if (a.getAttribute("data-nav") === path) a.classList.add("active");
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

  startStream();
  refreshDecisions();
  setInterval(refreshDecisions, POLL_MS * 4);
})();
