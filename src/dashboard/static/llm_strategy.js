/* LLM single-run viewer + user-confirmed live LIMIT submission. */
(function () {
  "use strict";
  var sel = document.getElementById("ls-symbol");
  var chSel = document.getElementById("ls-channel");
  var riskInp = document.getElementById("ls-risk");
  var capInp = document.getElementById("ls-cap");
  var btn = document.getElementById("ls-run");
  var notice = document.getElementById("ls-notice");
  var out = document.getElementById("ls-result");
  var chatOut = document.getElementById("ls-chat");
  if (!sel || !btn || !notice || !out) return;
  var currentRecord = null;
  var currentSubmission = null;
  var currentChatRequest = null;
  var channelInitialized = false;
  var liveInfo = null;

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
  function accountNums(acct) {
    acct = acct || {};
    var cap = Number(acct.cap_usdt != null ? acct.cap_usdt : acct.max_notional_usdt);
    if (!isFinite(cap) || cap <= 0) cap = NaN;
    var rp = Number(acct.risk_pct);
    if (!isFinite(rp)) rp = isFinite(cap) && acct.risk_budget_usdt != null ? Number(acct.risk_budget_usdt) / cap * 100 : NaN;
    var budget = isFinite(cap) && isFinite(rp) ? cap * rp / 100 : Number(acct.risk_budget_usdt);
    return {cap: cap, riskPct: rp, budget: budget};
  }
  function readSizingInputs() {
    var rp = Number(riskInp && riskInp.value), capStr = capInp ? String(capInp.value).trim() : "";
    var cap = Number(capStr);
    if (!isFinite(rp) || rp <= 0 || rp > 100) {
      notice.textContent = "Risk % 必须是 > 0 且 <= 100 的数字。";
      if (riskInp) riskInp.focus();
      return null;
    }
    if (!capStr || !isFinite(cap) || cap <= 0) {
      notice.textContent = "Cap USDT 必填，且必须是 > 0 的数字。";
      if (capInp) capInp.focus();
      return null;
    }
    return {risk_pct: rp, cap_usdt: cap};
  }
  function pendingSizingHtml(q) {
    var an = accountNums((q.input && q.input.account_context) || {});
    var riskRaw = riskInp ? String(riskInp.value).trim() : "";
    var capRaw = capInp ? String(capInp.value).trim() : "";
    var cr = riskRaw ? Number(riskRaw) : NaN, cc = capRaw ? Number(capRaw) : NaN;
    var same = isFinite(an.riskPct) && isFinite(an.cap) && isFinite(cr) && isFinite(cc) &&
      Math.abs(an.riskPct - cr) < 1e-9 && Math.abs(an.cap - cc) < 1e-9;
    var cls = same ? "small muted" : "notice warn";
    var curRisk = riskRaw && isFinite(cr) ? esc(num(cr, 2)) + "%" : "未填";
    var curCap = capRaw && isFinite(cc) ? esc(num(cc, 2)) + " USDT" : "未填";
    return '<div id="ls-chat-frozen" class="' + cls + '">该 request 已将 account_context 冻结为 ' +
      "Risk " + esc(num(an.riskPct, 2)) + "% · " + esc(num(an.budget, 2)) + " USDT · Cap " +
      esc(num(an.cap, 2)) + " USDT。当前上方输入为 Risk " + curRisk + " · Cap " + curCap +
      (same ? "。" : "，与 request 不一致；导入会按 request 的冻结值计算。要按当前输入，请重新点「准备 chat prompt」生成新 request。") +
      "</div>";
  }
  function refreshPendingSizing() {
    var el = document.getElementById("ls-chat-frozen");
    if (el && currentChatRequest) el.outerHTML = pendingSizingHtml(currentChatRequest);
  }
  function sizingQuery() {
    var x = readSizingInputs();
    return x ? "&risk_pct=" + encodeURIComponent(x.risk_pct) + "&cap_usdt=" + encodeURIComponent(x.cap_usdt) : null;
  }
  function isLiveLoopRecord(rec) {
    var kind = String((rec && rec.transport && rec.transport.kind) || "");
    return kind.indexOf("live_loop") === 0;
  }
  function liveTicketReady(rec) {
    if (isLiveLoopRecord(rec)) return false;
    var d = rec && rec.decision;
    if (!d || d.action !== "LIMIT" || !d.order) return false;
    var o = d.order;
    if (String(o.side || "").toLowerCase() !== "long" && String(o.side || "").toLowerCase() !== "short") return false;
    return Number(o.limit_price) > 0 && isFinite(Number(o.limit_price)) &&
      Number(o.stop_loss) > 0 && isFinite(Number(o.stop_loss)) &&
      Number(o.take_profit) > 0 && isFinite(Number(o.take_profit)) &&
      Number(o.valid_for_hours) > 0 && isFinite(Number(o.valid_for_hours));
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
    if (a === "MARKET" && d.order) {
      var mo = d.order;
      var mRef = d.reference_price != null ? d.reference_price : (rec.input && rec.input.reference_price);
      return '<div class="ls-order">' +
        '<div><span>LLM decision</span><b class="ls-' + esc(mo.side) + '">MARKET ' + esc(String(mo.side).toUpperCase()) + "</b></div>" +
        '<div><span>Ref entry</span><b class="num">' + esc(num(mRef)) + "</b></div>" +
        '<div><span>Stop loss</span><b class="num">' + esc(num(mo.stop_loss)) + "</b></div>" +
        '<div><span>Take profit</span><b class="num">' + esc(num(mo.take_profit)) + "</b></div>" +
        "</div>" +
        '<div class="notice" style="margin-top:8px">MARKET 提案：手动 Tools OTOCO 提交仅支持 LIMIT 订单。</div>';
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
    var acct = (rec.input && rec.input.account_context) || {};
    var an = accountNums(acct);
    var html = '<div class="ls-block"><div class="ls-block-head"><b>Python facts</b>' +
      '<span class="small muted">中性事实，不是建议、不是 gate；validation 不通过也照常显示</span></div>';
    html += '<div class="grid grid-2"><div>' +
      kv("RR gross / net", esc(num(f.rr_gross, 2)) + " / " + (f.rr_net != null ? esc(num(f.rr_net, 2)) : "—")) +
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
        '<div class="ls-riskline"><span>Risk <b>' + esc(num(an.riskPct, 2)) + "% · " + esc(num(an.budget, 2)) +
        " USDT</b></span><span>Cap <b>" + esc(num(an.cap, 2)) +
        " USDT</b></span><span>Taker fee <b>" + esc(pct((Number(acct.taker_fee_rate) || 0) * 100, 3)) + "</b></span></div>" +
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
      html += '<details class="ls-more"><summary>市场结构位关系 · ' + esc(levels.length) +
        ' 条 <span class="small muted">where the level sits; no protected/invalid verdict</span></summary>' +
        '<div class="table-wrap"><table class="table compact"><thead><tr><th>Level</th><th>Source / timeframe</th><th class="num">Price</th><th>Relation</th><th class="num">Entry Δ ATR</th></tr></thead><tbody>' +
        levels.map(function (l) {
          return '<tr><td data-label="Level">' + esc(l.name) + '</td><td data-label="Source / timeframe">' + esc(l.source) + '<br><span class="small muted">' +
            esc(l.timeframe) + " · " + esc((l.sources || []).join(",") || "—") + "</span></td>" +
            '<td class="num" data-label="Price">' + esc(num(l.price, 2)) + '</td><td data-label="Relation">' + esc(relationText(l)) + "</td>" +
            '<td class="num" data-label="Entry Δ ATR">' + esc(num(l.distance_from_entry_atr_micro, 2)) + "</td></tr>";
        }).join("") + "</tbody></table></div></details>";
    }
    var fc = (f.forecast_context || {}).targets || {};
    var fids = Object.keys(fc);
    if (fids.length) {
      html += '<details class="ls-more"><summary>TimesFM 风险预测上下文 · ' + esc(fids.length) +
        ' 个 target <span class="small muted">range = width only; not direction; not probability</span></summary>' +
        '<div class="table-wrap"><table class="table compact"><thead><tr><th>Target</th><th class="num">q10</th><th class="num">q50</th><th class="num">q90</th><th>Order distances</th></tr></thead><tbody>' +
        fids.map(function (id) {
          var x = fc[id], extra = "";
          if (x.risk_pct_over_q50_span != null) {
            extra = "risk " + esc(num(x.risk_pct_over_q50_span, 2)) + "× · reward " + esc(num(x.reward_pct_over_q50_span, 2)) + "×";
          }
          var unit = x.unit === "high_low_span_pct" ? " high-low span" : " hourly RMS";
          return '<tr><td data-label="Target">' + esc(id) + '<br><span class="small muted">' + esc(x.horizon_hours) + "h" + esc(unit) + "</span></td>" +
            '<td class="num" data-label="q10">' + esc(num(x.q10, 2)) + '</td><td class="num" data-label="q50">' + esc(num(x.q50, 2)) +
            '</td><td class="num" data-label="q90">' + esc(num(x.q90, 2)) + '</td><td data-label="Order distances">' + extra + "</td></tr>";
        }).join("") + "</tbody></table></div></details>";
    }
    html += '<details class="ls-more"><summary>Python facts JSON</summary><pre class="ls-json">' +
      esc(JSON.stringify(f, null, 2)) + "</pre></details></div>";
    return html;
  }

  function submissionHtml(rec) {
    var s = currentSubmission;
    if (!s || s.run_id !== rec.run_id) return "";
    var label = s.status === "pending" ? "LIVE LIMIT + OCO 已挂单"
      : (s.status === "filled" ? "LIVE 已成交 · OCO 保护中"
      : (s.status === "oco_cancelled" ? "⚠ OCO 已撤销 — 持仓可能无保护"
      : (s.status === "queued" ? "已提交，等待执行"
      : (s.status === "closed" ? "LIVE 已结束"
      : (s.status === "cancelled" ? "LIVE 已撤单"
      : (s.status === "rejected" ? "LIVE 未提交" : s.status))))));
    var cls = s.status === "oco_cancelled" ? "bear"
      : (s.status === "filled" ? "gold"
      : ((s.status === "pending" || s.status === "rejected") ? "warn" : "neutral"));
    var line = "qty " + esc(s.ticket && s.ticket.qty) + " · limit " +
      esc(num(s.ticket && s.ticket.limit_price, 2)) + " · " +
      esc(s.decision_ref || "");
    if (s.order_list_id != null) line += " · orderList " + esc(s.order_list_id);
    if (s.order_id) line += " · order " + esc(s.order_id);
    var listSt = s.list_order_status || s.order_list_status;
    if (listSt) line += " · " + esc(listSt);
    if (s.error) line += " · " + esc(s.error);
    var warnHtml = "";
    if (s.warning) {
      warnHtml += '<div class="notice bad" role="alert" style="margin-top:6px"><b>⚠ 保护告警</b> · ' + esc(s.warning) + '</div>';
    }
    if (s.last_refresh_error) {
      warnHtml += '<div class="notice warn" style="margin-top:6px"><b>状态刷新失败</b> · ' + esc(s.last_refresh_error) + '</div>';
    }
    return '<div class="ls-submission">' + badge(label, cls) + " " + line + warnHtml + "</div>";
  }

  function render(rec) {
    currentRecord = (rec && rec.schema) ? rec : null;
    if (!currentRecord) {
      out.innerHTML = '<div class="empty">还没有 LLM single run 记录。</div>';
      return;
    }
    rec = currentRecord;
    var d = rec.decision || {};
    var status = rec.status || "?";
    var cls = status === "ok" ? "gold" : (status === "invalid" ? "warn" : "neutral");
    var ref = rec.input && rec.input.reference_price;
    var params = (rec.request && rec.request.params) || {};
    var conf = (rec.decision && rec.decision.confidence != null) ? rec.decision.confidence : null;
    var transport = rec.transport || {};
    var effort = transport.kind === "chat_manual" ? ""
      : (params.reasoning_effort ? " · thinking " + params.reasoning_effort : "");
    var modelLabel = transport.kind === "chat_manual" ? "" : (rec.model && rec.model.id || "");
    var transportHtml = transport.kind === "chat_manual"
      ? ' <span class="badge neutral">chat manual</span>'
      : (isLiveLoopRecord(rec) ? ' <span class="badge warn">live loop (automated)</span>' : "");
    var html = '<div class="ls-result">' +
      '<div class="ls-result-head"><div><b>' + esc(rec.symbol) + "</b> · decision as of " +
      esc(ts(rec.decision_as_of_ms)) + " " + badge(status, cls) +
      (ref != null ? ' <span class="badge neutral">reference ' + esc(num(ref, 2)) + "</span>" : "") +
      (conf != null ? ' <span class="badge neutral" title="LLM self-reported; record only, not used in sizing">confidence ' +
        esc(num(conf, 2)) + "</span>" : "") + "</div>" +
      '<span class="small muted">run ' + esc(rec.run_id || "") + (modelLabel ? " · " + esc(modelLabel) : "") +
      esc(effort) + (rec.runtime_ms != null ? " · " + esc(Math.round(rec.runtime_ms / 100) / 10) + "s" : "") +
      transportHtml + "</span></div>";

    if (status === "error") {
      html += '<div class="notice warn"><b>LLM run error</b><br>' + esc(rec.error || "unknown error") + "</div>";
    } else {
      html += orderHtml(rec);
      if (d.rationale) html += '<div class="ls-rationale"><span class="small muted">LLM rationale</span><br>' + esc(d.rationale) + "</div>";
      var val = rec.validation || {};
      if (val.valid === false && val.errors && val.errors.length) {
        html += '<div class="notice warn"><b>Python validation 提醒（不阻断下单）</b><ul><li>' +
          val.errors.map(esc).join("</li><li>") + "</li></ul></div>";
      }
      html += factsHtml(rec);
      html += submissionHtml(rec);
      if (isLiveLoopRecord(rec)) {
        html += '<div class="notice warn">此记录由 LiveLoop 自动产生并管理，已禁用手动 Tools Live OTOCO 提交以避免重复下单。</div>';
      } else if (liveTicketReady(rec)) {
        var acct = (rec.input && rec.input.account_context) || {};
        var an = accountNums(acct);
        html += '<div class="ls-livebar"><button type="button" class="btn sm primary" id="ls-live-submit">提交 Live LIMIT + OCO</button>' +
          '<span class="small muted" title="Frozen in this run account_context">' +
          "risk " + esc(num(an.budget, 2)) + " USDT · cap " + esc(num(an.cap, 2)) +
          " USDT</span>" +
          '<span class="small muted" id="ls-live-note">读取 Live 状态…</span></div>';
      } else if (d.action === "LIMIT") {
        html += '<div class="small muted">这个 LIMIT 缺少可执行数字字段，无法构建 live 单。</div>';
      }
    }
    html += '<details class="ls-more"><summary>LLM raw output</summary><pre class="ls-json">' +
      esc((rec.response && rec.response.raw_text) || "(no raw text)") + "</pre></details>";
    html += '<details class="ls-more"><summary>LLMStrategyInput · provenance · request metadata</summary>' +
      '<pre class="ls-json">' + esc(JSON.stringify({
        provenance: rec.provenance, input_hash: rec.input_hash, prompt_hash: rec.prompt_hash,
        request_hash: rec.request_hash, validation: rec.validation, usage: rec.response && rec.response.usage,
        runtime_ms: rec.runtime_ms, transport: rec.transport, input: rec.input
      }, null, 2)) + "</pre></details>";
    html += '<div class="small muted ls-foot">LLM 原始提案 · Python validation 仅为提醒 · 确认后提交独立 Live LIMIT + OCO（OTOCO），不进入 LiveLoop</div></div>';
    out.innerHTML = html;
    var liveBtn = document.getElementById("ls-live-submit");
    if (liveBtn) liveBtn.onclick = openConfirm;
    updateLiveGate();
  }

  function channelValue() { return (chSel && chSel.value) || "chat_manual"; }

  function updateChannelUi() {
    var chat = channelValue() === "chat_manual";
    btn.textContent = chat ? "准备 chat prompt" : "LLM single run";
    notice.textContent = chat
      ? "不调用 API：生成与 API 相同的 prompt/input；复制到 chat，粘贴回复后导入。"
      : "运行会先拉最新行情、生成市场蒸馏快照与 TimesFM 风险预测，再调用当前配置的 LLM 一次。";
  }

  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) return navigator.clipboard.writeText(text);
    return new Promise(function (resolve, reject) {
      var ta = document.createElement("textarea");
      ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
      document.body.appendChild(ta); ta.select();
      try { document.execCommand("copy") ? resolve() : reject(new Error("copy failed")); }
      catch (e) { reject(e); }
      finally { document.body.removeChild(ta); }
    });
  }

  function renderChatRequest() {
    if (!chatOut) return;
    var q = currentChatRequest;
    if (!q) { chatOut.innerHTML = ""; return; }
    chatOut.innerHTML = '<div class="ls-chat-panel"><div class="ls-chat-head"><b>等待 Chat 回复</b> ' +
      badge("awaiting_chat", "warn") + ' <span class="small muted">request ' + esc(q.request_id) + '</span></div>' +
      '<div class="small muted">decision as of ' + esc(ts(q.decision_as_of_ms)) +
      ' · input ' + esc(String(q.input_hash || "").slice(0, 16)) + '…</div>' +
      pendingSizingHtml(q) +
      '<div class="ls-chat-actions"><button type="button" class="btn sm" id="ls-chat-copy">复制完整 prompt</button> ' +
      '<button type="button" class="btn sm" id="ls-chat-discard" title="丢弃此未导入草稿">丢弃草稿</button></div>' +
      '<textarea id="ls-chat-reply" rows="5" placeholder="粘贴 chat 返回的原始 JSON（不要改写）"></textarea>' +
      '<div class="ls-chat-submit"><button type="button" class="btn sm primary" id="ls-chat-import">导入回复</button>' +
      '<span class="small muted" id="ls-chat-msg"></span></div>' +
      '<details class="ls-more"><summary>查看完整 chat prompt bundle</summary><pre class="ls-json">' +
      esc(q.chat_bundle_text) + "</pre></details></div>";
    document.getElementById("ls-chat-copy").onclick = function () {
      copyText(q.chat_bundle_text).then(function () {
        document.getElementById("ls-chat-msg").textContent = "已复制到剪贴板。";
      }).catch(function (e) { document.getElementById("ls-chat-msg").textContent = "复制失败：" + e; });
    };
    var discBtn = document.getElementById("ls-chat-discard");
    if (discBtn) discBtn.onclick = function () {
      var msg = document.getElementById("ls-chat-msg");
      discBtn.disabled = true;
      fetch("/api/tools/llm-strategy/discard-chat?symbol=" + encodeURIComponent(q.symbol) + "&request_id=" + encodeURIComponent(q.request_id), { method: "POST" })
        .then(readResp).then(function (res) {
          if (!res.ok) { if (msg) msg.textContent = (res.body && res.body.detail) || ("HTTP " + res.status); discBtn.disabled = false; return; }
          currentChatRequest = null;
          renderChatRequest();
          notice.textContent = "已丢弃未导入的 chat 草稿。";
        }).catch(function (e) { if (msg) msg.textContent = String(e && e.message || e); discBtn.disabled = false; });
    };
    document.getElementById("ls-chat-import").onclick = function () {
      var raw = document.getElementById("ls-chat-reply").value;
      var msg = document.getElementById("ls-chat-msg");
      var ib = this;
      if (!raw.trim()) { msg.textContent = "先粘贴 chat 的原始回复。"; return; }
      ib.disabled = true;
      msg.textContent = "导入中…";
      fetch("/api/tools/llm-strategy/import-chat", {
        method: "POST", headers: {"Content-Type": "application/json", Accept: "application/json"},
        body: JSON.stringify({symbol: q.symbol, request_id: q.request_id, raw_text: raw})
      }).then(readResp).then(function (res) {
        if (!res.ok) { msg.textContent = (res.body && res.body.detail) || ("HTTP " + res.status); ib.disabled = false; return; }
        if (sel && sel.value !== q.symbol) { ib.disabled = false; return; }
        currentChatRequest = null; currentSubmission = null;
        notice.textContent = res.body.record.status === "ok"
          ? "Chat 回复已导入：LLM 提案 + Python facts。"
          : "Chat 回复已导入，但 JSON 或 validation 有提醒；可查看结果。";
        renderChatRequest();
        render(res.body.record);
      }).catch(function (e) { msg.textContent = String(e && e.message || e); ib.disabled = false; });
    };
  }

  function readResp(r) {
    return r.text().then(function (txt) {
      var body = null;
      if (txt) {
        try { body = JSON.parse(txt); } catch (e) { body = { detail: txt.slice(0, 240) }; }
      }
      return { ok: r.ok, status: r.status, body: body || {} };
    });
  }

  function getJSON(url) {
    return fetch(url, { headers: { Accept: "application/json" } }).then(readResp);
  }

  function updateLiveGate() {
    var b = document.getElementById("ls-live-submit");
    var note = document.getElementById("ls-live-note");
    if (!b || !note) return;
    if (!liveInfo) { b.disabled = true; note.textContent = "读取 Live 状态…"; return; }
    if (!liveInfo.available) {
      b.disabled = true;
      note.className = "small muted";
      note.textContent = "LIVE 未配置：缺少 Binance credentials。";
      return;
    }
    var recSym = currentRecord && currentRecord.symbol ? String(currentRecord.symbol).toUpperCase() : "";
    var liveMap = (liveInfo.live_sessions || liveInfo.sessions || {});
    var symSess = recSym ? (liveMap[recSym] || null) : null;
    if (symSess && (symSess.running || symSess.stopping || symSess.position || symSess.pending)) {
      b.disabled = true;
      note.className = "small warn";
      note.textContent = "防误触已拦截：" + recSym + " 的 LiveLoop 正在运行（或有在途仓位/挂单），请先到 /live 停止该品种再手动下单。";
      return;
    }
    note.className = "small muted";
    if (currentSubmission && currentSubmission.run_id === currentRecord.run_id) {
      if (currentSubmission.status === "rejected" && currentSubmission.retryable === true) {
        b.disabled = false;
        note.textContent = "上次 submission 已确认没有发出订单，可重试同一张 LIMIT + OCO ticket；仍需二次确认。";
        return;
      } else {
        b.disabled = true;
        note.textContent = "此 run 已有 Live 提交记录；不会重复下单。";
        return;
      }
    }
    b.disabled = false;
    note.textContent = "LIVE OTOCO available · 点击后仍需二次确认";
  }

  function refreshLiveState() {
    getJSON("/api/live").then(function (r) {
      liveInfo = r.ok ? r.body : null;
      updateLiveGate();
    }).catch(function () { liveInfo = null; updateLiveGate(); });
  }

  function confirmBodyHtml(rec) {
    var o = rec.decision.order;
    var s = rec.sizing || {};
    var acct = (rec.input && rec.input.account_context) || {};
    var an = accountNums(acct);
    var errs = (rec.validation && rec.validation.errors) || [];
    var html = '<div class="ls-confirm-grid">' +
      '<span>Side</span><b>' + esc(String(o.side).toUpperCase()) + "</b>" +
      '<span>Limit</span><b class="num">' + esc(num(o.limit_price, 4)) + "</b>" +
      '<span>Stop loss</span><b class="num">' + esc(num(o.stop_loss, 4)) + "</b>" +
      '<span>Take profit</span><b class="num">' + esc(num(o.take_profit, 4)) + "</b>" +
      '<span>Qty</span><b class="num">' + esc(s.qty != null ? s.qty : "—") + "</b>" +
      '<span>Notional</span><b class="num">' + esc(num(s.notional_usdt, 2)) + " USDT</b>" +
      '<span>Risk</span><b class="num">' + esc(num(an.riskPct, 2)) + "% · " + esc(num(an.budget, 2)) + " USDT</b>" +
      '<span>Cap</span><b class="num">' + esc(num(an.cap, 2)) + " USDT</b>" +
      '<span>Est. max loss</span><b class="num">' + esc(num(s.estimated_max_loss_usdt, 2)) + " USDT</b>" +
      '<span>Valid for</span><b>' + esc(o.valid_for_hours) + " h from decision cutoff</b>" +
      "</div>";
    html += '<div class="small muted" style="margin:6px 0 8px">Binance OTOCO：working LIMIT entry 完全成交后，自动挂本单 qty ' +
      esc(s.qty != null ? s.qty : "—") + " 的 OCO（TP " + esc(num(o.take_profit, 4)) + " / SL " +
      esc(num(o.stop_loss, 4)) + "）；已有其他仓位不参与。</div>";
    if (errs.length) {
      html += '<div class="notice warn"><b>Python validation 提醒（不阻断提交）</b><ul class="ls-warn-list"><li>' +
        errs.map(esc).join("</li><li>") + "</li></ul></div>";
    } else {
      html += '<div class="small muted">Python validation 通过。</div>';
    }
    html += '<div class="ls-error" id="ls-confirm-error"></div>';
    return html;
  }

  function openConfirm() {
    if (!currentRecord || !liveTicketReady(currentRecord)) return;
    var dialog = document.getElementById("ls-confirm");
    var body = document.getElementById("ls-confirm-body");
    var ok = document.getElementById("ls-confirm-ok");
    if (!dialog || !body || !ok || typeof dialog.showModal !== "function") return;
    body.innerHTML = confirmBodyHtml(currentRecord);
    ok.disabled = false;
    ok.onclick = submitConfirmed;
    dialog.showModal();
  }

  function submitConfirmed() {
    var rec = currentRecord, dialog = document.getElementById("ls-confirm");
    var ok = document.getElementById("ls-confirm-ok"), err = document.getElementById("ls-confirm-error");
    if (!rec || !dialog) return;
    ok.disabled = true;
    if (err) err.textContent = "";
    fetch("/api/tools/llm-strategy/submit-live", {
      method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ symbol: rec.symbol, run_id: rec.run_id, confirm: true })
    }).then(readResp).then(function (res) {
      if (!res.ok) {
        if (err) err.textContent = (res.body && res.body.detail) || ("HTTP " + res.status);
        ok.disabled = false;
        return;
      }
      dialog.close();
      currentSubmission = res.body.submission || null;
      notice.textContent = "已提交 Live：" + ((currentSubmission && currentSubmission.status) || "queued");
      render(rec);
      refreshLiveState();
    }).catch(function (e) {
      if (err) err.textContent = String(e && e.message || e);
      ok.disabled = false;
    });
  }

  var timer = null;

  function prepareChat() {
    if (!sel.value) return;
    var sq = sizingQuery();
    if (!sq) return;
    var start = Date.now();
    btn.disabled = true; sel.disabled = true;
    if (chSel) chSel.disabled = true;
    notice.textContent = "正在拉最新行情、生成市场蒸馏快照与 TimesFM 风险预测，并准备 chat prompt…";
    timer = window.setInterval(function () {
      notice.textContent = "正在准备 chat prompt… " + Math.floor((Date.now() - start) / 1000) + "s";
    }, 1000);
    fetch("/api/tools/llm-strategy/prepare-chat?symbol=" + encodeURIComponent(sel.value) + sq, { method: "POST" })
      .then(readResp)
      .then(function (res) {
        window.clearInterval(timer); timer = null;
        btn.disabled = false; sel.disabled = false;
        if (chSel) chSel.disabled = false;
        if (!res.ok) {
          notice.textContent = "chat prompt 准备失败：" + ((res.body && res.body.detail) || ("HTTP " + res.status));
          return;
        }
        currentChatRequest = res.body;
        currentSubmission = null;
        notice.textContent = "chat prompt 已准备好。复制到 chat，再把 chat 的原始回复粘贴回来并导入。";
        renderChatRequest();
        if (chatOut) chatOut.scrollIntoView({block: "nearest"});
      }).catch(function (e) {
        window.clearInterval(timer); timer = null;
        btn.disabled = false; sel.disabled = false;
        if (chSel) chSel.disabled = false;
        notice.textContent = "chat prompt 准备失败：" + String(e && e.message || e);
      });
  }

  function loadLatest() {
    var sym = sel.value;
    if (!sym) return;
    getJSON("/api/tools/llm-strategy/latest?symbol=" + encodeURIComponent(sym)).then(function (r) {
      if (!r.ok || sel.value !== sym) return;
      if (!channelInitialized && r.body.channel && chSel) {
        chSel.value = r.body.channel;
        channelInitialized = true;
        updateChannelUi();
      }
      currentSubmission = r.body.submission || null;
      currentChatRequest = r.body.chat_request || null;
      renderChatRequest();
      render(r.body.record);
    }).catch(function () {});
  }

  btn.onclick = function () {
    if (channelValue() === "chat_manual") { prepareChat(); return; }
    if (!sel.value) return;
    var sq = sizingQuery();
    if (!sq) return;
    var start = Date.now();
    btn.disabled = true; sel.disabled = true; if (chSel) chSel.disabled = true;
    notice.textContent = "正在拉最新行情、生成市场蒸馏快照与 TimesFM 风险预测，并调用当前配置的 LLM…";
    timer = window.setInterval(function () {
      notice.textContent = "正在拉最新行情、生成市场蒸馏快照与 TimesFM 风险预测，并调用当前配置的 LLM… " +
        Math.floor((Date.now() - start) / 1000) + "s";
    }, 1000);
    fetch("/api/tools/llm-strategy/single-run?symbol=" + encodeURIComponent(sel.value) + sq, { method: "POST" })
      .then(readResp)
      .then(function (res) {
        window.clearInterval(timer); timer = null;
        btn.disabled = false; sel.disabled = false; if (chSel) chSel.disabled = false;
        if (!res.ok) {
          var msg = (res.body && res.body.detail) || ("HTTP " + res.status);
          notice.textContent = "运行失败：" + msg;
          return;
        }
        if (!currentSubmission || currentSubmission.run_id !== res.body.run_id) currentSubmission = null;
        notice.textContent = res.body.status === "ok"
          ? "已完成：LLM 提案 + Python facts。"
          : "已返回记录；Python validation 提醒不阻断查看/" + "按 LLM 原始单确认提交。";
        render(res.body);
      }).catch(function (e) {
        window.clearInterval(timer); timer = null;
        btn.disabled = false; sel.disabled = false; if (chSel) chSel.disabled = false;
        notice.textContent = "运行失败：" + String(e && e.message || e);
      });
  };
  sel.onchange = function () {
    currentSubmission = null; currentChatRequest = null;
    renderChatRequest(); render(null); loadLatest();
  };
  if (chSel) chSel.onchange = updateChannelUi;
  if (riskInp) riskInp.addEventListener("input", refreshPendingSizing);
  if (capInp) capInp.addEventListener("input", refreshPendingSizing);

  var confirmDialog = document.getElementById("ls-confirm");
  var confirmCancel = document.getElementById("ls-confirm-cancel");
  if (confirmCancel && confirmDialog) {
    confirmCancel.onclick = function () { confirmDialog.close(); };
  }

  var bindingsProm = (window.BSv2 && typeof window.BSv2.getBindings === "function")
    ? window.BSv2.getBindings().then(function (b) { return { ok: true, status: 200, body: b }; }).catch(function () { return { ok: false, status: 0, body: {} }; })
    : (window.__bsBindingsPromise
      ? window.__bsBindingsPromise.then(function (b) { return { ok: true, status: 200, body: b }; }).catch(function () { return { ok: false, status: 0, body: {} }; })
      : getJSON("/api/bindings"));
  bindingsProm.then(function (r) {
    if (!r.ok) return;
    (r.body.symbols || []).forEach(function (s) {
      var o = document.createElement("option"); o.value = s; o.textContent = s; sel.appendChild(o);
    });
    if (Array.prototype.some.call(sel.options, function (o) { return o.value === "BTCUSDT"; })) sel.value = "BTCUSDT";
    else if (sel.options.length) sel.selectedIndex = 0;
    updateChannelUi();
    loadLatest();
    refreshLiveState();
  });

  // Local render hook for checks; it never calls the API.
  window.BSv2LLMStrategy = { render: render, openConfirm: openConfirm };
})();
