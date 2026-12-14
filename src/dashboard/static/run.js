/* BinaryStar dashboard v2 — Run page (session / backtest / audit). */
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

  /* ── Session ────────────────────────────────────────── */
  function renderSession(st) {
    var box = document.getElementById("s-status");
    if (st.running) {
      var p = st.progress || {};
      var elapsed = st.elapsed_seconds != null ? st.elapsed_seconds : p.elapsed_seconds;
      box.innerHTML = '<div class="kv"><span>Status</span><b>运行中</b></div>' +
        '<div class="kv"><span>Symbol</span><b>' + esc(st.symbol || "—") + "</b></div>" +
        '<div class="kv"><span>Stage</span><b>' + esc(p.stage_label || p.status || "—") + "</b></div>" +
        '<div class="kv"><span>Elapsed</span><b>' + duration(elapsed) + "</b></div>" +
        (elapsed != null && elapsed > 180
          ? '<div class="notice">已运行超过 3 分钟，可能卡住；可点 Stop 终止（10 分钟会自动超时）。</div>'
          : "");
      return;
    }
    if (st.last_run) {
      var r = st.last_run;
      box.innerHTML = '<div class="kv"><span>Last run</span><b>' + esc(r.symbol || "—") + "</b></div>" +
        '<div class="kv"><span>Result</span><b>' + esc(r.result || "—") + "</b></div>" +
        (r.error_message ? '<div class="notice">' + esc(r.error_message) + "</div>" : "");
    } else {
      box.innerHTML = "";
    }
  }

  function pollSession() {
    getJSON("/api/session/run-status").then(renderSession).catch(function () {});
  }

  document.getElementById("s-run").onclick = function () {
    var symbol = (document.getElementById("s-symbol").value || "").trim();
    if (!symbol) { document.getElementById("s-status").innerHTML = '<div class="notice">请输入交易对。</div>'; return; }
    if (!window.confirm("运行一次决策会话（" + symbol + "）？\n\n会产生 1 次 LLM 调用，结果写入 sessions/。")) return;
    postJSON("/api/session/run", { symbol_prefix: symbol }).then(function (res) {
      if (!res.ok) {
        document.getElementById("s-status").innerHTML =
          '<div class="notice">' + esc(res.body.detail || res.status) + "</div>";
        return;
      }
      pollSession();
      if (sessionTimer) clearInterval(sessionTimer);
      sessionTimer = setInterval(function () {
        getJSON("/api/session/run-status").then(function (st) {
          renderSession(st);
          if (!st.running && sessionTimer) { clearInterval(sessionTimer); sessionTimer = null; }
        }).catch(function () {});
      }, 1500);
    });
  };

  document.getElementById("s-stop").onclick = function () {
    postJSON("/api/session/stop").then(pollSession).catch(function () {});
  };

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
    if (!window.confirm("跑新架构 audit？\n\n只读缓存 reads，约 20s；后台运行，可随时 Stop。")) return;
    postJSON("/api/audits/run").then(function (res) {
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

  /* ── Backtest ───────────────────────────────────────── */
  Array.prototype.forEach.call(document.querySelectorAll("#b-mode button"), function (b) {
    b.onclick = function () {
      backtestMode = b.getAttribute("data-mode");
      Array.prototype.forEach.call(document.querySelectorAll("#b-mode button"), function (x) {
        x.classList.toggle("on", x === b);
      });
      var isTs = backtestMode === "timestamp";
      document.getElementById("b-ts-row").style.display = isTs ? "" : "none";
      document.getElementById("b-start-row").style.display = isTs ? "none" : "";
      document.getElementById("b-end-row").style.display = isTs ? "none" : "";
      document.getElementById("b-samples-row").style.display = isTs ? "none" : "";
    };
  });

  function backtestPayload(extra) {
    var symbol = (document.getElementById("b-symbol").value || "").trim();
    var payload = { mode: backtestMode, symbol_prefix: symbol };
    if (backtestMode === "timestamp") {
      payload.timestamp = (document.getElementById("b-timestamp").value || "").trim();
    } else {
      payload.start = (document.getElementById("b-start").value || "").trim();
      payload.end = (document.getElementById("b-end").value || "").trim();
      var samples = parseInt(document.getElementById("b-samples").value, 10);
      if (isFinite(samples)) payload.samples = samples;
    }
    return Object.assign(payload, extra || {});
  }

  function notice(msg) {
    document.getElementById("b-notice").textContent = msg || "";
  }

  function setSamples(list) {
    sampleTimestamps = list.slice();
    var box = document.getElementById("b-samples");
    if (!sampleTimestamps.length) { box.innerHTML = ""; return; }
    box.innerHTML = '<div class="kv" style="margin-top:12px"><span>Samples</span><b>' +
      sampleTimestamps.length + " 个 · " + esc(sampleTimestamps[0]) + " → " +
      esc(sampleTimestamps[sampleTimestamps.length - 1]) + "</b></div>";
  }

  function renderBacktestProgress(st) {
    var box = document.getElementById("b-progress");
    if (!st) { box.innerHTML = ""; return; }
    if (!st.running && st.error) {
      box.innerHTML = '<div class="notice">' + esc(st.error) + "</div>";
      return;
    }
    var samples = st.samples || [];
    if (!samples.length) { box.innerHTML = ""; return; }
    var done = samples.filter(function (s) { return s.status === "completed"; }).length;
    box.innerHTML =
      '<div class="kv"><span>Progress</span><b>' + done + " / " + samples.length + " completed</b></div>" +
      '<div class="meter"><div class="meter-fill" style="width:' +
        (samples.length ? (done / samples.length) * 100 : 0).toFixed(1) + '%"></div></div>';
  }

  function pollBacktest() {
    getJSON("/api/backtest/status").then(function (st) {
      renderBacktestProgress(st);
      if (!st.running && backtestTimer) { clearInterval(backtestTimer); backtestTimer = null; }
    }).catch(function () {});
  }

  document.getElementById("b-preview").onclick = function () {
    notice("");
    var payload = backtestPayload();
    postJSON("/api/backtest/preview", payload).then(function (res) {
      if (!res.ok) { notice("Preview 失败: " + (res.body.detail || res.status)); return; }
      var d = res.body || {};
      if (Array.isArray(d.timestamps)) {
        setSamples(d.timestamps);
        notice("样本已就绪。");
        return;
      }
      notice("正在计算样本…");
      if (previewTimer) clearInterval(previewTimer);
      previewTimer = setInterval(function () {
        getJSON("/api/backtest/status").then(function (st) {
          if (!st.preview || !st.running) {
            clearInterval(previewTimer); previewTimer = null;
            var list = (st.samples || []).map(function (s) { return typeof s === "string" ? s : s.timestamp; });
            setSamples(list);
            notice(list.length ? "样本已就绪。" : (st.error || "没有样本。"));
          }
        }).catch(function () {});
      }, 2000);
    });
  };

  document.getElementById("b-run").onclick = function () {
    if (!sampleTimestamps.length) { notice("请先 Preview samples。"); return; }
    if (!window.confirm("运行回测（" + sampleTimestamps.length + " 个样本）？\n\n" +
      "每个样本跑一次完整决策（1 次 LLM 调用），共 " + sampleTimestamps.length + " 次。")) return;
    notice("");
    postJSON("/api/backtest/run", backtestPayload({ sample_timestamps: sampleTimestamps }))
      .then(function (res) {
        if (!res.ok) { notice("启动失败: " + (res.body.detail || res.status)); return; }
        if (backtestTimer) clearInterval(backtestTimer);
        pollBacktest();
        backtestTimer = setInterval(pollBacktest, 2000);
      });
  };

  document.getElementById("b-stop").onclick = function () {
    postJSON("/api/backtest/stop").then(pollBacktest).catch(function () {});
  };

  /* ── Symbol pickers (from symbol_config.yaml) ── */
  function loadSymbols() {
    getJSON("/api/health").then(function (h) {
      var symbols = h.supported_symbols || [];
      ["s-symbol", "b-symbol"].forEach(function (id) {
        var sel = document.getElementById(id);
        if (!sel || !symbols.length) return;
        sel.innerHTML = symbols.map(function (sym) {
          return '<option value="' + esc(sym) + '">' + esc(sym) + "</option>";
        }).join("");
      });
    }).catch(function () {});
  }

  /* initial state */
  loadSymbols();
  pollSession();
  pollBacktest();
})();
