/* BinaryStar dashboard — shell: shared helpers, state bus (SSE + polling), nav. */
(function () {
  "use strict";

  var POLL_MS = 5000;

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

  function getJSON(url) {
    return fetch(url, { headers: { Accept: "application/json" } }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }

  /* ── Shell (sidebar env/version) ────────────────────── */
  function renderShell(health) {
    var env = document.getElementById("app-env");
    if (env) env.textContent = (health && health.data_root) || "data";
    var version = document.getElementById("app-version");
    if (version) version.textContent = "v" + ((health && health.version) || "—");
    var fresh = document.getElementById("app-fresh");
    if (fresh) {
      var pulse = (health && health.pulse) || {};
      var running = !!(health && health.daemon && health.daemon.running);
      var root = (health && health.data_root) || "data";
      var isBacktest = root === "backtest";
      var age = pulse.age_seconds != null ? duration(pulse.age_seconds) + " 前" : "";
      var parts = [];
      if (age) {
        // 明确来源：backtest 根 = 回测/手动计算；data 根 = live loop 或 Run once（标注 loop 是否在跑）
        parts.push(isBacktest ? "回测最新决策 " + age
          : (running ? "live 运行中 · 最新决策 " + age : "最新决策 " + age + "（loop 未运行）"));
      } else if (running) parts.push("live 运行中");
      fresh.textContent = parts.join(" · ") || "—";
      fresh.title = "当前数据根 " + root + " 的最新一条 decision" +
        (pulse.at ? "（" + pulse.at + "）" : "") +
        (running ? " · live loop 运行中" : " · live loop 未运行") +
        "；来源不区分 Run once / 回测计算 / live loop";
      fresh.style.color = running ? "var(--bull)" : "";
    }
  }

  /* ── 统一状态徽章：hold | tp | sl | no_fill | open（+ 已定结果的 R）── */
  function kindBadge(kind, pnlR) {
    var k = String(kind == null ? "hold" : kind).toLowerCase();
    var map = {
      tp: ["TP", "bull"], sl: ["SL", "bear"], no_fill: ["NO_FILL", "neutral"],
      open: ["OPEN", "warn"], hold: ["HOLD", "neutral"],
    };
    var m = map[k] || [String(kind).toUpperCase(), "neutral"];
    var title = k === "open" ? "未定：open（已成交未触 TP/SL）或 pending（forward 数据不够）"
      : k === "no_fill" ? "未成交：限价单在 fill_window 内没等到成交"
      : k === "hold" ? "HOLD：没有策略下单" : "";
    var html = '<span class="badge ' + m[1] + '"' + (title ? ' title="' + esc(title) + '"' : "") + ">" + esc(m[0]) + "</span>";
    if (pnlR != null && isFinite(pnlR) && (k === "tp" || k === "sl")) {
      html += ' <b class="mono ' + (pnlR >= 0 ? "text-ok" : "text-bad") + '">' +
        (pnlR >= 0 ? "+" : "") + Number(pnlR).toFixed(2) + "R</b>";
    }
    return html;
  }

  function _ageStr(iso) {
    var d = iso ? new Date(iso) : null;
    if (!d || isNaN(d.getTime())) return "";
    var s = Math.max(0, Math.round((Date.now() - d.getTime()) / 1000));
    if (s < 60) return s + "s 前";
    if (s < 3600) return Math.round(s / 60) + "m 前";
    if (s < 86400) return (s / 3600).toFixed(1) + "h 前";
    return (s / 86400).toFixed(1) + "d 前";
  }

  /* ── 数据集新鲜度横幅（Decisions / Performance 共用）── */
  function _fmtLocal(iso) {
    var d = iso ? new Date(iso) : null;
    if (!d || isNaN(d.getTime())) return "—";
    return (d.getMonth() + 1) + "/" + d.getDate() + " " +
      String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0") + " NZ";
  }

  function _runLink(sym, range, refresh) {
    var q = "symbol=" + encodeURIComponent(sym);
    if (range && range.from && range.to) {
      q += "&from=" + encodeURIComponent(range.from) + "&to=" + encodeURIComponent(range.to);
      if (refresh) q += "&refresh=1";
    }
    return "/run?" + q;
  }

  function datasetBanner(elId, symbols) {
    var el = document.getElementById(elId);
    if (!el || !symbols || !symbols.length) return;
    Promise.all(symbols.map(function (sym) {
      return getJSON("/api/dataset/status/" + encodeURIComponent(sym)).catch(function () { return null; });
    })).then(function (list) {
      var ok = list.filter(Boolean);
      if (!ok.length) { el.innerHTML = ""; return; }
      var stale = { strategy: 0, read: 0, distill: 0 };
      var decisions = 0, orders = 0, resolved = 0, latest = null;
      var staleSyms = [];
      ok.forEach(function (d) {
        stale.strategy += d.stale.strategy;
        stale.read += d.stale.read;
        stale.distill += d.stale.distill;
        decisions += d.decisions;
        orders += d.audit.orders;
        resolved += d.audit.resolved;
        if (d.latest_ts && (!latest || d.latest_ts > latest)) latest = d.latest_ts;
        var n = d.stale.strategy + d.stale.read + d.stale.distill;
        if (n > 0) staleSyms.push({ d: d, n: n });
      });
      var staleTotal = stale.strategy + stale.read + stale.distill;
      var html;
      if (!decisions) {
        html = '<span class="badge neutral">数据集空</span> <span class="small muted">还没有决策 —— 去 <a href="/run">Run 页</a>运行一次。</span>';
      } else if (!staleTotal) {
        html = '<span class="badge bull">数据集最新</span> <span class="small muted">' + decisions + " decisions · " +
          orders + " orders · " + resolved + " resolved" +
          (latest ? " · 最新 " + _ageStr(latest) : "") + "</span>";
      } else {
        var parts = [];
        if (stale.strategy) parts.push(stale.strategy + " 条旧策略版本");
        if (stale.read) parts.push(stale.read + " 条旧 read（model/prompt/visual）");
        if (stale.distill) parts.push(stale.distill + " 条旧 distill");
        // 每个 symbol 给出：旧版本条数 + 范围（哪个 ts 段）+ 一键带范围跳 Run 页刷新（0 LLM）
        var perSym = staleSyms.map(function (x) {
          var d = x.d, st = d.stale || {}, range = d.stale_range || null;
          var bits = [];
          if (st.strategy) bits.push("旧策略版本 " + st.strategy + " 条");
          if (st.read) bits.push("旧 read " + st.read + " 条");
          if (st.distill) bits.push("旧 distill " + st.distill + " 条");
          var rng = range && range.from && range.to
            ? "（" + esc(_fmtLocal(range.from)) + " → " + esc(_fmtLocal(range.to)) + "，共 " + esc(range.count) + " 个 ts）" : "";
          var hasRange = !!(range && range.from && range.to);
          var href = _runLink(d.symbol, range, hasRange);
          var label = hasRange ? "刷新这 " + x.n + " 个（0 LLM）" : "去 Run 页刷新";
          var title = "旧版本 = 这些 decision 是用旧配置（策略/read/distill 版本）算出来的；最新口径/进化只用当前版本。" +
            (hasRange ? "点这里把旧版本范围填进 Run 页 Backtest 窗口（read 已有则 0 LLM）→ 点「计算」→「审计」即刷新。" : "去 Run 页刷新后回来。");
          return '<span class="ds-stale-sym"><b class="mono">' + esc(d.symbol) + "</b>：" + esc(bits.join(" / ")) + esc(rng) +
            ' <a class="btn sm" href="' + esc(href) + '" title="' + esc(title) + '">' + esc(label) + "</a></span>";
        }).join("");
        html = '<span class="badge warn" title="旧版本 = 这些 decision 用旧配置（策略/read/distill 版本）算的；进化/最新口径只用当前版本">数据集有旧版本</span> ' +
          '<span class="small">' + esc(parts.join(" · ")) + "</span>" +
          '<div class="ds-stale-list small">' + perSym + "</div>" +
          '<div class="small" style="margin-top:2px">旧版本可能不在默认「最近 1 天」窗口内 → 请点上面的按钮带范围进入 Run 页（不要用默认窗口/侧栏 Run 重新进）；预检看到 `合法 N 个` 再点计算。</div>';
      }
      el.innerHTML = '<div class="ds-banner">' + html + "</div>";
    });
  }

  /* ── State bus (SSE with polling fallback) ──────────── */
  var handlers = [];
  var connHandlers = [];
  var lastState = null;
  var stream = null;
  var failures = 0;
  var polling = false;
  var connOk = true;

  /* ── Connectivity banner（服务重启/断连时持续可见，恢复自动消失；页面可 onConn 重载）── */
  function setConn(ok) {
    var was = connOk;
    connOk = !!ok;
    var el = document.getElementById("conn-banner");
    if (!el) return;
    if (connOk) {
      el.hidden = true;
      el.innerHTML = "";
      if (!was) {
        connHandlers.forEach(function (fn) { try { fn(true); } catch (e) { /* isolate */ } });
      }
      return;
    }
    if (!el.innerHTML) {
      el.innerHTML = '<span class="dot" aria-hidden="true"></span>' +
        '<span>无法连接服务（可能正在重启）· 自动重试中…</span>' +
        '<button class="btn sm" type="button" id="conn-retry">立即重试</button>';
      var b = document.getElementById("conn-retry");
      if (b) b.onclick = function () { pollOnce(); if (stream === null && !polling) startStream(); };
    }
    el.hidden = false;
  }

  function dispatch(state) {
    lastState = state;
    try { renderShell(state.health || {}); } catch (e) { /* noop */ }
    handlers.forEach(function (fn) {
      try { fn(state); } catch (e) { /* isolate page handlers */ }
    });
  }

  window.BSv2 = {
    onState: function (fn) {
      handlers.push(fn);
      if (lastState) fn(lastState);
    },
    onConn: function (fn) {
      connHandlers.push(fn);
    },
    getState: function () { return lastState; },
    getJSON: getJSON,
    kindBadge: kindBadge,
    datasetBanner: datasetBanner,
    util: { esc: esc, money: money, price: price, duration: duration, parseDate: parseDate },
  };

  function pollOnce() {
    return Promise.all([getJSON("/api/health"), getJSON("/api/gate")])
      .then(function (r) { setConn(true); dispatch({ health: r[0], gate: r[1] }); })
      .catch(function () { setConn(false); });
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
      stream = new EventSource("/api/stream?interval=2");
    } catch (e) { startPolling(); return; }

    stream.addEventListener("state", function (ev) {
      failures = 0;
      setConn(true);
      try { dispatch(JSON.parse(ev.data)); } catch (e) { /* ignore bad frame */ }
    });
    stream.onerror = function () {
      if (stream) { stream.close(); stream = null; }
      failures += 1;
      setConn(false);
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
    var burger = document.getElementById("app-burger");
    var sidebar = document.getElementById("app-sidebar");
    var overlay = document.getElementById("app-overlay");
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
    document.querySelectorAll("#app-nav a").forEach(function (a) {
      var target = a.getAttribute("data-nav");
      if (!target) return;
      var match = path === target || path.indexOf(target + "/") === 0;
      if (match) {
        a.classList.add("active");
        a.setAttribute("aria-current", "page");
      }
    });
  })();

  /* ── Init ───────────────────────────────────────────── */
  startStream();
})();
