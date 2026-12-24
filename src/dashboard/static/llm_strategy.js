/* Read-only LLM single-run research viewer. No order/actions. */
(function () {
  "use strict";
  var sel = document.getElementById("ls-symbol");
  var btn = document.getElementById("ls-run");
  var notice = document.getElementById("ls-notice");
  var out = document.getElementById("ls-result");
  if (!sel || !btn || !notice || !out) return;

  function esc(v) {
    return String(v == null ? "" : v).replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function ts(v) {
    if (!v) return "—";
    return new Date(Number(v)).toISOString().replace("T", " ").slice(0, 16) + " UTC";
  }
  function num(v, d) {
    return (v == null || v === "" || !isFinite(Number(v))) ? "—" : Number(v).toFixed(d == null ? 2 : d);
  }
  function pct(v, d) { return num(v, d == null ? 2 : d) + "%"; }
  function badge(text, cls) { return '<span class="badge ' + (cls || "neutral") + '">' + esc(text) + "</span>"; }
  function kv(label, value) {
    return '<div class="kv"><span>' + esc(label) + "</span><b>" + value + "</b></div>";
  }

  function relationText(l) {
    if (l.between_entry_sl) return "entry–SL 之间";
    if (l.between_entry_tp) return "entry–TP 之间";
    return l.above_entry ? "entry 上方" : "entry 下方";
  }

  function orderHtml(rec) {
    var d = rec.decision;
    if (!d || typeof d !== "object") return "";
    var a = d.action;
    if (a === "HOLD") {
      return '<div class="ls-order ls-order-hold"><div><span>LLM decision</span><b>HOLD</b></div></div>';
    }
    if (a !== "LIMIT" || !d.order) {
      return '<div class="ls-order ls-order-hold"><div><span>LLM decision</span><b>' + esc(a || "INVALID") + "</b></div></div>";
    }
    var o = d.order;
    return '<div class="ls-order">' +
      '<div><span>LLM decision</span><b class="ls-' + esc(o.side) + '">LIMIT ' + esc(String(o.side).toUpperCase()) + "</b></div>" +
      '<div><span>Limit</span><b class="num">' + esc(num(o.limit_price)) + "</b></div>" +
      '<div><span>Stop loss</span><b class="num">' + esc(num(o.stop_loss)) + "</b></div>" +
      '<div><span>Take profit</span><b class="num">' + esc(num(o.take_profit)) + "</b></div>" +
      '<div><span>Valid for</span><b class="num">' + esc(o.valid_for_hours) + " h</b></div>" +
      "</div>";
  }

  function factsHtml(rec) {
    var f = rec.facts;
    if (!f || !f.applicable) return "";
    var s = rec.sizing || {};
    var html = '<div class="ls-block"><div class="ls-block-head"><b>Python facts</b>' +
      '<span class="small muted">结构校验后的事实，不是建议、不是 gate</span></div>';
    html += '<div class="grid grid-2"><div>' +
      kv("RR gross", esc(num(f.rr_gross, 2))) +
      kv("Risk / reward", esc(pct(f.risk_pct, 2)) + " / " + esc(pct(f.reward_pct, 2))) +
      kv("Fee_R estimate", esc(num(f.fee_r_estimate, 3)) + " R") +
      "</div><div>" +
      kv("ATR micro / macro", esc(num((f.atr || {}).micro_15m, 2)) + " / " + esc(num((f.atr || {}).macro_1h, 2))) +
      kv("Entry distance", esc(pct(f.entry_distance_from_reference_pct, 3))) +
      kv("ATR units", "risk " + esc(num((f.micro_atr_units || {}).risk_distance, 2)) +
        " · reward " + esc(num((f.micro_atr_units || {}).reward_distance, 2)) + " (micro)") +
      "</div></div>";
    if (Object.keys(s).length) {
      html += '<div class="ls-sizing">' +
        "<b>Deterministic sizing</b>" +
        '<span class="small muted">risk budget / notional cap · 独立于 validator</span>' +
        '<div class="ls-order">' +
        '<div><span>Qty</span><b class="num">' + esc(s.qty) + "</b></div>" +
        '<div><span>Notional</span><b class="num">' + esc(num(s.notional_usdt, 2)) + "</b></div>" +
        '<div><span>Est. max loss</span><b class="num">' + esc(num(s.estimated_max_loss_usdt, 2)) + "</b></div>" +
        '<div><span>Binding</span><b>' + esc(s.binding_constraint || "—") + "</b></div>" +
        "</div>" +
        (s.feasible === false ? '<div class="notice warn">Sizing infeasible: ' + esc(s.reason || s.binding_constraint || "unknown") + "</div>" : "") +
        "</div>";
    }
    var levels = f.level_relations || [];
    if (levels.length) {
      html += '<div class="ls-subhead">市场结构位关系 <span class="small muted">where the level sits; no protected/invalid verdict</span></div>' +
        '<div class="table-wrap"><table class="table compact"><thead><tr><th>Level</th><th>Source / timeframe</th><th class="num">Price</th><th>Relation</th><th class="num">Entry Δ ATR</th></tr></thead><tbody>' +
        levels.map(function (l) {
          return "<tr><td>" + esc(l.name) + "</td><td>" + esc(l.source) + "<br><span class=\"small muted\">" +
            esc(l.timeframe) + " · " + esc((l.sources || []).join(",") || "—") + "</span></td>" +
            '<td class="num">' + esc(num(l.price, 2)) + "</td><td>" + esc(relationText(l)) + "</td>" +
            '<td class="num">' + esc(num(l.distance_from_entry_atr_micro, 2)) + "</td></tr>";
        }).join("") + "</tbody></table></div>";
    }
    var fc = (f.forecast_context || {}).targets || {};
    var fids = Object.keys(fc);
    if (fids.length) {
      html += '<div class="ls-subhead">TimesFM 风险预测上下文 <span class="small muted">range = width only; not direction; not probability</span></div>' +
        '<div class="table-wrap"><table class="table compact"><thead><tr><th>Target</th><th class="num">q10</th><th class="num">q50</th><th class="num">q90</th><th>Order distances</th></tr></thead><tbody>' +
        fids.map(function (id) {
          var x = fc[id], extra = "";
          if (x.risk_pct_over_q50_span != null) {
            extra = "risk " + esc(num(x.risk_pct_over_q50_span, 2)) + "× · reward " + esc(num(x.reward_pct_over_q50_span, 2)) + "×";
          }
          var unit = x.unit === "high_low_span_pct" ? " high-low span" : " hourly RMS";
          return "<tr><td>" + esc(id) + '<br><span class="small muted">' + esc(x.horizon_hours) + "h" + esc(unit) + "</span></td>" +
            '<td class="num">' + esc(num(x.q10, 2)) + "</td><td class=\"num\">" + esc(num(x.q50, 2)) +
            '</td><td class="num">' + esc(num(x.q90, 2)) + "</td><td>" + extra + "</td></tr>";
        }).join("") + "</tbody></table></div>";
    }
    html += '<details class="ls-more"><summary>Python facts JSON</summary><pre class="ls-json">' +
      esc(JSON.stringify(f, null, 2)) + "</pre></details></div>";
    return html;
  }

  function render(rec) {
    if (!rec || !rec.schema) {
      out.innerHTML = '<div class="empty">还没有 LLM single run 记录。</div>';
      return;
    }
    var d = rec.decision || {};
    var status = rec.status || "?";
    var cls = status === "ok" ? "gold" : (status === "invalid" ? "warn" : "neutral");
    var html = '<div class="ls-result">' +
      '<div class="ls-result-head"><div><b>' + esc(rec.symbol) + "</b> · decision as of " +
      esc(ts(rec.decision_as_of_ms)) + " " + badge(status, cls) +
      (rec.raw_only ? "" : "") + "</div>" +
      '<span class="small muted">run ' + esc(rec.run_id || "") + " · " + esc(rec.model && rec.model.id || "") + "</span></div>";

    if (status === "error") {
      html += '<div class="notice warn"><b>LLM run error</b><br>' + esc(rec.error || "unknown error") + "</div>";
    } else {
      html += orderHtml(rec);
      if (d.rationale) html += '<div class="ls-rationale"><span class="small muted">LLM rationale</span><br>' + esc(d.rationale) + "</div>";
      if (status === "invalid" && rec.validation && rec.validation.errors) {
        html += '<div class="notice warn"><b>Structural invalid</b><ul><li>' +
          rec.validation.errors.map(esc).join("</li><li>") + "</li></ul></div>";
      }
      html += factsHtml(rec);
    }
    html += '<details class="ls-more"><summary>LLM raw output</summary><pre class="ls-json">' +
      esc((rec.response && rec.response.raw_text) || "(no raw text)") + "</pre></details>";
    html += '<details class="ls-more"><summary>LLMStrategyInput · provenance · request metadata</summary>' +
      '<pre class="ls-json">' + esc(JSON.stringify({
        provenance: rec.provenance, input_hash: rec.input_hash, prompt_hash: rec.prompt_hash,
        request_hash: rec.request_hash, validation: rec.validation, usage: rec.response && rec.response.usage,
        runtime_ms: rec.runtime_ms, input: rec.input
      }, null, 2)) + "</pre></details>";
    html += '<div class="small muted ls-foot">只读研究提案 · 不是订单 · 不写 StrategyDecision / PortfolioDecision / OrderIntent</div></div>';
    out.innerHTML = html;
  }

  function getJSON(url) {
    return fetch(url, { headers: { Accept: "application/json" } }).then(function (r) {
      return r.json().then(function (d) { return { ok: r.ok, status: r.status, body: d }; });
    });
  }

  var timer = null;
  function loadLatest() {
    if (!sel.value) return;
    getJSON("/api/tools/llm-strategy/latest?symbol=" + encodeURIComponent(sel.value)).then(function (r) {
      if (!r.ok) return;
      if (r.body.record) render(r.body.record);
    }).catch(function () {});
  }

  btn.onclick = function () {
    if (!sel.value) return;
    var start = Date.now();
    btn.disabled = true; sel.disabled = true;
    notice.textContent = "正在拉最新行情、生成市场蒸馏快照与 TimesFM 风险预测，并调用 DeepSeek Flash…（最多约 3 分钟）";
    timer = window.setInterval(function () {
      notice.textContent = "正在拉最新行情、生成市场蒸馏快照与 TimesFM 风险预测，并调用 DeepSeek Flash… " +
        Math.floor((Date.now() - start) / 1000) + "s";
    }, 1000);
    fetch("/api/tools/llm-strategy/single-run?symbol=" + encodeURIComponent(sel.value), { method: "POST" })
      .then(function (r) {
        return r.json().then(function (d) { return { ok: r.ok, status: r.status, body: d }; });
      })
      .then(function (res) {
        window.clearInterval(timer); timer = null;
        btn.disabled = false; sel.disabled = false;
        if (!res.ok) {
          var msg = (res.body && res.body.detail) || ("HTTP " + res.status);
          notice.textContent = "运行失败：" + msg;
          return;
        }
        notice.textContent = res.body.status === "ok"
          ? "已完成：LLM 提案 + Python facts（只读）。"
          : "已返回记录，但不是结构合法的提案：" + res.body.status;
        render(res.body);
      }).catch(function (e) {
        window.clearInterval(timer); timer = null;
        btn.disabled = false; sel.disabled = false;
        notice.textContent = "运行失败：" + String(e && e.message || e);
      });
  };
  sel.onchange = function () { render(null); loadLatest(); };

  getJSON("/api/bindings").then(function (r) {
    if (!r.ok) return;
    (r.body.symbols || []).forEach(function (s) {
      var o = document.createElement("option"); o.value = s; o.textContent = s; sel.appendChild(o);
    });
    if (Array.prototype.some.call(sel.options, function (o) { return o.value === "XAUTUSDT"; })) sel.value = "XAUTUSDT";
    else if (sel.options.length) sel.selectedIndex = 1;
    loadLatest();
  });

  // Read-only debug hook for local render checks; it never calls the API.
  window.BSv2LLMStrategy = { render: render };
})();
