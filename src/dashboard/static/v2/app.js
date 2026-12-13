/* BinaryStar dashboard v2 — shell: health, gate board, activity, stream. */
(function () {
  "use strict";

  var POLL_MS = 5000;
  var ACTIVITY_MS = 15000;

  /* ── Helpers ────────────────────────────────────────── */
  function parseDate(value) {
    if (!value) return null;
    var str = String(value).trim();
    if (!str) return null;
    // Already carries a timezone (Z or +HH:MM) — parse as-is.
    if (/[zZ]$/.test(str) || /[+-]\d{2}:\d{2}$/.test(str)) return new Date(str);
    return new Date(str + "Z");
  }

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

  function timeOfDay(iso) {
    var d = parseDate(iso);
    return !d || isNaN(d.getTime())
      ? "—"
      : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function getJSON(url) {
    return fetch(url, { headers: { Accept: "application/json" } }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }

  /* ── Health tiles ───────────────────────────────────── */
  function renderHealth(h) {
    var daemon = h.daemon || {};
    var pulse = h.pulse || {};
    var running = !!daemon.running;
    var interval = pulse.interval_minutes || 2;
    var age = pulse.age_seconds;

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
    if (marketMeta) marketMeta.textContent = "interval " + interval + "m";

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
        (daemon.trade_enabled && daemon.balance != null ? " · cap " + money(daemon.balance) : "");
    }

    var symbols = daemon.symbols || [];
    var symEl = document.getElementById("h-symbols");
    if (symEl) symEl.textContent = symbols.length ? String(symbols.length) : "—";
    var symMeta = document.getElementById("h-symbols-meta");
    if (symMeta) symMeta.textContent = symbols.length ? symbols.join(" · ") : "none";

    var env = document.getElementById("v2-env");
    if (env) env.textContent = h.data_root || "data/prod";
    var version = document.getElementById("v2-version");
    if (version) version.textContent = "v" + (h.version || "—");
  }

  /* ── Gate board ─────────────────────────────────────── */
  var openMeters = {};

  var SOURCE_DESC = {
    flow: "CVD momentum / absorption / large trade / vol surge",
    divergence: "CVD divergence (price vs flow)",
    volatility: "squeeze",
    structure: "boundary test (VAH/VAL)",
    liquidity: "liquidation hunt",
    positioning: "positioning extreme (OI / long-short)",
    cross_symbol: "leader sync",
  };

  function verdictOf(sym) {
    if (sym.gate_result === "PASS" || sym.triggered) return { cls: "woke", text: "WOKE" };
    if (sym.gate_result === "FAIL") return { cls: "blocked", text: "BLOCKED" };
    if (sym.cooldown_active &&
        String(sym.gate_reason || "").toUpperCase().indexOf("COOLDOWN") === 0) {
      return { cls: "cooldown", text: "COOLDOWN" };
    }
    return { cls: "sleeping", text: "SLEEPING" };
  }

  function gateCard(sym) {
    var conf = sym.confluence_score;
    var thr = sym.threshold;
    var confPct = Math.max(0, Math.min(100, (Number(conf) || 0) * 100));
    var thrPct = Math.max(0, Math.min(100, (Number(thr) || 0) * 100));
    var v = verdictOf(sym);

    var cooldown = "";
    if (sym.cooldown_active && sym.cooldown_remaining_seconds != null) {
      cooldown = " · cooldown " + duration(sym.cooldown_remaining_seconds);
    }

    return (
      '<div class="card">' +
        '<div class="sym-head">' +
          '<span class="sym-name">' + esc(sym.symbol) + "</span>" +
          '<span class="sym-price">$' + price(sym.price) + "</span>" +
          (sym.direction ? '<span class="badge ' + (sym.direction === "BULLISH" ? "bull" : sym.direction === "BEARISH" ? "bear" : "neutral") + '">' + esc(sym.direction) + "</span>" : "") +
          (sym.regime ? '<span class="sym-regime">' + esc(String(sym.regime).toUpperCase()) + "</span>" : "") +
        "</div>" +
        '<div class="meter-wrap" tabindex="0" title="点击查看 confluence / threshold" data-meter="' +
          esc(sym.symbol) + '">' +
          '<div class="meter">' +
            '<div class="meter-fill' + (confPct >= thrPct ? " over" : "") + '" style="width:' +
              confPct.toFixed(1) + '%"></div>' +
            '<div class="meter-thr" style="left:' + Math.min(99.5, thrPct).toFixed(1) + '%"></div>' +
          "</div>" +
          '<div class="meter-info"' + (openMeters[sym.symbol] ? "" : ' style="display:none"') + ">" +
            "confluence " + (conf != null ? Number(conf).toFixed(2) : "—") +
            " · threshold " + (thr != null ? Number(thr).toFixed(2) : "—") +
          "</div>" +
        "</div>" +
        '<div class="row" style="margin-top:8px">' +
          '<span class="verdict ' + v.cls + '">● ' + v.text + "</span>" +
          '<span class="small muted" style="flex:1">' + esc(sym.gate_reason || "") + cooldown + "</span>" +
        "</div>" +
      "</div>"
    );
  }

  function renderGate(g) {
    var board = document.getElementById("gate-board");
    if (!board) return;
    var list = g.symbols || [];
    if (!list.length) {
      board.innerHTML = '<div class="empty">暂无脉冲数据 — sniper 未运行或尚未产生脉冲。</div>';
      renderPositions([]);
      return;
    }
    board.innerHTML = list.map(gateCard).join("");
    Array.prototype.forEach.call(board.querySelectorAll(".meter-wrap"), function (wrap) {
      wrap.onclick = function () {
        var key = wrap.getAttribute("data-meter");
        var info = wrap.querySelector(".meter-info");
        if (!info) return;
        var isOpen = info.style.display !== "none";
        info.style.display = isOpen ? "none" : "";
        openMeters[key] = !isOpen;
      };
    });
    renderPositions(list);
  }

  /* ── Open positions strip (only when exposed) ─────────── */
  function renderPositions(list) {
    var box = document.getElementById("v2-positions");
    if (!box) return;
    var open = (list || []).filter(function (sym) {
      return Number(((sym.position || {}).net_qty) || 0) !== 0;
    });
    if (!open.length) {
      box.style.display = "none";
      return;
    }
    box.style.display = "";
    box.innerHTML = '<div class="pos-strip">' +
      '<span class="badge gold">' + open.length + " open</span>" +
      '<div class="pos-strip-items">' + open.map(function (sym) {
        var pos = sym.position || {};
        var qty = Number(pos.net_qty || 0);
        var side = qty > 0 ? "LONG" : "SHORT";
        var sideCls = qty > 0 ? "bull" : "bear";
        return '<span class="pos-item">' +
          '<b class="mono">' + esc(sym.symbol) + "</b>" +
          '<span class="badge ' + sideCls + '">' + side + "</span>" +
          '<span class="mono">' + Math.abs(qty) + "</span>" +
          '<span class="muted small">entry ' + money(pos.entry_price) +
            " · TP " + money(pos.tp_price) + " · SL " + money(pos.sl_price) + "</span>" +
        "</span>";
      }).join("") + "</div>" +
      '<a class="btn sm" href="/v2/live">Live →</a>' +
    "</div>";
  }

  /* ── Activity feed (wakes / decisions / audits) ─────── */
  var ACTIVITY_BADGE = { wake: "gold", decision: "neutral", audit: "bull" };

  function renderActivity(data) {
    var box = document.getElementById("v2-activity");
    if (!box) return;
    var list = (data && data.events) || [];
    var hint = document.getElementById("activity-count");
    if (hint) hint.textContent = list.length ? "最近 " + list.length + " 条" : "—";

    if (!list.length) {
      box.innerHTML = '<div class="empty">暂无活动记录。</div>';
      return;
    }
    box.innerHTML = list.map(function (e) {
      var badge = ACTIVITY_BADGE[e.type] || "neutral";
      return '<div class="feed-row">' +
        '<span class="feed-time">' + esc(timeOfDay(e.at)) + "</span>" +
        '<span class="badge ' + badge + '">' + esc(String(e.type || "").toUpperCase()) + "</span>" +
        (e.symbol ? '<b class="feed-sym">' + esc(e.symbol) + "</b>" : "") +
        '<span class="feed-text">' + esc(e.title || "") +
          (e.detail ? ' <span class="muted">· ' + esc(e.detail) + "</span>" : "") + "</span>" +
        '<span class="spacer"></span>' +
        (e.href ? '<a class="btn sm" href="' + esc(e.href) + '">查看</a>' : "") +
      "</div>";
    }).join("");
  }

  function loadActivity() {
    if (!document.getElementById("v2-activity")) return;
    getJSON("/api/v2/events?limit=12").then(renderActivity).catch(function () {});
  }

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
    sourceDesc: SOURCE_DESC,
    util: { esc: esc, money: money, price: price, duration: duration, parseDate: parseDate },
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

  /* ── Init ───────────────────────────────────────────── */
  startStream();
  loadActivity();
  setInterval(loadActivity, ACTIVITY_MS);
})();
