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
      String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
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
    return Array.prototype.map.call(
      document.querySelectorAll("#r-strategies input:checked"),
      function (b) { return b.value; }
    ).join(",");
  }

  /* ══ Backtest 窗口 ═══════════════════════════════════════ */
  var bPlan = null;
  var bStepTouched = false;
  var bTimer = null;
  var bAuditTimer = null;
  var bAuditRunning = false;
  var allSymbols = [];

  function bSym() { return $("b-symbol") ? $("b-symbol").value : ""; }
  function bStep() { return $("b-step") ? parseInt($("b-step").value, 10) || 0 : 0; }
  function bParams() {
    var p = { sym: bSym(), step: bStep() };
    var all = $("b-all") && $("b-all").checked;
    if (all) {
      p.all = "1";
    } else {
      var from = ($("b-from") ? $("b-from").value : "").trim();
      var to = ($("b-to") ? $("b-to").value : "").trim();
      if (from) p.from = from;
      else p.days = ($("b-days") ? $("b-days").value : "1").trim() || "1";
      if (to) p.to = to;
    }
    var strats = Array.prototype.map.call(
      document.querySelectorAll("#b-strategies input:checked"),
      function (b) { return b.value; }
    ).join(",");
    if (strats) p.strategies = strats;
    return p;
  }
  function bQs(p) {
    var q = new URLSearchParams();
    Object.keys(p).forEach(function (k) { if (p[k] !== "" && p[k] != null) q.set(k, p[k]); });
    return q.toString();
  }
  function setBStatus(text) { var el = $("b-status"); if (el) el.textContent = text || ""; }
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
      e = p.estimate || {}, pf = p.preflight || {}, ex = p.existing || {};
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
        (h.start ? esc(fmtTime(h.start)) + " → " + esc(fmtTime(h.end)) + "（" + esc(h.micro_bars) + "×15m / " + esc(h.macro_bars) + "×1h）" : "空") +
        " " + (h.covers ? '<span class="badge bull">覆盖窗口</span>' : '<span class="badge warn">需拉取</span>') + "</b></div>" +
      (!h.covers && !w.all
        ? '<div class="kv"><span>raw 起点</span><b>建议 ≤ ' + esc(fmtTime(h.need_from)) + "（macro 预热 " + esc(h.warmup_days || 14) + " 天）</b></div>"
        : "") +
      '<div class="kv"><span>feature / decision</span><b>feature 新建 ' + esc(c.feature_new) + " · 复用 " + esc(Math.max(0, n - (c.feature_new || 0))) +
        " · decision 新建 " + esc(c.decision_new) + " · 复用 " + esc(c.decision_reuse) + "</b></div>" +
      '<div class="kv"><span>该根已有</span><b>' + esc(ex.decisions) + " decisions · " + esc(ex.orders) + " orders · " + esc(ex.audits) + " audits</b></div>" +
      "</div>";

    // 预检错误 / 警告
    var notes = [];
    (pf.errors || []).forEach(function (x) {
      notes.push('<div class="notice" style="border-color:rgba(226,87,76,.5);color:var(--bear)">✗ ' + esc(x) + "</div>");
    });
    (pf.warnings || []).forEach(function (x) {
      notes.push('<div class="notice" style="border-color:rgba(217,162,58,.45);color:var(--warn)">! ' + esc(x) + "</div>");
    });
    if (notes.length) html += '<div class="bt-notices">' + notes.join("") + "</div>";
    html += "</div>";
    box.innerHTML = html;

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
    var box = $("b-plan-box");
    if (box) box.innerHTML = '<div class="small muted" style="margin-top:var(--sp-3)">预检中…</div>';
    return getJSON("/api/backtest/plan/" + encodeURIComponent(p.sym) + "?" + bQs(p))
      .then(function (plan) { bPlan = plan; renderBPlan(plan); syncBStep(plan); })
      .catch(function (e) {
        if (box) box.innerHTML = '<div class="notice">预检失败：' + esc(String(e && e.message || e)) + "</div>";
      });
  }

  function bStartPoll() {
    var tick = function () {
      getJSON("/api/jobs/status").then(function (st) {
        var running = !!st.running;
        var txt = (st.output || "").trim();
        bOut(txt);
        if (running) {
          var lines = txt.split("\n").filter(function (x) { return x.trim(); });
          var last = lines.length ? lines[lines.length - 1].trim() : "";
          setBStatus((st.kind === "history" ? "拉 raw 中…" : "计算中…") + (last ? " " + last.slice(0, 70) : ""));
          return;
        }
        if (bTimer) { clearInterval(bTimer); bTimer = null; }
        var ok = st.returncode === 0;
        var fatal = (txt.match(/FATAL:[^\n]*/) || [""])[0];
        setBStatus(ok ? (st.kind === "history" ? "拉 raw 完成" : "计算完成") :
          ("失败" + (fatal ? "：" + fatal.slice(0, 120) : "（rc " + st.returncode + "）")));
        if (ok) {
          loadBOverview();
          onBPlan();
          if (st.kind === "run") loadAudit();
        }
      }).catch(function () {});
    };
    if (bTimer) clearInterval(bTimer);
    bTimer = setInterval(tick, 1000);
    tick();
  }

  function onBRaw() {
    if (!bPlan || !bPlan.fetch) return;
    var p = bParams();
    if (p.all) { setBStatus("全量模式无需拉 raw"); return; }
    setBStatus("拉 raw 启动中…");
    postJSON("/api/jobs/run?kind=history&symbol=" + encodeURIComponent(p.sym) +
      "&ts_from=" + encodeURIComponent(bPlan.fetch.from) +
      "&ts_to=" + encodeURIComponent(bPlan.fetch.to))
      .then(function (res) {
        if (!res.ok) { setBStatus("启动失败：" + (res.body.detail || res.status)); return; }
        bStartPoll();
      }).catch(function (e) { setBStatus(String(e && e.message || e)); });
  }

  function onBRun() {
    if (!bPlan || !bPlan.grid || !bPlan.grid.n) { setBStatus("先预检（窗口内需有合法决策点）"); return; }
    var p = bParams();
    var c = bPlan.counts || {}, e = bPlan.estimate || {};
    var msg = "计算（" + p.sym + "）：" + bPlan.grid.n + " 个决策点\n\n新建 read " + (c.read_new || 0) +
      " 次（LLM ≈ " + (e.llm_minutes || 0) + " 分钟）· 复用 " + (c.read_reuse || 0) + " 次\n" +
      "新建 feature " + (c.feature_new || 0) + " · 新建 decision " + (c.decision_new || 0) + "\n\n继续？";
    if (!window.confirm(msg)) return;
    setBStatus("计算启动中…");
    postJSON("/api/jobs/run?kind=run&symbol=" + encodeURIComponent(p.sym) +
      "&ts_from=" + encodeURIComponent(bPlan.grid.from) +
      "&ts_to=" + encodeURIComponent(bPlan.grid.to) +
      "&step=" + encodeURIComponent(String(bPlan.window.step)) +
      (p.strategies ? "&strategies=" + encodeURIComponent(p.strategies) : ""))
      .then(function (res) {
        if (!res.ok) { setBStatus("启动失败：" + (res.body.detail || res.status)); return; }
        bStartPoll();
      }).catch(function (e) { setBStatus(String(e && e.message || e)); });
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
    if (!bPlan || !bPlan.grid || !bPlan.grid.n) { setBStatus("先预检（窗口内需有合法决策点）"); return; }
    var p = bParams();
    if (!window.confirm("审计（" + p.sym + "）：窗口内已下单的 decision\n\n只在结果确定时写入（tp / sl / no_fill）；不调 LLM；必要时补拉后续行情。继续？")) return;
    setBStatus("审计启动中…");
    postJSON("/api/audits/run?symbol=" + encodeURIComponent(p.sym) +
      "&ts_from=" + encodeURIComponent(bPlan.grid.from) +
      "&ts_to=" + encodeURIComponent(bPlan.grid.to))
      .then(function (res) {
        if (!res.ok) { setBStatus("启动失败：" + (res.body.detail || res.status)); return; }
        bAuditRunning = true;
        if (bAuditTimer) clearInterval(bAuditTimer);
        bAuditTimer = setInterval(bPollAudit, 1500);
        bPollAudit();
        loadAudit();
      }).catch(function (e) { setBStatus(String(e && e.message || e)); });
  }

  function onBEvolve() {
    if (!bPlan || !bPlan.grid || !bPlan.grid.n) return;
    if ($("j-symbol")) $("j-symbol").value = bSym();
    if ($("j-from")) $("j-from").value = bPlan.grid.from || "";
    if ($("j-to")) $("j-to").value = bPlan.grid.to || "";
    loadPatches();
    var sec = $("evolution-sec");
    if (sec && sec.scrollIntoView) {
      try { sec.scrollIntoView({ behavior: "smooth", block: "start" }); } catch (e) { sec.scrollIntoView(); }
    }
    setBStatus("已把窗口 ts 填入下方 Evolution 的 From / To");
  }

  function initB(symbols, strategies, root) {
    allSymbols = symbols || [];
    fillSelect("b-symbol", allSymbols);
    var rootEl = $("b-root");
    if (rootEl) rootEl.textContent = "数据根 " + (root || "data");
    var box = $("b-strategies");
    if (box) {
      box.innerHTML = (strategies && strategies.length ? strategies : ["vp_trend", "vp_range"]).map(function (s) {
        return '<label class="chk"><input type="checkbox" value="' + esc(s) + '" checked>' + esc(s) + "</label>";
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
    var strat = selectedStrategies() || "vp_trend,vp_range";
    return { sym: sym, ts: ts, strat: strat };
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
      "?ts=" + encodeURIComponent(p.ts) + "&strategies=" + encodeURIComponent(p.strat))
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
      "?strategies=" + encodeURIComponent(p.strat) + "&ts=" + encodeURIComponent(p.ts))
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
    getJSON("/api/history/" + encodeURIComponent(sym) + "?limit=5").then(function (d) {
      var rows = d.runs || [];
      if (!rows.length) { box.innerHTML = ""; return; }
      box.innerHTML = '<div class="divider"></div>' +
        '<div class="small muted" style="margin-bottom:4px">最近决策（点「填回」把这个 ts 放进上面的输入框，再预检/运行）</div>' +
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
  function setAuditMsg(text) { var el = $("a-msg"); if (el) el.textContent = text || ""; }

  function renderCoverage(st) {
    var box = $("a-cover");
    if (!box) return;
    if (!st || st.decisions == null) { box.innerHTML = ""; return; }
    var pendingCls = st.pending > 0 ? "warn" : "neutral";
    box.innerHTML = '<div class="row wrap" style="gap:8px">' +
      badge("decisions " + st.decisions, "neutral") +
      badge("orders " + st.orders, "neutral") +
      badge("resolved " + st.resolved, st.resolved > 0 ? "bull" : "neutral") +
      badge("hold " + st.hold, "neutral") +
      badge("可定未审计 " + st.pending, pendingCls) +
      badge("未定 open/pending " + st.open, "neutral") +
      badge(st.pending === 0 ? "audit 已最新" : "待审计", st.pending === 0 ? "bull" : "warn") +
      "</div>";
  }

  function renderRecentAudits(list) {
    var box = $("a-recent");
    if (!box) return;
    if (!list || !list.length) {
      box.innerHTML = '<div class="small muted" style="margin-top:var(--sp-3)">还没有 audit（先跑 audit）。</div>';
      return;
    }
    var rows = list.map(function (a) {
      var reason = String(a.exit_reason || "").toUpperCase();
      var cls = reason === "TP" ? "bull" : reason === "SL" ? "bear" : "neutral";
      var pnl = a.pnl_r == null ? "—" : (a.pnl_r >= 0 ? "+" : "") + Number(a.pnl_r).toFixed(2) + "R";
      var pnlCls = a.pnl_r == null ? "" : a.pnl_r >= 0 ? "ok" : "bad";
      return "<tr>" +
        '<td class="num">' + esc(fmtTime(a.ts)) + "</td>" +
        "<td>" + badge(reason || "—", cls) + "</td>" +
        '<td class="num ' + pnlCls + '">' + esc(pnl) + "</td>" +
        '<td class="num">' + (a.bars_held == null ? "—" : esc(a.bars_held)) + "</td>" +
        '<td><a class="btn sm" href="/decisions/' +
          encodeURIComponent(a.decision_key || a.run_id || "") + '">查看</a></td>' +
        "</tr>";
    }).join("");
    box.innerHTML = '<div class="small muted" style="margin:var(--sp-4) 0 4px">最近审计</div>' +
      '<table class="table"><thead><tr><th>Time</th><th>结果</th><th class="num">P&amp;L R</th>' +
      '<th class="num">Bars</th><th></th></tr></thead><tbody>' + rows + "</tbody></table>";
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
        var lines = txt.split("\n").filter(function (x) { return x.trim(); });
        setAuditMsg("audit 运行中…" + (lines.length ? " " + lines[lines.length - 1].trim() : ""));
        if (!auditTimer) auditTimer = setInterval(pollAudit, 1500);
      } else {
        if (auditTimer) { clearInterval(auditTimer); auditTimer = null; }
        if (auditWasRunning) {
          auditWasRunning = false;
          setAuditMsg(st.pending === 0 ? "audit 完成，已最新" : "audit 完成（仍有 " + st.pending + " 条可定未审计）");
          loadAudit();
        }
      }
    }).catch(function () {});
  }

  function loadAudit() {
    var sym = auditSym();
    if (!sym) return;
    pollAudit();
    getJSON("/api/audit-history/" + encodeURIComponent(sym) + "?limit=8")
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

  function patchSym() { return $("j-symbol") ? $("j-symbol").value : ""; }
  function setJobMsg(text) { var el = $("j-status"); if (el) el.textContent = text || ""; }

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

  function renderPatchReport(p) {
    var box = $("j-report");
    if (!box) return;
    if (!p) {
      box.innerHTML = '<div class="divider"></div><div class="small muted">还没有 patch 报告（跑一次 evolution）。</div>';
      return;
    }
    var base = p.baseline || {};
    var html = '<div class="divider"></div>';
    html += '<div class="row wrap" style="gap:8px;margin-bottom:6px">' +
      badge(p.accepted ? "accepted" : "rejected", p.accepted ? "bull" : "bear") +
      badge(p.run_id || "", "neutral") +
      badge(p.strategy || "", "gold") +
      '<span class="small muted">' + esc(fmtTime(p.created_at)) + "</span></div>";
    html += '<div class="small" style="color:var(--text-secondary);margin-bottom:8px">' + esc(p.reason || "") + "</div>";
    html += '<div class="kv-grid">' +
      kv("baseline train", esc(summ(base.train))) +
      kv("baseline test", esc(summ(base.test))) +
      kv("chosen", '<span class="small">' + esc(JSON.stringify(p.chosen || {})) + "</span>") +
      kv("test result", esc(summ(p.test_result))) +
      kv("patch", '<span class="small">' + esc(JSON.stringify(p.patch || {})) + "</span>") +
      kv("applied", p.applied
        ? '<span class="small">' + esc(JSON.stringify(p.applied)) + "</span>"
        : '<span class="muted">否（未写回配置）</span>') +
      "</div>";
    var cands = p.candidates || [];
    if (cands.length) {
      var chS = JSON.stringify((p.chosen || {}).strategy || {});
      var chE = JSON.stringify((p.chosen || {}).exit || {});
      html += '<div class="small muted" style="margin:12px 0 4px">候选（按 train fitness 排序；chosen 高亮；候选只在内存评估、不落盘）</div>' +
        '<table class="table"><thead><tr><th>#</th><th>strategy 覆盖</th><th>exit 覆盖</th><th>train</th>' +
        '<th class="num">fitness</th></tr></thead><tbody>' +
        cands.slice(0, 10).map(function (c, i) {
          var isChosen = JSON.stringify(c.strategy || {}) === chS && JSON.stringify(c.exit || {}) === chE;
          return "<tr" + (isChosen ? ' style="background:rgba(212,163,72,.08)"' : "") + ">" +
            '<td class="num">' + (i + 1) + "</td>" +
            '<td class="mono small">' + esc(JSON.stringify(c.strategy || {})) + "</td>" +
            '<td class="mono small">' + esc(JSON.stringify(c.exit || {})) + "</td>" +
            '<td class="small">' + esc(summ(c.train)) + "</td>" +
            '<td class="num">' + (c.fitness == null ? "—" : Number(c.fitness).toFixed(2)) + "</td></tr>";
        }).join("") + "</tbody></table>";
    }
    box.innerHTML = html;
  }

  function renderPatchHistory(list) {
    var box = $("j-history");
    if (!box) return;
    if (!list || !list.length) { box.innerHTML = ""; return; }
    var rows = list.map(function (p, i) {
      return "<tr>" +
        '<td class="num">' + esc(fmtTime(p.created_at)) + "</td>" +
        '<td class="mono">' + esc(p.run_id || "") + "</td>" +
        "<td>" + esc(p.strategy || "") + "</td>" +
        "<td>" + badge(p.accepted ? "accepted" : "rejected", p.accepted ? "bull" : "bear") + "</td>" +
        '<td class="small muted">' + esc(p.reason || "") + "</td>" +
        '<td><button class="btn sm" data-patch="' + i + '">查看</button></td></tr>';
    }).join("");
    box.innerHTML = '<div class="small muted" style="margin:var(--sp-4) 0 4px">patch 历史（点击查看）</div>' +
      '<table class="table"><thead><tr><th>Time</th><th>Run</th><th>Strategy</th><th>Verdict</th>' +
      "<th>Reason</th><th></th></tr></thead><tbody>" + rows + "</tbody></table>";
    Array.prototype.forEach.call(box.querySelectorAll("button[data-patch]"), function (b) {
      b.addEventListener("click", function () {
        renderPatchReport(list[Number(b.getAttribute("data-patch"))]);
      });
    });
  }

  function renderSelection(d) {
    var box = $("j-selection");
    if (!box) return;
    var s = d.selection || {};
    box.innerHTML = "selection：<b>" + (s.decisions || 0) + "</b> 个 decision · <b>" +
      (s.orders || 0) + "</b> 个 order · <b>" + (s.audits || 0) + "</b> 个 audit" +
      "　（用该标的当前策略版本的全部 decision；候选参数只在内存评估、不落盘）";
  }

  function loadPatches() {
    var sym = patchSym();
    if (!sym) return;
    getJSON("/api/patches/" + encodeURIComponent(sym)).then(function (d) {
      renderSelection(d);
      var gbox = $("j-grid-rows");
      if (gbox && gbox.children.length === 0 && d.default_grid) {
        renderGridEditor("j-grid-rows", d.default_grid);
      }
      var list = d.patches || [];
      renderPatchReport(list[0] || null);
      renderPatchHistory(list);
    }).catch(function () {});
  }

  function jobStatusText(st) {
    if (st.running) return (st.kind || "job") + " 运行中…";
    if (st.returncode === 0) return (st.kind || "job") + " 完成";
    if (st.returncode === -9 || st.returncode === -15) return (st.kind || "job") + " 已停止";
    if (st.returncode == null) return "";
    return (st.kind || "job") + " 失败（rc " + st.returncode + "）";
  }

  function pollJob() {
    getJSON("/api/jobs/status").then(function (st) {
      var running = !!st.running;
      var isEvo = !st.kind || st.kind === "evolve" || st.kind === "patch";
      var runBtn = $("j-run"), stopBtn = $("j-stop");
      if (runBtn) runBtn.disabled = running && isEvo;
      if (stopBtn) stopBtn.disabled = !(running && isEvo);
      setJobMsg(isEvo ? jobStatusText(st) : "");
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
    var gridObj, exitObj;
    try {
      gridObj = gridFromEditor("j-grid-rows");
      exitObj = gridFromEditor("j-exit-rows");
    } catch (e) {
      setJobMsg("网格错误：" + (e && e.message || e));
      return;
    }
    var grid = Object.keys(gridObj).length ? JSON.stringify(gridObj) : "";
    var exitGrid = Object.keys(exitObj).length ? JSON.stringify(exitObj) : "";
    var from = ($("j-from") ? $("j-from").value : "").trim();
    var to = ($("j-to") ? $("j-to").value : "").trim();
    var apply = $("j-apply") && $("j-apply").checked;
    if (apply && !window.confirm("采纳后会写回 config/strategies/" + strat + "/config.yaml。继续？")) return;
    var range = (from || to) ? "（ts 范围 " + (from || "最早") + " → " + (to || "最新") + "）" : "（全部 decision）";
    if (!window.confirm("跑 evolution（" + sym + " / " + strat + "）" + range + "？\n\n不重调 LLM；约 10-30s，可 Stop。")) return;
    var q = new URLSearchParams({ kind: "evolve", symbol: sym, strategy: strat });
    if (grid) q.set("grid", grid);
    if (exitGrid) q.set("exit_grid", exitGrid);
    if (from) q.set("ts_from", from);
    if (to) q.set("ts_to", to);
    if (apply) q.set("apply", "true");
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
  }

  function onJobStop() {
    postJSON("/api/jobs/stop").then(pollJob).catch(function () {});
  }

  /* ══ Init ════════════════════════════════════════════════ */
  function initSymbols(symbols, strategies) {
    ["r-symbol", "a-symbol", "j-symbol"].forEach(function (id) { fillSelect(id, symbols); });
    var box = $("r-strategies");
    if (box) {
      box.innerHTML = (strategies && strategies.length ? strategies : ["vp_trend", "vp_range"]).map(function (s) {
        return '<label class="chk"><input type="checkbox" value="' + esc(s) + '" checked>' + esc(s) + "</label>";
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
    var bSymEl = $("b-symbol");
    if (bSymEl) bSymEl.addEventListener("change", function () { onBPlan(); });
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
    var ts = $("r-ts");
    if (ts) ts.addEventListener("keydown", function (e) { if (e.key === "Enter") onPlan(); });
    var rSym = $("r-symbol");
    if (rSym) rSym.addEventListener("change", function () {
      var plan = $("r-plan-box"), res = $("r-result");
      if (plan) plan.innerHTML = "";
      if (res) res.innerHTML = "";
      loadRecent();
    });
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
      loadPatches();
    });
  }

  function boot() {
    bind();
    getJSON("/api/health").then(function (h) {
      initSymbols(h.supported_symbols || [], h.strategies || []);
      initB(h.supported_symbols || [], h.strategies || [], h.data_root);
      loadBOverview();
      onBPlan();
      loadAudit();
      loadPatches();
      loadRecent();
      pollJob();
    }).catch(function () {});
  }

  boot();
})();
