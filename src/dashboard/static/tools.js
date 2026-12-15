/* BinaryStar dashboard — Tools (read-only calculator). */
(function () {
  "use strict";

  var BS = window.BSv2 || {};
  var U = BS.util || {};
  var esc = U.esc || function (v) { return String(v == null ? "" : v); };
  var getJSON = BS.getJSON;

  var direction = "LONG";

  function setDirection(dir) {
    direction = String(dir || "LONG").toUpperCase();
    Array.prototype.forEach.call(document.querySelectorAll("#q-direction button"), function (x) {
      x.classList.toggle("on", x.getAttribute("data-dir") === direction);
    });
  }
  Array.prototype.forEach.call(document.querySelectorAll("#q-direction button"), function (b) {
    b.onclick = function () { setDirection(b.getAttribute("data-dir")); };
  });

  function sym() {
    var el = document.getElementById("q-symbol");
    return el ? (el.value || "") : "";
  }
  function setVal(id, v) {
    var el = document.getElementById(id);
    if (el && v != null) el.value = String(v);
  }
  function note(msg) {
    var el = document.getElementById("q-prefill-note");
    if (el) el.textContent = msg || "";
  }

  /* 从最新（有订单的）决策带入 entry / tp / sl / direction / symbol */
  function prefillFromDecision() {
    var symNow = sym();
    var load = symNow ? Promise.resolve(symNow) : getJSON("/api/health").then(function (h) {
      return (h.supported_symbols || [])[0] || "";
    });
    load.then(function (symbol) {
      if (!symbol) { note("没有可用 symbol"); return; }
      return getJSON("/api/history/" + encodeURIComponent(symbol) + "?limit=10").then(function (d) {
        var rows = d.runs || [];
        var pick = null;
        for (var i = 0; i < rows.length; i++) { if (rows[i].chosen && rows[i].chosen.order) { pick = rows[i]; break; } }
        if (!pick) { note("最近 10 条决策都是 HOLD（无订单）"); return; }
        var o = pick.chosen.order;
        var sel = document.getElementById("q-symbol");
        if (sel && symNow !== symbol) {
          sel.value = symbol;
        }
        setVal("q-entry", o.entry);
        setVal("q-sl", o.sl);
        setVal("q-tp", o.tp);
        setDirection(o.direction || "LONG");
        var t = new Date(pick.generated_at);
        var when = isNaN(t.getTime()) ? pick.generated_at : t.toLocaleString([], { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
        note("已带入 " + symbol + " · " + when + " · " + pick.chosen.strategy_id + " " + (o.direction || "") + " " + (o.kind || ""));
      });
    }).catch(function (e) { note("带入失败：" + String(e && e.message || e)); });
  }

  function num(id) {
    var v = parseFloat((document.getElementById(id).value || "").trim());
    return isFinite(v) ? v : null;
  }

  function show(msg) {
    document.getElementById("q-notice").textContent = msg || "";
  }

  function kv(label, value) {
    return '<div class="kv"><span>' + esc(label) + "</span><b>" + value + "</b></div>";
  }

  function render(r) {
    var box = document.getElementById("q-result");
    var rows = [
      kv("Qty", esc(r.qty)),
      kv("Notional", "$" + Number(r.notional || 0).toFixed(2)),
      kv("Max loss", '<span style="color:var(--bear)">$' + Number(r.max_loss || 0).toFixed(2) + "</span>"),
    ];
    if (r.symbol) {
      rows.push(kv("Symbol", esc(r.symbol) + (r.symbol_configured
        ? " · 精度 " + esc(r.precision_qty) + " · 最小 " + esc(r.min_order_qty)
        : ' <span class="small muted">（未配置，按显示精度）</span>')));
    }
    if (r.sl_delta_pct != null) {
      rows.push(kv("SL 距离", Number(r.sl_delta).toFixed(2) + "（" + Number(r.sl_delta_pct).toFixed(2) + "%）"));
    }
    if (r.profit != null) {
      rows.push(kv("Profit (TP)", '<span style="color:var(--bull)">$' + Number(r.profit).toFixed(2) + "</span>"));
    }
    if (r.rr != null) rows.push(kv("RR", Number(r.rr).toFixed(2)));
    if (r.leverage != null) rows.push(kv("Leverage", Number(r.leverage).toFixed(2) + "x"));
    box.className = "";
    box.innerHTML = rows.join("") +
      (r.notes && r.notes.length
        ? '<div class="notice">' + r.notes.map(esc).join("<br>") + "</div>"
        : "");
  }

  var prefillBtn = document.getElementById("q-prefill");
  if (prefillBtn) prefillBtn.onclick = prefillFromDecision;

  // Symbol 选项（来自配置的 supported_symbols）
  getJSON("/api/health").then(function (h) {
    var sel = document.getElementById("q-symbol");
    if (!sel) return;
    (h.supported_symbols || []).forEach(function (symName) {
      var o = document.createElement("option");
      o.value = symName; o.textContent = symName;
      sel.appendChild(o);
    });
  }).catch(function () {});

  document.getElementById("q-calc").onclick = function () {
    var entry = num("q-entry");
    var sl = num("q-sl");
    var tp = num("q-tp");
    var risk = num("q-risk");

    if (entry == null || entry <= 0) return show("Entry 必须 > 0");
    if (sl == null || sl <= 0) return show("Stop loss 必须 > 0");
    if (risk == null || risk <= 0) return show("Risk 必须 > 0");

    show("");
    var payload = { entry: entry, sl: sl, direction: direction, risk_usdt: risk };
    if (tp != null) payload.tp = tp;
    if (sym()) payload.symbol = sym();

    fetch("/api/tools/qty", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }).then(function (r) {
      return r.json().then(function (d) { return { ok: r.ok, status: r.status, body: d }; });
    }).then(function (res) {
      if (!res.ok) {
        show("计算失败: " + (res.body.detail || res.status));
        return;
      }
      render(res.body);
    }).catch(function (e) { show("计算失败: " + e); });
  };

})();
