/* BinaryStar dashboard — Run page (session / backtest / audit). */
(function () {
  "use strict";

  var BS = window.BSv2 || {};
  var U = BS.util || {};
  var esc = U.esc || function (v) { return String(v == null ? "" : v); };
  var duration = U.duration || function (v) { return v == null ? "—" : v + "s"; };

  var sessionTimer = null;
  var backtestTimer = null;
  var previewTimer = null;
  var sampleTimestamps = [];
  var backtestMode = "timestamp";

  function postJSON(url, body) {
    return fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    }).then(function (r) {
      return r.json().then(function (d) { return { ok: r.ok, status: r.status, body: d }; });
    });
  }
  function getJSON(url) {
    return fetch(url).then(function (r) { return r.json(); });
  }

  /* ── Pipeline（每个 symbol 一次 1→5，dry-run）───────── */
  function renderPipelines(items) {
    var box = document.getElementById("s-status");
    box.innerHTML = items.map(function (it) {
      if (!it.res.ok) {
        return '<div class="kv"><span>' + esc(it.symbol) + '</span><b class="bad">' +
          esc(it.res.body.detail || it.res.status) + "</b></div>";
      }
      var d = (it.res.body && it.res.body.decision) || {};
      var read = d.read || {};
      var chosen = d.chosen;
      var line = chosen
        ? esc(chosen.strategy_id + " " + chosen.direction + " " + (chosen.order || {}).kind)
        : "HOLD";
      return '<div class="kv"><span>' + esc(it.symbol) + '</span><b>' +
        esc(read.macro || "—") + " / " + esc(read.micro || "—") + " → " + line + "</b>" +
        '<code class="small muted">' + esc((it.res.body && it.res.body.run_id) || "") + "</code></div>";
    }).join("");
  }

  function selectedSymbols() {
    return Array.prototype.map.call(
      document.querySelectorAll("#s-symbols input:checked"),
      function (b) { return b.value; });
  }
  function selectedStrategies() {
    return Array.prototype.map.call(
      document.querySelectorAll("#s-strategies input:checked"),
      function (b) { return b.value; }).join(",");
  }

  document.getElementById("s-run").onclick = function () {
    var symbols = selectedSymbols();
    var strategies = selectedStrategies();
    var box = document.getElementById("s-status");
    if (!symbols.length) { box.innerHTML = '<div class="notice">请选择 Symbol。</div>'; return; }
    if (!strategies) { box.innerHTML = '<div class="notice">请选择策略。</div>'; return; }
    if (!window.confirm("跑 pipeline（" + symbols.join(", ") + " / " + strategies + "）？\n\n每个 symbol 1 次 LLM，dry-run 不下单。")) return;
    box.innerHTML = '<div class="kv"><span>Status</span><b>运行中…</b></div>';
    var results = [];
    (function next(i) {
      if (i >= symbols.length) { renderPipelines(results); return; }
      postJSON("/api/run/" + encodeURIComponent(symbols[i]) + "?strategies=" + encodeURIComponent(strategies))
        .then(function (res) { results.push({ symbol: symbols[i], res: res }); next(i + 1); })
        .catch(function (e) {
          results.push({ symbol: symbols[i], res: { ok: false, body: { detail: String(e) } } });
          next(i + 1);
        });
    })(0);
  };

  /* ── 选择器初始化（symbols / strategies）──────────── */
  function fillSelect(id, values) {
    var sel = document.getElementById(id);
    if (!sel) return;
    sel.innerHTML = values.map(function (v) {
      return '<option value="' + esc(v) + '">' + esc(v) + "</option>";
    }).join("");
  }
  function fillChecks(id, values) {
    var box = document.getElementById(id);
    if (!box) return;
    box.innerHTML = values.map(function (v) {
      return '<label class="chk"><input type="checkbox" value="' + esc(v) + '" checked>' + esc(v) + "</label>";
    }).join("");
  }
  function initSelectors() {
    getJSON("/api/health").then(function (h) {
      var syms = h.supported_symbols || [];
      var strategies = ["vp_trend", "vp_range"];
      fillChecks("s-symbols", syms);
      fillChecks("s-strategies", strategies);
      fillSelect("a-symbol", syms);
      fillSelect("j-symbol", syms);
      var as = document.getElementById("a-strategies");
      if (as) {
        as.innerHTML = '<option value="vp_trend,vp_range">全部</option>' +
          strategies.map(function (n) { return '<option value="' + n + '">' + n + "</option>"; }).join("");
      }
    }).catch(function () {});
  }
  initSelectors();

  /* ── Audit (background task) ────────────────────────── */
  var auditTimer = null;

  function rcLabel(rc) {
    if (rc === 0) return "✓ 完成";
    if (rc === -9 || rc === -15) return "已停止";
    if (rc == null) return "—";
    return "失败 (rc " + rc + ")";
  }

  function renderAuditStatus(st) {
    var box = document.getElementById("a-status");
    var runBtn = document.getElementById("a-run");
    var stopBtn = document.getElementById("a-stop");
    if (!box) return;
    var known = st && (st.running || st.started_at || st.returncode != null);
    if (!known) { box.innerHTML = ""; return; }

    if (st.running) {
      if (runBtn) runBtn.disabled = true;
      if (stopBtn) stopBtn.disabled = false;
      box.innerHTML =
        '<div class="kv"><span>Status</span><b>运行中</b></div>' +
        '<div class="kv"><span>Symbol</span><b>' + esc(st.symbol || "—") + "</b></div>" +
        '<div class="kv"><span>Strategies</span><b>' + esc(st.strategies || "—") + "</b></div>" +
        (st.output ? '<pre class="muted" style="white-space:pre-wrap;font-size:11px;max-height:240px;overflow:auto;margin-top:10px">' + esc(st.output) + "</pre>" : "");
      return;
    }

    if (runBtn) runBtn.disabled = false;
    if (stopBtn) stopBtn.disabled = true;
    box.innerHTML =
      '<div class="kv"><span>Status</span><b>' + rcLabel(st.returncode) + "</b></div>" +
      '<div class="kv"><span>Symbol</span><b>' + esc(st.symbol || "—") + "</b></div>" +
      (st.output ? '<pre class="muted" style="white-space:pre-wrap;font-size:11px;max-height:240px;overflow:auto;margin-top:10px">' + esc(st.output) + "</pre>" : "");
  }

  function pollAudit() {
    getJSON("/api/audits/status").then(function (st) {
      renderAuditStatus(st);
      if (!st.running && auditTimer) { clearInterval(auditTimer); auditTimer = null; }
    }).catch(function () {});
  }

  document.getElementById("a-run").onclick = function () {
    var symbol = document.getElementById("a-symbol").value;
    var strategies = document.getElementById("a-strategies").value;
    if (!window.confirm("跑 audit（" + symbol + " / " + strategies + "）？\n\n只读缓存 reads，约 20s；后台运行，可随时 Stop。")) return;
    var symbol = document.getElementById("a-symbol").value;
    var strategies = document.getElementById("a-strategies").value;
    postJSON("/api/audits/run?symbol=" + encodeURIComponent(symbol) + "&strategies=" + encodeURIComponent(strategies)).then(function (res) {
      if (!res.ok) {
        document.getElementById("a-status").innerHTML =
          '<div class="notice">' + esc(res.body.detail || res.status) + "</div>";
        return;
      }
      renderAuditStatus({ running: true, symbol: res.body.symbol, strategies: res.body.strategies });
      if (auditTimer) clearInterval(auditTimer);
      auditTimer = setInterval(pollAudit, 1500);
    });
  };

  var stopBtn = document.getElementById("a-stop");
  if (stopBtn) {
    stopBtn.onclick = function () {
      if (!window.confirm("停止正在跑的 audit？")) return;
      postJSON("/api/audits/stop").then(function () { pollAudit(); }).catch(function () {});
    };
  }

  pollAudit();

  /* ── Backtest: sweep / evolve（jobs 子进程）────────── */
  var jobTimer = null;

  function rcLabel(rc) {
    if (rc === 0) return "✓ 完成";
    if (rc === -9 || rc === -15) return "已停止";
    if (rc == null) return "";
    return "失败 (rc " + rc + ")";
  }

  function renderJob(st) {
    var running = !!st.running;
    var runBtn = document.getElementById("j-run");
    var stopBtn = document.getElementById("j-stop");
    if (runBtn) runBtn.disabled = running;
    if (stopBtn) stopBtn.disabled = !running;
    var status = document.getElementById("j-status");
    if (status) {
      status.textContent = (st.kind || "—") +
        (running ? " · 运行中…" : " · " + rcLabel(st.returncode));
    }
    var out = document.getElementById("j-output");
    if (out) out.textContent = st.output || "";
  }

  function pollJob() {
    getJSON("/api/jobs/status").then(function (st) {
      renderJob(st);
      if (!st.running && jobTimer) { clearInterval(jobTimer); jobTimer = null; }
    }).catch(function () {});
  }

  document.getElementById("j-run").onclick = function () {
    var kind = document.getElementById("j-kind").value;
    var strategy = document.getElementById("j-strategy").value;
    var grid = (document.getElementById("j-grid").value || "").trim();
    var exitGrid = (document.getElementById("j-exit").value || "").trim();
    var symSel = document.getElementById("j-symbol");
    var symbol = symSel ? symSel.value : "";
    var q = new URLSearchParams({ kind: kind, strategy: strategy, symbol: symbol });
    if (grid) q.set("grid", grid);
    if (exitGrid) q.set("exit_grid", exitGrid);
    if (!window.confirm("跑 " + kind + "（" + strategy + "）？\n\n读缓存 reads，约 10-30s，可 Stop。")) return;
    postJSON("/api/jobs/run?" + q).then(function (res) {
      if (!res.ok) {
        document.getElementById("j-status").textContent = "失败: " + (res.body.detail || res.status);
        return;
      }
      if (jobTimer) clearInterval(jobTimer);
      jobTimer = setInterval(pollJob, 1500);
      pollJob();
    });
  };

  document.getElementById("j-stop").onclick = function () {
    postJSON("/api/jobs/stop").then(pollJob).catch(function () {});
  };

  /* initial state */
  loadSymbols();
  pollJob();
})();
