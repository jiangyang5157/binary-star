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
  var urlSymbolApplied = false;   // ?symbol= 只应用一次（否则自动刷新会把用户手选的 symbol 顶回去）

  // ── helpers ──────────────────────────────────────────────
  // 字段可能是 list 或逗号分隔字符串（如 job start 的 strategies="vp_trend,vp_range"）→ 统一成可读文本
  function joinList(v) {
    if (v == null || v === "") return "";
    if (Array.isArray(v)) return v.join(", ");
    if (typeof v === "string") return v;
    if (typeof v === "object") return Object.keys(v).join(", ");
    return String(v);
  }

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
  function compBadge(c) {
    var cls = c === "live" ? "bull" : c === "read" ? "gold" : (c === "job" || c === "audit") ? "warn"
      : c === "patch" ? "neutral" : "neutral";
    return badge(c || "—", cls);
  }
  function isoOfMs(ms) {
    var n = Number(ms);
    if (!isFinite(n) || n <= 0) return "";
    return new Date(n).toISOString();
  }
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
    if (c === "read") {
      if (e === "call") {
        return s + "READ " + esc(r.model || "?") + " · " + fmtMs(r.elapsed_ms) + " · " +
          esc(r.macro || "?") + " / " + esc(r.micro || "?") +
          (r.fallback ? " " + badge("fallback", "warn") : "") +
          (r.decision_ts ? ' <span class="log-x">decision ' + esc(fmtTime(isoOfMs(r.decision_ts))) + "</span>" : "");
      }
      if (e === "error") return s + "READ error · " + esc(r.error || r.reason || "");
      if (e === "start") {
        return s + "READ start · " + (r.count != null ? esc(r.count) + " 个决策点" : "") +
          (r.dry_run ? "（dry-run，不调 LLM）" : "");
      }
      if (e === "done") {
        return s + "READ done · built " + esc(r.built != null ? r.built : "—") +
          " · reused " + esc(r.reused != null ? r.reused : "—") +
          " · skipped " + esc(r.skipped != null ? r.skipped : "—") +
          " · failed " + esc(r.failed != null ? r.failed : "—") +
          (r.would_call != null && r.dry_run ? " · 将调用 " + esc(r.would_call) + " 次" : "") +
          (r.elapsed_ms != null ? " · " + fmtMs(r.elapsed_ms) : "");
      }
      return s + "READ · " + esc(e);
    }
    if (c === "audit") {
      if (e === "start") return s + "AUDIT start · " + (r.count != null ? esc(r.count) + " 个 decision" : "");
      if (e === "outcome") {
        var pnl = r.pnl_r == null ? "" : ' · <b class="' + (r.pnl_r >= 0 ? "ok" : "bad") + '">' +
          (r.pnl_r >= 0 ? "+" : "") + Number(r.pnl_r).toFixed(2) + "R</b>";
        return s + "AUDIT " + esc(String(r.exit_reason || "outcome").toUpperCase()) + pnl +
          (r.decision_key ? ' <span class="log-x">' + esc(r.decision_key) + "</span>" : "");
      }
      if (e === "done") {
        return s + "AUDIT done · resolved " + esc(r.resolved != null ? r.resolved : "—") +
          " · open " + esc(r.open != null ? r.open : "—") +
          " · pending " + esc(r.pending != null ? r.pending : "—") +
          " · hold " + esc(r.hold != null ? r.hold : "—") +
          " · written " + esc(r.written != null ? r.written : "—") +
          (r.elapsed_ms != null ? " · " + fmtMs(r.elapsed_ms) : "");
      }
      if (e === "error") return s + "AUDIT error · " + esc(r.error || "");
      return s + "AUDIT · " + esc(e);
    }
    if (c === "decision") {
      if (e === "start") {
        return s + "DECISION start · " + esc(joinList(r.strategies)) +
          (r.count != null ? " · " + esc(r.count) + " 个 ts" : "");
      }
      if (e === "done") {
        return s + "DECISION done · built " + esc(r.built != null ? r.built : "—") +
          " · reused " + esc(r.reused != null ? r.reused : "—") +
          " · skipped " + esc(r.skipped != null ? r.skipped : "—") +
          " · failed " + esc(r.failed != null ? r.failed : "—") +
          (r.elapsed_ms != null ? " · " + fmtMs(r.elapsed_ms) : "");
      }
      if (e === "error") return s + "DECISION error · " + esc(r.error || "");
      return s + "DECISION · " + esc(e);
    }
    if (c === "feature" || c === "history" || c === "patch") {
      var label = c.toUpperCase();
      if (e === "start") {
        if (c === "history") {
          return s + label + " start · " + (r.from_ms != null ? "from " + esc(r.from_ms) : "") +
            (r.to_ms != null ? " → " + esc(r.to_ms) : "");
        }
        if (c === "patch") {
          return s + label + " start · " + esc(r.strategy || "") +
            (r.count != null ? " · " + esc(r.count) + " decisions" : "");
        }
        return s + label + " start" + (r.count != null ? " · " + esc(r.count) : "");
      }
      if (e === "done") {
        if (c === "feature") {
          return s + label + " done · built " + esc(r.built != null ? r.built : "—") +
            " · reused " + esc(r.reused != null ? r.reused : "—") +
            " · skipped " + esc(r.skipped != null ? r.skipped : "—") +
            (r.elapsed_ms != null ? " · " + fmtMs(r.elapsed_ms) : "");
        }
        if (c === "history") {
          return s + label + " done · micro " + esc(r.bars_micro != null ? r.bars_micro : "—") +
            " · macro " + esc(r.bars_macro != null ? r.bars_macro : "—") +
            (r.fetched != null ? " · fetched " + esc(r.fetched) : "") +
            (r.elapsed_ms != null ? " · " + fmtMs(r.elapsed_ms) : "");
        }
        return s + label + " done · accepted " +
          (r.accepted === true ? "yes" : r.accepted === false ? "no" : "—") +
          (r.candidates != null ? " · " + esc(r.candidates) + " 候选" : "") +
          (r.elapsed_ms != null ? " · " + fmtMs(r.elapsed_ms) : "");
      }
      if (e === "error") return s + label + " error · " + esc(r.error || r.reason || "");
      return s + label + " · " + esc(e);
    }
    if (c === "job") {
      var kind = esc(r.kind || "job");
      var what = s + esc(r.strategy || joinList(r.strategies) || "");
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
          esc(joinList(r.strategies)) +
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
        var pnlL = r.pnl_r == null ? "" :
          ' · <b class="' + (r.pnl_r >= 0 ? "ok" : "bad") + '">' +
          (r.pnl_r >= 0 ? "+" : "") + Number(r.pnl_r).toFixed(2) + "R</b>";
        return s + "EXIT " + esc(r.reason || "") + " @ " + px(r.price) + pnlL;
      }
      if (e === "entry_timeout") return s + "Pending order timeout → cancelled" + (r.entry != null ? " · entry " + px(r.entry) : "");
      if (e === "entry_rejected") return s + "Entry rejected · " + esc(r.reason || "");
      if (e === "error") return s + "Live error · " + esc(r.error || "");
      return s + esc(e);
    }
    return esc(e);
  }

  // ── health cards ─────────────────────────────────────────
  // 4 张卡，每张回答一个问题、可直接点去筛日志（不再把 AUDIT resolved/open/pending 这类 Audit 页已有的数据堆进来）：
  //   状态 = SERVER+LIVE 合并；异常 = error / warn 分开、各自可点；LLM 读盘 = READ；最近任务 = JOB + 最近审计。
  function card(kind, title, value, sub, cls, opts) {
    opts = opts || {};
    return '<div class="health-card ' + (cls || "") + (opts.filter ? " clickable" : "") + '" data-kind="' + kind + '"' +
      (opts.filter ? ' data-filter="' + esc(opts.filter) + '"' : "") +
      (opts.title ? ' title="' + esc(opts.title) + '"' : "") + ">" +
      '<div class="h-title">' + title + "</div>" +
      '<div class="h-value">' + value + "</div>" +
      '<div class="h-sub" title="' + esc(String(sub).replace(/<[^>]+>/g, "")) + '">' + sub + "</div>" +
      "</div>";
  }
  function winLabel(win) {
    win = Number(win || 0);
    if (!win || win >= 525600) return "全部";
    if (win < 60) return win + "m";
    if (win <= 1440) return (win / 60) + "h";        // 60 → 1h；1440 → 24h
    if (win <= 43200) return (win / 1440) + "d";     // 43200 → 30d
    return "全部";
  }
  function lvlChip(lvl, n, cls, active) {
    return '<button type="button" class="health-chip ' + cls + (active ? " on" : "") + '" data-lvl="' + lvl +
      '" title="点此只看 ' + lvl + ' 日志（保留当前时间窗）；再点取消">' + lvl + " <b>" + esc(n || 0) + "</b></button>";
  }
  function auditBrief(a) {
    if (!a || !a.ts) return "";
    if (a.event === "done") {
      return "最近审计 written " + (a.written != null ? a.written : "—") +
        (a.elapsed_ms != null ? " · " + fmtMs(a.elapsed_ms) : "") + " · " + age(a.ts);
    }
    if (a.event === "outcome") {
      return "最近审计 " + esc(String(a.exit_reason || "outcome").toUpperCase()) +
        (a.pnl_r != null ? " " + Number(a.pnl_r).toFixed(2) + "R" : "") + " · " + age(a.ts);
    }
    if (a.event === "error") return "最近审计 error · " + age(a.ts);
    return "最近审计 " + esc(a.event || "audit") + " · " + age(a.ts);
  }
  function applyLevelFilter(lvl) {
    var le = document.getElementById("l-level");
    var cur = le ? le.value : "";
    if (le) le.value = (cur === lvl ? "" : lvl);
    renderHealth();
    renderRows();
  }
  function renderHealth() {
    var el = document.getElementById("log-health");
    if (!el) return;
    var s = summary || {};
    var last = s.last || {};
    var read = s.read || {};
    var srv = last.server || {};
    var liveLast = last.live || {};
    var jobLast = last.job || {};
    var auditLast = last.audit || {};
    var running = live.running || [];
    var errs = s.errors || 0, warns = s.warnings || 0;
    var win = s.window_minutes || 1440;
    var wl = winLabel(win);
    var lvlNow = (getFilters() || {}).level || "";
    var cards = [];

    // 1) 状态：服务版本/commit/数据根 + LIVE 运行状态
    var liveVal = running.length ? "LIVE 运行中" + (live.dry_run ? " · dry-run" : "") : "LIVE 未运行";
    var srvSub = srv.ts
      ? "v" + esc(srv.version || "?") + " · commit " + esc(srv.commit || "?") +
        (srv.data_root ? " · " + esc(srv.data_root) : "") + " · 启动 " + age(srv.ts)
      : "无 server 启动记录";
    if (liveLast.ts) srvSub += " · 最近 live " + esc(liveLast.event || "") + " " + age(liveLast.ts);
    cards.push(card("status", "状态", liveVal, srvSub, running.length ? "ok" : (liveLast.ts ? "warn" : "")));

    // 2) 异常：error / warn 分开、各自可点（保留当前时间窗；再点取消）
    var errVal = lvlChip("error", errs, "err", lvlNow === "error") + " " + lvlChip("warn", warns, "warn", lvlNow === "warn");
    var errSub;
    if (errs && s.error_samples && s.error_samples.length) {
      errSub = String(describe(s.error_samples[0]).replace(/<[^>]+>/g, "")).slice(0, 90);
    } else if (errs) errSub = "点 error 看日志";
    else if (warns) errSub = "无 error · " + warns + " 条 warn";
    else errSub = "无异常 ✓";
    cards.push(card("errors", "异常 · " + wl, errVal, errSub, errs ? "err" : (warns ? "warn" : "ok")));

    // 3) LLM 读盘（READ）：调用数 + 失败/fallback/延迟；点卡片只看 read 日志
    cards.push(card("read", "LLM 读盘 · " + wl, (read.calls || 0) + " 次",
      "失败 " + (read.errors || 0) + " · fallback " + (read.fallbacks || 0) +
        " · 平均 " + (read.avg_ms != null ? fmtMs(read.avg_ms) : "—") +
        " · 最慢 " + (read.max_ms != null ? fmtMs(read.max_ms) : "—"),
      (read.errors || 0) ? "err" : ((read.calls || 0) ? "ok" : ""),
      { filter: "read", title: "点此只看 read（LLM 读盘）日志" }));

    // 4) 最近任务：JOB + 最近审计（不重复 Audit 页的 resolved/open/pending 覆盖）
    var jVal = jobLast.kind ? esc(jobLast.kind) + " · " + esc(jobLast.event) : "无任务";
    var jSub = jobLast.ts
      ? (jobLast.symbol ? esc(jobLast.symbol) + " · " : "") +
        (jobLast.returncode != null ? "rc=" + esc(jobLast.returncode) + " · " : "") + age(jobLast.ts)
      : "还没有 job 记录";
    var ab = auditBrief(auditLast);
    if (ab) jSub += " · " + ab;
    cards.push(card("task", "最近任务", jVal, jSub,
      jobLast.returncode ? "err" : (jobLast.ts ? "ok" : ""),
      { filter: "job", title: "点此只看 job 日志" }));

    el.innerHTML = cards.join("");
    // error / warn chip：本地切换 level（保留时间窗；再点取消）——只重渲染，不重新拉日志
    el.querySelectorAll(".health-chip[data-lvl]").forEach(function (b) {
      b.onclick = function (ev) {
        if (ev && ev.stopPropagation) ev.stopPropagation();
        applyLevelFilter(b.getAttribute("data-lvl") || "");
      };
    });
    // 卡片：只看对应 component 的日志（本地筛选）
    el.querySelectorAll(".health-card[data-filter]").forEach(function (c) {
      c.onclick = function () {
        chipsComponent = c.getAttribute("data-filter") || "";
        renderRows();
        var body = document.getElementById("l-body");
        if (body && body.scrollIntoView) { try { body.scrollIntoView({ behavior: "smooth", block: "center" }); } catch (e) { body.scrollIntoView(); } }
      };
    });
  }

  // ── filters / chips / grouping ───────────────────────────
  function getFilters() {
    return {
      component: chipsComponent,
      symbol: ((document.getElementById("l-symbol") || {}).value || "").toUpperCase(),
      level: (document.getElementById("l-level") || {}).value || "",
      windowVal: (document.getElementById("l-window") || {}).value || "",
      search: ((document.getElementById("l-search") || {}).value || "").trim().toLowerCase(),
    };
  }
  function latestRunId() {
    for (var i = 0; i < all.length; i++) { if (all[i].run_id) return all[i].run_id; }
    return null;
  }
  function inWindow(r, w) {
    if (w === "run") {
      var rid = latestRunId();
      return !!rid && r.run_id === rid;
    }
    var m = Number(w || 0);
    if (!m) return true;
    var d = parseDate(r.ts);
    return d ? (Date.now() - d.getTime()) <= m * 60000 : false;
  }
  function matches(r, q) {
    if (!q) return true;
    try { return JSON.stringify(r).toLowerCase().indexOf(q) !== -1; } catch (e) { return false; }
  }
  function pass(r, f, ignoreComponent) {
    if (!ignoreComponent && f.component && r.component !== f.component) return false;
    if (f.symbol && String(r.symbol || "").toUpperCase() !== f.symbol) return false;
    if (f.level === "warn+") {
      if ((r.level || "info") === "info") return false;
    } else if (f.level && (r.level || "info") !== f.level) return false;
    if (!inWindow(r, f.windowVal)) return false;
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
    // 批量 run 的同类事件按 run_id 聚合（例如一次 run 的 N 条 read/call）；其余按内容区分
    if (r.run_id && ["read", "decision", "feature", "history"].indexOf(r.component) !== -1 &&
        r.event !== "error") {
      return [r.component, r.event, r.symbol || "", r.run_id].join("|");
    }
    return [r.component, r.event, r.symbol || "", r.reason || "", r.macro || "", r.micro || "",
            r.decision_key || ""].join("|");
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
      var wv = f.windowVal;
      var wtxt = wv === "run" ? " · 最近一次 run" : (wv ? " · 最近 " + (Number(wv) >= 43200 ? (Number(wv) / 43200) + " 天" : Number(wv) >= 1440 ? (Number(wv) / 1440) + " 天" : Number(wv) >= 60 ? (Number(wv) / 60) + " 小时" : Number(wv) + " 分钟") : " · 全部时间");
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
          (head.run_id ? ' <span class="log-x" title="run_id（同一次运行的日志）">run ' + esc(head.run_id) + "</span>" : "") +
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

  function windowParam() {
    var v = (document.getElementById("l-window") || {}).value || "";
    if (v === "run" || v === "") return 525600;      // 让 summary 覆盖全部日志
    return Number(v) || 1440;
  }

  // ── load + auto refresh ──────────────────────────────────
  var lastOkAt = null;
  var loadFailed = false;
  var retryTimer = null;

  function scheduleRetry() {
    if (retryTimer) return;
    retryTimer = setTimeout(function () { retryTimer = null; if (loadFailed) load(); }, 3000);
  }

  function showLogError(msg, retryable, detail) {
    loadFailed = !!retryable;
    var el = document.getElementById("log-health");
    if (el) {
      el.innerHTML = '<div class="notice">' + esc(msg) +
        (lastOkAt ? " · 上次成功 " + esc(lastOkAt.toLocaleTimeString()) : "") +
        (detail ? ' · <span class="muted">' + esc(detail) + "</span>" : "") +
        ' <button class="btn sm" type="button" id="log-retry">立即重试</button></div>';
      var b = document.getElementById("log-retry");
      if (b) b.onclick = function () { if (retryTimer) { clearTimeout(retryTimer); retryTimer = null; } load(); };
    }
    if (retryable) scheduleRetry();
  }

  function load() {
    return getJSON("/api/logs?limit=5000&window=" + windowParam()).then(function (d) {
      lastOkAt = new Date();
      loadFailed = false;
      try {
        all = (d && d.logs) || [];
        summary = (d && d.summary) || {};
        live = (d && d.live) || {};
        fillSymbols();
        // 支持 /logs?symbol=XAUTUSDT（从 Live 卡 / 决策跳转带过来；只应用一次）
        var qsym = (new URLSearchParams(location.search).get("symbol") || "").toUpperCase();
        var sel = document.getElementById("l-symbol");
        if (!urlSymbolApplied && qsym && sel) {
          if (!sel.querySelector('option[value="' + qsym + '"]')) {
            var opt = document.createElement("option");
            opt.value = qsym; opt.textContent = qsym;
            sel.appendChild(opt);
          }
          sel.value = qsym;
          urlSymbolApplied = true;
        }
        renderHealth();
        renderRows();
      } catch (e) {
        // 渲染/数据形状错误 ≠ 服务挂了：不要冒充「服务正在重启」，也不自动重试
        showLogError("日志渲染失败（不是服务问题；数据格式异常）", false, String(e && e.message || e));
      }
    }).catch(function (e) {
      showLogError("加载日志失败（服务可能正在重启；自动重试中…）", true, String(e && e.message || e));
    });
  }

  ["l-symbol", "l-level"].forEach(function (id) {
    var el = document.getElementById(id);
    if (el) el.addEventListener("change", function () { renderHealth(); renderRows(); });
  });
  var winSel = document.getElementById("l-window");
  if (winSel) winSel.addEventListener("change", load);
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

  // 初始时间窗：24h（批量回放/样例数据也能看到）
  if (winSel) winSel.value = "1440";

  // URL 直达：/logs?component=read&level=error&window=60
  (function () {
    var p = new URLSearchParams(location.search);
    var c = p.get("component");
    if (c && COMPONENTS.indexOf(c) !== -1) chipsComponent = c;
    var lvl = p.get("level");
    if (lvl) {
      var le = document.getElementById("l-level");
      if (le && le.querySelector && le.querySelector('option[value="' + lvl + '"]')) le.value = lvl;
    }
    var w = p.get("window");
    if (w) {
      var we = document.getElementById("l-window");
      if (we && we.querySelector && we.querySelector('option[value="' + w + '"]')) we.value = w;
    }
  })();
  // 自动刷新默认关闭（日志是回溯查看；默认不轮询/不重渲染，需要时手动刷新或勾选自动；选择记在 localStorage）
  (function initAuto() {
    var auto = document.getElementById("l-auto");
    if (!auto) return;
    try { if (localStorage.getItem("bs.logs.auto") === "1") auto.checked = true; } catch (e) { /* ignore */ }
    auto.addEventListener("change", function () {
      try { localStorage.setItem("bs.logs.auto", auto.checked ? "1" : "0"); } catch (e) { /* ignore */ }
    });
  })();
  load();
  setInterval(function () {
    var auto = document.getElementById("l-auto");
    if (!auto || !auto.checked || document.hidden) return;
    load();
  }, 10000);
  // 服务重连后自动补一次（即使自动刷新未勾选）
  if (window.BSv2 && window.BSv2.onConn) {
    window.BSv2.onConn(function (ok) { if (ok && loadFailed) load(); });
  }
  // 日志路径跟随当前数据根（backtest/logs/app.jsonl vs data/logs/app.jsonl）
  (function logPathFromState() {
    function setPath(root) {
      var el = document.getElementById("log-path");
      if (el) el.textContent = "运行日志 · " + (root || "data") + "/logs/app.jsonl";
    }
    if (window.BSv2 && window.BSv2.getState) {
      var st = window.BSv2.getState();
      if (st && st.health && st.health.data_root) setPath(st.health.data_root);
    }
    if (BS.onState) {
      BS.onState(function (state) {
        if (state && state.health && state.health.data_root) setPath(state.health.data_root);
      });
    }
  })();
})();
