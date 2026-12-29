/* BinaryStar dashboard — Tools (read-only calculator). */
(function () {
  "use strict";

  var BS = window.BSv2 || {};
  var U = BS.util || {};
  var esc = U.esc || function (v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  };
  var getJSON = BS.getJSON;
  function loadBindings() {
    if (BS.getBindings) return BS.getBindings();
    if (!window.__bsBindingsPromise) {
      window.__bsBindingsPromise = getJSON("/api/bindings").catch(function (e) {
        window.__bsBindingsPromise = null;
        throw e;
      });
    }
    return window.__bsBindingsPromise;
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

  /* 从最新 selected decision 带入 entry / tp / sl / direction / symbol（新 dashboard API） */
  function prefillFromDecision() {
    var symNow = sym();
    var q = "?action=enter&limit=1" + (symNow ? "&symbol=" + encodeURIComponent(symNow) : "");
    getJSON("/api/decisions" + q).then(function (d) {
      var row = (d.rows || [])[0];
      if (!row || !row.selected) { note("没有 selected decision（ENTER）；先生成策略决策或换 symbol"); return; }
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

  // Symbol 选项来自新 dashboard bindings（共享 promise，避免重复并发请求）
  loadBindings().then(function (b) {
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
    }).then(readResp).then(function (res) {
      if (!res.ok) {
        show("计算失败: " + ((res.body && res.body.detail) || ("HTTP " + res.status)));
        return;
      }
      render(res.body);
    }).catch(function (e) { show("计算失败: " + e); });
  };

})();

/* TimesFM ForecastView — read-only risk forecast viewer (no orders, no writes). */
(function () {
  "use strict";
  var BS = window.BSv2 || {};
  var U = BS.util || {};
  var esc = U.esc || function (v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  };
  var getJSON = BS.getJSON;
  function loadBindings() {
    if (BS.getBindings) return BS.getBindings();
    if (!window.__bsBindingsPromise) {
      window.__bsBindingsPromise = getJSON("/api/bindings").catch(function (e) {
        window.__bsBindingsPromise = null;
        throw e;
      });
    }
    return window.__bsBindingsPromise;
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
  var sel = document.getElementById("fv-symbol");
  var refreshButton = document.getElementById("fv-refresh");
  var notice = document.getElementById("fv-notice");
  var body = document.getElementById("fv-body");
  var chartHost = document.getElementById("fv-chart");
  if (!sel || !refreshButton || !notice || !body || !chartHost) return;

  function num(v, digits) {
    return (v == null || !isFinite(Number(v))) ? "—" : Number(v).toFixed(digits == null ? 2 : digits);
  }
  function pct(v, digits) {
    return (v == null || !isFinite(Number(v))) ? "—" : Number(v).toFixed(digits == null ? 2 : digits) + "%";
  }
  function ts(v) {
    if (!v) return "—";
    return new Date(Number(v)).toISOString().replace("T", " ").slice(0, 16) + " UTC";
  }
  function kv(label, value) {
    return '<div class="kv"><span>' + esc(label) + "</span><b>" + value + "</b></div>";
  }
  function levelText(level) {
    if (!level) return "—";
    return esc(num(level.center, 2)) + " · " + esc(num(level.dist_atr, 2)) + " ATR · strength " + esc(num(level.strength, 2));
  }
  function clusterList(rows) {
    if (!rows || !rows.length) return '<span class="muted">无簇</span>';
    return rows.map(function (x) {
      return esc(num(x.price, 2)) + " · " + esc(num(x.distance_atr, 2)) + " ATR · intensity " + esc(num(x.intensity, 2));
    }).join("<br>");
  }

  function render(r) {
    var f = r.freshness || {};
    var isLatest = !!f.is_latest;
    var head = '<div class="notice ' + (isLatest ? "" : "warn") + '">' +
      "<b>" + esc(r.symbol) + " · 只读预测视图</b><br>" +
      "预测基准时点（1h bar 收盘）" + esc(ts(f.forecast_information_cutoff_ms || f.latest_forecast_as_of_ms)) +
      " · 最新 1h bar " + esc(ts(f.latest_1h_bar_ts_ms)) +
      " · lag " + (f.lag_hours == null ? "—" : esc(num(f.lag_hours, 1)) + "h") +
      (isLatest ? " · <span class=\"badge gold\">已对齐最新 bar</span>"
                : " · <span class=\"badge warn\">不是最新 bar</span>") +
      (f.market_data_age_hours != null ? "<br><span class=\"small muted\">data age " + esc(num(f.market_data_age_hours, 1)) + "h</span>" : "") +
      "</div>";

    if (!r.targets || !r.targets.length) {
      body.innerHTML = head + '<div class="empty">没有 forecast targets。</div>';
      return;
    }
    var rows = r.targets.map(function (t) {
      var res = t.research || {};
      var state = '<span class="badge ' + esc(res.severity || "neutral") + '" title="' + esc(res.caveat || "") + '">' +
        esc(res.verdict_label || res.verdict || "—") + "</span>";
      if (!t.available) {
        return '<tr><td data-label="目标">' + esc(t.label) + '</td><td colspan="5" data-label="状态"><span class="badge neutral">不可用</span> ' +
          esc(t.reason || "") + "</td></tr>";
      }
      var d = t.display || {};
      var unit = d.unit === "high_low_span_pct" ? "未来最高/最低−1（%）" : "每小时 RMS 波动率（%）";
      var strong = res.pinball_improvement_vs_best_strong_pct;
      var compare = "";
      if (strong != null) {
        var baseline = String(res.best_strong_baseline || "HAR").toUpperCase();
        compare = Math.abs(strong) < 0.05
          ? "与 " + baseline + " 持平"
          : strong < 0
            ? "比 " + baseline + " 少错 " + num(Math.abs(strong), 1) + "%"
            : "比 " + baseline + " 多错 " + num(strong, 1) + "%";
      }
      return '<tr><td data-label="目标"><b>' + esc(t.label) + '</b><br><span class="small muted">' + esc(unit) +
        "</span></td>" +
        '<td class="num" data-label="低 q10">' + esc(pct(d.q10)) + "</td>" +
        '<td class="num" data-label="中位 q50">' + esc(pct(d.q50)) + "</td>" +
        '<td class="num" data-label="高 q90">' + esc(pct(d.q90)) + "</td>" +
        '<td class="num" data-label="历史80%区间命中">' + esc(pct(res.coverage_80 == null ? null : res.coverage_80 * 100, 1)) +
        (compare ? '<br><span class="small muted">' + esc(compare) + "</span>" : "") + "</td>" +
        '<td data-label="研究状态">' + state + "</td></tr>";
    }).join("");
    var table = '<div class="table-wrap"><table class="table"><thead><tr>' +
      "<th>目标</th><th class=\"num\">低 q10</th><th class=\"num\">中位 q50</th><th class=\"num\">高 q90</th>" +
      "<th class=\"num\">历史80%区间命中</th><th>研究状态</th></tr></thead><tbody>" + rows + "</tbody></table></div>";
    var legend = '<div class="small muted" style="margin-top:6px">' +
      "range = 未来最高价/最低价−1（大小，不是方向，也不是上下价格边界）；vol = 未来已实现波动率（每小时 RMS）。" +
      "历史覆盖/强基线来自研究评估，不是本次预测的保证。</div>";

    var context = "";
    var c = r.context;
    if (c) {
      context += '<div class="divider"></div><div class="card-head"><h3>当前市场背景 · as of ' + esc(ts(c.as_of_ts)) +
        '</h3><span class="small muted">与预测独立的市场快照，不作为预测输入</span></div>' +
        '<div class="grid grid-2">' +
        '<div>' +
        kv("Last price", esc(num(c.last_price, 2))) +
        kv("ATR percentile", esc(num(c.atr_percentile, 1))) +
        kv("Nearest support", levelText(c.nearest_support)) +
        kv("Nearest resistance", levelText(c.nearest_resistance)) +
        "</div><div>" +
        kv("Prior-day VAH", esc(num((c.prior_day || {}).vah, 2))) +
        kv("Prior-day VAL", esc(num((c.prior_day || {}).val, 2))) +
        kv("Prior-day POC", esc(num((c.prior_day || {}).poc, 2))) +
        "</div></div>";
      var liq = c.liquidation_estimates || {};
      context += '<div class="card-head" style="margin-top:10px"><h3>Estimated liquidation clusters</h3>' +
        '<span class="small muted">合成估算，不是实际强平；intensity 只在同侧比较</span></div>';
      if (liq.available) {
        context += '<div class="grid grid-2"><div>' + kv("下方 long_liquidation", clusterList(liq.long_liquidation)) +
          "</div><div>" + kv("上方 short_liquidation", clusterList(liq.short_liquidation)) + "</div></div>";
      } else {
        context += '<div class="notice warn">无可用清算估算：' + esc(liq.reason || "not available") +
          '<br><span class="small muted">现有 observation 若在配置更新前生成，需要重建后才会带这个字段。</span></div>';
      }
    } else {
      context = '<div class="notice warn">没有可用的当前市场背景快照。</div>';
    }

    var notes = (r.notices || []).map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("");
    body.innerHTML = head + table + legend + context +
      '<div class="notice" style="margin-top:10px"><ul style="margin:0;padding-left:18px">' + notes + "</ul></div>";
  }

  function loadForecast(doneMessage) {
    var symbol = sel.value;
    if (!symbol) return;
    var doneText = typeof doneMessage === "string" ? doneMessage : "";
    notice.textContent = "读取已保存预测…";
    if (window.BSv2ForecastChart) window.BSv2ForecastChart.clear(chartHost, "读取图表…");
    getJSON("/api/tools/forecast?symbol=" + encodeURIComponent(symbol)).then(function (r) {
      if (sel.value !== symbol) return;
      render(r);
      return getJSON("/api/tools/forecast/chart?symbol=" + encodeURIComponent(symbol) + "&bars=168").then(function (c) {
        if (sel.value !== symbol) return;
        window.BSv2ForecastChart.render(chartHost, c);
        notice.textContent = doneText;
      }).catch(function (e) {
        if (sel.value !== symbol) return;
        window.BSv2ForecastChart.clear(chartHost, "图表读取失败：" + String(e && e.message || e));
        notice.textContent = doneText;
      });
    }).catch(function (e) {
      if (sel.value !== symbol) return;
      notice.textContent = "读取失败：" + String(e && e.message || e);
      body.innerHTML = '<div class="empty">无法读取 forecast。</div>';
      window.BSv2ForecastChart.clear(chartHost, "无法读取图表。");
    });
  }

  refreshButton.onclick = function () {
    var symbol = sel.value;
    if (!symbol) return;
    refreshButton.disabled = true;
    sel.disabled = true;
    notice.textContent = "正在拉取行情并生成最新预测…（首次加载模型可能需要十几秒）";
    fetch("/api/tools/forecast/refresh?symbol=" + encodeURIComponent(symbol), { method: "POST" })
      .then(readResp)
      .then(function (res) {
        refreshButton.disabled = false;
        sel.disabled = false;
        if (!res.ok) {
          notice.textContent = "生成失败：" + ((res.body && res.body.detail) || ("HTTP " + res.status));
          return;
        }
        loadForecast(res.body.status === "already_latest"
          ? "已是最新 1h bar 的预测。"
          : "已生成：仍是同一套 immutable forecast artifact。");
      }).catch(function (e) {
        refreshButton.disabled = false;
        sel.disabled = false;
        notice.textContent = "生成失败：" + String(e && e.message || e);
      });
  };
  sel.onchange = function () { loadForecast(); };
  loadBindings().then(function (b) {
    (b.symbols || []).forEach(function (symName) {
      var o = document.createElement("option");
      o.value = symName; o.textContent = symName; sel.appendChild(o);
    });
    if (Array.prototype.some.call(sel.options, function (o) { return o.value === "BTCUSDT"; })) {
      sel.value = "BTCUSDT";
    } else if (sel.options.length) {
      sel.selectedIndex = 0;
    }
    loadForecast();
  }).catch(function (e) { notice.textContent = "读取 symbol 列表失败：" + String(e && e.message || e); });
})();
