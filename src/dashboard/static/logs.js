/* BinaryStar dashboard — Logs: health cards + readable, filterable event stream. */
(function () {
  "use strict";

  var BS = window.BSv2 || {};
  var U = BS.util || {};
  var esc = U.esc || function (v) { return String(v == null ? "" : v); };
  var getJSON = BS.getJSON;

  var COMPONENTS = ["history", "feature", "read", "decision", "audit", "patch", "live", "server", "job"];
  var COMP_DESC = {
    history: "raw 同步（klines + derived）",
    feature: "蒸馏（有界窗口）",
    read: "LLM 读盘",
    decision: "决策（read + 策略）",
    audit: "审计（模拟结果，只 resolved）",
    patch: "进化（验证 → 采纳/拒绝）",
    live: "live loop / 订单管理",
    server: "Dashboard 服务",
    job: "后台任务（audit / patch）",
  };
  var LEVEL_CLS = { info: "neutral", warn: "warn", error: "bear" };

  var all = [];        // fetched logs (newest first)
  var summary = {};
  var live = {};
  var openKey = null;  // expanded group key (for detail row)
  var chipsComponent = "";   // current component chip ("": all)

  // ── helpers ──────────────────────────────────────────────
  function parseDate(v) {
    if (!v) return null;
    var d = new Date(v);
    return isNaN(d.getTime()) ? null : d;
  }
  function fmtTime(iso) {
    var d = parseDate(iso);
    if (!d) return "—";
    return d.toLocaleString([], { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" });
  }
  function fmtClock(iso) {
    var d = parseDate(iso);
    if (!d) return "—";
    return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  }
  function age(iso) {
    var d = parseDate(iso);
    if (!d) return "—";
    var s = Math.max(0, Math.round((Date.now() - d.getTime()) / 1000));
    if (s < 60) return s + "s ago";
    if (s < 3600) return Math.round(s / 60) + "m ago";
    if (s < 86400) return (s / 3600).toFixed(1) + "h ago";
    return Math.round(s / 86400) + "d ago";
  }
  function fmtMs(ms) {
    if (ms == null) return "—";
    var n = Number(ms);
    return n >= 1000 ? (n / 1000).toFixed(1) + "s" : Math.round(n) + "ms";
  }
  function px(v) {
    var n = Number(v);
    if (!isFinite(n) || n === 0) return "—";
    return n.toLocaleString(undefined, { maximumFractionDigits: n >= 100 ? 2 : 4 });
  }
  function badge(text, cls) {
    return '<span class="badge ' + cls + '">' + esc(text) + "</span>";
  }
  function compBadge(c) { return badge(c || "—", c === "live" ? "bull" : c === "llm" ? "gold" : c === "job" ? "warn" : "neutral"); }
  function levelBadge(l) { return badge(l || "info", LEVEL_CLS[l] || "neutral"); }

  // ── readable message per (component, event) ──────────────
  function describe(r) {
    var c = r.component, e = r.event;
    var s = r.symbol ? "<b>" + esc(r.symbol) + "</b> · " : "";
    if (c === "server") {
      if (e === "start") {
        return "Server started · v" + esc(r.version || "?") + " · commit " + esc(r.commit || "?") +
          (r.data_root ? " · " + esc(r.data_root) : "") + (r.port ? " · :" + esc(r.port) : "");
      }
      return "Server · " + esc(e);
    }
    if (c === "llm") {
      if (e === "call") {
        return s + "LLM " + esc(r.model || "?") + " · " + fmtMs(r.elapsed_ms) + " · " +
          esc(r.macro || "?") + " / " + esc(r.micro || "?") +
          (r.fallback ? " " + badge("fallback", "warn") : "");
      }
      if (e === "error") return s + "LLM error · " + esc(r.error || r.reason || "");
      return s + "LLM · " + esc(e) + " " + esc(r.reason || "");
    }
    if (c === "job") {
      var kind = esc(r.kind || "job");
      var what = s + esc(r.strategy || (r.strategies || []).join(", ") || "");
      if (e === "start") return "Job " + kind + " started · " + what;
      if (e === "done") {
        return "Job " + kind + " done · " + what +
          (r.returncode != null ? " · rc=" + esc(r.returncode) : "") +
          (r.elapsed_ms != null ? " · " + fmtMs(r.elapsed_ms) : "");
      }
      return "Job " + kind + " · " + esc(e);
    }
    if (c === "live") {
      if (e === "start") {
        return s + "Live loop started · " + (r.dry_run ? "dry-run" : "LIVE") + " · " +
          esc((r.strategies || []).join(", ")) +
          (r.cap != null ? " · cap " + esc(r.cap) + " · risk " + esc(r.risk) : "");
      }
      if (e === "stop") return s + "Live loop stopped" + (r.reason ? " · " + esc(r.reason) : "");
      if (e === "hold") {
        return s + "HOLD" + (r.px != null ? " · px " + px(r.px) : "") +
          (r.reason ? " · " + esc(r.reason) : "");
      }
      if (e === "enter") {
        return s + "ENTER " + esc(r.direction || "") +
          (r.strategy ? " · " + esc(r.strategy) : "") +
          " · e " + px(r.entry) + " · tp " + px(r.tp) + " · sl " + px(r.sl) +
          (r.dry_run ? " · dry-run" : "");
      }
      if (e === "fill") return s + "FILLED · qty " + esc(r.qty) + " @ " + px(r.entry);
      if (e === "move_sl") return s + "SL moved → " + px(r.new_sl);
      if (e === "partial") return s + "Partial TP · qty " + esc(r.qty) + " @ " + px(r.price);
      if (e === "exit") {
        var pnl = r.pnl_r == null ? "" :
          ' · <b class="' + (r.pnl_r >= 0 ? "ok" : "bad") + '">' +
          (r.pnl_r >= 0 ? "+" : "") + Number(r.pnl_r).toFixed(2) + "R</b>";
        return s + "EXIT " + esc(r.reason || "") + " @ " + px(r.price) + pnl;
      }
      if (e === "entry_timeout") return s + "Pending order timeout → cancelled" + (r.entry != null ? " · entry " + px(r.entry) : "");
      if (e === "entry_rejected") return s + "Entry rejected · " + esc(r.reason || "");
      if (e === "error") return s + "Live error · " + esc(r.error || "");
      return s + esc(e);
    }
    return esc(e);
  }

  // ── health cards ─────────────────────────────────────────
  function card(kind, title, value, sub, cls) {
    return '<div class="health-card ' + (cls || "") + '" data-kind="' + kind + '">' +
      '<div class="h-title">' + title + "</div>" +
      '<div class="h-value">' + value + "</div>" +
      '<div class="h-sub" title="' + esc(String(sub).replace(/<[^>]+>/g, "")) + '">' + sub + "</div>" +
      "</div>";
  }
  function renderHealth() {
    var el = document.getElementById("log-health");
    if (!el) return;
    var s = summary || {};
    var last = s.last || {};
    var llm = s.llm || {};
    var srv = last.server || {};
    var liveLast = last.live || {};
    var jobLast = last.job || {};
    var running = live.running || [];
    var errs = s.errors || 0, warns = s.warnings || 0;
    var win = s.window_minutes || 60;

    var cards = [];
    cards.push(card("server", "SERVER",
      "v" + esc(srv.version || "?") + (srv.port ? " · :" + esc(srv.port) : ""),
      srv.ts ? "启动 " + age(srv.ts) + " · commit " + esc(srv.commit || "?") + (srv.data_root ? " · " + esc(srv.data_root) : "")
             : "无 server 启动记录",
      srv.ts ? "ok" : ""));

    var liveVal = running.length ? "运行中" : "未运行";
    var liveSub = running.length
      ? (live.dry_run ? "dry-run" : "LIVE") + " · " + running.join(", ")
      : "loop 未运行";
    if (liveLast.ts) liveSub += " · 最近 " + esc(liveLast.event || "") + " " + age(liveLast.ts);
    cards.push(card("live", "LIVE", liveVal, liveSub, running.length ? "ok" : (liveLast.ts ? "warn" : "")));

    cards.push(card("llm", "LLM · " + win + "m",
      (llm.calls || 0) + " 次调用",
      "平均 " + (llm.avg_ms != null ? fmtMs(llm.avg_ms) : "—") +
        " · 失败 " + (llm.errors || 0) + " · fallback " + (llm.fallbacks || 0) +
        (llm.max_ms != null ? " · 最慢 " + fmtMs(llm.max_ms) : ""),
      (llm.errors || 0) ? "err" : ((llm.calls || 0) ? "ok" : "")));

    var jTitle = jobLast.kind ? esc(jobLast.kind) + " · " + esc(jobLast.event) : "无任务";
    var jSub = jobLast.ts
      ? (jobLast.symbol ? esc(jobLast.symbol) + " · " : "") +
        (jobLast.returncode != null ? "rc=" + esc(jobLast.returncode) + " · " : "") + age(jobLast.ts)
      : "还没有 job 记录";
    cards.push(card("job", "JOB", jTitle, jSub,
      jobLast.returncode ? "err" : (jobLast.ts ? "ok" : "")));

    var eSub = errs ? "点此只看 error" : (warns ? warns + " 条 warn" : "无错误 ✓");
    if (errs && s.error_samples && s.error_samples.length) {
      eSub = String(describe(s.error_samples[0]).replace(/<[^>]+>/g, "")).slice(0, 90);
    }
    cards.push(card("errors", "ERRORS · " + win + "m",
      errs + (warns ? " / " + warns + " warn" : ""), eSub,
      errs ? "err" : (warns ? "warn" : "ok")));

    el.innerHTML = cards.join("");

    var ec = el.querySelector('.health-card[data-kind="errors"]');
    if (ec) {
      ec.onclick = function () {
        var lvl = document.getElementById("l-level");
        var winSel = document.getElementById("l-window");
        if (lvl) lvl.value = "error";
        if (winSel && errs) winSel.value = "60";
        renderRows();
      };
    }
  }

  // ── filters / chips / grouping ───────────────────────────
  function getFilters() {
    return {
      component: chipsComponent,
      symbol: ((document.getElementById("l-symbol") || {}).value || "").toUpperCase(),
      level: (document.getElementById("l-level") || {}).value || "",
      windowMin: Number((document.getElementById("l-window") || {}).value || 0),
      search: ((document.getElementById("l-search") || {}).value || "").trim().toLowerCase(),
    };
  }

  function inWindow(r, minutes) {
    if (!minutes) return true;
    var d = parseDate(r.ts);
    return d ? (Date.now() - d.getTime()) <= minutes * 60000 : false;
  }
  function matches(r, q) {
    if (!q) return true;
    try { return JSON.stringify(r).toLowerCase().indexOf(q) !== -1; } catch (e) { return false; }
  }
  function pass(r, f, ignoreComponent) {
    if (!ignoreComponent && f.component && r.component !== f.component) return false;
    if (f.symbol && String(r.symbol || "").toUpperCase() !== f.symbol) return false;
    if (f.level && (r.level || "info") !== f.level) return false;
    if (!inWindow(r, f.windowMin)) return false;
    if (!matches(r, f.search)) return false;
    return true;
  }

  function renderChips(f) {
    var el = document.getElementById("l-components");
    if (!el) return;
    var counts = { "": 0 };
    COMPONENTS.forEach(function (c) { counts[c] = 0; });
    all.forEach(function (r) {
      if (!pass(r, f, true)) return;
      counts[""] = (counts[""] || 0) + 1;
      counts[r.component] = (counts[r.component] || 0) + 1;
    });
    var html = chip("", "全部", counts[""], COMPONENTS.join(" / ")) +
      COMPONENTS.map(function (c) { return chip(c, c, counts[c], COMP_DESC[c]); }).join("");
    el.innerHTML = html;
    el.querySelectorAll(".chip").forEach(function (b) {
      b.onclick = function () {
        chipsComponent = b.getAttribute("data-comp") || "";
        renderRows();
      };
    });
  }
  function chip(comp, label, n, title) {
    var on = (chipsComponent || "") === (comp || "");
    return '<button type="button" class="chip' + (on ? " on" : "") + '" data-comp="' + esc(comp) +
      '" title="' + esc(title || "") + '">' + esc(label) +
      ' <span class="n">' + esc(n || 0) + "</span></button>";
  }

  function groupKey(r) {
    return [r.component, r.event, r.symbol || "", r.reason || "", r.macro || "", r.micro || ""].join("|");
  }
  function groupRows(rows) {
    var out = [];
    rows.forEach(function (r) {
      var k = groupKey(r);
      var g = out.length ? out[out.length - 1] : null;
      if (g && g.key === k) g.rows.push(r);
      else out.push({ key: k, rows: [r] });
    });
    return out;
  }

  function detailsHtml(rec) {
    var keys = Object.keys(rec).filter(function (k) {
      return ["ts", "level", "component", "event"].indexOf(k) === -1;
    });
    var rows = keys.map(function (k) {
      var v = rec[k];
      var txt = (v !== null && typeof v === "object") ? JSON.stringify(v) : String(v);
      return '<div class="kv"><span>' + esc(k) + '</span><b class="mono">' + esc(txt) + "</b></div>";
    }).join("");
    return '<div class="log-detail">' +
      '<div class="log-detail-meta small muted">' + esc(rec.ts) + " · " + esc(rec.component) + "/" + esc(rec.event) + "</div>" +
      (rows ? '<div class="kv-grid log-detail-grid">' + rows + "</div>" : "") +
      '<details class="log-raw"><summary class="small muted">raw JSON</summary><pre>' +
      esc(JSON.stringify(rec, null, 2)) + "</pre></details>" +
      "</div>";
  }

  function renderRows() {
    var body = document.getElementById("l-body");
    if (!body) return;
    var f = getFilters();
    renderChips(f);
    var rows = all.filter(function (r) { return pass(r, f); });
    var groups = groupRows(rows);
    var cnt = document.getElementById("l-count");
    if (cnt) {
      var wtxt = f.windowMin ? " · 最近 " + (f.windowMin >= 1440 ? (f.windowMin / 1440) + " 天" : f.windowMin >= 60 ? (f.windowMin / 60) + " 小时" : f.windowMin + " 分钟") : " · 全部时间";
      cnt.textContent = rows.length + " 条 · " + groups.length + " 组" + wtxt;
    }
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="5" class="muted">' +
        (all.length ? "没有匹配的日志 —— 换一下时间范围 / 过滤条件。" : "还没有日志：启动 server 或 live loop 后会出现在这里。") +
        "</td></tr>";
      return;
    }
    var html = "";
    groups.forEach(function (g) {
      var head = g.rows[0];
      var n = g.rows.length;
      var k = g.key + "|" + head.ts;
      var lvl = head.level || "info";
      var expanded = openKey === k;
      html += '<tr class="log-row' + (lvl === "error" ? " lv-error" : lvl === "warn" ? " lv-warn" : "") +
        '" data-key="' + esc(k) + '">' +
        '<td class="num small" data-label="Time">' + esc(fmtTime(head.ts)) + "</td>" +
        "<td>" + levelBadge(lvl) + "</td>" +
        "<td>" + compBadge(head.component) + "</td>" +
        '<td class="mono small">' + esc(head.event || "") + "</td>" +
        '<td class="msg small">' + describe(head) +
          (n > 1 ? ' <span class="log-x" title="连续相同事件，已合并">×' + n +
            " · 自 " + esc(fmtClock(g.rows[n - 1].ts)) + "</span>" : "") +
        "</td></tr>";
      if (expanded) {
        html += '<tr class="log-detail-row"><td colspan="5">' + detailsHtml(head) + "</td></tr>";
      }
    });
    body.innerHTML = html;
    body.querySelectorAll("tr.log-row").forEach(function (tr) {
      tr.onclick = function () {
        var k = tr.getAttribute("data-key");
        openKey = (openKey === k) ? null : k;
        renderRows();
      };
    });
  }

  function fillSymbols() {
    var sel = document.getElementById("l-symbol");
    if (!sel) return;
    var cur = sel.value;
    var seen = {};
    all.forEach(function (r) { if (r.symbol) seen[String(r.symbol).toUpperCase()] = true; });
    Object.keys(seen).sort().forEach(function (sym) {
      if (sel.querySelector('option[value="' + sym + '"]')) return;
      var opt = document.createElement("option");
      opt.value = sym; opt.textContent = sym;
      sel.appendChild(opt);
    });
    if (cur) sel.value = cur;
  }

  // ── load + auto refresh ──────────────────────────────────
  function load() {
    return getJSON("/api/logs?limit=1000").then(function (d) {
      all = (d && d.logs) || [];
      summary = (d && d.summary) || {};
      live = (d && d.live) || {};
      fillSymbols();
      renderHealth();
      renderRows();
    }).catch(function () {
      var el = document.getElementById("log-health");
      if (el) el.innerHTML = '<div class="notice">加载日志失败（server 是否在运行？）</div>';
    });
  }

  ["l-symbol", "l-level", "l-window"].forEach(function (id) {
    var el = document.getElementById(id);
    if (el) el.addEventListener("change", renderRows);
  });
  var search = document.getElementById("l-search");
  if (search) {
    var timer = null;
    search.addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(renderRows, 150);
    });
  }
  var rf = document.getElementById("l-refresh");
  if (rf) rf.onclick = load;

  load();
  setInterval(function () {
    var auto = document.getElementById("l-auto");
    if (!auto || !auto.checked || document.hidden) return;
    load();
  }, 10000);
})();
