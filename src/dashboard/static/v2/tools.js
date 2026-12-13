/* BinaryStar dashboard v2 — Tools (read-only calculator). */
(function () {
  "use strict";

  var BS = window.BSv2 || {};
  var U = BS.util || {};
  var esc = U.esc || function (v) { return String(v == null ? "" : v); };
  var getJSON = BS.getJSON;

  var direction = "LONG";

  Array.prototype.forEach.call(document.querySelectorAll("#q-direction button"), function (b) {
    b.onclick = function () {
      direction = b.getAttribute("data-dir");
      Array.prototype.forEach.call(document.querySelectorAll("#q-direction button"), function (x) {
        x.classList.toggle("on", x === b);
      });
    };
  });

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
      kv("Max loss", "$" + Number(r.max_loss || 0).toFixed(2)),
      kv("SL distance", Number(r.sl_delta || 0).toFixed(4) + " (" + Number(r.sl_delta_pct || 0).toFixed(2) + "%)"),
      kv("Fee / unit", Number(r.fee_per_unit || 0).toFixed(6)),
    ];
    if (r.rr != null) rows.push(kv("RR", Number(r.rr).toFixed(2)));
    if (r.leverage != null) rows.push(kv("Leverage", Number(r.leverage).toFixed(2) + "x"));
    if (r.precision_qty != null) rows.push(kv("Precision / min", esc(r.precision_qty) + " / " + esc(r.min_order_qty)));
    box.className = "";
    box.innerHTML = rows.join("") +
      (r.notes && r.notes.length
        ? '<div class="notice">' + r.notes.map(esc).join("<br>") + "</div>"
        : "");
  }

  document.getElementById("q-calc").onclick = function () {
    var entry = num("q-entry");
    var sl = num("q-sl");
    var tp = num("q-tp");
    var risk = num("q-risk");
    var symbol = (document.getElementById("q-symbol").value || "").trim();

    if (entry == null || entry <= 0) return show("Entry 必须 > 0");
    if (sl == null || sl <= 0) return show("Stop loss 必须 > 0");
    if (risk == null || risk <= 0) return show("Risk 必须 > 0");

    show("");
    var payload = { entry: entry, sl: sl, direction: direction, risk_usdt: risk };
    if (tp != null) payload.tp = tp;
    if (symbol) payload.symbol = symbol;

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

  if (getJSON) {
    getJSON("/api/v2/health").then(function (h) {
      var el = document.getElementById("t-dataroot");
      if (el) el.textContent = h.data_root || "—";
    }).catch(function () {});
  }
})();
