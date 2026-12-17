/* BinaryStar dashboard — Run page: one-off run · audit coverage · evolution (patch). */
(function () {
  "use strict";

  var BS = window.BSv2 || {};
  var U = BS.util || {};
  var esc = U.esc || function (v) { return String(v == null ? "" : v); };
  var getJSON = BS.getJSON;

  function $(id) { return document.getElementById(id); }

  function postJSON(url) {
    return fetch(url, { method: "POST", headers: { Accept: "application/json" } })
      .then(function (r) {
        return r.json().then(function (d) { return { ok: r.ok, status: r.status, body: d }; });
      });
  }

  function parseDate(v) {
    if (!v) return null;
    return new Date(String(v));
  }
  function fmtTime(v) {
    if (v == null || v === "") return "—";
    var d = typeof v === "number" ? new Date(v) : parseDate(v);
    if (!d || isNaN(d.getTime())) return String(v);
    return (d.getMonth() + 1) + "/" + d.getDate() + " " +
      String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0") + " NZ";
  }
  function macroCls(m) {
    return m === "TREND_UP" ? "bull" : m === "TREND_DOWN" ? "bear" : m === "RANGE" ? "warn" : "neutral";
  }
  function microCls(m) {
    if (!m) return "neutral";
    return String(m).indexOf("LONG") === 0 ? "bull" : String(m).indexOf("SHORT") === 0 ? "bear" : "neutral";
  }
  function badge(text, cls) { return '<span class="badge ' + (cls || "neutral") + '">' + esc(text) + "</span>"; }
  function confBadge(c) { return badge(c || "—", c === "high" ? "gold" : "neutral"); }
  var kindBadge = BS.kindBadge || function (k, p) {
    return '<span class="badge neutral">' + esc(k || "—") + "</span>" +
      (p != null ? " " + Number(p).toFixed(2) + "R" : "");
  };

  /* ── 参数网格编辑器：参数名 + 逗号分隔取值（结构化，替代手写 JSON）── */
  function parseVal(raw) {
    var t = String(raw == null ? "" : raw).trim();
    if (t === "") return null;
    if (t === "true") return true;
    if (t === "false") return false;
    var n = Number(t);
    return (t !== "" && isFinite(n)) ? n : t;
  }
  function gridRowHtml(key, vals) {
    return '<div class="grid-row">' +
      '<input class="input g-key" placeholder="参数名（如 structural_buffer_atr）" value="' + esc(key || "") + '">' +
      '<input class="input g-vals" placeholder="取值（逗号分隔，如 0.75, 1.5, 2.5）" value="' + esc(vals || "") + '">' +
      '<button class="g-del" title="删除">×</button></div>';
  }
  function addGridRow(boxId, key, vals) {
    var box = $(boxId);
    if (!box) return;
    box.insertAdjacentHTML("beforeend", gridRowHtml(key, vals));
    var row = box.lastElementChild;
    if (row) {
      var del = row.querySelector(".g-del");
      if (del) del.onclick = function () {
        if (row.parentNode) row.parentNode.removeChild(row);
      };
    }
  }
  function renderGridEditor(boxId, grid) {
    var box = $(boxId);
    if (!box) return;
    box.innerHTML = "";
    Object.keys(grid || {}).forEach(function (k) {
      addGridRow(boxId, k, (grid[k] || []).map(String).join(", "));
    });
  }
  function gridFromEditor(boxId) {
    var box = $(boxId);
    var out = {};
    if (!box) return out;
    var rows = box.querySelectorAll(".grid-row");
    for (var i = 0; i < rows.length; i++) {
      var keyEl = rows[i].querySelector(".g-key");
      var valEl = rows[i].querySelector(".g-vals");
      var key = ((keyEl && keyEl.value) || "").trim();
      var raw = ((valEl && valEl.value) || "").trim();
      if (!key && !raw) continue;
      if (!key) throw new Error("网格有一行缺参数名");
      var vals = raw.split(/[,\s]+/).map(parseVal).filter(function (v) { return v !== null; });
      if (!vals.length) throw new Error("参数 " + key + " 没有取值");
      out[key] = vals;
    }
    return out;
  }

  function kv(label, valueHtml) {
    return '<div class="kv"><span>' + esc(label) + "</span><b>" + valueHtml + "</b></div>";
  }
  function keyHtml(key) {
    return key ? '<span class="mono">' + esc(key) + "</span>" : '<span class="muted">—</span>';
  }
  function chainStep(name, state, stateCls, detail) {
    return '<div class="pipe-step ' + stateCls + '">' +
      '<span class="idx"></span>' +
      '<span class="name">' + esc(name) + "</span>" +
      '<span class="detail">' + detail + "</span>" +
      '<span class="state">' + esc(state) + "</span></div>";
  }
  function fillSelect(id, values) {
    var sel = $(id);
    if (!sel) return;
    sel.innerHTML = values.map(function (v) {
      return '<option value="' + esc(v) + '">' + esc(v) + "</option>";
    }).join("");
  }
  function selectedStrategies() {
    // P2d 单策略：只取第一个选中的策略（UI 侧单选；后端也用 resolve_strategy 校验）
    var xs = document.querySelectorAll("#r-strategies input:checked");
    return xs && xs.length ? xs[0].value : "";
  }

  /* ══ Backtest 窗口 ═══════════════════════════════════════ */
  var bPlan = null;
  var bPlanKey = "";        // 最近一次预检对应的 bParams 序列化（判断当前 From/To/step 是否已预检）
  var bDataset = null;      // 该 symbol 的 dataset_status（含 stale_range）：预检时提示「旧版本不在本次窗口内」
  var bStepTouched = false;
  var bTimer = null;
  var bAuditTimer = null;
  var bAuditRunning = false;
  var allSymbols = [];

  function bSym() { return $("b-symbol") ? $("b-symbol").value : ""; }
  function bStep() { return $("b-step") ? parseInt($("b-step").value, 10) || 0 : 0; }
  function bParams() {
    // 默认不传 step → 后端用该 symbol manifest 的步长（backtest 根 = 30m）；「决策间隔」下拉只是显示/覆盖
    // （修复：首次/深链预检时下拉默认 15m 会把窗口错切成 15m 网格并混入未读 ts）
    var p = { sym: bSym() };
    if (bStepTouched) p.step = bStep();
    var all = $("b-all") && $("b-all").checked;
    if (all) {
      p.all = "1";
    } else {
      var from = ($("b-from") ? $("b-from").value : "").trim();
      var to = ($("b-to") ? $("b-to").value : "").trim();
      // 注意：预检接口参数是 ts_from / ts_to（与 jobs/audits 一致）；之前误发 from/to 会被后端忽略 → 永远落回最近 N 天
      if (from) p.ts_from = from;
      else p.days = ($("b-days") ? $("b-days").value : "1").trim() || "1";
      if (to) p.ts_to = to;
    }
    var strats = document.querySelectorAll("#b-strategies input:checked");
    if (strats && strats.length) p.strategy = strats[0].value;
    return p;
  }
  function bQs(p) {
    var q = new URLSearchParams();
    Object.keys(p).forEach(function (k) { if (p[k] !== "" && p[k] != null) q.set(k, p[k]); });
    return q.toString();
  }
  function setBStatus(text) { var el = $("b-status"); if (el) el.textContent = text || ""; }
  // 从任务输出里挑一行可读的进度：优先 `[i/N] <ts> ...` 进度行；否则最后一条非噪声日志（剥掉时间戳/logger 前缀）
  function cleanJobLine(line) {
    return String(line || "")
      .replace(/^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:[,.]\d+)?\s+-\s+[^-]+?\s+-\s+(?:DEBUG|INFO|WARNING|ERROR|CRITICAL)\s+-\s+/i, "")
      .trim();
  }
  function bProgressLabel(kind, txt) {
    var prefix = kind === "history" ? "拉 raw 中…" : "计算中…";
    var lines = String(txt || "").split("\n").map(function (x) { return x.trim(); }).filter(function (x) { return x; });
    for (var i = lines.length - 1; i >= 0; i--) {
      if (/^\[\d+\/\d+\]\s/.test(lines[i])) return prefix + " " + lines[i].slice(0, 160);
    }
    for (var j = lines.length - 1; j >= 0; j--) {
      var c = cleanJobLine(lines[j]);
      if (!c || /chart rendered|file=\/|^\[(BTC|XAUT|ETH)[A-Z]*\]/.test(c)) continue;
      return prefix + " " + c.slice(0, 160);
    }
    return prefix;
  }
  // 全局 sticky 运行条：运行中（带 Stop）/ 失败 / 已停止；成功/空闲隐藏
  function syncJobBar(st) {
    var el = $("job-bar");
    if (!el) return;
    st = st || {};
    var running = !!st.running;
    var kind = st.kind || "";
    var out = String(st.output || "").trim();
    var label = (kind === "evolve" || kind === "patch") ? "Evolution"
      : kind === "audit" ? "Audit" : kind === "history" ? "拉 raw" : kind === "run" ? "计算" : "任务";
    var sym = st.symbol || "";
    var rc = st.returncode;
    var stopped = rc === -9 || rc === -15;
    var failed = !running && rc != null && rc !== 0 && !stopped;
    if (running) {
      jobBarDismissed = false;
      var line = "";
      if (kind === "history" || kind === "run") line = bProgressLabel(kind, out);
      else if (kind === "audit") {
        var al = out.split("\n").filter(function (x) { return x.trim(); });
        line = "审计中…" + (al.length ? " " + al[al.length - 1].trim().slice(0, 90) : "");
      } else line = jobStatusText(st);
      el.hidden = false;
      el.className = "job-bar";
      el.innerHTML = '<span class="dot pulse" aria-hidden="true"></span><b>' + esc(label) + "</b>" +
        (sym ? ' <span class="badge neutral">' + esc(sym) + "</span>" : "") +
        '<span class="jb-text">' + esc(line) + "</span>" +
        '<button class="btn sm danger" type="button" id="job-bar-stop"><svg class="btn-ico" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><rect x="3.5" y="3.5" width="9" height="9" rx="1.2"/></svg>Stop</button>';
      var sb = $("job-bar-stop");
      if (sb) sb.onclick = function () {
        postJSON("/api/jobs/stop").then(function () {
          postJSON("/api/audits/stop").catch(function () {});
          pollJob(); pollAudit(); bStartPoll();
        }).catch(function () {});
      };
      return;
    }
    if (failed && !jobBarDismissed) {
      el.hidden = false;
      el.className = "job-bar bad";
      el.innerHTML = '<span class="dot bad" aria-hidden="true"></span><b>' + esc(label) + " 失败</b>" +
        (sym ? ' <span class="badge neutral">' + esc(sym) + "</span>" : "") +
        '<span class="jb-text">' + esc("rc " + rc + (out ? " · " + out.split("\n").slice(-2).join(" ").slice(-220) : "")) + "</span>" +
        '<button class="btn sm" type="button" id="job-bar-dismiss">关闭</button>';
      var db = $("job-bar-dismiss");
      if (db) db.onclick = function () { jobBarDismissed = true; el.hidden = true; el.innerHTML = ""; };
      return;
    }
    if (stopped && !jobBarDismissed) {
      el.hidden = false;
      el.className = "job-bar";
      el.innerHTML = '<span class="dot" aria-hidden="true"></span><b>' + esc(label) + " 已停止</b>" +
        '<span class="jb-text">已完成的保留；再点运行只补缺</span>' +
        '<button class="btn sm" type="button" id="job-bar-dismiss">关闭</button>';
      var db2 = $("job-bar-dismiss");
      if (db2) db2.onclick = function () { jobBarDismissed = true; el.hidden = true; el.innerHTML = ""; };
      return;
    }
    el.hidden = true;
    el.innerHTML = "";
  }

  function bOut(text) {
    var el = $("b-output");
    if (!el) return;
    var t = (text || "").trim();
    el.style.display = t ? "block" : "none";
    el.textContent = t.slice(-4000);
  }

  function renderBOverview(list) {
    var box = $("b-overview");
    if (!box) return;
    if (!list || !list.length) { box.style.display = "none"; box.innerHTML = ""; return; }
    box.style.display = "";
    box.innerHTML = '<div class="bt-ov-head">数据集 · 当前数据根</div>' + list.map(function (d) {
      var h = d.history || {}, a = d.audit || {}, k = d.kinds || {};
      var fresh = d.up_to_date ? '<span class="badge bull">最新</span>' : '<span class="badge warn">有旧版本</span>';
      return '<div class="bt-ov-row"><span class="sym">' + esc(d.symbol) + "</span>" +
        '<span class="muted">raw ' + esc(fmtTime(h.start)) + " → " + esc(fmtTime(h.end)) + "（" + (h.micro_bars || 0) + "×15m / " + (h.macro_bars || 0) + "×1h）</span>" +
        badge("decisions " + (d.decisions || 0), "neutral") +
        badge("orders " + (a.orders || 0), "neutral") +
        badge("resolved " + (a.resolved || 0), (a.resolved || 0) ? "bull" : "neutral") +
        badge("open " + (a.open || 0), (a.open || 0) ? "warn" : "neutral") +
        (k.no_fill ? badge("no_fill " + k.no_fill, "neutral") : "") +
        fresh +
        '<a class="small" href="/decisions?symbol=' + encodeURIComponent(d.symbol || "") + '">查看 →</a>' +
        "</div>";
    }).join("");
  }
  function loadBOverview() {
    Promise.all(allSymbols.map(function (s) {
      return getJSON("/api/dataset/status/" + encodeURIComponent(s)).catch(function () { return null; });
    })).then(function (list) {
      renderBOverview(list.filter(function (d) { return d && d.symbol; }));
    });
  }

  function syncBStep(plan) {
    var sel = $("b-step");
    if (!sel || !plan || !plan.window || bStepTouched) return;
    var cur = String(plan.window.step);
    if (!sel.querySelector('option[value="' + cur + '"]')) {
      var o = document.createElement("option");
      o.value = cur; o.textContent = plan.window.step_minutes + "m";
      sel.appendChild(o);
    }
    sel.value = cur;
  }

  function renderBPlan(p) {
    var box = $("b-plan-box");
    if (!box) return;
    if (!p || p.error) {
      box.innerHTML = '<div class="notice">' + esc((p && p.error) || "预检失败") + "</div>";
      return;
    }
    var w = p.window || {}, g = p.grid || {}, h = p.history || {}, c = p.counts || {},
      e = p.estimate || {}, pf = p.preflight || {}, ex = p.existing || {}, exr = p.existing_range || {};
    var n = g.n || 0;
    var html = '<div class="bt-plan"><div class="bt-stats">';

    // ① 合法决策点
    html += '<div class="bt-stat"><div class="k">合法决策点</div><div class="v">' + esc(n) + "</div>" +
      '<div class="s">' + (w.all ? "全量（该根全部）" : esc(fmtTime(w.from)) + " → " + esc(fmtTime(w.to))) +
      " · " + esc(w.step_minutes) + "m 网格" +
      (g.requested != null ? " · 请求 " + esc(g.requested) + " / 跳过 " + esc(g.skipped || 0) : "") +
      (w.manifest_step && w.manifest_step !== w.step
        ? ' <span class="badge warn">manifest 为 ' + esc(w.manifest_step * 15) + "m</span>" : "") + "</div></div>";

    // ② LLM read
    html += '<div class="bt-stat"><div class="k">LLM read</div><div class="v' + ((c.read_new || 0) ? " llm" : "") + '">' +
      ((c.read_new || 0) ? "新建 " + esc(c.read_new) + " 次" : "无需调用") + "</div>" +
      '<div class="s">' + ((c.read_new || 0)
        ? "≈ " + esc(e.llm_minutes) + " 分钟（实测 " + esc(e.avg_seconds) + "s/次）· "
        : "") + "复用 " + esc(c.read_reuse || 0) + " 次</div></div>";

    // ③ 订单预估
    html += '<div class="bt-stat"><div class="k">订单预估</div><div class="v">' +
      (e.orders_min != null ? esc(e.orders_min) + "–" + esc(e.orders_max) + " 单" : "—") + "</div>" +
      '<div class="s">经验区间 · 该根现有 ' + esc(ex.orders) + " orders / " + esc(ex.decisions) + " decisions</div></div>";

    html += "</div>";

    // 明细行
    html += '<div class="bt-meta">' +
      '<div class="kv"><span>raw</span><b>' +
        (h.start ? esc(fmtTime(h.start)) + " → " + esc(fmtTime(h.end)) + "（" + esc(h.micro_bars) + "×" + esc((w.micro_interval || "15m")) + " / " + esc(h.macro_bars) + "×" + esc((w.macro_interval || "1h")) + "）" : "空") +
        " " + (h.covers ? '<span class="badge bull">覆盖窗口</span>' : '<span class="badge warn">需拉取</span>') + "</b></div>" +
      (!h.covers && !w.all
        ? '<div class="kv"><span>raw 起点</span><b>建议 ≤ ' + esc(fmtTime(h.need_from)) + "（macro 预热 " + esc(h.warmup_days || 14) + " 天）</b></div>"
        : "") +
      (p.fetch && !w.all
        ? '<div class="kv"><span>拉 raw 范围</span><b>' + esc(fmtTime(p.fetch.from)) + " → " + esc(fmtTime(p.fetch.to)) +
          (h.covers ? ' <span class="badge bull">已覆盖</span>' : ' <span class="badge warn">点「拉 raw」按此补</span>') +
          ' <span class="muted">（按当前 From/To 算出；改完直接点「拉 raw」会自动先预检）</span></b></div>'
        : "") +
      '<div class="kv"><span>feature / decision</span><b>feature 新建 ' + esc(c.feature_new) + " · 复用 " + esc(Math.max(0, n - (c.feature_new || 0))) +
        " · decision 新建 " + esc(c.decision_new) + " · 复用 " + esc(c.decision_reuse) + "</b></div>" +
      '<div class="kv"><span>本次遍历</span><b>' + esc(n) + " 个 ts：read 新建 " + esc(c.read_new || 0) + " / 复用 " + esc(c.read_reuse || 0) +
        "（<b>LLM 次数 = read 新建</b>" + ((c.read_new || 0) ? " ≈ " + esc(e.llm_minutes) + " 分钟" : "=0") + "）· decision 新建 " + esc(c.decision_new || 0) +
        " / 复用 " + esc(c.decision_reuse || 0) + "（本地重算，0 LLM）</b></div>" +
      '<div class="kv"><span>该根已有</span><b>' + esc(ex.decisions) + " decisions" +
        (exr.count && exr.count !== ex.decisions ? "（最新 " + esc(exr.count) + " 个 ts；含旧版本产物）" : "") +
        " · " + esc(ex.orders) + " orders · " + esc(ex.audits) + " audits" +
        (exr.count ? " · 已有范围 " + esc(fmtTime(exr.from)) + " → " + esc(fmtTime(exr.to)) + "（" + esc(exr.count) + " 个 ts）" +
          ' · <button class="btn sm" id="b-fill-existing" type="button" title="把 From/To 填为已有 decisions 的范围（只刷新已有：read 复用，0 LLM）">填入已有范围</button>' : "") +
        "</b></div>" +
      "</div>";

    // 预检错误 / 警告
    var notes = [];
    (pf.errors || []).forEach(function (x) {
      notes.push('<div class="notice" style="border-color:rgba(226,87,76,.5);color:var(--bear)">✗ ' + esc(x) + "</div>");
    });
    (pf.warnings || []).forEach(function (x) {
      notes.push('<div class="notice" style="border-color:rgba(217,162,58,.45);color:var(--warn)">! ' + esc(x) + "</div>");
    });
    if (w.all && (c.read_new || 0) > 0) {
      notes.push('<div class="notice warn">全量含未读 ts：将新建 read ' + esc(c.read_new) + " 次（≈ " + esc(e.llm_minutes) + " 分钟 LLM）——「0 LLM」只适用于 read 已有的范围；只刷新已有请点「填入已有范围」（或取消全量）</div>");
    }
    // 该根有旧版本 decision，但不在本次窗口内 → 明确提示（否则「算了但横幅还在」很难察觉）
    var dsr = (bDataset && bDataset.stale_range) || null;
    if (dsr && dsr.count) {
      var gf = g.from ? new Date(g.from).getTime() : null, gt = g.to ? new Date(g.to).getTime() : null;
      var coversStale = !!(w.all || (gf != null && gt != null && gf <= dsr.from_ts && gt >= dsr.to_ts));
      if (!coversStale) {
        notes.push('<div class="notice warn">! 该根还有 ' + esc(dsr.count) + " 条旧版本（" + esc(fmtTime(dsr.from)) + " → " + esc(fmtTime(dsr.to)) +
          "，" + esc(dsr.count) + " 个 ts）<b>不在本次窗口内</b> → 本次计算不会刷新它们" +
          ' <button class="btn sm" id="b-fill-stale" type="button" title="把 From/To 填为旧版本范围（只重算旧版本 ts；read 复用 0 LLM）">填入旧版本范围（' + esc(dsr.count) + " 个，0 LLM）</button></div>");
      }
    }
    if (notes.length) html += '<div class="bt-notices">' + notes.join("") + "</div>";
    html += "</div>";
    box.innerHTML = html;
    var fillBtn = $("b-fill-existing");
    if (fillBtn) fillBtn.onclick = function () { fillBExisting(p.existing_range || {}, "", null); };
    var staleBtn = $("b-fill-stale");
    if (staleBtn && dsr) staleBtn.onclick = function () {
      fillBExisting(dsr, "已填入旧版本范围（" + dsr.count + " 个 ts；read 复用 0 LLM）→ 预检确认「合法 " + dsr.count + " 个」→ 点「计算」→「审计」", bSym());
    };

    var rawBtn = $("b-raw"), runBtn = $("b-run"), audBtn = $("b-audit"), evoBtn = $("b-evolve");
    if (rawBtn) {
      rawBtn.disabled = !!w.all || (!!h.covers && n > 0);
      rawBtn.title = w.all ? "全量模式按已有 raw（无需拉取）" : (h.covers && n > 0 ? "raw 已覆盖窗口" : "按预检的起点/终点补 raw（重叠自动跳过）");
    }
    if (runBtn) runBtn.disabled = !pf.ok || n === 0 || ((c.read_new || 0) + (c.decision_new || 0) === 0);
    if (audBtn) audBtn.disabled = !(ex.orders > 0);
    if (evoBtn) evoBtn.disabled = !(ex.decisions > 0);
  }

  function onBPlan() {
    var p = bParams();
    if (!p.sym) return;
    var key = bQs(p);
    var box = $("b-plan-box");
    if (box) box.innerHTML = '<div class="small muted" style="margin-top:var(--sp-3)">预检中…</div>';
    return Promise.all([
      getJSON("/api/backtest/plan/" + encodeURIComponent(p.sym) + "?" + key),
      getJSON("/api/dataset/status/" + encodeURIComponent(p.sym)).catch(function () { return null; }),
    ])
      .then(function (r) { bPlan = r[0]; bPlanKey = key; bDataset = r[1]; renderBPlan(bPlan); syncBStep(bPlan); })
      .catch(function (e) {
        if (box) box.innerHTML = '<div class="notice">预检失败：' + esc(String(e && e.message || e)) + "</div>";
      });
  }

  // 用「当前 From/To/step 对应的预检」执行动作：若字段改过但预检还没回来（或没点预检），先自带预检再继续。
  // 修复：改 From/To 后直接点「拉 raw」/「计算」会用上一次预检的范围（如默认最近 1 天）→ 只补尾部/跑错窗口。
  function withBPlan(fn) {
    var key = bQs(bParams());
    if (bPlan && bPlanKey === key) { fn(bPlan); return; }
    setBStatus("先按当前 From/To 更新预检…");
    onBPlan().then(function () {
      if (bPlan && bPlanKey === key) fn(bPlan);
      else setBStatus("预检失败，请先点「预检」或检查 From/To");
    });
  }

  function bStartPoll() {
    var tick = function () {
      getJSON("/api/jobs/status").then(function (st) {
        var running = !!st.running;
        var kind = st.kind || "";
        var stopBtn = $("b-stop");
        // 非 Backtest 窗口任务（如 evolution）：交给 Evolution 的 pollJob 管
        if (kind && kind !== "history" && kind !== "run") {
          if (bTimer) { clearInterval(bTimer); bTimer = null; }
          pollJob();
          return;
        }
        var txt = (st.output || "").trim();
        bOut(txt);
        if (stopBtn) stopBtn.disabled = !running;
        syncJobBar(st);
        if (running) {
          setBStatus(bProgressLabel(kind, txt));
          return;
        }
        if (bTimer) { clearInterval(bTimer); bTimer = null; }
        var ok = st.returncode === 0;
        var stopped = st.returncode === -9 || st.returncode === -15;
        var fatal = (txt.match(/FATAL:[^\n]*/) || [""])[0];
        if (stopped) setBStatus("已停止（已完成的保留；再点继续只补缺）");
        else if (ok) setBStatus(kind === "history" ? "拉 raw 完成" : "计算完成");
        else setBStatus("失败" + (fatal ? "：" + fatal.slice(0, 120) : "（rc " + st.returncode + "）"));
        if (ok || stopped) {
          loadBOverview();
          onBPlan();
          if (kind === "run") loadAudit();
        }
      }).catch(function () {});
    };
    if (bTimer) clearInterval(bTimer);
    bTimer = setInterval(tick, 1000);
    tick();
  }

  function onBStop() {
    var btn = $("b-stop");
    if (btn) btn.disabled = true;
    postJSON("/api/jobs/stop").then(function () {
      bStartPoll();   // history/run → 由 bStartPoll 收尾；evolution → 转给 pollJob
      pollJob();
    }).catch(function () {});
  }

  function onBRaw() {
    var p0 = bParams();
    if (p0.all) { setBStatus("全量模式无需拉 raw"); return; }
    withBPlan(function (plan) {
      if (!plan.fetch) { setBStatus("预检缺少 fetch 范围"); return; }
      setBStatus("拉 raw 启动中…（" + fmtTime(plan.fetch.from) + " → " + fmtTime(plan.fetch.to) + "）");
      if ($("b-stop")) $("b-stop").disabled = false;
      postJSON("/api/jobs/run?kind=history&symbol=" + encodeURIComponent(plan.symbol) +
        "&ts_from=" + encodeURIComponent(plan.fetch.from) +
        "&ts_to=" + encodeURIComponent(plan.fetch.to))
        .then(function (res) {
          if (!res.ok) { setBStatus("启动失败：" + (res.body.detail || res.status)); return; }
          bStartPoll();
        }).catch(function (e) { setBStatus(String(e && e.message || e)); });
    });
  }

  function onBRun() {
    withBPlan(function (plan) {
      if (!plan.grid || !plan.grid.n) { setBStatus("先预检（窗口内需有合法决策点）"); return; }
      var p = bParams();
      var c = plan.counts || {}, e = plan.estimate || {};
      var msg = "计算（" + p.sym + "）：" + plan.grid.n + " 个决策点\n\n新建 read " + (c.read_new || 0) +
        " 次（LLM ≈ " + (e.llm_minutes || 0) + " 分钟）· 复用 " + (c.read_reuse || 0) + " 次\n" +
        "新建 feature " + (c.feature_new || 0) + " · 新建 decision " + (c.decision_new || 0) + "\n\n继续？";
      if (!window.confirm(msg)) return;
      setBStatus("计算启动中…");
      if ($("b-stop")) $("b-stop").disabled = false;
      postJSON("/api/jobs/run?kind=run&symbol=" + encodeURIComponent(plan.symbol) +
        "&ts_from=" + encodeURIComponent(plan.grid.from) +
        "&ts_to=" + encodeURIComponent(plan.grid.to) +
        "&step=" + encodeURIComponent(String(plan.window.step)) +
        (p.strategy ? "&single_strategy=" + encodeURIComponent(p.strategy) : ""))
        .then(function (res) {
          if (!res.ok) { setBStatus("启动失败：" + (res.body.detail || res.status)); return; }
          bStartPoll();
        }).catch(function (e) { setBStatus(String(e && e.message || e)); });
    });
  }

  function bPollAudit() {
    getJSON("/api/audits/status?symbol=" + encodeURIComponent(bSym())).then(function (st) {
      var running = !!st.running;
      var txt = (st.output || "").trim();
      if (running) {
        var lines = txt.split("\n").filter(function (x) { return x.trim(); });
        setBStatus("审计中…" + (lines.length ? " " + lines[lines.length - 1].trim().slice(0, 80) : ""));
        return;
      }
      if (bAuditTimer) { clearInterval(bAuditTimer); bAuditTimer = null; }
      if (bAuditRunning) {
        bAuditRunning = false;
        setBStatus(st.pending === 0 ? "审计完成" : "审计完成（可定未审计 " + st.pending + "）");
        loadBOverview();
        onBPlan();
      }
    }).catch(function () {});
  }

  function onBAudit() {
    withBPlan(function (plan) {
      if (!plan.grid || !plan.grid.n) { setBStatus("先预检（窗口内需有合法决策点）"); return; }
      var p = bParams();
      if (!window.confirm("审计（" + p.sym + "）：窗口内已下单的 decision\n\n只在结果确定时写入（tp / sl / no_fill）；不调 LLM；必要时补拉后续行情。继续？")) return;
      setBStatus("审计启动中…");
      // Audit 区跟随同一个 symbol，进度/覆盖才会同步显示（后端是同一个 audit 任务）
      if ($("a-symbol")) $("a-symbol").value = p.sym;
      postJSON("/api/audits/run?symbol=" + encodeURIComponent(p.sym) +
        "&ts_from=" + encodeURIComponent(plan.grid.from) +
        "&ts_to=" + encodeURIComponent(plan.grid.to))
        .then(function (res) {
          if (!res.ok) { setBStatus("启动失败：" + (res.body.detail || res.status)); return; }
          bAuditRunning = true;
          if (bAuditTimer) clearInterval(bAuditTimer);
          bAuditTimer = setInterval(bPollAudit, 1500);
          bPollAudit();
          loadAudit();
        }).catch(function (e) { setBStatus(String(e && e.message || e)); });
    });
  }

  function onBEvolve() {
    withBPlan(function (plan) {
      if (!plan.grid || !plan.grid.n) { setBStatus("先预检（窗口内需有合法决策点）"); return; }
      // 用下方 Evolution 的当前模式与配置（策略 / 网格 / LLM 对照）+ 本窗口范围 → 直接运行（只出报告）
      if ($("j-symbol")) $("j-symbol").value = bSym();
      if ($("j-from")) $("j-from").value = plan.grid.from || "";
      if ($("j-to")) $("j-to").value = plan.grid.to || "";
      patchViewId = null;
      loadPatches();
      var sec = $("evolution-sec");
      if (sec && sec.scrollIntoView) {
        try { sec.scrollIntoView({ behavior: "smooth", block: "start" }); } catch (e) { sec.scrollIntoView(); }
      }
      setBStatus("已把窗口 ts 填入下方 Evolution → 确认后运行");
      if (onJobRun() === false) {
        setBStatus("先在下方 Evolution 配置网格（或切到 LLM 复盘提议）；详见 Evolution 状态");
      }
    });
  }

  function initB(symbols, strategies, root) {
    allSymbols = symbols || [];
    fillSelect("b-symbol", allSymbols);
    var rootEl = $("b-root");
    if (rootEl) rootEl.textContent = "数据根 " + (root || "data");
    var box = $("b-strategies");
    if (box) {
      box.innerHTML = (strategies && strategies.length ? strategies : ["vp_trend", "vp_range"]).map(function (s, i) {
        return '<label class="chk"><input type="radio" name="b-strategy" value="' + esc(s) + '"' + (i === 0 ? " checked" : "") + '>' + esc(s) + "</label>";
      }).join("");
    }
    var qsym = (new URLSearchParams(location.search).get("symbol") || "").toUpperCase();
    if (qsym && allSymbols.indexOf(qsym) !== -1 && $("b-symbol")) $("b-symbol").value = qsym;
  }

  /* ══ Run once ════════════════════════════════════════════ */
  var lastResult = null;
  var lastPlan = null;

  function runParams() {
    var sym = $("r-symbol") ? $("r-symbol").value : "";
    var ts = ($("r-ts") ? $("r-ts").value : "").trim() || "now";
    var strat = selectedStrategies() || "vp_trend";   // P2d 单策略（默认第一个）
    return { sym: sym, ts: ts, strategy: strat };
  }
  function setRunMsg(text) {
    var el = $("r-run");
    if (el) el.disabled = !!text;
  }

  function renderPlan(plan) {
    var box = $("r-plan-box");
    if (!box) return;
    if (!plan || plan.error) {
      box.innerHTML = '<div class="notice">' + esc((plan && plan.error) || "预检失败") + "</div>";
      return;
    }
    var html = '<div class="pipe" style="margin-top:var(--sp-3)">';
    if (plan.needs_history) {
      html += chainStep("history", "需补数据", "warn", esc(plan.note || "本地窗口数据不足"));
      html += chainStep("feature", "待定", "warn", "运行后按真实窗口计算");
      html += chainStep("read", "待定", "warn", "预计 1 次 LLM");
      html += chainStep("decision", "待定", "warn", "运行后计算");
    } else {
      var f = plan.feature || {}, r = plan.read || {}, d = plan.decision || {};
      html += chainStep("history", "已覆盖", "ok",
        "本地 history 已到该 ts · " + esc(fmtTime(plan.ts_iso)));
      html += chainStep("feature", f.exists ? "复用" : "新建", f.exists ? "ok" : "warn", keyHtml(f.key));
      html += chainStep("read", r.exists ? "复用" : "新建", r.exists ? "ok" : "warn",
        (r.exists ? "复用已有 read（不调 LLM）" : "将调用 LLM（" + esc(r.model || "") + "，1 次）") +
        " · " + keyHtml(r.key));
      html += chainStep("decision", d.exists ? "复用" : "新建", d.exists ? "ok" : "warn", keyHtml(d.key));
    }
    html += "</div>";
    var n = plan.would_call_llm;
    html += '<div class="small muted" style="margin-top:var(--sp-2)">预计 LLM 调用：<b>' +
      (n == null ? "?" : n) + " 次</b> · 策略：" + esc((plan.strategies || []).join(", ")) + "</div>";
    box.innerHTML = html;
  }

  function onPlan() {
    var p = runParams();
    var box = $("r-plan-box");
    if (box) box.innerHTML = '<div class="small muted" style="margin-top:var(--sp-3)">预检中…</div>';
    getJSON("/api/run/plan/" + encodeURIComponent(p.sym) +
      "?ts=" + encodeURIComponent(p.ts) + "&strategy=" + encodeURIComponent(p.strategy))
      .then(function (plan) { lastPlan = plan; renderPlan(plan); })
      .catch(function (e) {
        if (box) box.innerHTML = '<div class="notice">预检失败：' + esc(String(e && e.message || e)) + "</div>";
      });
  }

  function renderResult(res) {
    var box = $("r-result");
    if (!box) return;
    if (!res || res.error) {
      box.innerHTML = '<div class="notice">' + esc((res && res.error) || "运行失败") + "</div>";
      return;
    }
    var reused = res.reused || {};
    var html = '<div class="divider"></div><div class="pipe">';
    html += chainStep("history", "ok", "ok", "已确保窗口数据（必要时补拉）");
    html += chainStep("feature", reused.feature ? "复用" : "新建", reused.feature ? "ok" : "warn", keyHtml(res.feature_key));
    html += chainStep("read", reused.read ? "复用" : "新建", reused.read ? "ok" : "warn",
      (reused.read ? "复用已有 read（不调 LLM）" : "调用 LLM（1 次）") + " · " + keyHtml(res.read_key));
    html += chainStep("decision", reused.decision ? "复用" : "新建", reused.decision ? "ok" : "warn", keyHtml(res.decision_key));
    html += "</div>";

    var rd = res.read || {};
    html += '<div class="row wrap" style="gap:8px;margin-top:var(--sp-3)">' +
      badge("macro " + (rd.macro || "—"), macroCls(rd.macro)) +
      badge("micro " + (rd.micro || "—"), microCls(rd.micro)) +
      (rd.macro_confidence ? confBadge(rd.macro_confidence) : "") +
      '<span class="spacer"></span><span class="small muted">' + esc(fmtTime(res.ts_iso)) + "</span></div>";
    if (rd.reasoning) {
      html += '<p class="small muted" style="margin:6px 0 0">' + esc(rd.reasoning) + "</p>";
    }

    html += '<div class="divider"></div><div class="small muted" style="margin-bottom:4px">各策略动作（仲裁前）</div>';
    (res.actions || []).forEach(function (a) {
      var isChosen = res.chosen && res.chosen.strategy_id === a.strategy_id;
      var body;
      if (a.hold) {
        body = '<span class="badge neutral">HOLD</span> <span class="small muted">' + esc(a.reason || "—") + "</span>";
      } else {
        var o = a.order || {};
        body = '<span class="badge ' + microCls(o.direction) + '">' +
          esc((o.direction || "") + " " + (o.kind || "")) + "</span> " +
          '<span class="mono small">e=' + esc(o.entry) + " tp=" + esc(o.tp) + " sl=" + esc(o.sl) +
          " rr=" + esc(o.rr) + "</span>";
      }
      html += '<div class="kv"><span>' + esc(a.strategy_id) +
        (isChosen ? ' <span class="badge gold">chosen</span>' : "") +
        '</span><b style="font-weight:500">' + body + "</b></div>";
    });

    if (res.chosen) {
      var o2 = res.chosen.order || {};
      html += '<div class="notice" style="border-color:rgba(63,185,104,.45);background:rgba(63,185,104,.08);color:var(--bull)">' +
        "选中：<b>" + esc(res.chosen.strategy_id) + " " + esc(String(o2.direction || "").toLowerCase()) +
        " " + esc(o2.kind || "") + "</b> · entry " + esc(o2.entry) + " · TP " + esc(o2.tp) +
        " · SL " + esc(o2.sl) + " · RR " + esc(o2.rr) + "</div>";
    } else {
      html += '<div class="notice">HOLD — 没有策略下单（看上面各策略的 reason）。</div>';
    }

    var links = [];
    if (res.decision_key) {
      links.push('<a class="btn sm" href="/decisions/' + encodeURIComponent(res.decision_key) + '">查看决策</a>');
    }
    links.push('<a class="btn sm" href="/logs?component=read">读盘日志</a>');
    links.push('<a class="btn sm" href="/logs?component=decision">决策日志</a>');
    html += '<div class="row wrap" style="margin-top:var(--sp-3);gap:8px">' + links.join("") +
      '<span class="spacer"></span><span class="small muted">' +
      (res.llm_called ? "本次调用 LLM 1 次" : "本次复用已有 read（不调 LLM）") + "</span></div>";
    box.innerHTML = html;
  }

  function onRun() {
    var p = runParams();
    var box = $("r-result");
    if (box) box.innerHTML = '<div class="divider"></div><div class="small muted">运行中…（可能先补 history，需几秒）</div>';
    setRunMsg("running");
    postJSON("/api/run/" + encodeURIComponent(p.sym) +
      "?strategy=" + encodeURIComponent(p.strategy) + "&ts=" + encodeURIComponent(p.ts))
      .then(function (res) {
        setRunMsg("");
        if (!res.ok) {
          if (box) box.innerHTML = '<div class="notice">失败：' + esc(res.body.detail || res.status) + "</div>";
          return;
        }
        lastResult = res.body;
        renderResult(res.body);
        // 新决策可能带来"可定未审计" → 刷新 audit 覆盖
        pollAudit();
        if (p.sym === auditSym()) loadAudit();
      })
      .catch(function (e) {
        setRunMsg("");
        if (box) box.innerHTML = '<div class="notice">失败：' + esc(String(e && e.message || e)) + "</div>";
      });
  }

  /* ── 最近决策（点「填回」把 ts 放进输入框）── */
  function loadRecent() {
    var sym = runParams().sym;
    var box = $("r-recent");
    if (!box || !sym) return;
    getJSON("/api/history/" + encodeURIComponent(sym) + "?limit=3").then(function (d) {
      var rows = d.runs || [];
      if (!rows.length) { box.innerHTML = ""; return; }
      box.innerHTML = '<div class="divider"></div>' +
        '<div class="small muted" style="margin-bottom:4px;display:flex;justify-content:space-between;gap:8px;align-items:center"><span>最近决策（点「填回」填进上面的 ts 并预检）</span><a class="small" href="/decisions?symbol=' + encodeURIComponent(sym) + '">全部决策 →</a></div>' +
        '<table class="table"><thead><tr><th>Time</th><th>Result</th><th>Strategy / Direction</th>' +
        '<th class="num">RR</th><th></th></tr></thead><tbody>' +
        rows.map(function (r) {
          var ch = r.chosen || {};
          var o = ch.order || {};
          return "<tr>" +
            '<td class="num">' + esc(fmtTime(r.generated_at)) + "</td>" +
            "<td>" + kindBadge(r.kind, r.pnl_r) + "</td>" +
            '<td class="small">' + (ch.strategy_id
              ? esc(ch.strategy_id + " " + (o.direction || "") + " " + (o.kind || ""))
              : '<span class="muted">HOLD</span>') + "</td>" +
            '<td class="num">' + (o.rr != null ? Number(o.rr).toFixed(2) : "—") + "</td>" +
            '<td><button class="btn sm" data-ts="' + esc(r.ts != null ? r.ts : "") + '">填回</button> ' +
              '<a class="btn sm" href="/decisions/' + encodeURIComponent(r.key || "") + '">查看</a></td></tr>';
        }).join("") + "</tbody></table>";
      Array.prototype.forEach.call(box.querySelectorAll("button[data-ts]"), function (b) {
        b.onclick = function () {
          var tsVal = b.getAttribute("data-ts");
          if (!tsVal) return;
          if ($("r-ts")) $("r-ts").value = tsVal;
          onPlan();
        };
      });
    }).catch(function () {});
  }

  /* ══ Audit ═══════════════════════════════════════════════ */
  var auditTimer = null;
  var auditWasRunning = false;

  function auditSym() { return $("a-symbol") ? $("a-symbol").value : ""; }
  var auditMsg = "";
  function setAuditMsg(text) { auditMsg = text || ""; var el = $("a-msg"); if (el) el.textContent = auditMsg; }

  function tile(label, value, sub, cls) {
    return '<div class="bt-stat"><div class="k">' + esc(label) + '</div><div class="v' + (cls ? " " + cls : "") + '">' +
      esc(value) + '</div><div class="s">' + sub + "</div></div>";
  }

  function renderCoverage(st) {
    var box = $("a-cover");
    if (!box) return;
    if (!st || st.decisions == null) { box.innerHTML = ""; return; }
    var k = st.kinds || {};
    var running = !!st.running;
    var status = running ? badge("运行中…", "warn")
      : (st.pending > 0 ? badge("待审计 " + st.pending, "warn") : badge("audit 已最新", "bull"));
    var sub = running ? "" : (st.pending > 0 ? "点「运行 audit（全部）」补齐 " + st.pending + " 条" : "全部可定结果已落 audit");
    var html = '<div class="aud-status">' + status +
      (sub ? '<span class="small muted">' + esc(sub) + "</span>" : "") +
      '<span class="spacer"></span>' +
      (st.policy_hash ? '<span class="small muted" title="当前 exit policy 的 hash（audit key 的一部分）；改 exit 参数后旧 audit 自动失效、需重新审计">exit_policy ' + esc(String(st.policy_hash).slice(0, 8)) + "</span>" : "") +
      '<span class="bt-status small muted" id="a-msg">' + esc(auditMsg) + "</span>" +
      "</div>";
    html += '<div class="bt-stats cols-4" style="margin-top:var(--sp-2)">' +
      tile("已下单", st.orders, "decisions " + esc(st.decisions) + " · HOLD " + esc(st.hold)) +
      tile("已出结果", st.resolved, "tp " + esc(k.tp || 0) + " · sl " + esc(k.sl || 0) + " · no_fill " + esc(k.no_fill || 0)) +
      tile("未定", st.open, "open/pending（等后续行情）") +
      tile("待审计", st.pending, st.pending ? "本地数据够但还没 audit" : "没有可定未审计") +
      "</div>";
    box.innerHTML = html;
  }

  var aRecentOpen = false;      // 最近审计：默认收起为一行摘要（占空间小）；展开看表格
  var aRecentSym = "";
  var aRecentList = [];

  function renderRecentAudits(list) {
    var box = $("a-recent");
    if (!box) return;
    aRecentList = list || [];
    if (!aRecentList.length) {
      box.innerHTML = '<div class="bt-subhead"><h3>最近审计</h3><span class="hint">还没有 audit —— 点「运行 audit（全部）」或上方「Backtest 窗口」的「审计」</span></div>';
      return;
    }
    function reasonCls(r) { return r === "TP" ? "bull" : r === "SL" ? "bear" : "neutral"; }
    function pnlTxt(v) { return v == null ? "—" : (v >= 0 ? "+" : "") + Number(v).toFixed(2) + "R"; }
    var rows = aRecentList.map(function (a) {
      var reason = String(a.exit_reason || "").toUpperCase();
      var pnl = pnlTxt(a.pnl_r);
      var pnlCls = a.pnl_r == null ? "" : (a.pnl_r >= 0 ? "ok" : "bad");
      var dir = String(a.direction || "").toUpperCase();
      return "<tr>" +
        '<td class="num" data-label="Time">' + esc(fmtTime(a.ts)) + "</td>" +
        '<td data-label="结果">' + badge(reason || "—", reasonCls(reason)) + "</td>" +
        '<td class="num ' + pnlCls + '" data-label="P&L R">' + esc(pnl) + "</td>" +
        '<td data-label="策略">' + (a.strategy_id ? esc(a.strategy_id) : '<span class="muted">—</span>') + "</td>" +
        '<td data-label="方向">' + badge(dir || "—", microCls(dir)) + "</td>" +
        '<td class="num" data-label="Bars">' + (a.bars_held == null ? "—" : esc(a.bars_held)) + "</td>" +
        '<td><a class="btn sm" href="/decisions/' + encodeURIComponent(a.decision_key || a.run_id || "") + '">查看</a></td>' +
        "</tr>";
    }).join("");
    // 收起时的摘要：最近 N 条计数 + 最新一条（时间/结果/P&L/策略/方向）+ 查看链接；计数仅统计这批（全部统计看上方覆盖 tiles）
    var counts = { TP: 0, SL: 0, NO_FILL: 0 };
    aRecentList.forEach(function (a) { var r = String(a.exit_reason || "").toUpperCase(); if (counts[r] != null) counts[r] += 1; });
    var lat = aRecentList[0] || {};
    var lr = String(lat.exit_reason || "").toUpperCase();
    var ldir = String(lat.direction || "").toUpperCase();
    var lpnlCls = lat.pnl_r == null ? "" : (lat.pnl_r >= 0 ? "ok" : "bad");
    var summary = "最近 " + aRecentList.length + " 条已定（TP " + counts.TP + " · SL " + counts.SL + " · no_fill " + counts.NO_FILL + "）" +
      ' · 最新 ' + esc(fmtTime(lat.ts)) + " " + badge(lr || "—", reasonCls(lr)) +
      ' <span class="' + lpnlCls + '">' + esc(pnlTxt(lat.pnl_r)) + "</span>" +
      (lat.strategy_id ? " · " + esc(lat.strategy_id) : "") +
      (ldir ? " " + badge(ldir, microCls(ldir)) : "") +
      (lat.bars_held != null ? " · Bars " + esc(lat.bars_held) : "") +
      ' · <a class="btn sm" href="/decisions/' + encodeURIComponent(lat.decision_key || lat.run_id || "") + '">查看</a>';
    box.innerHTML = '<div class="bt-subhead"><h3>最近审计</h3><span class="hint" title="摘要计数只统计下面这批（最近 ' + aRecentList.length +
      ' 条）；全部统计见上方覆盖 tiles；点「查看」进决策详情">' + summary + "</span>" +
      '<span class="spacer"></span><button type="button" class="btn sm" id="a-recent-toggle">' +
      (aRecentOpen ? "收起最近审计" : "展开最近审计") + "</button></div>" +
      '<div id="a-recent-body"' + (aRecentOpen ? "" : ' style="display:none"') + ">" +
      '<div class="bt-tablewrap"><table class="table"><thead><tr><th>Time</th><th>结果</th><th class="num">P&amp;L R</th>' +
      '<th>策略</th><th>方向</th><th class="num">Bars</th><th></th></tr></thead><tbody>' + rows + "</tbody></table></div></div>";
    var rk = $("a-recent-toggle");
    if (rk) rk.onclick = function () { aRecentOpen = !aRecentOpen; renderRecentAudits(aRecentList); };
  }

  function pollAudit() {
    var sym = auditSym();
    if (!sym) return;
    getJSON("/api/audits/status?symbol=" + encodeURIComponent(sym)).then(function (st) {
      renderCoverage(st);
      var running = !!st.running;
      var runBtn = $("a-run"), stopBtn = $("a-stop");
      if (runBtn) runBtn.disabled = running;
      if (stopBtn) stopBtn.disabled = !running;
      var out = $("a-output");
      var txt = (st.output || "").trim();
      if (out) {
        out.style.display = txt ? "block" : "none";
        out.textContent = txt.slice(-4000);
      }
      if (running) {
        auditWasRunning = true;
        syncJobBar({ running: true, kind: "audit", symbol: sym, output: txt });
        var lines = txt.split("\n").filter(function (x) { return x.trim(); });
        setAuditMsg("audit 运行中…" + (lines.length ? " " + lines[lines.length - 1].trim() : ""));
        if (!auditTimer) auditTimer = setInterval(pollAudit, 1500);
      } else {
        if (auditTimer) { clearInterval(auditTimer); auditTimer = null; }
        if (auditWasRunning) {
          auditWasRunning = false;
          syncJobBar({ running: false, kind: "audit", symbol: sym, output: txt, returncode: 0 });
          setAuditMsg(st.pending === 0 ? "audit 完成，已最新" : "audit 完成（仍有 " + st.pending + " 条可定未审计）");
          loadAudit();
        }
      }
    }).catch(function () {});
  }

  function loadAudit() {
    var sym = auditSym();
    if (!sym) return;
    if (sym !== aRecentSym) { aRecentSym = sym; aRecentOpen = false; }
    pollAudit();
    getJSON("/api/audit-history/" + encodeURIComponent(sym) + "?limit=10")
      .then(function (d) { renderRecentAudits(d.audits || []); })
      .catch(function () {});
  }

  function onAuditRun() {
    var sym = auditSym();
    if (!sym) return;
    if (!window.confirm("跑 audit（" + sym + "）？\n\n只读已有 decision + 补齐后续行情；只写确定的结果（tp / sl / no_fill）；不调 LLM。")) return;
    setAuditMsg("启动中…");
    postJSON("/api/audits/run?symbol=" + encodeURIComponent(sym)).then(function (res) {
      if (!res.ok) { setAuditMsg("启动失败：" + (res.body.detail || res.status)); return; }
      if (!res.body.started) {
        setAuditMsg("audit 已最新（无需重跑）");
        pollAudit();
        return;
      }
      auditWasRunning = true;
      if (auditTimer) clearInterval(auditTimer);
      auditTimer = setInterval(pollAudit, 1500);
      pollAudit();
    }).catch(function (e) { setAuditMsg(String(e && e.message || e)); });
  }

  function onAuditStop() {
    if (!window.confirm("停止正在跑的 audit？")) return;
    postJSON("/api/audits/stop").then(function () { pollAudit(); }).catch(function () {});
  }

  /* ══ Evolution ═══════════════════════════════════════════ */
  var jobTimer = null;
  var jobWasRunning = false;
  var patchViewId = null;
  var jSelection = null;
  var jSelectionData = null;
  var patchList = [];
  var jReport = null;
  var applyError = "";
  var applyErrorRun = null;
  var J_MODE = "grid";
  var MIN_FILLS = 15;
  var MIN_FILLS_TEST = 5;
  var jCurrentConfig = null;   // /api/patches 返回的当前生效配置（策略 global + symbol exit）
  var jParamDocs = {};         // 参数中文说明（schema doc）：tooltip 用
  var jAffected = [];          // 当前策略全局参数影响的 symbols
  var candState = { source: "all", showAll: false, open: false, run: null };   // 候选排名：默认收起；展开状态按 run_id 记忆
  var jobBarDismissed = false;

  function patchSym() { return $("j-symbol") ? $("j-symbol").value : ""; }
  function setJobMsg(text) { var el = $("j-status"); if (el) el.textContent = text || ""; }

  function jMode() { return J_MODE === "llm" ? "llm" : "grid"; }
  function minFills() {
    var el = $("j-min-fills");
    var n = el ? parseInt(String(el.value), 10) : NaN;
    if (isFinite(n) && n >= 0) return n;
    if (jSelection && jSelection.min_fills != null) return Number(jSelection.min_fills);
    return MIN_FILLS;
  }
  function minFillsTest() {
    var el = $("j-min-fills-test");
    var n = el ? parseInt(String(el.value), 10) : NaN;
    if (isFinite(n) && n >= 0) return n;
    if (jSelection && jSelection.min_fills_test != null) return Number(jSelection.min_fills_test);
    return MIN_FILLS_TEST;
  }
  function setJMode(mode) {
    J_MODE = mode === "llm" ? "llm" : "grid";
    var g = $("j-mode-grid"), l = $("j-mode-llm");
    if (g) { g.className = "bt-tab" + (J_MODE === "grid" ? " on" : ""); g.setAttribute("aria-selected", J_MODE === "grid" ? "true" : "false"); }
    if (l) { l.className = "bt-tab" + (J_MODE === "llm" ? " on" : ""); l.setAttribute("aria-selected", J_MODE === "llm" ? "true" : "false"); }
    var note = $("j-llm-note");
    if (note) note.style.display = J_MODE === "llm" ? "block" : "none";
    var run = $("j-run");
    if (run) run.textContent = J_MODE === "llm" ? "运行 LLM 提议 + 本地核对" : "运行 evolution";
    updateJobEstimate();
  }

  function summ(s) {
    if (!s) return "—";
    var parts = [];
    if (s.orders != null) parts.push(s.orders + " orders");
    if (s.fills != null) parts.push(s.fills + " fills");
    if (s.closed != null) parts.push(s.closed + " closed");
    if (s.total_r != null) parts.push("total " + (s.total_r >= 0 ? "+" : "") + Number(s.total_r).toFixed(2) + "R");
    if (s.win_rate != null) parts.push("win " + Math.round(Number(s.win_rate) * 100) + "%");
    return parts.join(" · ");
  }
  function rTxt(v) { return v == null ? "—" : (Number(v) >= 0 ? "+" : "") + Number(v).toFixed(2) + "R"; }
  function pctTxt(v) { return v == null ? "—" : Math.round(Number(v) * 100) + "%"; }
  function paramChanges(obj) {
    var docs = jParamDocs || {};
    return Object.keys(obj || {}).filter(function (k) {
      return obj[k] !== undefined && obj[k] !== null && obj[k] !== "";
    }).map(function (k) {
      var doc = docs[k] ? ' title="' + esc(docs[k]) + '"' : "";
      return '<span class="chg"' + doc + '><span class="k">' + esc(k) + "</span> → " + esc(String(obj[k])) + "</span>";
    }).join(" ");
  }
  // 候选参数覆盖：与「当前生效配置」同款紧凑表（参数 / 候选值 / 类别）；未列出 = 保持当前配置
  function paramOverrideTable(ovS, ovE) {
    var docs = jParamDocs || {};
    var keysS = Object.keys(ovS || {}), keysE = Object.keys(ovE || {});
    if (!keysS.length && !keysE.length) return '<span class="muted">无（= 当前配置）</span>';
    function row(k, v, kind) {
      var doc = docs[k] ? ' title="' + esc(docs[k]) + '"' : "";
      return '<tr><td class="k"' + doc + ">" + esc(k) + '</td><td class="v">' + esc(String(v)) +
        '</td><td class="src"><span class="scope-tag">' + (kind === "exit" ? "exit" : "策略") + "</span></td></tr>";
    }
    var rows = keysS.map(function (k) { return row(k, ovS[k], "strategy"); }).join("") +
      keysE.map(function (k) { return row(k, ovE[k], "exit"); }).join("");
    return '<table class="cfg-table"><thead><tr><th>参数</th><th>候选值</th><th>类别</th></tr></thead><tbody>' + rows + "</tbody></table>";
  }
  function sameSummary(a, b) {
    if (!a || !b) return false;
    return ["orders", "fills", "closed", "wins", "total_r"].every(function (k) { return a[k] === b[k]; });
  }
  function sameOverrides(a, b) {
    var ka = Object.keys(a || {}), kb = Object.keys(b || {});
    if (ka.length !== kb.length) return false;
    for (var i = 0; i < ka.length; i++) {
      if (!Object.prototype.hasOwnProperty.call(b || {}, ka[i]) ||
          JSON.stringify(a[ka[i]]) !== JSON.stringify(b[ka[i]])) return false;
    }
    return true;
  }

  function sourceLabel(src) {
    return src === "llm_grid" ? "LLM 网格" : src === "llm_candidate" ? "LLM 候选" : "网格";
  }
  function isLlmReport(p) { return !!p && (p.mode || "grid") === "llm"; }
  function isNoProposal(p) {
    if (!p || !isLlmReport(p) || p.accepted) return false;
    if ((p.candidates || []).length) return false;
    return !p.chosen;
  }
  function reportThresholds(p) {
    var t = (p && p.thresholds) || {};
    var s = (p && p.selection) || {};
    return {
      min_fills: t.min_fills != null ? Number(t.min_fills)
        : (s.min_fills != null ? Number(s.min_fills) : minFills()),
      min_fills_test: t.min_fills_test != null ? Number(t.min_fills_test)
        : (s.min_fills_test != null ? Number(s.min_fills_test) : minFillsTest()),
    };
  }
  function appliedChangeChips(obj) {
    var keys = Object.keys(obj || {});
    if (!keys.length) return '<span class="muted">—（无改动）</span>';
    return keys.map(function (k) {
      var e = obj[k];
      var oldV = "—", newV = e;
      if (e && typeof e === "object") { oldV = e.old; newV = e.new; }
      return '<span class="chg"><span class="k">' + esc(k) + "</span> " +
        esc(String(oldV == null ? "—" : oldV)) + " → " + esc(String(newV == null ? "—" : newV)) + "</span>";
    }).join(" ");
  }
  function proposalGridHtml(g) {
    var keys = Object.keys(g || {});
    if (!keys.length) return '<span class="muted">（未提议网格）</span>';
    return keys.map(function (k) {
      return '<span class="chg"><span class="k">' + esc(k) + "</span> ∈ {" +
        esc((g[k] || []).map(String).join(", ")) + "}</span>";
    }).join(" ");
  }
  function patchStatus(p) {
    if (p.accepted) return p.applied ? "ACCEPTED·已写回" : "ACCEPTED·未写回";
    if (isNoProposal(p)) return "NO PROPOSAL";
    return "REJECTED";
  }
  function statusCls(st) {
    if (st === "ACCEPTED·已写回") return "bull";
    if (st === "ACCEPTED·未写回") return "warn";
    if (st === "NO PROPOSAL") return "neutral";
    return "bear";
  }
  function patchFilesList(p) {
    var chosen = (p && p.chosen) || {};
    var ovS = chosen.strategy || {}, ovE = chosen.exit || {};
    var files = [];
    var sym = (p && p.symbol) || patchSym();
    // A′：strategy + exit 都写同一个 override 文件（overrides/<SYM>.yaml 的 overrides.<domain>）
    var overrideFile = "config/strategies/" + ((p && p.strategy) || "") + "/overrides/" + sym + ".yaml";
    if (Object.keys(ovS).length || Object.keys(ovE).length) files.push(overrideFile);
    if (!files.length) files.push(overrideFile);
    return files;
  }

  function renderPatchReport(p) {
    var box = $("j-report");
    if (!box) return;
    jReport = p || null;
    if (!p) {
      box.innerHTML = '<div class="bt-subhead"><h3>最近一次报告</h3><span class="hint">还没有 patch 报告 —— 选模式后点「运行 evolution」（网格模式需先填网格）</span></div>';
      return;
    }
    var mode = p.mode || "grid";
    var isLlm = mode === "llm";
    var base = p.baseline || {};
    var cands = p.candidates || [];
    var chosen = p.chosen || {};
    var ovS = chosen.strategy || {};
    var ovE = chosen.exit || {};
    var proposal = p.proposal || null;
    var applied = p.applied || null;
    var accepted = !!p.accepted;
    var noProposal = isNoProposal(p);
    var chosenCand = null;
    if (p.chosen) {
      for (var ci = 0; ci < cands.length; ci++) {
        if (sameOverrides(cands[ci].strategy, ovS) && sameOverrides(cands[ci].exit, ovE)) { chosenCand = cands[ci]; break; }
      }
      if (!chosenCand && cands.length) chosenCand = cands[0];
    }
    var chosenTrain = chosenCand ? chosenCand.train : ((noProposal || p.chosen) ? null : base.train);
    var testRes = p.test_result || {};
    var th = reportThresholds(p);
    var minTrain = th.min_fills, minTest = th.min_fills_test;
    var chTrainFills = chosenTrain && chosenTrain.fills != null ? Number(chosenTrain.fills) : 0;
    var testFills = testRes && testRes.fills != null ? Number(testRes.fills) : 0;
    var sameAsBase = sameSummary(chosenTrain, base.train);
    var evaluated = !noProposal && (!!p.chosen || cands.length > 0 || p.test_result != null);
    var chosenSrc = p.chosen_source || (chosenCand && chosenCand.source) || "";
    var gridSrcTxt = p.grid_source === "llm"
      ? (p.include_grid ? "LLM 网格 + 当前网格对照" : "LLM 网格")
      : (isLlm ? (p.include_grid ? "当前网格对照" : "未用网格") : "手填网格");

    var html = '<div class="bt-verdict">' +
      '<span class="verdict ' + (noProposal ? "rej" : (accepted ? "acc" : "rej")) + '">' +
        (noProposal ? "NO PROPOSAL 无有效候选" : (accepted ? "ACCEPTED 采纳" : "REJECTED 未采纳")) + "</span>" +
      (accepted ? (applied ? badge("已写回", "bull") : badge("未写回", "warn")) : "") +
      '<span class="bt-source">' + (isLlm ? "LLM 复盘提议" : "网格搜索（0 LLM）") + "</span>" +
      '<span class="bt-source">来源：' + esc(gridSrcTxt) + "</span>" +
      badge(p.strategy || "—", "gold") +
      (p.symbol ? badge(p.symbol, "neutral") : "") +
      '<span class="mono small">' + esc(p.run_id || "") + "</span>" +
      '<span class="small muted">' + esc(fmtTime(p.created_at)) +
        (p.elapsed_ms != null ? " · " + (Number(p.elapsed_ms) / 1000).toFixed(1) + "s" : "") + "</span>" +
      "</div>";

    var ps = p.selection || {};
    var psTotal = ps.total != null ? ps.total : ps.total_decisions;
    var hasSelMeta = ps.used != null || psTotal != null || ps.train != null || ps.test != null ||
      ps.skipped_stale != null || ps.skipped_window != null || ps.exit_policy_hash;
    if (hasSelMeta) {
      var selBits = [];
      if (ps.used != null || psTotal != null) {
        selBits.push("使用 " + esc(ps.used != null ? ps.used : "—") + " / 总 " + esc(psTotal != null ? psTotal : "—") + " decisions");
      }
      if (Number(ps.skipped_stale || 0) > 0) selBits.push("旧版本跳过 " + esc(ps.skipped_stale));
      if (Number(ps.skipped_window || 0) > 0) selBits.push("窗口不足跳过 " + esc(ps.skipped_window));
      if (ps.train != null || ps.test != null) selBits.push("train " + esc(ps.train) + " / test " + esc(ps.test));
      if (ps.train_closed != null || ps.test_closed != null) {
        selBits.push("已审计已结算 train " + esc(ps.train_closed) + " / test " + esc(ps.test_closed));
      }
      selBits.push("门槛 ≥" + esc(minTrain) + " / ≥" + esc(minTest) + " 笔成交");
      if (ps.exit_policy_hash) {
        selBits.push('<span title="' + esc(ps.exit_policy_hash) + '">exit_policy ' + esc(String(ps.exit_policy_hash).slice(0, 8)) + "</span>");
      }
      html += '<div class="small muted" style="margin-top:6px">选择：' + selBits.join(" · ") + "</div>";
    } else {
      html += '<div class="bt-notices"><div class="notice warn">旧版报告：无选择集/版本元数据（评估时的样本范围可能与当前选择集不同；baseline/chosen 按当时样本计算）</div></div>';
    }
    var cm = p.config_match || null;

    var verdictLine;
    if (noProposal) verdictLine = "LLM 没有给出有效候选（未评估、未改动配置）——看下方「LLM 诊断」与被拒提议。";
    else if (accepted) verdictLine = "候选在样本外（test）也赢过基线 → 采纳。";
    else if (sameAsBase) {
      var hasOv = Object.keys(ovS || {}).length + Object.keys(ovE || {}).length > 0;
      verdictLine = hasOv
        ? "未采纳：train 上最优候选与基线持平（没有超过基线）—— 未发现更好的组合。"
        : "未采纳：train 上最优候选与基线一致 —— 当前配置已是网格内最优，没有更好的组合。";
    }
    else verdictLine = "未采纳：候选在 train 上更好，但样本外（test）没赢过基线 —— 很可能过拟合。";
    html += '<div class="bt-reason">' + esc(verdictLine) + ' <span class="small muted">（' + esc(p.reason || "") + "）</span></div>";

    var baseTrainFills = (base.train || {}).fills, baseTestFills = (base.test || {}).fills;
    if (evaluated && (chTrainFills < minTrain || testFills < minTest)) {
      html += '<div class="bt-notices"><div class="notice warn">! 样本偏少：chosen（排名第 1 的候选）train 成交 ' + esc(chTrainFills) +
        " 笔（基线 " + esc(baseTrainFills == null ? "—" : baseTrainFills) + " 笔；门槛 ≥" + esc(minTrain) + "）· test 成交 " + esc(testFills) +
        " 笔（基线 " + esc(baseTestFills == null ? "—" : baseTestFills) + " 笔；门槛 ≥" + esc(minTest) +
        "）→ 结论参考意义有限；建议攒到 1–2 周（或调整 From/To）再进化</div></div>";
    }
    if (evaluated && (p.fragile || testFills < 5 || chTrainFills < 10)) {
      html += '<div class="bt-notices"><div class="notice warn">! 样本脆弱：chosen train 成交 ' + esc(chTrainFills) +
        " 笔 / test 成交 " + esc(testFills) + " 笔（&lt;5 易翻盘）——结论仅供参考，建议攒样本或调高门槛</div></div>";
    }
    if (cm && cm.ok === false) {
      var diffs = [];
      if (cm.strategy_match === false) diffs.push("策略版本（评估时 " + esc(String(cm.recorded_strategy_version || "—").slice(0, 8)) + " → 当前 " + esc(String(cm.current_strategy_version || "—").slice(0, 8)) + "）");
      if (cm.exit_match === false) diffs.push("exit hash（评估时 " + esc(String(cm.recorded_exit_hash || "—").slice(0, 8)) + " → 当前 " + esc(String(cm.current_exit_hash || "—").slice(0, 8)) + "）");
      html += '<div class="bt-notices"><div class="notice warn">配置已变：当前配置 ≠ 评估时 —— ' + diffs.join("；") +
        " → 不能直接写回（请重新运行进化；旧报告仅作历史参考）</div></div>";
    } else if (cm && cm.ok === true && accepted && !applied) {
      html += '<div class="bt-notices"><div class="notice" style="background:transparent;border-color:var(--border-subtle);color:var(--text-secondary)">当前配置与评估时一致 ✓ 可写回</div></div>';
    }
    if (cm && cm.applied_drift) {
      html += '<div class="bt-notices"><div class="notice warn">已写回后被手动修改：当前配置 ≠ 写回记录（当前策略 ' +
        esc(String(cm.current_strategy_version || "—").slice(0, 8)) + " / exit " + esc(String(cm.current_exit_hash || "—").slice(0, 8)) +
        "）→ 该报告仅作参考；刷新数据后再进化</div></div>";
    }

    // KPI strip：一眼看结论（基线 → chosen；test 是验收口径）
    if (evaluated && !noProposal) {
      var thMargin = th.margin != null ? th.margin : ((p.thresholds || {}).margin != null ? (p.thresholds || {}).margin : 1.0);
      var testDelta = (testRes.total_r != null && base.test && base.test.total_r != null)
        ? (Number(testRes.total_r) - Number(base.test.total_r)) : null;
      var trainDelta = (chosenTrain && chosenTrain.total_r != null && base.train && base.train.total_r != null)
        ? (Number(chosenTrain.total_r) - Number(base.train.total_r)) : null;
      var wlTxt = function (s) {
        if (!s || s.closed == null) return "—";
        return (s.wins == null ? "?" : s.wins) + "胜 / " + (s.closed - (s.wins || 0)) + "负";
      };
      html += '<div class="bt-kpis">' +
        '<div class="bt-kpi"><div class="k">test total R（基线 → chosen）</div><div class="v ' + (testDelta != null ? (testDelta > 0 ? "text-ok" : "text-bad") : "") + '">' +
          rTxt(base.test && base.test.total_r) + " → " + rTxt(testRes.total_r) + '</div><div class="s">Δ ' +
          (testDelta == null ? "—" : ((testDelta >= 0 ? "+" : "") + testDelta.toFixed(2) + "R")) + "（采纳需 &gt; 基线 + margin " + esc(thMargin) + "）</div></div>" +
        '<div class="bt-kpi"><div class="k">test 成交 / 胜-负</div><div class="v">' + esc(testFills) + " 笔 · " + esc(wlTxt(testRes)) +
          '</div><div class="s">门槛 ≥' + esc(minTest) + " 笔</div></div>" +
        '<div class="bt-kpi"><div class="k">train total R（基线 → chosen）</div><div class="v">' + rTxt(base.train && base.train.total_r) + " → " + rTxt(chosenTrain && chosenTrain.total_r) +
          '</div><div class="s">Δ ' + (trainDelta == null ? "—" : ((trainDelta >= 0 ? "+" : "") + trainDelta.toFixed(2) + "R")) + " · 成交 " + esc(chTrainFills) + " 笔</div></div>" +
        '<div class="bt-kpi"><div class="k">候选数 / 样本</div><div class="v">' + esc(cands.length) + " 个" +
          (p.fragile ? ' <span class="badge warn">样本脆弱</span>' : "") +
          '</div><div class="s">chosen 来源 ' + esc(sourceLabel(chosenSrc || "grid")) + " · 门槛 ≥" + esc(minTrain) + " / ≥" + esc(minTest) + "</div></div>" +
        "</div>";
    }

    if (p.chosen_eval || p.gates) {
      var ce = p.chosen_eval || {};
      var cacc = ce.accepted || {};
      var ctest = (ce.split || {}).test || {};
      var cfolds = (p.folds || ce.folds || []).map(function (f) { return rTxt(f.total_r); }).join(" / ");
      var g = p.gates || {};
      var gchecks = g.checks || {};
      var gfails = Object.keys(gchecks).filter(function (k) { return !gchecks[k]; });
      var gt = p.gate_thresholds || {};
      html += '<div class="bt-notices"><div class="notice ' + (g.accepted ? "" : "warn") + '">' +
        "v2 口径（成本后 · 单仓位 accepted）：accepted net " + rTxt(cacc.total_r) + "R · test accepted " + rTxt(ctest.total_r) +
        "R · folds " + (cfolds || "—") + " · 跳过重叠 " + esc(ce.skipped_overlap == null ? "—" : ce.skipped_overlap) + " 单 · breakeven fee/边 " +
        esc(cacc.breakeven_fee == null ? "—" : (Number(cacc.breakeven_fee) * 100).toFixed(3) + "%") +
        (g.accepted ? " · 门禁全部通过" : " · 门禁未过：" + esc(gfails.join(", ") || "—")) +
        "（要求 accepted 总 net&gt;0、train net&gt;0、test &gt; 基线+" + esc(gt.margin == null ? "1" : gt.margin) + "R、fills 总≥" + esc(gt.min_fills_total == null ? "15" : gt.min_fills_total) + "/test≥" + esc(gt.min_fills_test == null ? "5" : gt.min_fills_test) + "、breakeven fee≥" + esc(gt.min_breakeven_fee == null ? "0.0008" : gt.min_breakeven_fee) + "/边）" +
        "</div></div>";
      if (p.fragile_reasons && p.fragile_reasons.length) {
        html += '<div class="bt-notices"><div class="notice warn">fragile：' + esc(p.fragile_reasons.join("；")) + "</div></div>";
      }
    }

    if (isLlm && proposal) {
      html += '<div class="bt-subhead"><h3>LLM 诊断</h3><span class="hint">LLM 只看 train + 当前配置（不给 test）；1 次文本 LLM，不重读 read</span></div>';
      // 诊断/网格说明 = 自然语言长文：独立卡片 + UI 字体 + 1.75 行距（不再塞进 .bt-meta .kv 的等宽粗体行里）
      html += '<div class="diag-card">';
      if (proposal.diagnosis) {
        html += '<div class="diag-block"><div class="diag-k">诊断（为什么这么提议）</div><div class="diag-v">' + esc(proposal.diagnosis) + "</div></div>";
      }
      if (proposal.grid_notes) {
        html += '<div class="diag-block"><div class="diag-k">网格说明（每个维度想验证什么）</div><div class="diag-v">' + esc(proposal.grid_notes) + "</div></div>";
      }
      html += "</div>";
      var metas = [];
      if (proposal.model) metas.push("model " + esc(proposal.model));
      if (proposal.params) metas.push("params " + esc(JSON.stringify(proposal.params)));
      if (proposal.prompt_hash) {
        metas.push("prompt_hash " + esc(proposal.prompt_hash));
      }
      if (proposal.advice_ref) metas.push("advice_ref " + esc(proposal.advice_ref));
      if (metas.length) html += '<div class="small muted" style="margin-top:6px">' + metas.join(" · ") + "</div>";

      html += '<div class="bt-subhead"><h3>提议网格</h3><span class="hint">LLM 建议的搜索范围（策略 / exit）；「带入网格编辑器」= 复制到上方编辑器并切网格 tab（不自动运行、不改配置）</span>' +
        '<span class="spacer"></span><button class="btn sm" id="j-copy-grid" title="把这份 LLM 网格复制到上方网格编辑器，并切到「网格搜索」tab；只填编辑器、不自动运行、不改配置">带入网格编辑器</button></div>';
      html += '<div class="bt-meta">' +
        '<div class="bt-changes"><span>策略网格：</span>' + proposalGridHtml(proposal.grid) + "</div>" +
        '<div class="bt-changes"><span>Exit 网格：</span>' + proposalGridHtml(proposal.exit_grid) + "</div>" +
        "</div>";

      var rejected = proposal.rejected || [];
      if (rejected.length) {
        html += '<div class="bt-notices">' + rejected.map(function (r) {
          var kind = r && r.kind ? r.kind : "";
          return '<div class="notice warn">! 被拒提议' + (kind ? "（" + esc(kind) + "）" : "") + "：" + esc((r && r.detail) || "") + "</div>";
        }).join("") + "</div>";
      }
    }

    html += '<div class="bt-subhead"><h3>候选参数覆盖</h3><span class="hint">chosen 的覆盖值；未列出的保持当前（apply 跳过已是当前值的键）</span></div>' +
      '<div class="bt-tablewrap">' + paramOverrideTable(ovS, ovE) + "</div>";

    html += '<div class="bt-subhead"><h3>基线 vs 候选</h3><span class="hint">train 70% 选优 · test 30% 验收（时间序）</span></div>';
    function cell(s, key, fmt, cls) {
      var v = s ? s[key] : null;
      if (v == null) return '<td class="num">—</td>';
      return '<td class="num' + (cls ? " " + cls(v) : "") + '">' + fmt(v) + "</td>";
    }
    function cmpRow(label, key, fmt, cls) {
      return "<tr><td>" + esc(label) + "</td>" + cell(base.train, key, fmt, cls) + cell(base.test, key, fmt, cls) +
        cell(chosenTrain, key, fmt, cls) + cell(testRes, key, fmt, cls) + "</tr>";
    }
    function wlCell(s) {
      if (!s || s.closed == null) return '<td class="num">—</td>';
      return '<td class="num">' + esc((s.wins == null ? "?" : s.wins) + "–" + (s.closed - (s.wins || 0))) + "</td>";
    }
    var wlRow = "<tr><td>胜-负</td>" + wlCell(base.train) + wlCell(base.test) + wlCell(chosenTrain) + wlCell(testRes) + "</tr>";
    html += '<div class="bt-tablewrap"><table class="table"><thead><tr><th>指标</th>' +
      '<th class="num">基线 train</th><th class="num">基线 test</th><th class="num">chosen train</th><th class="num">chosen test</th></tr></thead><tbody>' +
      cmpRow("Orders", "orders", function (v) { return esc(v); }) +
      cmpRow("成交 fills", "fills", function (v) { return esc(v); }) +
      wlRow +
      cmpRow("胜率", "win_rate", pctTxt) +
      cmpRow("Avg R", "avg_r", rTxt) +
      cmpRow("Total R", "total_r", rTxt, function (v) { return v >= 0 ? "ok" : "bad"; }) +
      "</tbody></table></div>";

    if (noProposal) {
      html += '<div class="bt-notices"><div class="notice warn">未评估、未改动配置。可补样本 / 扩大范围 / 改用网格模式。</div></div>';
    } else if (accepted && applied) {
      var ap = applied || {};
      var apParts = [];
      if (Object.keys(ap.strategy || {}).length) apParts.push("策略 " + appliedChangeChips(ap.strategy));
      if (Object.keys(ap.exit || {}).length) apParts.push("exit " + appliedChangeChips(ap.exit));
      if (!apParts.length && ap.overrides) apParts.push("改动 " + paramChanges(ap.overrides));
      var apHtml = "→ 已写回配置：";
      if (apParts.length) apHtml += apParts.join(" · ") + " · ";
      if (ap.files && ap.files.length) {
        apHtml += "文件 " + ap.files.map(function (f) { return '<span class="mono">' + esc(f) + "</span>"; }).join("、") + " · ";
      }
      if (ap.new_strategy_version) apHtml += '新策略版本 <span class="mono">' + esc(ap.new_strategy_version) + "</span> · ";
      if (ap.new_exit_policy_hash) {
        apHtml += '新 exit hash <span class="mono">' + esc(ap.new_exit_policy_hash) + "</span> · ";
      }
      if (ap.scope) {
        var scBits = [];
        if (ap.scope.strategy) scBits.push("策略 " + ap.scope.strategy);
        if (ap.scope.exit) scBits.push("exit " + ap.scope.exit);
        if (scBits.length) apHtml += "作用域 " + esc(scBits.join(" · ")) + " · ";
      }
      if (ap.affected_symbols && ap.affected_symbols.length) {
        apHtml += "影响 symbol " + esc(ap.affected_symbols.join("、")) + " · ";
      }
      var skS = (ap.skipped && ap.skipped.strategy) || [], skE = (ap.skipped && ap.skipped.exit) || [];
      if (skS.length || skE.length) {
        apHtml += "跳过（已等于当前生效值）" + esc(skS.concat(skE).join("、")) + " · ";
      }
      var ns = ap.next_steps || [];
      var nextTxt = "";
      if (ns.length) {
        nextTxt = "下一步：" + ns.map(function (st) {
          return '<b>' + esc(st.symbol || "") + "</b> " + esc(st.label || st.action || "");
        }).join("；") + "。完成后再等新数据/新样本验证（别在同一小样本上立刻反复进化）。";
      } else {
        nextTxt = "下一步：全量 计算（0 LLM）→ 审计 → 再进化（Backtest 窗口勾「全量」）。";
      }
      html += '<div class="bt-notices"><div class="notice ok">' + apHtml + nextTxt + "</div></div>";
    } else if (accepted) {
      var canApply = !(cm && cm.ok === false);
      html += '<div class="bt-notices"><div class="notice ok">→ 建议采纳（未写回配置）：读报告后点「应用采纳（写回配置）」或手动改 config；' +
        "写回会改 config/strategies/" + esc(p.strategy || "") + "/overrides/" + esc(p.symbol || patchSym() || "<SYM>") +
        ".yaml 的 overrides.strategy / overrides.exit_policy（仅该 strategy × symbol；global 默认不改）；其它 symbol 不受影响；写回后按报告里「下一步」刷新（策略变 → 本 symbol 计算+审计；只 exit 变 → 只审计）。</div></div>";
      if (canApply) {
        html += '<div class="row wrap" style="margin-top:8px;gap:8px"><button class="btn primary" id="j-apply-btn">应用采纳（写回配置）</button>' +
          '<span class="small muted">写回会改配置；写回后需刷新（计算 + 审计）</span></div>';
      } else {
        html += '<div class="bt-notices"><div class="notice warn">配置已变：当前配置 ≠ 评估时 → 「应用采纳」已停用；请重新运行进化后再写回。</div></div>';
      }
    } else {
      html += '<div class="bt-notices"><div class="notice warn">未改动任何配置。想再试：放宽网格 / 换策略 / 扩大 From–To 范围（样本足够时再进化）。' +
        (isLlm ? "（可再跑一次 LLM 提议：下一次证据会带上次结果。）" : "") + "</div></div>";
    }

    if (applyError && (applyErrorRun == null || applyErrorRun === p.run_id)) {
      html += '<div class="bt-notices"><div class="notice bad">✗ 写回失败：' + esc(applyError) + "</div></div>";
    }

    if (cands.length) {
      var srcs = {};
      cands.forEach(function (c) { var sk = c.source || "grid"; srcs[sk] = (srcs[sk] || 0) + 1; });
      var srcKeys = Object.keys(srcs);
      if (candState.source !== "all" && !srcs[candState.source]) candState.source = "all";
      var filtered = cands.filter(function (c) { return candState.source === "all" || (c.source || "grid") === candState.source; });
      var show = candState.showAll ? filtered : filtered.slice(0, 10);
      var hasChosenObj = !!(p.chosen && (Object.keys(ovS).length || Object.keys(ovE).length || chosenCand));
      var candOpen = !!(candState.open && candState.run === p.run_id);
      html += '<div class="bt-subhead"><h3>候选排名</h3><span class="hint">按 train fitness 倒序；chosen 高亮；test 只评 chosen；候选只在内存评估、不落盘</span>' +
        '<span class="spacer"></span><button type="button" class="btn sm" id="cand-rank-toggle">' +
        (candOpen ? "收起候选排名" : "展开候选排名") + "</button></div>" +
        '<div id="cand-rank-body"' + (candOpen ? "" : ' style="display:none"') + ">";
      if (srcKeys.length > 1 || candState.source !== "all") {
        html += '<div class="cand-bar"><span class="small muted">来源</span><div class="chips">' +
          '<button type="button" class="cand-chip' + (candState.source === "all" ? " on" : "") + '" data-cand-src="all">全部 ' + cands.length + "</button>" +
          srcKeys.map(function (sk) {
            return '<button type="button" class="cand-chip' + (candState.source === sk ? " on" : "") + '" data-cand-src="' + esc(sk) + '">' +
              esc(sourceLabel(sk)) + " " + srcs[sk] + "</button>";
          }).join("") + "</div>" +
          (filtered.length > 10 ? '<button type="button" class="btn sm" id="cand-toggle">' + (candState.showAll ? "收起（只看前 10）" : "显示全部 " + filtered.length + " 个") + "</button>" : "") +
          "</div>";
      }
      html += '<div class="bt-tablewrap"><table class="table"><thead><tr><th class="num">#</th><th>来源</th><th>参数覆盖</th>' +
        '<th>train</th><th>test（仅 chosen）</th><th class="num">fitness</th></tr></thead><tbody>' +
        show.map(function (c) {
          var rank = cands.indexOf(c) + 1;
          var isChosen = hasChosenObj && (chosenCand ? (c === chosenCand || (sameOverrides(c.strategy, ovS) &&
            sameOverrides(c.exit, ovE))) : rank === 1);
          var params = paramChanges(c.strategy) + (paramChanges(c.strategy) && paramChanges(c.exit) ? " " : "") + paramChanges(c.exit);
          params = params ? '<div class="chg-list">' + params + "</div>" : '<span class="muted">—（= 当前配置）</span>';
          var testCell = isChosen
            ? '<td class="small">' + esc(summ(testRes)) + "</td>"
            : '<td class="small muted" title="test 只评 chosen（最近 30% 样本外）">—</td>';
          return "<tr" + (isChosen ? ' class="patch-active"' : "") + ">" +
            '<td class="num">' + rank + (isChosen ? ' <span class="badge gold">chosen</span>' : "") + "</td>" +
            '<td><span class="bt-source">' + esc(sourceLabel(c.source || "grid")) + "</span></td>" +
            "<td>" + params + "</td>" +
            '<td class="small">' + esc(summ(c.train)) + "</td>" +
            testCell +
            '<td class="num">' + (c.fitness == null
              ? '<span class="muted" title="train 成交不足门槛 → 不可选">样本不足</span>'
              : Number(c.fitness).toFixed(2)) + "</td></tr>";
        }).join("") + "</tbody></table></div>";
      html += "</div>";   // #cand-rank-body
    }

    if (chosenSrc && !noProposal) {
      html += '<div class="small muted" style="margin-top:var(--sp-2)">chosen 来源：' +
        esc(sourceLabel(chosenSrc)) + "</div>";
    }
    box.innerHTML = html;

    Array.prototype.forEach.call((box.querySelectorAll ? box.querySelectorAll("[data-cand-src]") : []), function (b) {
      b.onclick = function () {
        candState.source = b.getAttribute("data-cand-src") || "all";
        candState.showAll = false;
        renderPatchReport(p);
      };
    });
    var ctog = $("cand-toggle");
    if (ctog) ctog.onclick = function () { candState.showAll = !candState.showAll; renderPatchReport(p); };
    var crk = $("cand-rank-toggle");
    if (crk) crk.onclick = function () {
      candState.open = !(candState.open && candState.run === p.run_id);
      candState.run = p.run_id;
      renderPatchReport(p);
    };
    var cp = $("j-copy-grid");
    if (cp) cp.onclick = onCopyLlmGrid;
    var ab = $("j-apply-btn");
    if (ab) ab.onclick = onApplyPatch;
  }

  // patch 历史 Reason：显示中文短结论（原始 reason 放 title；不再 slice 硬截断，也不让英文长句占满列）
  function reasonZh(p) {
    if (!p) return "";
    var raw = String(p.reason || "").replace(/^(accepted|rejected):\s*/, "");
    if (isNoProposal(p)) return "无有效候选（未评估、未改动配置）";
    if (p.accepted) return "样本外（test）赢过基线 → 可采纳";
    var baseTrain = (p.baseline || {}).train || {};
    var cands = p.candidates || [];
    var ct = null;
    if (p.chosen && cands.length) {
      var ovS = (p.chosen || {}).strategy || {}, ovE = (p.chosen || {}).exit || {};
      for (var i = 0; i < cands.length; i++) {
        if (sameOverrides(cands[i].strategy, ovS) && sameOverrides(cands[i].exit, ovE)) { ct = cands[i].train || null; break; }
      }
      if (!ct && cands[0]) ct = cands[0].train || null;
    }
    if (ct && Object.keys(baseTrain).length) {
      if (sameSummary(ct, baseTrain)) return "train 最优与基线持平/一致（当前配置已是网格内最优）";
      return "train 更好但 test 未赢基线 → 可能过拟合";
    }
    if (/overfit/i.test(raw)) return "未采纳：test 未赢基线（可能过拟合）";
    if (/does not beat|rejected/i.test(raw)) return "未采纳：样本外未赢基线";
    return raw || "—";
  }

  function renderPatchHistory(list, activeRunId) {
    var box = $("j-history");
    if (!box) return;
    patchList = list || [];
    if (!patchList.length) { box.innerHTML = ""; return; }
    list = patchList;
    var acc = list.filter(function (p) { return p.accepted; }).length;
    var appliedN = list.filter(function (p) { return p.accepted && p.applied; }).length;
    var rows = list.map(function (p) {
      var rawFull = String(p.reason || "");
      var raw = rawFull.replace(/^(accepted|rejected):\s*/, "");
      var st = patchStatus(p);
      var active = p.run_id === activeRunId;
      var src = (isLlmReport(p) ? "LLM" : "网格") + " · " + (p.strategy || "—");
      return '<tr' + (active ? ' class="patch-active"' : "") + ">" +
        '<td class="num nowrap" data-label="Time">' + esc(fmtTime(p.created_at)) + "</td>" +
        '<td class="nowrap" data-label="来源/策略"><span class="bt-source">' + (isLlmReport(p) ? "LLM" : "网格") + "</span> <span class=\"mono small\">" + esc(p.strategy || "—") + "</span></td>" +
        '<td class="nowrap" data-label="Verdict">' + badge(st, statusCls(st)) + "</td>" +
        '<td class="reason" data-label="Reason" title="' + esc(rawFull || "—") + '">' + esc(reasonZh(p)) + "</td>" +
        '<td class="nowrap"><button class="btn sm" data-patch="' + esc(p.run_id || "") + '"' +
          (active ? ' title="当前显示的报告（点击回到上方报告）" style="opacity:.72"' : ' title="切换到这份报告（显示在上方）"') + ">" +
          (active ? "当前" : "查看") + "</button></td></tr>";
    }).join("");
    box.innerHTML = '<div class="bt-subhead"><h3>patch 历史</h3><span class="hint">' +
      list.length + " 条 · accepted " + acc + " · 已写回 " + appliedN +
      " · 点「查看」切换；Reason 悬停看原始英文</span></div>" +
      '<div class="bt-tablewrap"><table class="table patch-hist"><thead><tr><th>Time</th><th>来源 / 策略</th><th>Status</th>' +
      "<th>Reason</th><th></th></tr></thead><tbody>" + rows + "</tbody></table></div>";
    Array.prototype.forEach.call(box.querySelectorAll("button[data-patch]"), function (b) {
      b.onclick = function () {
        var id = b.getAttribute("data-patch");
        var pick = null;
        list.forEach(function (p) { if (p.run_id === id) pick = p; });
        if (!pick) return;
        patchViewId = id;
        applyError = ""; applyErrorRun = null;
        candState.open = false; candState.run = null;
        renderPatchReport(pick);
        renderPatchHistory(list, id);
        // 报告在上方：点「查看/当前」都滚到报告（单份报告时也有可见反馈）
        var rbox = $("j-report");
        if (rbox && rbox.scrollIntoView) {
          try { rbox.scrollIntoView({ behavior: "smooth", block: "start" }); } catch (e) { rbox.scrollIntoView(); }
        }
      };
    });
  }

  function onCopyLlmGrid() {
    var pr = (jReport && jReport.proposal) || {};
    renderGridEditor("j-grid-rows", pr.grid || {});
    renderGridEditor("j-exit-rows", pr.exit_grid || {});
    setJMode("grid");
    updateJobEstimate();
    setJobMsg("已把 LLM 网格带入网格编辑器（网格模式）");
  }

  function onApplyPatch() {
    var p = jReport;
    if (!p || !p.run_id) return;
    if (p.config_match && p.config_match.ok === false) {
      setJobMsg("配置已变：当前配置 ≠ 评估时 → 请重新运行进化后再写回");
      return;
    }
    var chosen = p.chosen || {};
    var ovS = chosen.strategy || {};
    var ovE = chosen.exit || {};
    var files = patchFilesList(p);
    var cc = jCurrentConfig || {};
    var aff = cc.affected_symbols || jAffected || [];
    var ovBits = [];
    Object.keys(ovS).forEach(function (k) { ovBits.push("策略 " + k + " → " + ovS[k]); });
    Object.keys(ovE).forEach(function (k) { ovBits.push("exit " + k + " → " + ovE[k]); });
    var skipBits = [];
    if (cc.params) Object.keys(ovS).forEach(function (k) {
      if (cc.params[k] != null && String(cc.params[k]) === String(ovS[k])) skipBits.push("策略 " + k + "（已是 " + ovS[k] + "）");
    });
    var exEff = (cc.exit || {}).effective || {};
    Object.keys(ovE).forEach(function (k) {
      if (exEff[k] != null && String(exEff[k]) === String(ovE[k])) skipBits.push("exit " + k + "（已是 " + ovE[k] + "）");
    });
    var lines = [
      "应用采纳（写回配置）？", "",
      "run " + (p.run_id || "") + " · " + (p.strategy || "—") + (p.symbol ? " / " + p.symbol : ""),
      "选定覆盖：" + (ovBits.length ? ovBits.join(" · ") : "（无覆盖）"),
      "作用域：策略参数 = 仅 " + (p.symbol || patchSym()) + " 的 symbol 覆盖（global 默认不改；其它 symbol 不受影响）" +
        "；exit = 仅 " + (p.symbol || patchSym()) + "（独立覆盖）",
      "将写回文件：",
    ];
    files.forEach(function (f) { lines.push("  · " + f); });
    if (skipBits.length) lines.push("将跳过（已等于当前生效值）：" + skipBits.join("、"));
    if (p.fragile) lines.push("⚠ 样本脆弱（train/test 成交偏少）——写回后建议多观察，可回滚配置。");
    lines.push("", "写回后：只影响本 symbol（策略变 → 本 symbol 计算+审计；只 exit 变 → 只审计）；其它 symbol 不变。", "写回会改该 symbol 的覆盖文件；建议先核对上述内容。继续？");
    if (!window.confirm(lines.join("\n"))) return;
    setJobMsg("写回中…");
    var sym = p.symbol || patchSym();
    postJSON("/api/patches/" + encodeURIComponent(sym) + "/" + encodeURIComponent(p.run_id) + "/apply")
      .then(function (res) {
        if (res.ok && res.body && res.body.ok) {
          p.applied = res.body.applied || p.applied;
          applyError = ""; applyErrorRun = null;
          renderPatchReport(p);
          renderPatchHistory(patchList, p.run_id);
          var msg = "已写回配置";
          if (p.applied && p.applied.files && p.applied.files.length) msg += "（" + p.applied.files.join("、") + "）";
          msg += "；下一步见报告（刷新已有范围/全量 → 审计）";
          setJobMsg(msg);
        } else {
          var detail = (res.body && res.body.detail) || ("HTTP " + res.status);
          applyError = detail; applyErrorRun = p.run_id;
          renderPatchReport(p);
          setJobMsg("写回失败：" + detail);
        }
      }).catch(function (e) {
        var detail = String(e && e.message || e);
        applyError = detail; applyErrorRun = p.run_id;
        renderPatchReport(p);
        setJobMsg("写回失败：" + detail);
      });
  }

  // 把 Backtest 窗口的 From/To 填为「已有 decisions 范围」（只刷新已有；read 复用，0 LLM）
  function fillBExisting(r, statusText, sym) {
    if (!r || !r.from || !r.to) return;
    if (sym && $("b-symbol")) $("b-symbol").value = sym;
    var all = $("b-all");
    if (all) all.checked = false;
    ["b-days", "b-from", "b-to"].forEach(function (id) { var el = $(id); if (el) el.disabled = false; });
    if ($("b-from")) $("b-from").value = r.from;
    if ($("b-to")) $("b-to").value = r.to;
    var sec = $("backtest-sec");
    if (sec && sec.scrollIntoView) {
      try { sec.scrollIntoView({ behavior: "smooth", block: "start" }); } catch (e) { sec.scrollIntoView(); }
    }
    setBStatus(statusText || "已填入已有范围（read 复用，0 LLM）→ 预检后点「计算」/「审计」");
    onBPlan();
  }

  function onJRefresh() {
    // 优先「刷新已有范围」：只重算已有 decisions（read 复用，0 LLM）；避免全量把从未读过的 ts 也跑一遍（花 LLM）
    var er = (jSelectionData && jSelectionData.selection && jSelectionData.selection.existing_range) || null;
    if (er && er.count && er.from && er.to) {
      fillBExisting(er, "已填入已有范围（" + er.count + " 个 decisions，read 复用 0 LLM）→ 点「计算」→「审计」→ 回 Evolution", patchSym());
      return;
    }
    var all = $("b-all");
    if (all) {
      all.checked = true;
      ["b-days", "b-from", "b-to"].forEach(function (id) { var el = $(id); if (el) el.disabled = true; });
    }
    if (patchSym() && $("b-symbol")) $("b-symbol").value = patchSym();
    var sec = $("backtest-sec");
    if (sec && sec.scrollIntoView) {
      try { sec.scrollIntoView({ behavior: "smooth", block: "start" }); } catch (e) { sec.scrollIntoView(); }
    }
    setBStatus("已切到全量（可能含未读 ts → 看预检的 read 新建次数）→ 点「计算（read + decision）」→「审计」→ 再回 Evolution");
    onBPlan();
  }

  function selectionRangeTxt(r) {
    r = r || {};
    if (r.all || (!r.from && !r.to)) return "全部（到最新）";
    return (r.from ? esc(r.from) : "最早") + " → " + (r.to ? esc(r.to) : "最新");
  }

  function updateJobEstimate() {
    var box = $("j-estimate");
    var jr = $("j-run");
    var grid = {}, exitGrid = {}, gridErr = null;
    try {
      grid = gridFromEditor("j-grid-rows");
      exitGrid = gridFromEditor("j-exit-rows");
    } catch (e) {
      gridErr = e && e.message || String(e);
    }
    var hasGrid = Object.keys(grid).length > 0, hasExit = Object.keys(exitGrid).length > 0;
    var hasAny = hasGrid || hasExit;
    var sg = Object.keys(grid).reduce(function (n, k) { return n * Math.max(1, (grid[k] || []).length); }, 1);
    var eg = Object.keys(exitGrid).reduce(function (n, k) { return n * Math.max(1, (exitGrid[k] || []).length); }, 1);
    var cands = sg * eg;
    var mode = jMode();
    var includeGrid = !!($("j-include-grid") && $("j-include-grid").checked);
    var blockedMsg = null;
    if (gridErr && (mode === "grid" || includeGrid)) blockedMsg = "网格：" + gridErr;
    else if (mode === "grid" && !hasAny) blockedMsg = "网格为空";
    else if (mode === "llm" && includeGrid && !hasAny) blockedMsg = "网格为空";
    if (jr && !jobWasRunning) jr.disabled = !!blockedMsg;
    if (!box) return;
    if (gridErr && (mode === "grid" || includeGrid)) {
      box.innerHTML = '<span style="color:var(--warn)">网格：' + esc(gridErr) + "</span>";
      return;
    }
    if (mode === "llm") {
      var llmParts = ["1 次文本 LLM（不重读 read）", "LLM 网格 ≤60 + 候选 ≤5"];
      if (includeGrid) {
        llmParts.push(hasAny ? "同时对照当前网格 " + cands + " 个" : "已勾选对照但网格为空 → 请填写网格，或取消勾选");
      } else {
        llmParts.push("手填网格不参与（可勾选对照）");
      }
      llmParts.push("评估秒级");
      box.innerHTML = llmParts.join(" · ");
      return;
    }
    if (!hasAny) {
      box.innerHTML = '<span style="color:var(--warn)">未填网格：网格模式至少填一个策略参数或 Exit 参数（<b>不再有默认网格</b>）；或改用 LLM 复盘提议。</span>';
      return;
    }
    var s = jSelection || {};
    var parts = ["候选 <b>" + cands + "</b> 个" + (eg > 1 ? "（策略 " + sg + " × exit " + eg + "）" : "")];
    if (s.decisions) {
      var trainN = s.split ? s.split.train : s.decisions;
      var testN = s.split ? s.split.test : 0;
      parts.push("train 评估 ≈ " + cands + " × " + trainN + " 个 decision · test 只评 chosen（" + testN + " 个）");
      parts.push("≈ " + (cands * trainN) + " 次模拟（秒级）· 不重调 LLM（复用已有 read）");
    }
    box.innerHTML = parts.join(" · ");
  }

  function renderSelection(d) {
    if (d && d.selection) jSelectionData = d;
    var box = $("j-selection");
    if (!box) return;
    var s = (jSelectionData && jSelectionData.selection) || {};
    jSelection = s;
    var sp = s.split || {}, r = s.range || {};
    var total = s.total_decisions != null ? s.total_decisions : s.decisions;
    var rangeN = s.range_decisions != null ? s.range_decisions : s.decisions;
    var skippedStale = Number(s.skipped_stale || 0);
    var skippedWindow = Number(s.skipped_window || 0);
    var ordersUnresolved = Number(s.orders_unresolved || 0);
    var mf = minFills(), mft = minFillsTest();
    var chips = "";
    if (skippedStale > 0) {
      chips += ' <span class="bt-source" title="旧版本 decision 未参与（按当前策略/read 版本过滤）">旧版本跳过 ' + esc(skippedStale) + "</span>";
    }
    if (skippedWindow > 0) {
      chips += ' <span class="bt-source" title="raw / read / feature 窗口不足或缺失">窗口不足跳过 ' + esc(skippedWindow) + "</span>";
    }
    var rangeExtra = (rangeN != null && s.decisions != null && Number(rangeN) !== Number(s.decisions))
      ? "（范围内共 " + esc(rangeN) + " 条）" : "";
    var exr = s.existing_range || {};
    var html = '<div class="kv"><span>该根已有</span><b>' + esc(total) + " decisions" +
      (exr.count ? "（" + esc(fmtTime(exr.from)) + " → " + esc(fmtTime(exr.to)) + "，" + esc(exr.count) + " 个）" : "") + "</b></div>" +
      '<div class="kv"><span>本次范围</span><b>' + selectionRangeTxt(r) + " → " + esc(s.decisions) + " usable decisions · " +
      esc(s.orders) + " orders · " + esc(s.audits) + " 已审计（" + esc(s.closed) + " 已结算）" + rangeExtra + chips + "</b></div>" +
      '<div class="kv"><span>切分 / 门槛</span><b>train ' + esc(sp.train) + " / test " + esc(sp.test) +
      "（时间序 70/30）· 已审计已结算 train " + esc(sp.train_closed) + " / test " + esc(sp.test_closed) +
      " · 门槛 ≥" + esc(mf) + " / ≥" + esc(mft) + " 笔成交" +
      (s.exit_policy_hash
        ? ' · <span title="' + esc(s.exit_policy_hash) + '">exit_policy ' + esc(String(s.exit_policy_hash).slice(0, 8)) + "</span>"
        : "") +
      "</b></div>";
    if (ordersUnresolved > 0) {
      html += '<div class="small muted" style="margin-top:4px">· ' + esc(ordersUnresolved) +
        " 个 usable order 尚无当前 exit 的 audit → 评估时会按当前 exit 重模拟</div>";
    }
    var warns = [];
    var hasExisting = !!(exr.count && exr.from && exr.to);
    var refreshLabel = hasExisting ? "刷新已有（" + exr.count + " 个，0 LLM）" : "去全量刷新";
    var refreshBtn = '<button class="btn sm" id="j-refresh-btn" style="margin-left:6px" title="' +
      (hasExisting ? "只重算已有 decisions（read 复用，0 LLM）；不会跑从未读过的 ts" : "全量刷新：可能含未读 ts → 看预检的 read 新建次数") +
      '">' + esc(refreshLabel) + "</button>";
    if (skippedStale > 0) {
      warns.push('<div class="notice warn">! 旧版本 decision ' + esc(skippedStale) +
        " 条未参与（按当前版本过滤）→ " + (hasExisting
          ? "刷新已有范围（只重算已有 decisions；read 复用，0 LLM）再进化"
          : "先全量刷新（注意预检的 read 新建次数，可能花 LLM）再进化") +
        (s.decisions ? refreshBtn : "") + "</div>");
    }
    if (!s.decisions) {
      warns.push('<div class="notice bad">✗ 范围内没有可用 decision —— 先在「Backtest 窗口」计算 + 审计，或调整 From/To' +
        refreshBtn + "</div>");
    }
    var tc = sp.train_closed != null ? Number(sp.train_closed) : 0;
    var te = sp.test_closed != null ? Number(sp.test_closed) : 0;
    if (s.decisions && (tc < mf || te < mft)) {
      warns.push('<div class="notice warn">! 样本偏少：train 已结算 ' + esc(tc) + " / 门槛 " + esc(mf) +
        "，test 已结算 " + esc(te) + " / 门槛 " + esc(mft) +
        " → 结论可能不可靠；建议攒到 1–2 周或扩大 From–To</div>");
    }
    // 当前生效配置（策略参数 = 全局；exit = 仅本 symbol）：解决「哪些是 global / 哪些是 symbol」与「当前配置是什么」
    var cc = (jSelectionData && jSelectionData.current_config) || jCurrentConfig;
    if (cc && cc.params) {
      var psrc = cc.param_sources || {};
      var symNow = patchSym();
      var pRows = Object.keys(cc.params).map(function (k) {
        var doc = (cc.param_docs || {})[k] ? ' title="' + esc(cc.param_docs[k]) + '"' : "";
        var tag = psrc[k] === "symbol"
          ? '<span class="scope-tag symbol" title="来自 config/strategies/' + esc(cc.strategy || "") + "/overrides/" + esc(symNow) + '.yaml（该 strategy × symbol 覆盖）">覆盖</span>'
          : '<span class="scope-tag global" title="来自 config/strategies/' + esc(cc.strategy || "") + '/config.yaml（全局默认）">global</span>';
        return '<tr><td class="k"' + doc + ">" + esc(k) + '</td><td class="v">' + esc(String(cc.params[k])) + '</td><td class="src">' + tag + "</td></tr>";
      }).join("");
      var exEff = (cc.exit || {}).effective || {};
      var exDocs = (cc.exit || {}).docs || {};
      var exOv = (cc.exit || {}).overrides || {};
      function _exHasOv(k) {
        if (Object.prototype.hasOwnProperty.call(exOv, k)) return true;
        if ((k === "trail_start_r" || k === "trail_distance_r") && exOv.trail && typeof exOv.trail === "object") {
          return Object.prototype.hasOwnProperty.call(exOv.trail, k === "trail_start_r" ? "start_r" : "distance_r");
        }
        return false;
      }
      var eRows = ["breakeven_r", "trail_start_r", "trail_distance_r"].map(function (k) {
        var doc = exDocs[k] ? ' title="' + esc(exDocs[k]) + '"' : "";
        var tag = _exHasOv(k)
          ? '<span class="scope-tag symbol" title="来自 config/instruments.yaml 基线或 config/strategies/' + esc(cc.strategy || "") + '/overrides/' + esc(symNow) + '.yaml（该 symbol 覆盖）">覆盖</span>'
          : '<span class="scope-tag global" title="来自 config/execution.yaml 的全局默认">global</span>';
        return '<tr><td class="k"' + doc + ">" + esc(k) + '</td><td class="v">' + esc(String(exEff[k] == null ? "—" : exEff[k])) + '</td><td class="src">' + tag + "</td></tr>";
      }).join("");
      html += '<div class="cfg-scope"><span class="scope-tag symbol">仅 ' + esc(symNow) + '</span> <span>' + esc(cc.strategy || "") + " 生效参数</span>" +
        ' <span class="muted">（global 默认 ⊕ 本 symbol 覆盖；apply 只写本 symbol，其它 symbol 不变；悬停参数名看说明）</span></div>' +
        '<div class="bt-tablewrap"><table class="cfg-table"><thead><tr><th>参数</th><th>生效值</th><th>来源</th></tr></thead><tbody>' + pRows + "</tbody></table></div>" +
        '<div class="cfg-scope"><span class="scope-tag symbol">仅 ' + esc(symNow) + '</span> <span>exit 生效值</span>' +
        ' <span class="muted" title="' + esc((cc.exit || {}).exit_policy_hash || "") + '">· hash ' + esc(String((cc.exit || {}).exit_policy_hash || "").slice(0, 8)) + "</span></div>" +
        '<div class="bt-tablewrap"><table class="cfg-table"><thead><tr><th>参数</th><th>生效值</th><th>来源</th></tr></thead><tbody>' + eRows + "</tbody></table></div>" +
        '<div class="small muted" style="margin-top:2px">当前生效配置（写回后旧 decision/audit 变旧版本；写回前报告校验配置一致性）</div>';
    }
    // 各策略 baseline 统计（决定进化哪个策略 / 数据不足的忽略）：纯展示；数据来自 /api/patches 的 selection.by_strategy
    var bs = s.by_strategy || {};
    var bnames = Object.keys(bs);
    if (bnames.length) {
      var curStrat0 = $("j-strategy") ? $("j-strategy").value : "";
      var bsRows = bnames.map(function (n) {
        var x = bs[n] || {}, trn = x.train || {}, tst = x.test || {};
        var tf = Number(trn.fills || 0), ef = Number(tst.fills || 0);
        var trainOk = tf >= mf, testOk = ef >= mft;
        var judge;
        if (!trainOk || !testOk) {
          judge = '<span class="badge warn" title="基线样本不足：train fills ' + tf + '（门槛 ≥' + mf + '）/ test fills ' + ef + '（门槛 ≥' + mft + '）→ 结论不可靠，建议忽略该策略">数据不足</span>';
          if (!testOk) {
            judge += ' <span class="badge warn" title="基线 test fills ' + ef + ' &lt; 门槛 ' + mft + ' → 验收退化：任何 test fills ≥ ' + mft + ' 的候选都可能“赢”基线（即使亏钱）→ 该策略的 ACCEPTED 不可信，建议忽略">验收退化</span>';
          }
        } else {
          judge = '<span class="badge bull">可进化</span>';
        }
        var wl = (x.closed != null && x.closed > 0) ? ((x.wins == null ? "?" : x.wins) + "–" + (x.closed - (x.wins || 0))) : "—";
        return '<tr' + (n === curStrat0 ? ' style="font-weight:600"' : "") + '><td>' + esc(n) +
          (n === curStrat0 ? ' <span class="muted">（当前 Strategy）</span>' : "") + "</td>" +
          '<td class="num">' + esc(x.orders == null ? "—" : x.orders) + "</td>" +
          '<td class="num">' + esc(x.chosen_orders == null ? "—" : x.chosen_orders) + "</td>" +
          '<td class="num">' + esc(x.fills == null ? "—" : x.fills) + "</td>" +
          '<td class="num">' + esc(wl) + "</td>" +
          '<td class="num">' + rTxt(x.total_r) + "</td>" +
          '<td class="num">' + esc(tf) + " / " + esc(ef) + "</td>" +
          "<td>" + judge + "</td></tr>";
      }).join("");
      html += '<div class="bt-subhead" style="margin-top:10px"><h3>各策略 baseline</h3>' +
        '<span class="hint">当前配置 · 当前版本 · 本区间，按仲裁后结果；选「可进化」策略，忽略数据不足 / 验收退化</span></div>' +
        '<div class="bt-tablewrap"><table class="table"><thead><tr><th>策略</th><th class="num">产生 orders</th><th class="num">被选中 orders</th>' +
        '<th class="num">fills</th><th class="num">胜-负</th><th class="num">total R</th><th class="num">train / test fills</th><th>判定</th></tr></thead>' +
        "<tbody>" + bsRows + "</tbody></table></div>" +
        '<div class="small muted" style="margin-top:2px">产生 = 该策略带单的决策数；被选中 = 仲裁后 chosen（≤ 产生）；fills 含 open；胜-负/total R 只算已结算（tp/sl）。</div>';
    }
    var _acc = s.accepted;
    if (_acc) {
      var _afolds = (s.accepted_folds || []).map(function (f) { return rTxt(f.total_r); }).join(" / ");
      var _acm = s.cost_model || {};
      html += '<div class="small muted" style="margin-top:6px">v2 口径（成本后 · 单仓位 accepted）：accepted ' + esc(_acc.orders) +
        " 单 / closed " + esc(_acc.closed) + " · net " + rTxt(_acc.total_r) + "R · 跳过重叠 " +
        esc(s.overlap_skipped == null ? "—" : s.overlap_skipped) + " 单 · breakeven fee/边 " +
        esc(_acc.breakeven_fee == null ? "—" : (Number(_acc.breakeven_fee) * 100).toFixed(3) + "%") +
        " · folds " + (_afolds || "—") + " · 成本 fee " + esc(_acm.taker_fee_rate == null ? "—" : _acm.taker_fee_rate) +
        "/边 + SL buffer " + esc(_acm.sl_slippage_buffer == null ? "—" : _acm.sl_slippage_buffer) + "</div>";
    }
    box.innerHTML = html + (warns.length ? '<div class="bt-notices">' + warns.join("") + "</div>" : "");
    var rb = $("j-refresh-btn");
    if (rb) rb.onclick = onJRefresh;
    updateJobEstimate();
  }

  function loadPatches() {
    var sym = patchSym();
    if (!sym) return;
    var q = new URLSearchParams();
    var from = ($("j-from") ? $("j-from").value : "").trim();
    var to = ($("j-to") ? $("j-to").value : "").trim();
    var strat = $("j-strategy") ? $("j-strategy").value : "";
    if (from) q.set("ts_from", from);
    if (to) q.set("ts_to", to);
    if (strat) q.set("strategy", strat);
    getJSON("/api/patches/" + encodeURIComponent(sym) + (q.toString() ? "?" + q.toString() : ""))
      .then(function (d) {
        jCurrentConfig = d.current_config || null;
        jAffected = d.affected_symbols || [];
        jParamDocs = {};
        if (d.current_config) {
          Object.keys(d.current_config.param_docs || {}).forEach(function (k) { jParamDocs[k] = d.current_config.param_docs[k]; });
          Object.keys((d.current_config.exit || {}).docs || {}).forEach(function (k) { jParamDocs[k] = d.current_config.exit.docs[k]; });
        }
        renderSelection(d);
        // 不再有默认网格：编辑器保持用户自己填的内容（空 = 未填；网格模式/勾选对照时会校验报错）
        var list = d.patches || [];
        patchList = list;
        applyError = ""; applyErrorRun = null;
        var cur = null;
        if (patchViewId) {
          for (var i = 0; i < list.length; i++) { if (list[i].run_id === patchViewId) { cur = list[i]; break; } }
        }
        if (!cur) cur = list[0] || null;
        if (cur) patchViewId = cur.run_id;
        renderPatchReport(cur);
        renderPatchHistory(list, cur ? cur.run_id : null);
        updateJobEstimate();
      }).catch(function (e) {
        var box = $("j-selection");
        if (box) {
          box.innerHTML = '<div class="notice">加载 selection 失败（服务可能正在重启）：' + esc(String(e && e.message || e)) +
            ' <button class="btn sm" id="j-selection-retry" type="button">重试</button></div>';
          var rb = $("j-selection-retry");
          if (rb) rb.onclick = function () { loadPatches(); };
        }
      });
  }

  function jobStatusText(st) {
    var name = (st.kind === "evolve" || st.kind === "patch") ? "evolution" : (st.kind || "job");
    if (st.running) return name + " 运行中…";
    if (st.returncode === 0) return name + " 完成";
    if (st.returncode === -9 || st.returncode === -15) return name + " 已停止";
    if (st.returncode == null) return "";
    return name + " 失败（rc " + st.returncode + "）";
  }

  function pollJob() {
    getJSON("/api/jobs/status").then(function (st) {
      var running = !!st.running;
      var isEvo = !st.kind || st.kind === "evolve" || st.kind === "patch";
      var runBtn = $("j-run"), stopBtn = $("j-stop");
      // 空闲/非 evolve 时不禁用 run（禁用态由 updateJobEstimate 按「网格是否为空/对照是否为空」决定）
      if (runBtn && running && isEvo) runBtn.disabled = true;
      if (stopBtn) stopBtn.disabled = !(running && isEvo);
      if (isEvo && st.kind) syncJobBar({ running: running, kind: st.kind, symbol: st.symbol || patchSym(), output: st.output, returncode: st.returncode });
      setJobMsg(isEvo ? jobStatusText(st) : "");
      var evoKind = st.kind === "evolve" || st.kind === "patch";
      if (evoKind) {
        var bStop = $("b-stop");
        if (bStop) bStop.disabled = !running;
        if (running) setBStatus("进化运行中…（进度见下方 Evolution）");
        else if (jobWasRunning) {
          setBStatus(st.returncode === 0 ? "进化完成（见下方报告）" : "进化已停止（见下方状态）");
        }
      }
      var out = $("j-output");
      var txt = isEvo ? (st.output || "").trim() : "";
      if (out) {
        out.style.display = txt ? "block" : "none";
        out.textContent = txt.slice(-4000);
      }
      if (running && isEvo) {
        jobWasRunning = true;
        if (!jobTimer) jobTimer = setInterval(pollJob, 1500);
      } else {
        if (jobTimer) { clearInterval(jobTimer); jobTimer = null; }
        if (jobWasRunning) { jobWasRunning = false; loadPatches(); }
      }
    }).catch(function () {});
  }

  function onJobRun() {
    var sym = patchSym();
    var strat = $("j-strategy") ? $("j-strategy").value : "vp_trend";
    var mode = jMode();
    var includeGrid = mode === "llm" && !!($("j-include-grid") && $("j-include-grid").checked);
    var gridObj = {}, exitObj = {}, gridErr = null;
    try {
      gridObj = gridFromEditor("j-grid-rows");
      exitObj = gridFromEditor("j-exit-rows");
    } catch (e) {
      gridErr = e && e.message || String(e);
    }
    if (gridErr && (mode === "grid" || includeGrid)) {
      setJobMsg("网格错误：" + gridErr);
      return false;
    }
    var hasAny = Object.keys(gridObj).length + Object.keys(exitObj).length > 0;
    if (mode === "grid" && !hasAny) {
      setJobMsg("网格为空：请至少填一个策略参数或 Exit 参数（不再有默认网格）；或改用 LLM 复盘提议");
      return false;
    }
    if (mode === "llm" && includeGrid && !hasAny) {
      setJobMsg("已勾选「同时评估当前网格（对照）」但网格为空：请填写网格，或取消勾选");
      return false;
    }
    var grid = Object.keys(gridObj).length ? JSON.stringify(gridObj) : "";
    var exitGrid = Object.keys(exitObj).length ? JSON.stringify(exitObj) : "";
    var from = ($("j-from") ? $("j-from").value : "").trim();
    var to = ($("j-to") ? $("j-to").value : "").trim();
    var candN = Object.keys(gridObj).reduce(function (n, k) { return n * Math.max(1, (gridObj[k] || []).length); }, 1) *
      Object.keys(exitObj).reduce(function (n, k) { return n * Math.max(1, (exitObj[k] || []).length); }, 1);
    var rangeTxt = (from || to) ? ("范围 " + (from || "最早") + " → " + (to || "最新")) : "范围 全部（到最新）";
    var splitTxt = (jSelection && jSelection.split)
      ? "（train " + jSelection.split.train + " / test " + jSelection.split.test + " 个 decision）" : "";
    var lines;
    if (mode === "llm") {
      lines = [
        "跑 LLM 复盘提议（" + sym + " / " + strat + "）？", "",
        rangeTxt + splitTxt,
        "将调用 1 次文本 LLM（不重读 read）· 约 20–60s · LLM 网格 ≤60 + 候选 ≤5",
        includeGrid ? "同时评估当前网格 " + candN + " 个（本地对照）" : "手填网格不参与",
        "本地评估约 15–60s（候选只在内存评估、不落盘，可 Stop）",
        "只出报告，不改配置（采纳后在报告里点「应用采纳」写回）",
        "", "继续？",
      ];
    } else {
      lines = [
        "跑 evolution（" + sym + " / " + strat + "）？", "",
        rangeTxt + splitTxt,
        "网格模式（0 LLM）：候选 " + candN + " 个",
        "本地评估约 15–60s，不重调 LLM（复用已读的 read，只重算策略/exit 模拟；候选不落盘，可 Stop）",
        "只出报告，不改配置（采纳后在报告里点「应用采纳」写回）",
        "", "继续？",
      ];
    }
    if (!window.confirm(lines.join("\n"))) return false;
    patchViewId = null;
    applyError = ""; applyErrorRun = null;
    var q = new URLSearchParams({
      kind: "evolve", symbol: sym, strategy: strat, mode: mode,
      min_fills: String(minFills()), min_fills_test: String(minFillsTest()),
    });
    if (from) q.set("ts_from", from);
    if (to) q.set("ts_to", to);
    if (mode === "grid") {
      if (grid) q.set("grid", grid);
      if (exitGrid) q.set("exit_grid", exitGrid);
    } else if (includeGrid) {
      q.set("include_grid", "1");
      if (grid) q.set("grid", grid);
      if (exitGrid) q.set("exit_grid", exitGrid);
    }
    setJobMsg("启动中…");
    postJSON("/api/jobs/run?" + q.toString()).then(function (res) {
      if (!res.ok) {
        setJobMsg("启动失败：" + (res.body.detail || res.status));
        return;
      }
      jobWasRunning = true;
      if (jobTimer) clearInterval(jobTimer);
      jobTimer = setInterval(pollJob, 1500);
      pollJob();
    }).catch(function (e) { setJobMsg(String(e && e.message || e)); });
    return true;
  }

  function onJobStop() {
    postJSON("/api/jobs/stop").then(pollJob).catch(function () {});
  }

  /* ══ Init ════════════════════════════════════════════════ */
  function initSymbols(symbols, strategies) {
    ["r-symbol", "a-symbol", "j-symbol"].forEach(function (id) { fillSelect(id, symbols); });
    var box = $("r-strategies");
    if (box) {
      box.innerHTML = (strategies && strategies.length ? strategies : ["vp_trend", "vp_range"]).map(function (s, i) {
        return '<label class="chk"><input type="radio" name="r-strategy" value="' + esc(s) + '"' + (i === 0 ? " checked" : "") + '>' + esc(s) + "</label>";
      }).join("");
    }
    // ?symbol=XAUTUSDT → 三个选择器都预选
    var qsym = (new URLSearchParams(location.search).get("symbol") || "").toUpperCase();
    if (qsym && symbols.indexOf(qsym) !== -1) {
      ["r-symbol", "a-symbol", "j-symbol"].forEach(function (id) { if ($(id)) $(id).value = qsym; });
    }
  }

  function bind() {
    var btn;
    btn = $("b-plan"); if (btn) btn.onclick = onBPlan;
    btn = $("b-raw"); if (btn) btn.onclick = onBRaw;
    btn = $("b-run"); if (btn) btn.onclick = onBRun;
    btn = $("b-audit"); if (btn) btn.onclick = onBAudit;
    btn = $("b-evolve"); if (btn) btn.onclick = onBEvolve;
    btn = $("b-stop"); if (btn) btn.onclick = onBStop;
    var bSymEl = $("b-symbol");
    if (bSymEl) bSymEl.addEventListener("change", function () {
      bStepTouched = false;   // 换 symbol → 回到该 symbol 的 manifest 步长
      onBPlan();
    });
    var bStepEl = $("b-step");
    if (bStepEl) bStepEl.addEventListener("change", function () { bStepTouched = true; onBPlan(); });
    ["b-days", "b-from", "b-to"].forEach(function (id) {
      var el = $(id);
      if (el) el.addEventListener("change", function () { onBPlan(); });
    });
    var bAll = $("b-all");
    if (bAll) bAll.addEventListener("change", function () {
      ["b-days", "b-from", "b-to"].forEach(function (id) {
        var el = $(id);
        if (el) el.disabled = !!bAll.checked;
      });
      onBPlan();
    });
    btn = $("r-plan"); if (btn) btn.onclick = onPlan;
    btn = $("r-run"); if (btn) btn.onclick = onRun;
    btn = $("a-run"); if (btn) btn.onclick = onAuditRun;
    btn = $("a-stop"); if (btn) btn.onclick = onAuditStop;
    btn = $("j-run"); if (btn) btn.onclick = onJobRun;
    btn = $("j-stop"); if (btn) btn.onclick = onJobStop;
    btn = $("j-mode-grid"); if (btn) btn.onclick = function () { setJMode("grid"); };
    btn = $("j-mode-llm"); if (btn) btn.onclick = function () { setJMode("llm"); };
    var incGrid = $("j-include-grid");
    if (incGrid) incGrid.onchange = function () { updateJobEstimate(); };
    ["j-min-fills", "j-min-fills-test"].forEach(function (id) {
      var el = $(id);
      if (!el) return;
      el.onchange = function () { renderSelection(); updateJobEstimate(); };
      el.oninput = function () { renderSelection(); updateJobEstimate(); };
    });
    var ts = $("r-ts");
    if (ts) ts.addEventListener("keydown", function (e) { if (e.key === "Enter") onPlan(); });
    var rSym = $("r-symbol");
    if (rSym) rSym.addEventListener("change", function () {
      var plan = $("r-plan-box"), res = $("r-result");
      if (plan) plan.innerHTML = "";
      if (res) res.innerHTML = "";
      if ($("runonce-fold") && $("runonce-fold").open) loadRecent();
    });
    var roFold = $("runonce-fold");
    if (roFold) roFold.addEventListener("toggle", function () { if (roFold.open) loadRecent(); });
    var evBtn = $("j-llm-evidence-btn");
    if (evBtn) evBtn.onclick = function () {
      var evBody = $("j-llm-evidence");
      if (!evBody) return;
      var willOpen = evBody.hidden !== false;
      evBody.hidden = !willOpen;
      evBtn.setAttribute("aria-expanded", willOpen ? "true" : "false");
    };
    var gAdd = $("j-grid-add");
    if (gAdd) gAdd.onclick = function () { addGridRow("j-grid-rows", "", ""); };
    var eAdd = $("j-exit-add");
    if (eAdd) eAdd.onclick = function () { addGridRow("j-exit-rows", "", ""); };
    var aSym = $("a-symbol");
    if (aSym) aSym.addEventListener("change", function () {
      var out = $("a-output"); if (out) out.style.display = "none";
      setAuditMsg("");
      loadAudit();
    });
    var jSym = $("j-symbol");
    if (jSym) jSym.addEventListener("change", function () {
      var out = $("j-output"); if (out) out.style.display = "none";
      setJobMsg("");
      patchViewId = null;
      loadPatches();
    });
    ["j-from", "j-to"].forEach(function (id) {
      var el = $(id);
      if (el) el.addEventListener("change", function () { patchViewId = null; loadPatches(); });
    });
    var jStrat = $("j-strategy");
    if (jStrat) jStrat.addEventListener("change", function () { patchViewId = null; loadPatches(); });
    ["j-grid-rows", "j-exit-rows"].forEach(function (id) {
      var el = $(id);
      if (el) el.addEventListener("input", function () { updateJobEstimate(); });
    });
  }

  var runBooted = false;   // 首屏只加载一次（之前 onConn + /api/health 回调各加载一遍 → patches×2/dataset×4/audit status×2/history×2）

  function boot() {
    bind();
    setJMode("grid");
    if (BS.onConn) BS.onConn(function (ok) {
      if (!ok || !runBooted) return;   // 首次连接由 /api/health 回调统一加载；重连时才补刷
      loadBOverview(); loadPatches(); loadAudit(); pollJob();
      if ($("runonce-fold") && $("runonce-fold").open) loadRecent();
    });
    getJSON("/api/health").then(function (h) {
      initSymbols(h.supported_symbols || [], h.strategies || []);
      initB(h.supported_symbols || [], h.strategies || [], h.data_root);
      // URL 深链：/run?symbol=XAUTUSDT&from=…&to=…&refresh=1（Decisions/Performance 旧版本横幅的「刷新这 N 个」）
      var qp = new URLSearchParams(location.search || "");
      var qf = (qp.get("from") || "").trim(), qt = (qp.get("to") || "").trim();
      if (qf || qt) {
        if ($("b-all")) $("b-all").checked = false;
        ["b-days", "b-from", "b-to"].forEach(function (id) { var el = $(id); if (el) el.disabled = false; });
        if (qf && $("b-from")) $("b-from").value = qf;
        if (qt && $("b-to")) $("b-to").value = qt;
      }
      loadBOverview();
      var bootPlan = onBPlan();
      if (qp.get("refresh")) {
        var sec = $("backtest-sec");
        if (sec && sec.scrollIntoView) {
          try { sec.scrollIntoView({ behavior: "smooth", block: "start" }); } catch (e) { sec.scrollIntoView(); }
        }
        if (bootPlan && bootPlan.then) {
          bootPlan.then(function () {
            var g = (bPlan && bPlan.grid) || {}, c = (bPlan && bPlan.counts) || {};
            var errs = ((bPlan && bPlan.preflight) || {}).errors || [];
            setBStatus("已填入旧版本范围（" + (g.n != null ? g.n : "?") + " 个 ts）→ 预检：read 新建 " + (c.read_new || 0) +
              " · decision 新建 " + (c.decision_new || 0) + "（0 LLM）→ 点「计算」→「审计」即刷新" +
              (errs.length ? "（预检有错误，看下方提示）" : ""));
          });
        }
      }
      runBooted = true;
      loadAudit();
      loadPatches();
      if ($("runonce-fold") && $("runonce-fold").open) loadRecent();
      pollJob();
      // 刷新/重开页面时若「拉 raw / 计算」还在跑 → 自动续上进度显示与 Stop
      getJSON("/api/jobs/status").then(function (st) {
        if (st.running && (st.kind === "history" || st.kind === "run")) {
          if ($("b-stop")) $("b-stop").disabled = false;
          bStartPoll();
        }
      }).catch(function () {});
    }).catch(function () {});
  }

  boot();
})();
