/* BinaryStar dashboard — Decision detail: Order / Outcome / Actions / Read / Live vs audit / Trace. */
(function () {
  "use strict";

  var BS = window.BSv2 || {};
  var U = BS.util || {};
  var esc = U.esc || function (v) { return String(v == null ? "" : v); };
  var kindBadge = BS.kindBadge || function (k, p) {
    return '<span class="badge neutral">' + esc(k || "—") + "</span>" +
      (p != null ? " " + Number(p).toFixed(2) + "R" : "");
  };

  var root = document.getElementById("decision-root");
  if (!root) return;
  var filename = root.getAttribute("data-filename");

  function badge(text, cls) {
    return '<span class="badge ' + cls + '">' + esc(text) + "</span>";
  }
  function macroCls(m) {
    return m === "TREND_UP" ? "bull" : m === "TREND_DOWN" ? "bear"
      : (m === "RANGE" || m === "COILING") ? "warn" : "neutral";
  }
  function microCls(m) {
    if (!m) return "neutral";
    m = String(m);
    return m.indexOf("LONG") === 0 ? "bull" : m.indexOf("SHORT") === 0 ? "bear" : "neutral";
  }
  function num(v) {
    if (v == null) return null;
    var n = Number(v);
    return isFinite(n) ? n : null;
  }
  function money(v) {
    var n = num(v);
    return n == null ? "—" : n.toLocaleString(undefined, { maximumFractionDigits: 2 });
  }
  function rfmt(v) {
    var n = num(v);
    return n == null ? "—" : (n >= 0 ? "+" : "") + n.toFixed(2) + "R";
  }
  function fmtTime(iso) {
    if (!iso) return "—";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return String(iso);
    return d.toLocaleString([], {
      year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
    });
  }
  function kv(label, valueHtml) {
    return '<div class="kv"><span>' + esc(label) + "</span><b>" + valueHtml + "</b></div>";
  }

  /* 退出类型（规则模拟的 outcome 区用） */
  function exitInfo(order, res) {
    if (!res) return { label: "—", cls: "neutral" };
    if (!res.filled) return { label: "未成交（no_fill）", cls: "neutral" };
    var reason = String(res.exit_reason || "");
    if (reason === "tp") return { label: "TP 止盈", cls: "bull" };
    if (reason === "sl") {
      var improved = order && (order.direction === "SHORT"
        ? num(res.exit_price) < num(order.sl)
        : num(res.exit_price) > num(order.sl));
      return improved ? { label: "追踪止损（锁利）", cls: "warn" } : { label: "初始止损", cls: "bear" };
    }
    if (reason === "open") return { label: "未平仓（open）", cls: "warn" };
    if (reason === "timeout") return { label: "超时平仓（旧规则）", cls: "neutral" };
    return { label: String(reason).toUpperCase() || "—", cls: "neutral" };
  }

  /* 价格 lane：TP / Entry / SL / Exit */
  function laneHtml(order, res) {
    if (!order) return "";
    var vals = [order.tp, order.entry, order.sl, res && res.exit_price]
      .filter(function (v) { return num(v) != null; })
      .map(Number);
    if (vals.length < 2) return "";
    var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
    var span = hi - lo || 1;
    function pct(v) { return ((Number(v) - lo) / span) * 100; }
    function dot(v, cls, title) {
      if (num(v) == null) return "";
      var p = Math.max(2, Math.min(98, pct(v)));
      return '<span class="lane-dot ' + cls + '" style="left:' + p.toFixed(1) + '%" title="' +
        esc(title + " " + money(v)) + '"></span>';
    }
    return '<div class="lane-row">' +
      '<span class="lane-lbl tp">TP ' + money(order.tp) + "</span>" +
      '<div class="lane"><div class="lane-track"></div>' +
        dot(order.tp, "tp", "TP") +
        dot(order.entry, "entry", "Entry") +
        dot(order.sl, "sl", "SL") +
        dot(res && res.exit_price, "exit", "Exit") +
      "</div>" +
      '<span class="lane-lbl sl">SL ' + money(order.sl) + "</span>" +
      "</div>";
  }

  function copyText(text) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text);
        return;
      }
    } catch (e) { /* fall through */ }
    try {
      var ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
    } catch (e) { /* ignore */ }
  }

  function chainRow(label, value) {
    if (!value) {
      return '<div class="chain-row"><span class="k-lbl">' + esc(label) + '</span><span class="muted">—</span></div>';
    }
    return '<div class="chain-row"><span class="k-lbl">' + esc(label) + "</span>" +
      '<span class="k-val">' + esc(value) + "</span>" +
      '<button class="copy-btn k-copy" data-copy="' + esc(value) + '">复制</button></div>';
  }
  function verRow(label, used, current, stale) {
    var val = used == null ? "—" : esc(String(used));
    if (stale) val += ' <span class="badge warn">旧版本</span>';
    if (current != null && !stale && used != null && String(current) !== String(used)) {
      val += ' <span class="small muted">（当前 ' + esc(String(current)) + "）</span>";
    }
    return '<div class="chain-row"><span class="k-lbl">' + esc(label) + '</span><span class="k-val">' + val + "</span></div>";
  }

  function render(d) {
    var read = d.read || {};
    var symbol = d._symbol || "";
    var chosen = d.chosen;
    var order = (chosen && chosen.order) || null;
    var res = (chosen && chosen.result) || {};
    var ref = num(d.reference_price);
    var ex = exitInfo(order, res);
    var audit = d.audit || null;
    var meta = d.read_meta || {};
    var cur = (d.versions || {}).current || {};
    var stale = (d.versions || {}).stale || {};
    var live = d.live_trades || [];

    /* ── Header ── */
    var kind = d.kind || (chosen ? (res.exit_reason || "open") : "hold");
    var reBtn = d.status !== "hold"
      ? ' <button class="btn sm" id="d-reaudit" title="用当前 forward 数据重新模拟本决策（必要时补拉 history）">↻ 重跑 audit</button>'
      : "";
    document.getElementById("d-header").innerHTML =
      '<div class="dec-head">' +
        '<span class="dec-symbol">' + esc(symbol) + "</span>" +
        '<span class="dec-time">' + esc(fmtTime(d.generated_at)) + "</span>" +
        '<span class="dec-badges">' +
          badge("macro " + (read.macro || "—"), macroCls(read.macro)) +
          badge("micro " + (read.micro || "—"), microCls(read.micro)) +
          (read.macro_confidence ? badge("conf " + read.macro_confidence, "gold") : "") +
        "</span>" +
        '<span class="dec-result">' +
          kindBadge(kind, res.pnl_r) +
        "</span>" +
      "</div>" +
      '<div class="dec-meta">' +
        (chosen
          ? badge(chosen.strategy_id, "gold") + badge((order && order.kind || "").toUpperCase(), "neutral") +
            badge(chosen.direction, microCls(chosen.direction))
          : '<span class="muted">未产生订单（HOLD）</span>') +
        (ref != null ? '<span class="dec-sub">当时价 ' + money(ref) + "</span>" : "") +
        (d.decided_at ? '<span class="dec-sub">决策于 ' + esc(fmtTime(d.decided_at)) + "</span>" : "") +
        '<span class="spacer"></span>' + reBtn +
      "</div>";

    /* ── 版本提示 ── */
    var banner = document.getElementById("d-banner");
    var staleParts = [];
    if (stale.strategy) staleParts.push("策略版本");
    if (stale.read) staleParts.push("read（model/prompt/visual）");
    if (stale.distill) staleParts.push("distill");
    if (banner) {
      banner.innerHTML = staleParts.length
        ? '<div class="ds-banner"><span class="badge warn">来自旧版本</span> <span class="small">' +
          esc(staleParts.join(" · ")) + ' 已变化 —— 去 <a href="/run">Run 页</a> 重跑 decision/audit。</span></div>'
        : "";
    }
    var rb = document.getElementById("d-reaudit");
    if (rb) rb.onclick = function () { reaudit(); };

    /* ── Order ── */
    var orderBox = document.getElementById("d-order");
    if (!order) {
      orderBox.innerHTML = '<span class="muted">—（HOLD：没有下单）</span>';
    } else {
      var risk = num(order.entry) != null && num(order.sl) != null
        ? Math.abs(num(order.entry) - num(order.sl)) : null;
      orderBox.innerHTML =
        laneHtml(order, res) +
        '<div class="kv-grid" style="margin-top:10px">' +
          kv("方向", badge(order.direction || "—", microCls(order.direction))) +
          kv("类型", esc((order.kind || "").toUpperCase())) +
          kv("Entry", money(order.entry)) +
          kv("TP", '<span style="color:var(--bull)">' + money(order.tp) + "</span>") +
          kv("SL（初始）", '<span style="color:var(--bear)">' + money(order.sl) + "</span>") +
          kv("RR", order.rr != null ? Number(order.rr).toFixed(2) : "—") +
          kv("Risk（1R）", risk != null ? money(risk) : "—") +
          kv("当时价", ref != null ? money(ref) : "—") +
        "</div>";
    }

    /* ── Outcome（audit 规则模拟） ── */
    var outBox = document.getElementById("d-outcome");
    var auditButtons = "";
    if (!chosen) {
      outBox.innerHTML = '<span class="muted">HOLD — 没有订单，无成交、无 audit。</span>' + auditButtons;
    } else if (!audit) {
      outBox.innerHTML =
        '<div class="kv-grid">' +
          kv("状态", kindBadge("open")) +
          kv("说明", '<span class="small muted">' + (d.status === "open"
            ? "audit 未落盘：open（已成交没碰 TP/SL）或 pending（forward 数据不够）"
            : "—") + "</span>") +
        "</div>" + auditButtons;
    } else {
      var improved = ex.label === "追踪止损（锁利）";
      outBox.innerHTML =
        '<div class="kv-grid">' +
          kv("状态", res.filled ? badge("已成交", "bull") : badge("未成交", "neutral")) +
          kv("退出原因", badge(ex.label, ex.cls)) +
          kv("Entry", money(res.entry_price)) +
          kv("Exit", money(res.exit_price)) +
          kv("PnL", '<span class="' + (res.pnl_r >= 0 ? "text-ok" : "text-bad") + '">' + rfmt(res.pnl_r) + "</span>") +
          kv("MAE / MFE", (res.mae_r != null ? Number(res.mae_r).toFixed(2) + "R / " + Number(res.mfe_r).toFixed(2) + "R" : "—")) +
          kv("Bars held / to fill", (res.bars_held != null ? res.bars_held : "—") + " / " + (res.bars_to_fill != null ? res.bars_to_fill : "—")) +
          kv("确定于", audit.created_at ? esc(fmtTime(audit.created_at)) : "—") +
        "</div>" +
        (improved
          ? '<div class="notice dec-note">初始 SL ' + money(order && order.sl) + " → 追踪止损把止损移到 <b>" +
            money(res.exit_price) + "</b>，锁利 <b>" + rfmt(res.pnl_r) + "</b>。</div>"
          : "") + auditButtons;
    }

    /* ── Actions（仲裁前各策略动作） ── */
    var actBox = document.getElementById("d-actions");
    if (actBox) {
      var actions = d.actions || [];
      actBox.innerHTML = actions.length ? actions.map(function (a) {
        var o = a.order || {};
        var isChosen = chosen && chosen.strategy_id === a.strategy_id;
        var body = a.hold
          ? '<span class="badge neutral">HOLD</span> <span class="small muted">' + esc(a.reason || "—") + "</span>"
          : '<span class="badge ' + microCls(o.direction) + '">' + esc((o.direction || "") + " " + (o.kind || "")) + "</span>" +
            ' <span class="mono small">e=' + esc(o.entry) + " tp=" + esc(o.tp) + " sl=" + esc(o.sl) + " rr=" + esc(o.rr) + "</span>" +
            (a.reason ? ' <span class="small muted">' + esc(a.reason) + "</span>" : "");
        return '<div class="kv"><span>' + esc(a.strategy_id) +
          (isChosen ? ' <span class="badge gold">chosen</span>' : "") + '</span><b style="font-weight:500">' + body + "</b></div>";
      }).join("") : '<span class="muted">—</span>';
    }

    /* ── Read ── */
    document.getElementById("d-read").innerHTML =
      '<div class="row" style="gap:8px;margin-bottom:8px">' +
        badge("macro " + (read.macro || "—"), macroCls(read.macro)) +
        badge("micro " + (read.micro || "—"), microCls(read.micro)) +
        (read.macro_confidence ? badge("conf " + read.macro_confidence, "gold") : "") +
      "</div>" +
      '<p class="muted" style="margin:0">' + esc(read.reasoning || "—") + "</p>";

    /* ── Live vs audit ── */
    var liveBox = document.getElementById("d-live");
    if (liveBox) {
      if (!live.length) {
        liveBox.innerHTML = '<span class="muted">没有引用本决策的实盘成交' +
          (d.status === "open" ? "（当前未定：open / pending）。" : "（未走 live，或尚未平仓）。") + "</span>";
      } else {
        var html = '<div class="kv-grid">' +
          kv("audit（规则模拟）", audit && audit.outcome
            ? '<span class="mono">' + esc(audit.outcome.exit_reason || "—") + " @ " + money(audit.outcome.exit_price) +
              '</span> · <b class="' + (audit.outcome.pnl_r >= 0 ? "text-ok" : "text-bad") + '">' + rfmt(audit.outcome.pnl_r) + "</b>"
            : '<span class="muted">—</span>') +
          kv("live（真实成交）", '<span class="mono">' + esc(live[0].exit_reason || "—") + " @ " + money(live[0].exit_price) +
            '</span> · <b class="' + (live[0].pnl_r >= 0 ? "text-ok" : "text-bad") + '">' + rfmt(live[0].pnl_r) + "</b>") +
          "</div>" +
          '<div class="small muted" style="margin:6px 0 2px">entry / SL / TP 与订单一致；exit / pnl 的差异来自真实滑点与成交细节。</div>' +
          '<table class="table"><thead><tr><th>平仓时间</th><th>策略</th><th>方向</th>' +
          '<th class="num">Entry</th><th class="num">Exit</th><th class="num">SL</th><th class="num">TP</th>' +
          '<th class="num">Qty</th><th class="num">P&amp;L R</th><th>原因</th></tr></thead><tbody>' +
          live.map(function (t) {
            var cls = t.exit_reason === "tp" ? "bull" : t.exit_reason === "sl" ? "bear" : "neutral";
            return "<tr>" +
              '<td class="num">' + esc(fmtTime(t.closed_at)) + "</td>" +
              "<td>" + esc(t.strategy_id || "—") + "</td>" +
              "<td>" + badge(t.direction || "—", microCls(t.direction)) + "</td>" +
              '<td class="num">' + money(t.entry) + "</td>" +
              '<td class="num">' + money(t.exit_price) + "</td>" +
              '<td class="num">' + money(t.sl) + "</td>" +
              '<td class="num">' + money(t.tp) + "</td>" +
              '<td class="num">' + esc(t.qty != null ? t.qty : "—") + "</td>" +
              '<td class="num ' + (t.pnl_r >= 0 ? "ok" : "bad") + '">' + rfmt(t.pnl_r) + "</td>" +
              "<td>" + badge(t.exit_reason || "—", cls) + "</td></tr>";
          }).join("") + "</tbody></table>";
        liveBox.innerHTML = html;
      }
    }

    /* ── Trace ── */
    var trace = document.getElementById("d-trace");
    if (trace) {
      var timeline = [];
      timeline.push("决策 bar：" + fmtTime(d.generated_at));
      if (d.decided_at) timeline.push("决策时刻（bar 收盘）：" + fmtTime(d.decided_at));
      if (audit) {
        timeline.push("audit 确定：" + fmtTime(audit.created_at) +
          (audit.forward ? "（forward " + fmtTime(new Date(audit.forward.start_ms).toISOString()) +
            " → " + fmtTime(new Date(audit.forward.end_ms).toISOString()) + "）" : ""));
      }
      if (live.length) timeline.push("live 平仓：" + fmtTime(live[live.length - 1].closed_at));
      var stratList = Object.keys(d.strategies || {}).map(function (k) {
        return k + "=" + d.strategies[k];
      }).join(" · ");
      trace.innerHTML =
        '<div class="small muted" style="margin-bottom:4px">链路 key（可点击复制 → 回溯/复用）</div>' +
        chainRow("feature", d.feature_key) +
        chainRow("read", d.read_key) +
        chainRow("decision", d._run_id || d.key) +
        chainRow("audit", d.audit_key) +
        '<div class="divider"></div>' +
        '<div class="small muted" style="margin-bottom:4px">版本</div>' +
        verRow("distill", meta.distill_version, cur.distill_version, stale.distill) +
        verRow("model", meta.model, cur.read && cur.read.model, stale.read) +
        verRow("prompt", meta.prompt_hash, cur.read && cur.read.prompt_hash, stale.read) +
        verRow("visual", meta.visual_hash, cur.read && cur.read.visual_hash, stale.read) +
        verRow("read_ver", meta.read_version, cur.read && cur.read.read_version, stale.read) +
        chainRow("strategies", stratList) +
        chainRow("exit_policy", d.exit_policy_hash || (audit && audit.exit_policy_hash) || "") +
        '<div class="divider"></div>' +
        '<div class="small muted" style="margin-bottom:4px">时间线</div>' +
        timeline.map(function (x) {
          return '<div class="chain-row"><span class="k-lbl">·</span><span class="k-val small">' + esc(x) + "</span></div>";
        }).join("");
      trace.querySelectorAll(".copy-btn").forEach(function (b) {
        b.onclick = function () {
          copyText(b.getAttribute("data-copy") || "");
          var old = b.textContent;
          b.textContent = "已复制";
          setTimeout(function () { b.textContent = old; }, 900);
        };
      });
    }
  }

  /* ── re-audit 单点 ── */
  function reaudit() {
    var btn = document.getElementById("d-reaudit");
    if (btn) { btn.disabled = true; btn.textContent = "重跑中…"; }
    var d = current;
    var sym = (d && d._symbol) || "";
    fetch("/api/audits/run?symbol=" + encodeURIComponent(sym) +
      "&decision_key=" + encodeURIComponent(filename), { method: "POST" })
      .then(function (r) { return r.json().then(function (b) { return { ok: r.ok, status: r.status, body: b }; }); })
      .then(function (res) {
        var msg;
        if (!res.ok) {
          msg = "重跑失败：" + (res.body.detail || res.status);
        } else {
          var b = res.body;
          if (b.status === "resolved") {
            msg = "已解析（" + (b.written ? "新写入 audit" : "复用已有 audit") + "）" + (b.key ? "：" + b.key : "");
          } else if (b.status === "hold") {
            msg = "HOLD — 没有订单，无需 audit。";
          } else {
            msg = "仍为 " + (b.status || "未定") + "：forward 数据不够（可先跑 history 补数据）。";
          }
        }
        return load().then(function () { notice(msg); });
      })
      .catch(function (e) { notice("重跑失败：" + String(e && e.message || e)); });
  }
  function notice(html) {
    var el = document.getElementById("d-outcome");
    if (!el) return;
    var box = document.getElementById("d-banner");
    if (box) box.innerHTML = '<div class="ds-banner">' + esc(html) + "</div>";
  }

  var current = null;
  function load() {
    return fetch("/api/decisions/" + encodeURIComponent(filename))
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) { current = d; render(d); })
      .catch(function (e) {
        document.getElementById("d-header").innerHTML =
          '<div class="notice">加载失败: ' + esc(String(e)) + "</div>";
      });
  }
  load();
})();
