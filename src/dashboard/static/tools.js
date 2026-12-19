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

  /* 从最新 Step4 selected decision 带入 entry / tp / sl / direction / symbol（新 dashboard API） */
  function prefillFromDecision() {
    var symNow = sym();
    var q = "?action=enter&limit=1" + (symNow ? "&symbol=" + encodeURIComponent(symNow) : "");
    getJSON("/api/step4/decisions" + q).then(function (d) {
      var row = (d.rows || [])[0];
      if (!row || !row.selected) { note("没有 selected decision（ENTER）；先跑 Step4 决策或换 symbol"); return; }
      var sel = row.selected; var o = sel.order_intent || {};
      var selSym = document.getElementById("q-symbol");
      if (selSym && selSym.value !== row.symbol) {
        if (!Array.prototype.some.call(selSym.options, function (op) { return op.value === row.symbol; })) {
          var opt = document.createElement("option"); opt.value = row.symbol; opt.textContent = row.symbol; selSym.appendChild(opt);
        }
        selSym.value = row.symbol;
      }
      setVal("q-entry", o.entry); setVal("q-sl", o.stop_loss); setVal("q-tp", o.take_profit);
      setDirection(sel.side === "short" ? "SHORT" : "LONG");
      note("已带入 " + row.symbol + " · " + new Date(row.ts).toLocaleString() + " · " + sel.release + " " + sel.side + " · selected (counterfactual)");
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

  // Symbol 选项来自新 dashboard bindings（不再读 /api/health）
  getJSON("/api/step4/bindings").then(function (b) {
    var sel = document.getElementById("q-symbol");
    if (!sel) return;
    (b.symbols || []).forEach(function (symName) {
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
