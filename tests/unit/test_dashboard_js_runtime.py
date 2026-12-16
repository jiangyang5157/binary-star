"""Run the JS against stub DOMs to catch runtime wiring regressions.

`node --check` only validates syntax; it cannot see a ReferenceError from a
helper that was accidentally deleted (which blanked every page once).
"""
import shutil
import subprocess
from pathlib import Path

import pytest

NODE = shutil.which("node")
APP_JS = Path(__file__).resolve().parents[2] / "src" / "dashboard" / "static" / "app.js"

HARNESS = r"""
process.on("uncaughtException", (e) => { console.error(e && e.stack || e); process.exit(1); });
process.on("unhandledRejection", (e) => { console.error(e && e.stack || e); process.exit(1); });

function makeEl() {
  return {
    innerHTML: "", textContent: "", className: "", style: {}, onclick: null,
    setAttribute() {}, setAttributeNS() {}, getAttribute() { return null; },
    querySelectorAll() { return []; }, querySelector() { return null; },
    appendChild() {}, removeChild() {}, firstChild: null, clientWidth: 600,
    addEventListener() {},
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
  };
}
const elements = {};
global.window = global;
global.addEventListener = () => {};
global.document = {
  getElementById(id) { return elements[id] || (elements[id] = makeEl()); },
  createElementNS() { return makeEl(); },
  querySelectorAll() { return []; },
  addEventListener() {},
};
global.location = { pathname: "/" };
global.setInterval = () => 0;
global.setTimeout = () => 0;
global.EventSource = undefined;
const health = {
  daemon: { running: true, symbols: ["XAUTUSDT"], uptime_seconds: 60, pid: 1, risk_per_trade: 0.01 },
  pulse: { age_seconds: 10, interval_minutes: 2 },
  data_root: "data", version: "26.12.12", supported_symbols: ["XAUTUSDT"],
};
const gate = {
  all_sources: ["flow"],
  symbols: [{
    symbol: "XAUTUSDT", price: 3709, atr: 1.2, regime: "ranging",
    confluence_score: 0.2, threshold: 0.34, direction: "BEARISH",
    gate_result: "SKIPPED", gate_reason: "BELOW_THRESHOLD",
    signals: [], sources: ["flow"], cooldown_active: false,
    position: { net_qty: 0.5, entry_price: 3700, tp_price: 3720, sl_price: 3690, active_orders: 2 },
  }],
};
global.fetch = (url) => {
  const u = String(url);
  const data = u.indexOf("health") !== -1 ? health
    : u.indexOf("gate") !== -1 ? gate
    : { series: {}, events: [] };
  return Promise.resolve({ ok: true, json: () => Promise.resolve(data) });
};
require(process.argv[2]);
console.log("loaded");
"""


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_app_js_loads_and_renders_with_stub_dom(tmp_path):
    harness = tmp_path / "harness.js"
    harness.write_text(HARNESS, encoding="utf-8")
    proc = subprocess.run(
        [NODE, str(harness), str(APP_JS)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    assert "loaded" in proc.stdout


LIVE_JS = Path(__file__).resolve().parents[2] / "src" / "dashboard" / "static" / "live.js"

LIVE_HARNESS = r'''const appPath = process.argv[2];
const livePath = process.argv[3];
process.on("uncaughtException", (e) => { console.error(e && e.stack || e); process.exit(1); });
process.on("unhandledRejection", (e) => { console.error(e && e.stack || e); process.exit(1); });

const elements = {};
function makeEl(id) {
  const el = {
    id, _html: "", children: [], style: {}, className: "", textContent: "",
    onclick: null, clientWidth: 600,
    setAttribute() {}, setAttributeNS() {}, getAttribute() { return null; },
    removeAttribute() {}, addEventListener() {},
    querySelectorAll() { return []; }, querySelector() { return null; },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    appendChild(c) { this.children.push(c); return c; },
    removeChild(c) { const i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); return c; },
    get firstChild() { return this.children[0] || null; },
  };
  Object.defineProperty(el, "innerHTML", {
    get() { return this._html; },
    set(v) {
      this._html = v;
      // Rebuilding the symbol cards recreates their sparkline SVGs in the browser.
      if (this.id === "live-symbols") {
        Object.keys(elements).forEach(function (k) {
          if (k.indexOf("spark-") === 0) delete elements[k];
        });
      }
    },
  });
  return el;
}
global.window = global;
global.addEventListener = () => {};
global.document = {
  getElementById(id) { if (!elements[id]) elements[id] = makeEl(id); return elements[id]; },
  createElementNS(ns, name) { return makeEl("svg:" + name); },
  querySelectorAll() { return []; },
  addEventListener() {},
};
global.location = { pathname: "/live" };
global.setInterval = () => 0;
global.EventSource = undefined;

const health = { daemon: { running: true, symbols: ["XAUTUSDT"], uptime_seconds: 60, pid: 1, risk_per_trade: 0.01 },
  pulse: { age_seconds: 10, interval_minutes: 2 }, data_root: "data", version: "26.12.12",
  supported_symbols: ["XAUTUSDT"] };
const gate = { symbols: [{
  symbol: "XAUTUSDT", price: 3709, macro: "TREND_DOWN", micro: "SHORT_LIMIT", confidence: "medium",
  reasoning: "price below EMAs",
  actions: [
    { strategy_id: "vp_trend", hold: false, direction: "SHORT", order: { kind: "limit", entry: 3710, tp: 3690, sl: 3715, rr: 4.0 }, reason: "" },
    { strategy_id: "vp_range", hold: true, direction: null, order: null, reason: "macro TREND_DOWN not in ['RANGE']" },
  ],
  chosen: { strategy_id: "vp_trend", direction: "SHORT", order: { kind: "limit", entry: 3710, tp: 3690, sl: 3715, rr: 4.0 } },
  run_id: "20261214_094509", key: "abc123def456", loop_running: true,
  kind: "tp", result: { filled: true, exit_reason: "tp", pnl_r: 1.8 },
  generated_at: new Date(Date.now() - 20 * 60000).toISOString(),
  last_trade: { closed_at: new Date(Date.now() - 40 * 60000).toISOString(), decision_key: "oldkey000001",
    strategy_id: "vp_trend", direction: "SHORT", entry: 3710, exit_price: 3690.4, pnl_r: 1.77, exit_reason: "tp" },
  loop_updated_at: new Date().toISOString(), loop_error: "",
  loop_events: [
    { tick: 40, price: 3709, event: "hold", detail: { reason: "no decision" } },
    { tick: 41, price: 3565.25, event: "enter", detail: { direction: "LONG", entry: 3565.25, tp: 3594.01, sl: 3550.87 } },
  ],
  position: { net_qty: 0, status: "pending", direction: "LONG", entry_price: 3565.25, tp_price: 3594.01,
    sl_price: 3550.87, active_orders: 1, strategy_id: "vp_trend", decision_key: "dec999",
    decision_ts: Date.now() - 50 * 60000 } }] };
global.fetch = (url) => {
  const u = String(url);
  const data = u.indexOf("health") !== -1 ? health
    : u.indexOf("gate") !== -1 ? gate
    : { series: {}, events: [] };
  return Promise.resolve({ ok: true, json: () => Promise.resolve(data) });
};

require(appPath);
require(livePath);

setTimeout(() => {
  const html = (elements["live-symbols"] || {})._html || "";
  const need = ["XAUTUSDT", "TREND_DOWN", "SHORT_LIMIT", "vp_trend", "SHORT limit",
                "连接正常", "查看决策", "/decisions/abc123def456",
                "TP 止盈", "+1.80R", "最近平仓（live）", "+1.77R", "oldkey000001",
                "PENDING", "LONG limit", "已等", "/decisions/dec999", "下次", "enter"];
  for (const token of need) {
    if (html.indexOf(token) === -1) {
      console.error("live card missing: " + token + "\n" + html.slice(0, 600));
      process.exit(1);
    }
  }
  console.log("ok");
}, 120);
'''


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_live_js_renders_new_symbol_card(tmp_path):
    """The Live card shows the new decision data (read/actions/chosen/loop/run)."""
    # (legacy sparkline test replaced: the card no longer renders signals/confluence)
    harness = tmp_path / "live_harness.js"
    harness.write_text(LIVE_HARNESS, encoding="utf-8")
    proc = subprocess.run(
        [NODE, str(harness), str(APP_JS), str(LIVE_JS)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


LOGS_JS = Path(__file__).resolve().parents[2] / "src" / "dashboard" / "static" / "logs.js"

LOGS_HARNESS = r'''const logsPath = process.argv[2];
process.on("uncaughtException", (e) => { console.error(e && e.stack || e); process.exit(1); });
process.on("unhandledRejection", (e) => { console.error(e && e.stack || e); process.exit(1); });

const elements = {};
function makeEl(id) {
  const el = {
    id, _html: "", children: [], style: {}, className: "", textContent: "", value: "",
    onclick: null, checked: false,
    setAttribute() {}, setAttributeNS() {}, getAttribute() { return null; },
    removeAttribute() {}, addEventListener() {},
    querySelectorAll() { return []; }, querySelector() { return null; },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    appendChild(c) { this.children.push(c); return c; },
    removeChild(c) { return c; },
  };
  Object.defineProperty(el, "innerHTML", {
    get() { return this._html; },
    set(v) { this._html = v; },
  });
  return el;
}
global.window = global;
global.addEventListener = () => {};
global.document = {
  getElementById(id) { if (!elements[id]) elements[id] = makeEl(id); return elements[id]; },
  createElement() { return makeEl("el"); },
  createElementNS() { return makeEl("svg"); },
  querySelectorAll() { return []; },
  addEventListener() {},
};
global.location = { pathname: "/logs" };
global.setInterval = () => 0;
global.EventSource = undefined;

const now = new Date().toISOString();
const logsData = {
  logs: [
    { ts: now, level: "error", component: "job", event: "done", kind: "evolve", symbol: "XAUTUSDT", returncode: -9, elapsed_ms: 7200 },
    { ts: now, level: "error", component: "read", event: "error", symbol: "BTCUSDT", model: "deepseek-flash", error: "HTTP 504", decision_ts: 1797213600000, run_id: "r1" },
    { ts: now, level: "error", component: "live", event: "error", symbol: "XAUTUSDT", error: "boom" },
    { ts: now, level: "info", component: "audit", event: "outcome", symbol: "XAUTUSDT", decision_ts: 1797213600000, decision_key: "abc123def456", exit_reason: "tp", pnl_r: 1.8, run_id: "r2" },
    { ts: now, level: "info", component: "read", event: "call", symbol: "XAUTUSDT", model: "deepseek-flash", elapsed_ms: 5200, macro: "TREND_DOWN", micro: "SHORT_LIMIT", decision_ts: 1797213600000, run_id: "r1" },
    { ts: now, level: "info", component: "live", event: "hold", symbol: "XAUTUSDT", px: 3685.58, reason: "no decision" },
    { ts: now, level: "info", component: "live", event: "hold", symbol: "XAUTUSDT", px: 3647.85, reason: "no decision" },
  ],
  summary: {
    now, window_minutes: 1440,
    last: {
      server: { ts: now, version: "26.12.12", commit: "0ee12d33", port: 8091, data_root: "data" },
      live: { ts: now, event: "hold", symbol: "XAUTUSDT" },
      read: { ts: now, event: "call", symbol: "XAUTUSDT" },
      audit: { ts: now, event: "done", symbol: "XAUTUSDT", resolved: 6, open: 1, pending: 1, hold: 2, written: 6, elapsed_ms: 900 },
      job: { ts: now, kind: "audit", event: "done", symbol: "XAUTUSDT", returncode: 0, elapsed_ms: 1200 },
    },
    counts: { live: 3, read: 2, audit: 1 }, levels: { info: 4, warn: 0, error: 2 },
    errors: 2, warnings: 0,
    error_samples: [{ ts: now, level: "error", component: "live", event: "error", symbol: "XAUTUSDT", error: "boom" }],
    read: { calls: 1, errors: 1, fallbacks: 0, avg_ms: 5200, max_ms: 5200 },
  },
  live: { running: ["XAUTUSDT"], dry_run: true },
  components: ["history", "feature", "read", "decision", "audit", "patch", "live", "server", "job"],
};
global.BSv2 = {
  util: { esc: (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])) },
  getJSON: (url) => Promise.resolve(logsData),
};

require(logsPath);

setTimeout(() => {
  const health = (elements["log-health"] || {})._html || "";
  const body = (elements["l-body"] || {})._html || "";
  // 新 4 卡：状态 / 异常（error 与 warn 分开、各自可点）/ LLM 读盘 / 最近任务（JOB + 最近审计）
  const needHealth = ["状态", "LIVE 运行中", "dry-run", "服务启动", "最近 live hold",
                      "异常 · 24h", "error <b>2</b>", "warn <b>0</b>", 'data-lvl="error"', 'data-lvl="warn"', "boom",
                      "LLM 读盘 · 24h", "1 次", "失败 1", "保守回退 0", "平均 5.2s", "最慢 5.2s",
                      "最近任务", "audit · done", "XAUTUSDT", "成功（rc=0）"];
  // 状态卡不再重复版本/commit/数据根（侧栏已有）
  if (health.indexOf("v26.12.12") !== -1 || health.indexOf("commit 0ee12d33") !== -1) {
    console.error("status card should not repeat version/commit");
    process.exit(1);
  }
  // 卡片不再可点/不再自动滚动；最近任务只显示 job（不混审计 written）；fallback 有解释 tooltip
  if (health.indexOf("data-filter") !== -1) {
    console.error("health cards should not be clickable filters");
    process.exit(1);
  }
  if (health.indexOf("written 6") !== -1 || health.indexOf("最近审计") !== -1) {
    console.error("task card should not mix audit info");
    process.exit(1);
  }
  if (health.indexOf("保守回退（fallback）") === -1) {
    console.error("fallback tooltip missing");
    process.exit(1);
  }
  for (const token of needHealth) {
    if (health.indexOf(token) === -1) {
      console.error("health card missing: " + token + "\n" + health.slice(0, 1600));
      process.exit(1);
    }
  }
  // 自动刷新默认关闭（模板不再 checked；localStorage 无值 → 保持关）
  if (elements["l-auto"] && elements["l-auto"].checked) {
    console.error("l-auto should default unchecked");
    process.exit(1);
  }
  const needBody = ["READ deepseek-flash", "5.2s", "TREND_DOWN / SHORT_LIMIT", "AUDIT TP", "+1.80R",
                    "abc123def456", "READ error", "HTTP 504", "run r1", "HOLD", "px 3,685.58", "boom", "×2",
                    "Job evolve done", "被强制停止（rc=-9 · SIGKILL）"];
  for (const token of needBody) {
    if (body.indexOf(token) === -1) {
      console.error("log row missing: " + token + "\n" + body.slice(0, 1200));
      process.exit(1);
    }
  }
  console.log("ok");
}, 150);
'''


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_logs_js_renders_health_and_rows(tmp_path):
    """Logs page: health cards from summary + readable rows + repeat grouping."""
    harness = tmp_path / "logs_harness.js"
    harness.write_text(LOGS_HARNESS, encoding="utf-8")
    proc = subprocess.run(
        [NODE, str(harness), str(LOGS_JS)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


PERF_JS = Path(__file__).resolve().parents[2] / "src" / "dashboard" / "static" / "performance.js"

PERF_HARNESS = r'''const appPath = process.argv[2];
const perfPath = process.argv[3];
process.on("uncaughtException", (e) => { console.error(e && e.stack || e); process.exit(1); });
process.on("unhandledRejection", (e) => { console.error(e && e.stack || e); process.exit(1); });

const elements = {};
function makeEl(id) {
  const el = {
    id, _html: "", children: [], style: {}, className: "", textContent: "", value: "",
    attrs: {}, onclick: null, clientWidth: 700,
    setAttribute(k, v) { this.attrs[k] = v; },
    setAttributeNS() {}, getAttribute(k) { return this.attrs[k] == null ? null : this.attrs[k]; },
    removeAttribute() {}, _listeners: {}, addEventListener(type, fn) { this._listeners[type] = fn; },
    querySelectorAll() { return []; }, querySelector() { return null; },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    appendChild(c) { this.children.push(c); return c; },
    removeChild(c) { const i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); return c; },
    get firstChild() { return this.children[0] || null; },
  };
  Object.defineProperty(el, "innerHTML", {
    get() { return this._html; },
    set(v) { this._html = v; },
  });
  return el;
}
global.window = global;
global.addEventListener = () => {};
global.document = {
  getElementById(id) { if (!elements[id]) elements[id] = makeEl(id); return elements[id]; },
  createElement(tag) { return makeEl(tag); },
  createElementNS(ns, name) { return makeEl("svg:" + name); },
  querySelectorAll() { return []; },
  addEventListener() {},
};
global.location = { pathname: "/performance" };
global.setInterval = () => 0;
global.EventSource = undefined;

const trades = [
  { time: "2026-12-14T02:00:00+00:00", symbol: "XAUTUSDT", strategy_id: "vp_trend", key: "k_tp",
    rr: 2.0, opinion: "BEARISH", confidence: "high", is_filled: true, tp_sl_result: "TP_HIT",
    pnl_pct: 1.8, status: "resolved", exit_reason: "tp" },
  { time: "2026-12-14T03:00:00+00:00", symbol: "XAUTUSDT", strategy_id: "vp_trend", key: "k_sl",
    rr: 2.0, opinion: "BULLISH", confidence: "medium", is_filled: true, tp_sl_result: "SL_HIT",
    pnl_pct: -1.2, status: "resolved", exit_reason: "sl" },
  { time: "2026-12-14T04:00:00+00:00", symbol: "XAUTUSDT", strategy_id: "vp_trend", key: "k_nf",
    rr: 2.0, opinion: "BEARISH", confidence: "medium", is_filled: false, tp_sl_result: "NO_FILL",
    pnl_pct: null, status: "resolved", exit_reason: "no_fill" },
  { time: "2026-12-14T05:00:00+00:00", symbol: "XAUTUSDT", strategy_id: "vp_range", key: "k_open",
    rr: 2.0, opinion: "BULLISH", confidence: "medium", is_filled: null, tp_sl_result: "OPEN",
    pnl_pct: null, status: "open", exit_reason: null },
];
const decisions = trades.concat([
  { time: "2026-12-14T01:00:00+00:00", symbol: "XAUTUSDT", strategy_id: null, key: "k_hold",
    rr: null, opinion: "NEUTRAL", confidence: "low", is_filled: null, tp_sl_result: "HOLD",
    pnl_pct: null, status: "hold", exit_reason: null },
]);
const perf = {
  net_pnl_pct: 0.6, win_rate: 50.0, max_drawdown_pct: 1.2, calmar_ratio: 0.5,
  total_sessions: 4, total_audited: 4, total_filled: 2, total_wins: 1, total_losses: 1,
  equity_curve: [{ time: "2026-12-14T02:00:00+00:00", cumulative_pnl_pct: 1.8 },
                 { time: "2026-12-14T03:00:00+00:00", cumulative_pnl_pct: 0.6 }],
  strategies: ["vp_range", "vp_trend"], unit: "R", source: "backtest",
  by_strategy: { vp_trend: { orders: 3, fills: 2, wins: 1, losses: 1, win_rate: 50.0, avg_r: 0.3, total_r: 0.6 } },
  by_confidence: {
    high: { decisions: 1, orders: 1, resolved: 1, closed: 1, wins: 1, losses: 0, win_rate: 100.0, avg_r: 1.8, total_r: 1.8 },
    medium: { decisions: 3, orders: 3, resolved: 2, closed: 1, wins: 0, losses: 1, win_rate: 0.0, avg_r: -1.2, total_r: -1.2 },
    low: { decisions: 1, orders: 0, resolved: 0, closed: 0, wins: 0, losses: 0, win_rate: null, avg_r: null, total_r: 0.0 },
  },
};
global.fetch = (url) => {
  const u = String(url);
  let data;
  if (u.indexOf("/api/performance") !== -1) data = perf;
  else if (u.indexOf("scope=decisions") !== -1) data = { trades: decisions };
  else if (u.indexOf("/api/trades") !== -1) data = { trades: trades };
  else data = {};
  return Promise.resolve({ ok: true, json: () => Promise.resolve(data) });
};

elements["p-show-hold"] = makeEl("p-show-hold"); elements["p-show-hold"].checked = false;
require(appPath);
require(perfPath);

setTimeout(() => {
  const svg = elements["p-scatter"];
  const circles = () => svg.children.filter((c) => String(c.id || "").indexOf("svg:circle") === 0);
  const body = (elements["t-body"] || {})._html || "";
  const legend = () => (elements["p-hold-legend"] || {}).textContent || "";
  const problems = [];
  // ① 默认 HOLD 隐藏：只画 4 个有 order 的点；无灰点；图例计数 + 已隐藏
  if (circles().length !== trades.length) problems.push("default circles=" + circles().length + " want " + trades.length);
  const fills0 = circles().map((c) => c.attrs.fill);
  if (fills0.indexOf("#3fb968") === -1) problems.push("no green (tp) bubble");
  if (fills0.indexOf("#e2574c") === -1) problems.push("no red (sl) bubble");
  if (fills0.indexOf("none") === -1) problems.push("no hollow bubble");
  if (fills0.indexOf("#6f8098") !== -1) problems.push("HOLD should be hidden by default");
  if (legend().indexOf("HOLD（未下单）· 1 个") === -1 || legend().indexOf("已隐藏") === -1) problems.push("legend hidden: " + legend());
  // x = time：TP(02:00) 与 SL(03:00) 的 cx 不同；y = 信心：high 在 medium 上方
  const byFill = (f) => circles().filter((c) => c.attrs.fill === f)[0];
  const cTp = byFill("#3fb968"), cSl = byFill("#e2574c");
  if (!(Number(cTp.attrs.cx) < Number(cSl.attrs.cx))) problems.push("cx not chronological");
  if (!(Number(cTp.attrs.cy) < Number(cSl.attrs.cy))) problems.push("high not above medium");
  if (body.indexOf("high") === -1 || body.indexOf("TP") === -1) problems.push("table missing conf/result");
  // ② 勾选「显示 HOLD」→ 5 个点：HOLD 小灰点（r=2.6 / opacity=0.35），low 在 medium 下方；图例显示已显示
  elements["p-show-hold"].checked = true;
  elements["p-show-hold"]._listeners.change();
  if (circles().length !== decisions.length) problems.push("show-hold circles=" + circles().length + " want " + decisions.length);
  const cHold = byFill("#6f8098");
  if (!cHold) problems.push("no hold dot after toggle");
  else {
    if (cHold.attrs.r !== "2.6" || String(cHold.attrs["fill-opacity"]) !== "0.35") problems.push("hold dot style: r=" + cHold.attrs.r + " op=" + cHold.attrs["fill-opacity"]);
    if (!(Number(cHold.attrs.cy) > Number(cSl.attrs.cy))) problems.push("low not below medium");
  }
  if (legend().indexOf("已显示") === -1) problems.push("legend shown: " + legend());
  // By strategy / By confidence 分解表
  const ps = (elements["ps-body"] || {})._html || "";
  const pc = (elements["pc-body"] || {})._html || "";
  if (ps.indexOf("vp_trend") === -1 || ps.indexOf("50.0%") === -1) problems.push("by-strategy table missing");
  ["high", "medium", "low", "100.0%", "0.0%", "1.80R", "-1.20R", "—"].forEach((t) => {
    if (pc.indexOf(t) === -1) problems.push("by-confidence table missing: " + t);
  });
  if (problems.length) { console.error(problems.join("; ")); process.exit(1); }
  console.log("ok");
}, 150);
'''

@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_performance_js_scatter_is_time_x_confidence_y(tmp_path):
    """Decision quality：x=时间、y=信心；气泡颜色/大小=|P&L|；空心=未命中；HOLD 默认隐藏（图例带计数），勾选后小灰点。"""
    harness = tmp_path / "perf_harness.js"
    harness.write_text(PERF_HARNESS, encoding="utf-8")
    proc = subprocess.run([NODE, str(harness), str(APP_JS), str(PERF_JS)],
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


RUN_JS = Path(__file__).resolve().parents[2] / "src" / "dashboard" / "static" / "run.js"

RUN_HARNESS = r'''const appPath = process.argv[2];
const runPath = process.argv[3];
process.on("uncaughtException", (e) => { console.error(e && e.stack || e); process.exit(1); });
process.on("unhandledRejection", (e) => { console.error(e && e.stack || e); process.exit(1); });

const elements = {};
function makeEl(id) {
  const el = {
    id, _html: "", children: [], style: {}, className: "", textContent: "", value: "",
    checked: false, disabled: false, onclick: null, clientWidth: 700,
    setAttribute() {}, setAttributeNS() {}, getAttribute() { return null; },
    removeAttribute() {}, addEventListener() {},
    querySelectorAll(sel) {
      if (sel === ".grid-row") return this.children.slice();
      if (sel === "button[data-patch]") return this._patchBtns || [];
      return [];
    },
    querySelector() { return null; },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    appendChild(c) { this.children.push(c); return c; }, removeChild(c) { return c; },
    firstChild: null,
    insertAdjacentHTML(pos, html) {
      this._html += html;
      const vals = [];
      String(html).replace(/value="([^"]*)"/g, (_, v) => { vals.push(v); return _; });
      const row = makeEl("row");
      row.querySelector = (sel) => sel === ".g-key" ? { value: vals[0] || "" }
        : sel === ".g-vals" ? { value: vals[1] || "" } : null;
      this.children.push(row);
    },
    get lastElementChild() { return this.children[this.children.length - 1] || null; },
  };
  Object.defineProperty(el, "innerHTML", {
    get() { return this._html; },
    set(v) {
      this._html = v;
      this.children = [];
      // History rows carry 查看 buttons: expose them so 查看 click flows can be simulated.
      if (this.id === "j-history") {
        const btns = [];
        String(v).replace(/<button[^>]*data-patch="([^"]*)"[^>]*>/g, (_, id) => {
          const b = makeEl("patch-btn");
          b.getAttribute = (k) => (k === "data-patch" ? id : null);
          btns.push(b); return _;
        });
        this._patchBtns = btns;
      }
    },
  });
  return el;
}
global.window = global;
global.addEventListener = () => {};
global.document = {
  getElementById(id) { if (!elements[id]) elements[id] = makeEl(id); return elements[id]; },
  createElement(tag) { return makeEl(tag); },
  createElementNS(ns, name) { return makeEl("svg:" + name); },
  querySelectorAll(sel) {
    if (sel === "#r-strategies input:checked") return [{ value: "vp_trend" }, { value: "vp_range" }];
    return [];
  },
  addEventListener() {},
};
global.location = { pathname: "/run" };
global.setInterval = () => 0;
const confirmMsgs = [];
global.confirm = (m) => { confirmMsgs.push(String(m)); return true; };
global.EventSource = undefined;

const health = { supported_symbols: ["XAUTUSDT", "BTCUSDT"], data_root: "mock", version: "26.12.12" };
const plan = {
  symbol: "XAUTUSDT", ts: 1797220800000, ts_iso: "2026-12-14T04:00:00+00:00",
  strategies: ["vp_trend", "vp_range"], window_ok: true, needs_history: false,
  would_call_llm: 0,
  feature: { key: "fkey123456789", exists: true },
  read: { key: "rkey123456789", exists: true, model: "deepseek-flash" },
  decision: { key: "dkey123456789", exists: true },
};
const run = {
  run_id: "dkey123456789", ts: 1797220800000, ts_iso: "2026-12-14T04:00:00+00:00",
  symbol: "XAUTUSDT", strategies: ["vp_trend", "vp_range"],
  feature_key: "fkey123456789", read_key: "rkey123456789", decision_key: "dkey123456789",
  reused: { feature: true, read: true, decision: true }, llm_called: false, would_call_llm: 0,
  read: { macro: "TREND_DOWN", micro: "SHORT_LIMIT", macro_confidence: "medium", reasoning: "bearish retest" },
  actions: [
    { strategy_id: "vp_trend", hold: false, direction: "SHORT", order: { direction: "SHORT", kind: "limit", entry: 3604, tp: 3594, sl: 3612, rr: 2.0 }, reason: "" },
    { strategy_id: "vp_range", hold: true, direction: null, order: null, reason: "macro TREND_DOWN not in ['RANGE']" },
  ],
  chosen: { strategy_id: "vp_trend", direction: "SHORT", order: { direction: "SHORT", kind: "limit", entry: 3604, tp: 3594, sl: 3612, rr: 2.0 } },
};
const auditStatus = {
  running: false, symbol: "XAUTUSDT", decisions: 10, hold: 2, orders: 8, resolved: 6,
  pending: 0, open: 2, up_to_date: true, total: 8, output: "",
  kinds: { tp: 2, sl: 1, no_fill: 3, open: 2, hold: 2 }, policy_hash: "abcd1234ef56",
};
const selection = {
  decisions: 10, orders: 8, audits: 6, closed: 5, total_decisions: 10, range_decisions: 10,
  used: 10, train: 7, test: 3,
  skipped_stale: 0, skipped_window: 0, orders_unresolved: 0,
  range: { from: null, to: null, all: true },
  split: { train: 7, test: 3, train_closed: 6, test_closed: 3 },
  min_fills: 5, min_fills_test: 2, margin: 1.0,
  exit_policy_hash: "016b9f2cdeadbeef",
};
const thresholds = { min_fills: 5, min_fills_test: 2, margin: 1.0 };
const appliedOk = {
  strategy: { structural_buffer_atr: { old: 0.75, new: 1.5 } },
  exit: { trail_distance_r: { old: 1.0, new: 2.0 } },
  files: ["config/strategies/vp_trend/config.yaml", "config/symbols/XAUTUSDT.yaml"],
  new_strategy_version: "sv2abc",
  new_exit_policy_hash: "hash1234deadbeef",
  applied_at: "2026-12-15T12:05:00+00:00",
  scope: { strategy: "global", exit: "symbol:XAUTUSDT" },
};
const patches = {
  symbol: "XAUTUSDT",
  selection: selection,
  thresholds: thresholds,
  patches: [
    { run_id: "20261215_120000", symbol: "XAUTUSDT", strategy: "vp_trend", mode: "grid",
      grid_source: "manual", accepted: true, created_at: "2026-12-15T12:00:00+00:00",
      elapsed_ms: 2400, fragile: false, thresholds: thresholds, selection: selection,
      reason: "accepted: beats baseline",
      baseline: { train: { orders: 5, fills: 5, closed: 4, total_r: 1.68, win_rate: 0.5 },
        test: { orders: 3, fills: 3, closed: 2, total_r: 0.5, win_rate: 0.5 } },
      chosen: { strategy: { structural_buffer_atr: 1.5 }, exit: { trail_distance_r: 2.0 } },
      chosen_source: "grid",
      candidates: [
        { source: "grid", strategy: { structural_buffer_atr: 1.5 }, exit: { trail_distance_r: 2.0 },
          train: { orders: 5, fills: 5, closed: 4, total_r: 4.44, win_rate: 0.5 }, fitness: 4.44 },
        { strategy: { structural_buffer_atr: 2.5 }, exit: {},
          train: { orders: 5, fills: 3, closed: 2, total_r: 1.0 }, fitness: null },
      ],
      test_result: { orders: 3, fills: 3, closed: 2, total_r: 1.8, win_rate: 0.5 },
      patch: { strategy: { structural_buffer_atr: 1.5 }, exit_policy: { trail_distance_r: 2.0 } },
      applied: null },
    { run_id: "20261214_180000", strategy: "vp_trend", mode: "grid", accepted: false,
      created_at: "2026-12-14T18:00:00+00:00",
      reason: "rejected: overfit", baseline: { train: {}, test: {} }, chosen: {}, test_result: {}, patch: {}, applied: null },
  ],
};
const audits = { symbol: "XAUTUSDT", audits: [
  { run_id: "dkey123456789", key: "akey1", decision_key: "dkey123456789", ts: 1797213600000,
    exit_reason: "tp", pnl_r: 1.8, filled: true, bars_held: 4,
    strategy_id: "vp_trend", direction: "SHORT" },
] };
const urls = [];
const calls = [];
let applyFails = 1;
global.fetch = (url, opts) => {
  const u = String(url);
  const method = (opts && opts.method) || "GET";
  urls.push(u);
  calls.push({ url: u, method });
  let data = {}, ok = true, status = 200;
  if (u.indexOf("/api/health") !== -1) data = health;
  else if (u.indexOf("/api/run/plan/") !== -1) data = plan;
  else if (u.indexOf("/api/run/") !== -1) data = run;
  else if (u.indexOf("/api/audits/status") !== -1) data = auditStatus;
  else if (u.indexOf("/api/audits/run") !== -1) data = { started: false, up_to_date: true };
  else if (u.indexOf("/api/audit-history/") !== -1) data = audits;
  else if (u.indexOf("/apply") !== -1) {
    if (applyFails > 0) {
      applyFails -= 1;
      ok = false; status = 409;
      data = { detail: "配置在评估后已变化，请重新运行 evolution" };
    } else {
      data = { ok: true, run_id: "20261215_120000", applied: appliedOk };
    }
  }
  else if (u.indexOf("/api/patches/") !== -1) data = patches;
  else if (u.indexOf("/api/jobs/status") !== -1) data = { running: false, kind: "evolve", returncode: 0, output: "ok done" };
  else if (u.indexOf("/api/jobs/run") !== -1) data = { started: true };
  else if (u.indexOf("/api/history/") !== -1) data = { runs: [
    { ts: 1797213600000, key: "dkey123456789", kind: "tp", pnl_r: 1.8,
      chosen: { strategy_id: "vp_trend", order: { direction: "SHORT", kind: "limit", rr: 2.0 } } },
  ] };
  return Promise.resolve({ ok, status, json: () => Promise.resolve(data) });
};

// 模拟 <select> 的默认选中项（真实浏览器里 innerHTML 后首个 option 自动选中）
["r-symbol", "a-symbol", "j-symbol"].forEach((id) => { elements[id] = makeEl(id); elements[id].value = "XAUTUSDT"; });
// Run once 默认折叠；这里模拟用户已展开 → boot 时懒加载最近决策（limit=3 + 全部决策链接）
elements["runonce-fold"] = makeEl("runonce-fold");
elements["runonce-fold"].open = true;
elements["j-strategy"] = makeEl("j-strategy");
elements["j-strategy"].value = "vp_trend";
elements["j-min-fills"] = makeEl("j-min-fills");
elements["j-min-fills"].value = "5";
elements["j-min-fills-test"] = makeEl("j-min-fills-test");
elements["j-min-fills-test"].value = "2";
elements["j-llm-evidence"] = makeEl("j-llm-evidence");
elements["j-llm-evidence"].hidden = true;
// 不再有默认网格：模拟用户自己填的网格（策略 2 维 → 6 候选）
const grow = makeEl("j-grid-rows");
grow.insertAdjacentHTML("beforeend", '<input class="g-key" value="structural_buffer_atr"><input class="g-vals" value="0.75, 1.5, 2.5">');
grow.insertAdjacentHTML("beforeend", '<input class="g-key" value="target_source"><input class="g-vals" value="macro, micro">');
elements["j-grid-rows"] = grow;
elements["j-exit-rows"] = makeEl("j-exit-rows");

require(appPath);
require(runPath);

function reportHtml() { return (elements["j-report"] || {})._html || ""; }
function histHtml() { return (elements["j-history"] || {})._html || ""; }

setTimeout(() => {
  // 1) 预检
  elements["r-plan"].onclick();
}, 30);

setTimeout(() => {
  // 2) 运行一次
  elements["r-run"].onclick();
  // 3) audit：点 run（已最新分支 → pollAudit）+ 刷新覆盖
  elements["a-run"].onclick();
  // 4) evolution：点 run（网格模式；job → 完成后 loadPatches）
  elements["j-run"].onclick();
  setTimeout(() => {
    // 5) 等 job 完成后再点「应用采纳」
    if (typeof elements["j-apply-btn"].onclick === "function") elements["j-apply-btn"].onclick();
  }, 140);
}, 90);

setTimeout(() => {
  const problems = [];
  const planHtml = (elements["r-plan-box"] || {})._html || "";
  if (planHtml.indexOf("预计 LLM 调用") === -1 || planHtml.indexOf("fkey123456789") === -1) problems.push("plan not rendered");
  if (planHtml.indexOf("复用") === -1) problems.push("plan missing reuse state");
  if (planHtml.indexOf('<span class="idx"></span>') === -1) problems.push("chain step dot missing");
  if (planHtml.indexOf('<span class="idx">1') !== -1) problems.push("chain step still shows stage numbers");
  const resHtml = (elements["r-result"] || {})._html || "";
  ["dkey123456789", "TREND_DOWN", "vp_trend", "chosen", "查看决策", "复用"].forEach((t) => {
    if (resHtml.indexOf(t) === -1) problems.push("result missing: " + t);
  });
  const cover = (elements["a-cover"] || {})._html || "";
  ["audit 已最新", "已下单", "已出结果", "tp 2 · sl 1 · no_fill 3", "decisions 10 · HOLD 2",
   "未定", "待审计", "exit_policy abcd1234"].forEach((t) => {
    if (cover.indexOf(t) === -1) problems.push("coverage missing: " + t);
  });
  const recent = (elements["a-recent"] || {})._html || "";
  ["TP", "vp_trend", "SHORT", "dkey123456789"].forEach((t) => {
    if (recent.indexOf(t) === -1) problems.push("recent audits missing: " + t);
  });
  // Run once 内「最近决策」：limit=3（不再固定 5）+ 全部决策链接 + 填回
  const rRecent = (elements["r-recent"] || {})._html || "";
  ["最近决策（点「填回」填进上面的 ts 并预检）", "全部决策 →", "填回", "dkey123456789"].forEach((t) => {
    if (rRecent.indexOf(t) === -1) problems.push("r-recent missing: " + t);
  });
  if (!urls.some((u) => u.indexOf("/api/history/") !== -1 && u.indexOf("limit=3") !== -1)) {
    problems.push("recent decisions should request limit=3");
  }
  // 最近审计：展示上限 10（与后端默认一致；8 是随手写的、无业务含义）
  if (!urls.some((u) => u.indexOf("/api/audit-history/") !== -1 && u.indexOf("limit=10") !== -1)) {
    problems.push("recent audits should request limit=10");
  }
  // 最近审计默认收起为一行摘要（计数 + 最新一条），点「展开最近审计」才显示表格
  ["最近审计", "最近 1 条已定（TP 1 · SL 0 · no_fill 0）", "展开最近审计",
   'id="a-recent-body" style="display:none"'].forEach((t) => {
    if (recent.indexOf(t) === -1) problems.push("recent audits summary missing: " + t);
  });
  if (!elements["a-recent-toggle"] || typeof elements["a-recent-toggle"].onclick !== "function") {
    problems.push("a-recent-toggle missing");
  } else {
    elements["a-recent-toggle"].onclick();
    const ro = (elements["a-recent"] || {})._html || "";
    if (ro.indexOf('id="a-recent-body" style="display:none"') !== -1) problems.push("recent audits did not expand");
    if (ro.indexOf("收起最近审计") === -1) problems.push("recent audits collapse label missing");
    elements["a-recent-toggle"].onclick();
    if (((elements["a-recent"] || {})._html || "").indexOf('id="a-recent-body" style="display:none"') === -1) {
      problems.push("recent audits did not collapse");
    }
  }
  const report = reportHtml();
  ["ACCEPTED 采纳", "20261215_120000", "候选在样本外（test）也赢过基线", "基线 vs 候选",
   "structural_buffer_atr", "1.5", "trail_distance_r", "→ 2", "未写回配置", "候选排名",
   "chosen", "fitness", "4.44", "50%", "来源", "网格", "样本不足", "样本脆弱",
   "建议采纳", "应用采纳（写回配置）", "手填网格", "选择：", "使用 10 / 总 10 decisions"].forEach((t) => {
    if (report.indexOf(t) === -1) problems.push("patch report missing: " + t);
  });
  const sel = (elements["j-selection"] || {})._html || "";
  ["该根已有", "10 decisions", "usable decisions", "8 orders", "已审计已结算 train 6 / test 3",
   "train 7 / test 3", "门槛 ≥5 / ≥2", "exit_policy 016b9f2c", "6 已审计（5 已结算）"].forEach((t) => {
    if (sel.indexOf(t) === -1) problems.push("selection missing: " + t);
  });
  if (sel.indexOf("旧版本跳过") !== -1) problems.push("unexpected stale chip");
  if (sel.indexOf("样本偏少") !== -1) problems.push("unexpected sample warning");
  const est = (elements["j-estimate"] || {})._html || "";
  if (est.indexOf("候选 <b>6</b> 个") === -1 || est.indexOf("6 × 7") === -1
    || est.indexOf("test 只评 chosen（3 个）") === -1 || est.indexOf("不重调 LLM（复用已有 read）") === -1) {
    problems.push("estimate wrong: " + est.slice(0, 160));
  }
  const hist = histHtml();
  ["20261214_180000", "REJECTED", "ACCEPTED·未写回", "accepted 1", "已写回 0", "patch 历史", "网格", "当前"].forEach((t) => {
    if (hist.indexOf(t) === -1) problems.push("patch history missing: " + t);
  });
  const evolveUrl = urls.filter((u) => u.indexOf("/api/jobs/run?kind=evolve") !== -1);
  if (!evolveUrl.some((u) => u.indexOf("mode=grid") !== -1 && u.indexOf("min_fills=5") !== -1
    && u.indexOf("min_fills_test=2") !== -1 && u.indexOf("strategy=vp_trend") !== -1)) {
    problems.push("evolve url missing mode/min_fills: " + evolveUrl.join(" | "));
  }
  if (evolveUrl.some((u) => u.indexOf("apply=") !== -1)) problems.push("evolve url must not send apply");
  if (!confirmMsgs.some((m) => m.indexOf("只出报告，不改配置") !== -1 && m.indexOf("候选 6 个") !== -1)) {
    problems.push("grid confirm missing report-only/candidate info");
  }
  if (problems.length) { console.error(problems.join("; ")); process.exit(1); }
}, 210);

setTimeout(() => {
  // 第一次「应用采纳」：后端返回 409 → 报告内 .notice.bad + j-status；按钮仍在
  const problems = [];
  const report = reportHtml();
  const applyUrl = "/api/patches/XAUTUSDT/20261215_120000/apply";
  if (!calls.some((c) => c.url.indexOf(applyUrl) !== -1 && c.method === "POST")) problems.push("apply POST url missing");
  ["写回失败", "配置在评估后已变化，请重新运行 evolution"].forEach((t) => {
    if (report.indexOf(t) === -1) problems.push("apply error report missing: " + t);
  });
  if (report.indexOf('class="notice bad"') === -1 && report.indexOf("notice bad") === -1) problems.push("apply error missing .notice.bad");
  if (report.indexOf("应用采纳（写回配置）") === -1) problems.push("apply button disappeared after error");
  if (((elements["j-status"] || {}).textContent || "").indexOf("写回失败") === -1) problems.push("j-status apply error missing");
  if (problems.length) { console.error(problems.join("; ")); process.exit(1); }
  // 第二次「应用采纳」：成功
  if (typeof elements["j-apply-btn"].onclick === "function") elements["j-apply-btn"].onclick();
}, 360);

setTimeout(() => {
  const problems = [];
  const report = reportHtml();
  ["已写回配置", "0.75 → 1.5", "config/strategies/vp_trend/config.yaml", "config/symbols/XAUTUSDT.yaml",
   "sv2abc", "下一步", "全量 计算（0 LLM）", "已写回"].forEach((t) => {
    if (report.indexOf(t) === -1) problems.push("applied report missing: " + t);
  });
  if (report.indexOf("建议采纳（未写回配置）") !== -1) problems.push("stale writeback prompt after apply");
  if (report.indexOf("写回失败") !== -1) problems.push("stale apply error after success");
  const hist = histHtml();
  ["ACCEPTED·已写回", "已写回 1", "accepted 1", "patch 历史"].forEach((t) => {
    if (hist.indexOf(t) === -1) problems.push("applied history missing: " + t);
  });
  const status = (elements["j-status"] || {}).textContent || "";
  if (status.indexOf("已写回配置") === -1) problems.push("j-status after apply: " + status);
  const applyCalls = calls.filter((c) => c.url.indexOf("/api/patches/XAUTUSDT/20261215_120000/apply") !== -1);
  if (applyCalls.length < 2 || applyCalls.some((c) => c.method !== "POST")) problems.push("apply calls wrong: " + JSON.stringify(applyCalls));
  if (problems.length) { console.error(problems.join("; ")); process.exit(1); }
  console.log("ok");
}, 480);
'''


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_run_js_plan_result_coverage_and_patch_report(tmp_path):
    """Run 页：预检（LLM 次数/复用）→ 运行结果；audit 覆盖；patch 报告 v2 + 历史 + 应用采纳（失败→成功）。"""
    harness = tmp_path / "run_harness.js"
    harness.write_text(RUN_HARNESS, encoding="utf-8")
    proc = subprocess.run([NODE, str(harness), str(APP_JS), str(RUN_JS)],
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


DECISIONS_JS = Path(__file__).resolve().parents[2] / "src" / "dashboard" / "static" / "decisions.js"

DECISIONS_HARNESS = r'''const appPath = process.argv[2];
const decPath = process.argv[3];
process.on("uncaughtException", (e) => { console.error(e && e.stack || e); process.exit(1); });
process.on("unhandledRejection", (e) => { console.error(e && e.stack || e); process.exit(1); });

const elements = {};
function makeEl(id) {
  const el = {
    id, _html: "", children: [], style: {}, className: "", textContent: "", value: "",
    onclick: null, clientWidth: 700,
    setAttribute() {}, setAttributeNS() {}, getAttribute() { return null; },
    removeAttribute() {}, addEventListener() {},
    querySelectorAll() { return []; }, querySelector() { return null; },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    appendChild(c) { return c; }, removeChild(c) { return c; }, firstChild: null,
  };
  Object.defineProperty(el, "innerHTML", { get() { return this._html; }, set(v) { this._html = v; } });
  return el;
}
global.window = global;
global.addEventListener = () => {};
global.document = {
  getElementById(id) { if (!elements[id]) elements[id] = makeEl(id); return elements[id]; },
  createElement(tag) { return makeEl(tag); },
  createElementNS(ns, name) { return makeEl("svg:" + name); },
  querySelectorAll() { return []; },
  addEventListener() {},
};
global.location = { pathname: "/decisions", search: "?symbol=XAUTUSDT&result=tp" };
global.history = { replaceState() {} };
global.setInterval = () => 0;
global.EventSource = undefined;

const health = { supported_symbols: ["BTCUSDT", "XAUTUSDT"], strategies: ["vp_range", "vp_trend"],
  pulse: { age_seconds: 120, interval_minutes: 15 }, daemon: { running: false } };
const ds = (sym) => (sym === "XAUTUSDT"
  ? { symbol: sym, decisions: 48, latest_ts: "2026-12-15T02:30:00+00:00",
      current: {}, stale: { strategy: 9, read: 0, distill: 0 }, up_to_date: false,
      stale_range: { from: "2026-12-14T03:00:00+00:00", to: "2026-12-14T07:00:00+00:00",
        from_ts: 1797217200000, to_ts: 1797231600000, count: 9 },
      audit: { orders: 8, resolved: 6, open: 2 } }
  : { symbol: sym, decisions: 10, latest_ts: "2026-12-14T10:00:00+00:00",
      current: {}, stale: { strategy: 0, read: 0, distill: 0 }, up_to_date: true,
      audit: { orders: 8, resolved: 6, open: 2 } });
const sessions = {
  sessions: [
    { filename: "k_tp", symbol: "XAUTUSDT", source: "grid", observed_at: "2026-12-14T02:00:00+00:00",
      opinion: "SHORT", confidence: "high", rr: 2.0, verdict: "TRADED", template: "vp_trend",
      macro: "TREND_DOWN", micro: "SHORT_LIMIT", strategy: "vp_trend", result: "tp",
      pnl_r: 1.8, status: "resolved", kind: "tp" },
    { filename: "k_sl", symbol: "XAUTUSDT", source: "grid", observed_at: "2026-12-14T03:00:00+00:00",
      opinion: "LONG", confidence: "medium", rr: 2.0, verdict: "TRADED", template: "vp_trend",
      macro: "TREND_UP", micro: "LONG_LIMIT", strategy: "vp_trend", result: "sl",
      pnl_r: -1.2, status: "resolved", kind: "sl" },
  ],
  total: 16, offset: 0, limit: 50, has_more: false,
  summary: { total: 16, hold: 4, tp: 3, sl: 3, no_fill: 3, open: 3, orders: 12, resolved: 9,
    closed: 6, wins: 3, win_rate: 50.0, net_r: 0.913 },
};
global.fetch = (url) => {
  const u = String(url);
  let data = {};
  if (u.indexOf("/api/health") !== -1) data = health;
  else if (u.indexOf("/api/gate") !== -1) data = { symbols: [] };
  else if (u.indexOf("/api/dataset/status/") !== -1) data = ds(u.split("/api/dataset/status/")[1].split("?")[0]);
  else if (u.indexOf("/api/sessions") !== -1) data = sessions;
  return Promise.resolve({ ok: true, json: () => Promise.resolve(data) });
};

require(appPath);
require(decPath);

setTimeout(() => {
  const problems = [];
  const body = (elements["d-body"] || {})._html || "";
  ["TP", "+1.80R", "SL", "-1.20R", "vp_trend", "TREND_DOWN", "SHORT_LIMIT",
   'href="/decisions/k_tp"', 'data-key="k_tp"', "high"].forEach((t) => {
    if (body.indexOf(t) === -1) problems.push("row missing: " + t);
  });
  const sum = (elements["d-summary"] || {})._html || "";
  ["共 16", "TP 3", "SL 3", "OPEN 3", "HOLD 4", "胜率 50.0%", "净 +0.91R"].forEach((t) => {
    if (sum.indexOf(t) === -1) problems.push("summary missing: " + t);
  });
  // 数据集横幅：旧版本按 symbol 给出条数 + 范围 + 带范围跳 Run 页刷新（0 LLM）的链接
  const banner = (elements["d-banner"] || {})._html || "";
  if (banner.indexOf("数据集有旧版本") === -1) problems.push("banner not stale");
  if (banner.indexOf("9 条旧策略版本") === -1) problems.push("banner stale count missing");
  ["XAUTUSDT", "旧策略版本 9 条", "共 9 个 ts", "刷新这 9 个（0 LLM）",
   "/run?symbol=XAUTUSDT&amp;from=2026-12-14T03%3A00%3A00%2B00%3A00&amp;to=2026-12-14T07%3A00%3A00%2B00%3A00&amp;refresh=1",
   "旧版本 = 这些 decision 是用旧配置", "旧版本可能不在默认「最近 1 天」窗口内",
   "预检看到 `合法 N 个` 再点计算"].forEach((t) => {
    if (banner.indexOf(t) === -1) problems.push("stale banner missing: " + t);
  });
  if (banner.indexOf("去 Run 页重跑") !== -1) problems.push("old vague rerun button still present");
  const cnt = (elements["d-count"] || {}).textContent || "";
  if (cnt.indexOf("共 16") === -1) problems.push("count: " + cnt);
  const pager = (elements["d-pager"] || {})._html || "";
  if (pager.indexOf("/ 16") === -1) problems.push("pager: " + pager);
  if (elements["f-symbol"].value !== "XAUTUSDT") problems.push("symbol filter not restored from URL");
  if (elements["f-result"].value !== "tp") problems.push("result filter not restored from URL");
  if (problems.length) { console.error(problems.join("; ")); process.exit(1); }
  console.log("ok");
}, 150);
'''


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_decisions_js_filters_summary_banner(tmp_path):
    """Decisions 列表：新列（Conf/Result/Strategy）+ 统计条 + 数据集横幅 + URL 过滤恢复。"""
    harness = tmp_path / "decisions_harness.js"
    harness.write_text(DECISIONS_HARNESS, encoding="utf-8")
    proc = subprocess.run([NODE, str(harness), str(APP_JS), str(DECISIONS_JS)],
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


DECISION_JS = Path(__file__).resolve().parents[2] / "src" / "dashboard" / "static" / "decision.js"

DECISION_HARNESS = r'''const appPath = process.argv[2];
const decPath = process.argv[3];
process.on("uncaughtException", (e) => { console.error(e && e.stack || e); process.exit(1); });
process.on("unhandledRejection", (e) => { console.error(e && e.stack || e); process.exit(1); });

const elements = {};
function makeEl(id) {
  const el = {
    id, _html: "", children: [], style: {}, className: "", textContent: "", value: "",
    onclick: null, clientWidth: 700,
    setAttribute() {}, setAttributeNS() {}, getAttribute() { return null; },
    removeAttribute() {}, addEventListener() {},
    querySelectorAll() { return []; }, querySelector() { return null; },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    appendChild(c) { return c; }, removeChild(c) { return c; }, firstChild: null,
  };
  Object.defineProperty(el, "innerHTML", { get() { return this._html; }, set(v) { this._html = v; } });
  return el;
}
global.window = global;
global.addEventListener = () => {};
global.document = {
  getElementById(id) { if (!elements[id]) elements[id] = makeEl(id); return elements[id]; },
  createElement(tag) { return makeEl(tag); },
  createElementNS(ns, name) { return makeEl("svg:" + name); },
  querySelectorAll() { return []; },
  addEventListener() {},
};
global.location = { pathname: "/decisions/abc123", search: "" };
global.navigator = {};
global.document.body = makeEl("body");
global.setInterval = () => 0;
global.EventSource = undefined;
const rootEl = global.document.getElementById("decision-root");
rootEl.getAttribute = (k) => (k === "data-filename" ? "abc123" : null);

const health = { supported_symbols: ["XAUTUSDT"], strategies: ["vp_range", "vp_trend"], pulse: {}, daemon: {} };
const order = { direction: "SHORT", kind: "limit", entry: 3622.0, tp: 3593.02, sl: 3636.49, rr: 2.0 };
const outcome = { filled: true, exit_reason: "tp", entry_price: 3622.0, exit_price: 3593.02, pnl_r: 1.8,
  bars_to_fill: 0, bars_held: 3, mae_r: 0.05, mfe_r: 1.73 };
const detail = {
  _run_id: "abc123", _symbol: "XAUTUSDT", generated_at: "2026-12-14T02:00:00+00:00", ts: 1797213600000,
  decided_at: "2026-12-14T02:15:00+00:00", reference_price: 3622.0,
  read: { macro: "TREND_DOWN", micro: "SHORT_LIMIT", macro_confidence: "high", reasoning: "bearish retest" },
  read_key: "rkey123", read_meta: { model: "deepseek-flash", prompt_hash: "ph1", visual_hash: "vh1",
    read_version: "1", distill_version: "1-dv1" },
  feature_key: "fkey456", strategies: { vp_trend: "sv1", vp_range: "sv2" },
  actions: [
    { strategy_id: "vp_trend", hold: false, direction: "SHORT", order: order, reason: "" },
    { strategy_id: "vp_range", hold: true, reason: "macro TREND_DOWN not in ['RANGE']" },
  ],
  chosen: { strategy_id: "vp_trend", strategy_version: "sv1", direction: "SHORT", order: order, result: outcome },
  audit_key: "akey1",
  audit: { key: "akey1", outcome: outcome, forward: { start_ms: 1797214500000, end_ms: 1797216300000 },
    exit_policy_hash: "eh1", created_at: "2026-12-14T03:00:14+00:00" },
  status: "resolved", kind: "tp",
  versions: {
    current: { distill_version: "1-dv1",
      read: { model: "deepseek-flash", prompt_hash: "ph1", visual_hash: "vh1", read_version: "1" } },
    stale: { strategy: false, read: false, distill: false },
  },
  live_trades: [
    { decision_key: "abc123", strategy_id: "vp_trend", direction: "SHORT", entry: 3622.0,
      exit_price: 3593.42, sl: 3636.49, tp: 3593.02, qty: 0.276, pnl_r: 1.7724,
      exit_reason: "tp", closed_at: "2026-12-14T03:00:06+00:00" },
  ],
};
global.fetch = (url) => {
  const u = String(url);
  let data = {};
  if (u.indexOf("/api/decisions/") !== -1) data = detail;
  else if (u.indexOf("/api/health") !== -1) data = health;
  else if (u.indexOf("/api/gate") !== -1) data = { symbols: [] };
  return Promise.resolve({ ok: true, json: () => Promise.resolve(data) });
};

require(appPath);
require(decPath);

setTimeout(() => {
  const problems = [];
  const header = (elements["d-header"] || {})._html || "";
  ["TP", "+1.80R", "TREND_DOWN", "SHORT_LIMIT", "vp_trend", "3,622", "重跑 audit"].forEach((t) => {
    if (header.indexOf(t) === -1) problems.push("header missing: " + t);
  });
  const out = (elements["d-outcome"] || {})._html || "";
  ["已成交", "TP 止盈", "+1.80R", "3,593.02", "确定于"].forEach((t) => {
    if (out.indexOf(t) === -1) problems.push("outcome missing: " + t);
  });
  const acts = (elements["d-actions"] || {})._html || "";
  ["vp_range", "HOLD", "macro TREND_DOWN"].forEach((t) => {
    if (acts.indexOf(t) === -1) problems.push("actions missing: " + t);
  });
  const read = (elements["d-read"] || {})._html || "";
  if (read.indexOf("bearish retest") === -1) problems.push("read reasoning missing");
  const live = (elements["d-live"] || {})._html || "";
  ["live（真实成交）", "3,593.42", "1.77R", "3,593.02", "1.80R", "entry / SL / TP 与订单一致"].forEach((t) => {
    if (live.indexOf(t) === -1) problems.push("live compare missing: " + t);
  });
  const trace = (elements["d-trace"] || {})._html || "";
  ["fkey456", "rkey123", "abc123", "akey1", "1-dv1", "deepseek-flash", "vp_trend=sv1",
   "时间线", "决策时刻"].forEach((t) => {
    if (trace.indexOf(t) === -1) problems.push("trace missing: " + t);
  });
  const banner = (elements["d-banner"] || {})._html || "";
  if (banner.indexOf("旧版本") !== -1) problems.push("unexpected stale banner");
  if (problems.length) { console.error(problems.join("; ")); process.exit(1); }
  console.log("ok");
}, 150);
'''


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_decision_js_trace_and_live_compare(tmp_path):
    """Decision 详情：状态徽章 + Outcome + Actions + Read + Live vs audit + Trace（key/版本/时间线）。"""
    harness = tmp_path / "decision_harness.js"
    harness.write_text(DECISION_HARNESS, encoding="utf-8")
    proc = subprocess.run([NODE, str(harness), str(APP_JS), str(DECISION_JS)],
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


LOGS_URL_HARNESS = r'''const appPath = process.argv[2];
const logsPath = process.argv[3];
process.on("uncaughtException", (e) => { console.error(e && e.stack || e); process.exit(1); });
process.on("unhandledRejection", (e) => { console.error(e && e.stack || e); process.exit(1); });

const elements = {};
function makeEl(id) {
  const el = {
    id, _html: "", children: [], style: {}, className: "", textContent: "", value: "",
    onclick: null, clientWidth: 700,
    setAttribute() {}, setAttributeNS() {}, getAttribute() { return null; },
    removeAttribute() {}, addEventListener() {},
    querySelectorAll() { return []; }, querySelector() { return null; },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    appendChild(c) { return c; }, removeChild(c) { return c; }, firstChild: null,
    insertAdjacentHTML() {},
  };
  Object.defineProperty(el, "innerHTML", { get() { return this._html; }, set(v) { this._html = v; } });
  return el;
}
global.window = global;
global.addEventListener = () => {};
global.document = {
  getElementById(id) { if (!elements[id]) elements[id] = makeEl(id); return elements[id]; },
  createElement() { return makeEl("el"); },
  createElementNS() { return makeEl("svg"); },
  querySelectorAll() { return []; },
  addEventListener() {},
};
global.location = { pathname: "/logs", search: "?component=audit&level=info" };
global.setInterval = () => 0;
global.EventSource = undefined;

const now = new Date().toISOString();
const logsData = {
  logs: [
    { ts: now, level: "info", component: "audit", event: "outcome", symbol: "XAUTUSDT",
      decision_key: "abc123def456", exit_reason: "tp", pnl_r: 1.8 },
    { ts: now, level: "info", component: "live", event: "hold", symbol: "XAUTUSDT", px: 3685.58, reason: "no decision" },
  ],
  summary: { now, window_minutes: 1440, last: {}, counts: { audit: 1, live: 1 }, levels: { info: 2, warn: 0, error: 0 },
    errors: 0, warnings: 0, error_samples: [], read: { calls: 0, errors: 0, fallbacks: 0, avg_ms: null, max_ms: null } },
  live: { running: [], dry_run: true },
  components: ["history", "feature", "read", "decision", "audit", "patch", "live", "server", "job"],
};
global.fetch = () => Promise.resolve({ ok: true, json: () => Promise.resolve(logsData) });

require(appPath);
require(logsPath);

setTimeout(() => {
  const body = (elements["l-body"] || {})._html || "";
  const problems = [];
  if (body.indexOf("AUDIT TP") === -1) problems.push("audit row missing");
  if (body.indexOf("HOLD") !== -1) problems.push("component filter not applied from URL");
  if (problems.length) { console.error(problems.join("; ")); process.exit(1); }
  console.log("ok");
}, 150);
'''


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_logs_js_deep_link_component_filter(tmp_path):
    """/logs?component=audit 直达（Run 页「读盘日志/决策日志」链接）：组件 chip 按 URL 预选并过滤。"""
    harness = tmp_path / "logs_url_harness.js"
    harness.write_text(LOGS_URL_HARNESS, encoding="utf-8")
    proc = subprocess.run([NODE, str(harness), str(APP_JS), str(LOGS_JS)],
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


EVOLUTION_HARNESS = r'''const appPath = process.argv[2];
const runPath = process.argv[3];
process.on("uncaughtException", (e) => { console.error(e && e.stack || e); process.exit(1); });
process.on("unhandledRejection", (e) => { console.error(e && e.stack || e); process.exit(1); });

const elements = {};
function makeEl(id) {
  const el = {
    id, _html: "", children: [], style: {}, className: "", textContent: "", value: "",
    checked: false, disabled: false, onclick: null, clientWidth: 700,
    setAttribute() {}, setAttributeNS() {}, getAttribute() { return null; },
    removeAttribute() {}, addEventListener() {},
    querySelectorAll(sel) {
      if (sel === ".grid-row") return this.children.slice();
      if (sel === "button[data-patch]") return this._patchBtns || [];
      return [];
    },
    querySelector() { return null; },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    appendChild(c) { this.children.push(c); return c; }, removeChild(c) { return c; },
    firstChild: null,
    insertAdjacentHTML(pos, html) {
      this._html += html;
      const vals = [];
      String(html).replace(/value="([^"]*)"/g, (_, v) => { vals.push(v); return _; });
      const row = makeEl("row");
      row.querySelector = (sel) => sel === ".g-key" ? { value: vals[0] || "" }
        : sel === ".g-vals" ? { value: vals[1] || "" } : null;
      this.children.push(row);
    },
    get lastElementChild() { return this.children[this.children.length - 1] || null; },
  };
  Object.defineProperty(el, "innerHTML", {
    get() { return this._html; },
    set(v) {
      this._html = v;
      this.children = [];
      // History rows carry 查看 buttons: expose them so 查看 click flows can be simulated.
      if (this.id === "j-history") {
        const btns = [];
        String(v).replace(/<button[^>]*data-patch="([^"]*)"[^>]*>/g, (_, id) => {
          const b = makeEl("patch-btn");
          b.getAttribute = (k) => (k === "data-patch" ? id : null);
          btns.push(b); return _;
        });
        this._patchBtns = btns;
      }
    },
  });
  return el;
}
global.window = global;
global.addEventListener = () => {};
global.document = {
  getElementById(id) { if (!elements[id]) elements[id] = makeEl(id); return elements[id]; },
  createElement(tag) { return makeEl(tag); },
  createElementNS(ns, name) { return makeEl("svg:" + name); },
  querySelectorAll() { return []; },
  addEventListener() {},
};
global.location = { pathname: "/run", search: "" };
global.setInterval = () => 0;
const confirmMsgs = [];
global.confirm = (m) => { confirmMsgs.push(String(m)); return true; };
global.EventSource = undefined;

const health = { supported_symbols: ["XAUTUSDT", "BTCUSDT"], strategies: ["vp_trend", "vp_range"],
  data_root: "backtest", version: "26.12.15" };
const plan = {
  symbol: "XAUTUSDT", root: "backtest",
  window: { from: "2026-12-14T03:00:00+00:00", to: "2026-12-15T02:30:00+00:00", days: 1, all: false,
    step: 2, step_minutes: 30, manifest_step: 2 },
  grid: { n: 48, requested: 48, skipped: 0, from: "2026-12-14T03:00:00+00:00", to: "2026-12-15T02:30:00+00:00" },
  history: { start: "2026-11-29T02:45:00+00:00", end: "2026-12-15T02:45:00+00:00", micro_bars: 1537,
    macro_bars: 385, covers: true, need_from: "2026-11-30T02:00:00+00:00", warmup_days: 14 },
  counts: { feature_new: 0, read_new: 0, read_reuse: 48, decision_new: 0, decision_reuse: 48 },
  estimate: { llm_calls: 0, avg_seconds: 9.0, llm_minutes: 0, orders_min: 14, orders_max: 29 },
  existing: { decisions: 48, orders: 18, audits: 17 },
  existing_range: { count: 48, from: "2026-12-14T03:00:00+00:00", to: "2026-12-15T02:30:00+00:00", span_days: 0.98 },
  preflight: { ok: true, llm_key_ok: true, errors: [], warnings: [] },
  strategies: ["vp_range", "vp_trend"],
};
const ds = (sym) => ({ symbol: sym, decisions: 48, latest_ts: "2026-12-15T02:30:00+00:00", up_to_date: true,
  audit: { orders: 18, resolved: 17, open: 1 },
  kinds: { hold: 30, tp: 4, sl: 4, no_fill: 9, open: 1 },
  history: { start: "2026-11-29T02:45:00+00:00", end: "2026-12-15T02:45:00+00:00", micro_bars: 1537, macro_bars: 385 },
  stale: { strategy: 0, read: 0, distill: 0 } });
const auditStatus = { running: false, symbol: "XAUTUSDT", decisions: 48, hold: 30, orders: 18,
  resolved: 17, pending: 0, open: 1, total: 18, up_to_date: true, output: "" };

const sel = {
  decisions: 48, orders: 18, audits: 17, closed: 8,
  total_decisions: 48, range_decisions: 48,
  skipped_stale: 2, skipped_window: 0, orders_unresolved: 1,
  range: { from: null, to: null, all: true },
  split: { train: 33, test: 15, train_closed: 5, test_closed: 3 },
  min_fills: 5, min_fills_test: 2, margin: 1.0,
  exit_policy_hash: "016b9f2cdeadbeef",
  existing_range: { count: 48, from: "2026-12-14T03:00:00+00:00", to: "2026-12-15T02:30:00+00:00", span_days: 0.98 },
  by_strategy: {
    vp_trend: { orders: 18, chosen_orders: 17, fills: 8, closed: 8, wins: 4, win_rate: 0.5, avg_r: 0.2, total_r: 1.6,
      train: { orders: 12, chosen_orders: 11, fills: 5, closed: 5, wins: 2, win_rate: 0.4, avg_r: 0.1, total_r: 0.5 },
      test: { orders: 6, chosen_orders: 6, fills: 3, closed: 3, wins: 2, win_rate: 0.667, avg_r: 0.37, total_r: 1.1 } },
    vp_range: { orders: 2, chosen_orders: 1, fills: 1, closed: 1, wins: 0, win_rate: 0.0, avg_r: -1.0, total_r: -1.0,
      train: { orders: 2, chosen_orders: 1, fills: 1, closed: 1, wins: 0, win_rate: 0.0, avg_r: -1.0, total_r: -1.0 },
      test: { orders: 0, chosen_orders: 0, fills: 0, closed: 0, wins: 0, win_rate: null, avg_r: null, total_r: null } },
  },
};
const thresholds = { min_fills: 5, min_fills_test: 2, margin: 1.0 };
const currentConfig = {
  strategy: "vp_trend", strategy_version: "sv1", global_strategy_version: "svg0",
  scope: { strategy: "symbol:XAUTUSDT", exit: "symbol:XAUTUSDT" },
  params: { min_rr: 1.0, structural_buffer_atr: 1.25, target_source: "micro" },
  params_global: { min_rr: 1.2, structural_buffer_atr: 0.75, target_source: "macro" },
  params_override: { min_rr: 1.0, structural_buffer_atr: 1.25, target_source: "micro" },
  param_sources: { min_rr: "symbol", structural_buffer_atr: "symbol", target_source: "symbol" },
  param_docs: { min_rr: "盈亏比下限", structural_buffer_atr: "结构位外侧 ATR 缓冲", target_source: "TP 来源" },
  other: { enabled: true },
  exit: {
    effective: { breakeven_r: 1.5, trail_start_r: 1.0, trail_distance_r: 3.0, partial_tp: [] },
    overrides: { breakeven_r: 1.5, trail: { distance_r: 3.0 } },
    exit_policy_hash: "016b9f2cdeadbeef",
    docs: { breakeven_r: "保本 R", trail_start_r: "追踪起点", trail_distance_r: "追踪距离" },
  },
  affected_symbols: ["XAUTUSDT"],
};
const appliedOk = {
  strategy: { structural_buffer_atr: { old: 0.75, new: 1.5, scope: "symbol:XAUTUSDT" } },
  exit: { trail_distance_r: { old: 1.0, new: 2.0 } },
  skipped: { strategy: ["min_rr"], exit: [] },
  files: ["config/strategies/vp_trend/symbols/XAUTUSDT.yaml", "config/symbols/XAUTUSDT.yaml"],
  new_strategy_version: "sv2abc",
  new_exit_policy_hash: "hash1234deadbeef",
  applied_at: "2026-12-15T13:05:00+00:00",
  scope: { strategy: "symbol:XAUTUSDT", exit: "symbol:XAUTUSDT" },
  affected_symbols: ["XAUTUSDT"],
  next_steps: [
    { symbol: "XAUTUSDT", action: "refresh_full", label: "全量 计算（read 复用；只有未读 ts 会调 LLM）→ 审计" },
  ],
};
function oldGridReport() {
  return {
    run_id: "20261214_180000", symbol: "XAUTUSDT", strategy: "vp_trend", created_at: "2026-12-14T18:00:00+00:00",
    mode: "grid", grid_source: "manual", accepted: false, fragile: false,
    reason: "rejected: overfit", baseline: { train: {}, test: {} }, chosen: {}, test_result: {},
    patch: {}, applied: null,
  };
}
function llmReport() {
  return {
    run_id: "20261215_130000", symbol: "XAUTUSDT", strategy: "vp_trend",
    created_at: "2026-12-15T13:00:00+00:00", elapsed_ms: 5200,
    mode: "llm", grid_source: "llm", include_grid: false,
    grid: { structural_buffer_atr: [1.5, 2.5], target_source: ["macro", "micro"] },
    exit_grid: { trail_distance_r: [1.0, 2.0] },
    selection: {
      used: 48, range_decisions: 48, total_decisions: 48, skipped_stale: 2, skipped_window: 0,
      train: 33, test: 15, train_closed: 5, test_closed: 3,
      train_orders: 14, test_orders: 4, train_fills: 8, test_fills: 4,
      range: { from: null, to: null, all: true }, min_fills: 5, min_fills_test: 2, margin: 1.0,
      exit_policy_hash: "016b9f2cdeadbeef", versions: {},
    },
    thresholds: thresholds,
    baseline: {
      train: { orders: 12, fills: 9, closed: 8, wins: 4, win_rate: 0.5, avg_r: 0.2, total_r: 1.6 },
      test: { orders: 4, fills: 3, closed: 3, wins: 1, win_rate: 0.33, avg_r: 0.1, total_r: 0.3 },
      exit_policy_hash: "016b9f2cdeadbeef",
    },
    candidates: [
      { source: "llm_grid", strategy: { structural_buffer_atr: 1.5 }, exit: { trail_distance_r: 2.0 },
        rationale: "更宽的结构缓冲 + 更长追踪距离",
        train: { orders: 12, fills: 8, closed: 7, wins: 4, win_rate: 0.57, avg_r: 0.4, total_r: 2.8 }, fitness: 2.8 },
      { source: "grid", strategy: { structural_buffer_atr: 2.5 }, exit: {},
        rationale: "当前网格对照",
        train: { orders: 11, fills: 9, closed: 8, wins: 3, win_rate: 0.375, avg_r: 0.1, total_r: 0.8 }, fitness: 0.8 },
    ],
    chosen: { strategy: { structural_buffer_atr: 1.5 }, exit: { trail_distance_r: 2.0 } },
    chosen_source: "llm_grid",
    split: { train: 33, test: 15 },
    test_result: { orders: 4, fills: 3, closed: 3, wins: 2, win_rate: 0.67, avg_r: 0.5, total_r: 1.5 },
    accepted: true, fragile: true,
    config_match: { ok: true, strategy_match: true, exit_match: true, applied_drift: null },
    reason: "accepted: beats baseline on test",
    patch: { strategy: { structural_buffer_atr: 1.5 }, exit_policy: { trail_distance_r: 2.0 } },
    applied: null,
    proposal: {
      diagnosis: "趋势策略在震荡段止损偏多；建议放宽结构缓冲并加大追踪距离。",
      grid: { structural_buffer_atr: [1.5, 2.5], target_source: ["macro", "micro"] },
      exit_grid: { trail_distance_r: [1.0, 2.0] },
      grid_notes: "围绕当前配置上下各取一档，不扩大参数域。",
      candidates: [{ strategy: { structural_buffer_atr: 1.5 }, exit: { trail_distance_r: 2.0 }, rationale: "更宽的缓冲" }],
      rejected: [{ kind: "dim", detail: "stop_atr_mult 超出参数域" }],
      model: "deepseek-flash", prompt_hash: "ph1234567890abcdef", evidence_hash: "ev1234567890",
      advice_ref: "advice/20261215_130000.json", elapsed_ms: 3200,
    },
  };
}
let evolveRan = false;
let lastJobKind = "run";
function patchesPayload() {
  return {
    symbol: "XAUTUSDT",
    selection: sel,
    thresholds: thresholds,
    current_config: currentConfig,
    affected_symbols: currentConfig.affected_symbols,
    patches: evolveRan ? [llmReport(), oldGridReport()] : [oldGridReport()],
  };
}
const urls = [];
const calls = [];
global.fetch = (url, opts) => {
  const u = String(url);
  const method = (opts && opts.method) || "GET";
  urls.push(u); calls.push({ url: u, method });
  let data = {}, ok = true, status = 200;
  if (u.indexOf("/api/health") !== -1) data = health;
  else if (u.indexOf("/api/backtest/plan/") !== -1) data = plan;
  else if (u.indexOf("/api/dataset/status/") !== -1) data = ds(u.split("/api/dataset/status/")[1]);
  else if (u.indexOf("/api/jobs/run") !== -1) {
    lastJobKind = u.indexOf("kind=evolve") !== -1 ? "evolve"
      : (u.indexOf("kind=history") !== -1 ? "history" : "run");
    if (lastJobKind === "evolve") evolveRan = true;
    data = { started: true, kind: lastJobKind, symbol: "XAUTUSDT" };
  } else if (u.indexOf("/api/jobs/status") !== -1) {
    data = { running: false, kind: lastJobKind, symbol: "XAUTUSDT", returncode: 0,
      output: lastJobKind === "evolve" ? "[1/1] llm proposal ok\nXAUTUSDT: accepted=true\n" : "" };
  } else if (u.indexOf("/api/audits/status") !== -1) data = auditStatus;
  else if (u.indexOf("/api/audits/run") !== -1) data = { started: false, up_to_date: true };
  else if (u.indexOf("/api/audit-history/") !== -1) data = { audits: [] };
  else if (u.indexOf("/apply") !== -1) {
    data = { ok: true, run_id: "20261215_130000", applied: appliedOk };
  }
  else if (u.indexOf("/api/patches/") !== -1) data = patchesPayload();
  else if (u.indexOf("/api/history/") !== -1) data = { runs: [] };
  return Promise.resolve({ ok, status, json: () => Promise.resolve(data) });
};

// 模拟 <select> / <input> 的默认值
["r-symbol", "a-symbol", "j-symbol"].forEach((id) => { elements[id] = makeEl(id); elements[id].value = "XAUTUSDT"; });
elements["b-symbol"] = makeEl("b-symbol");
elements["b-symbol"].value = "XAUTUSDT";
elements["b-days"] = makeEl("b-days");
elements["b-days"].value = "1";
elements["j-strategy"] = makeEl("j-strategy");
elements["j-strategy"].value = "vp_trend";
elements["j-min-fills"] = makeEl("j-min-fills");
elements["j-min-fills"].value = "5";
elements["j-min-fills-test"] = makeEl("j-min-fills-test");
elements["j-min-fills-test"].value = "2";
// 不再有默认网格：模拟用户自己填的网格（策略 2 维 → 6 候选）
const grow = makeEl("j-grid-rows");
grow.insertAdjacentHTML("beforeend", '<input class="g-key" value="structural_buffer_atr"><input class="g-vals" value="0.75, 1.5, 2.5">');
grow.insertAdjacentHTML("beforeend", '<input class="g-key" value="target_source"><input class="g-vals" value="macro, micro">');
elements["j-grid-rows"] = grow;
elements["j-exit-rows"] = makeEl("j-exit-rows");

require(appPath);
require(runPath);

function reportHtml() { return (elements["j-report"] || {})._html || ""; }
function histHtml() { return (elements["j-history"] || {})._html || ""; }
function clickHistory(id) {
  const btns = (elements["j-history"] || {}).querySelectorAll("button[data-patch]") || [];
  const b = btns.filter((x) => x.getAttribute("data-patch") === id)[0];
  if (!b || typeof b.onclick !== "function") throw new Error("history button missing: " + id);
  b.onclick();
}

setTimeout(() => {
  const problems = [];
  const selHtml = (elements["j-selection"] || {})._html || "";
  ["旧版本跳过 2", "刷新已有（48 个，0 LLM）",
   "旧版本 decision 2 条未参与（按当前版本过滤）→ 刷新已有范围（只重算已有 decisions；read 复用，0 LLM）再进化",
   "48 usable decisions", "18 orders", "17 已审计（8 已结算）",
   "train 33 / test 15", "已审计已结算 train 5 / test 3", "门槛 ≥5 / ≥2", "exit_policy 016b9f2c",
   "1 个 usable order 尚无当前 exit 的 audit",
   "当前生效配置", "仅 XAUTUSDT", "生效参数", "global 默认 ⊕ 本 symbol 覆盖", "exit 生效值",
   "覆盖", "global", "min_rr", "target_source", "trail_distance_r",
   "各策略 baseline", "vp_trend", "vp_range", "可进化", "数据不足", "验收退化", "train / test fills"].forEach((t) => {
    if (selHtml.indexOf(t) === -1) problems.push("selection missing: " + t);
  });
  if (selHtml.indexOf("样本偏少") !== -1) problems.push("unexpected sample warning (5/3 vs 5/2)");
  const report = reportHtml();
  if (report.indexOf("REJECTED 未采纳") === -1 || report.indexOf("未改动任何配置") === -1) {
    problems.push("initial old grid report missing");
  }
  if (report.indexOf("来源") === -1 || report.indexOf("网格") === -1) problems.push("old report missing source/old tokens");
  if (report.indexOf("旧版报告") === -1 || report.indexOf("无选择集/版本元数据") === -1) problems.push("legacy report banner missing");
  // T5.2 UX：生效配置改表格；历史 Reason 中文短结论（不 slice 硬截断）+ 原始 reason 放 title
  ["cfg-table", "生效值", "来源"].forEach((t) => {
    if (selHtml.indexOf(t) === -1) problems.push("cfg table missing: " + t);
  });
  var h0 = histHtml();
  ["来源 / 策略", "未采纳：test 未赢基线（可能过拟合）"].forEach((t) => {
    if (h0.indexOf(t) === -1) problems.push("history ux token missing: " + t);
  });
  if (h0.indexOf('title="rejected: overfit"') === -1) problems.push("history reason title should keep raw reason");
  if (problems.length) { console.error(problems.join("; ")); process.exit(1); }
  // 「刷新已有（48 个，0 LLM）」→ 回 Backtest 窗口：填 From/To=已有范围（不勾全量）+ 自动预检 + b-status 提示
  if (!elements["j-refresh-btn"] || typeof elements["j-refresh-btn"].onclick !== "function") {
    console.error("j-refresh-btn not bound"); process.exit(1);
  }
  elements["j-refresh-btn"].onclick();
}, 30);

setTimeout(() => {
  const problems = [];
  if (elements["b-all"].checked !== false) problems.push("b-all should be unchecked by refresh-existing");
  const bf = (elements["b-from"] || {}).value || "", bt = (elements["b-to"] || {}).value || "";
  if (bf.indexOf("2026-12-14T03:00") !== 0) problems.push("b-from not filled with existing range: " + bf);
  if (bt.indexOf("2026-12-15T02:30") !== 0) problems.push("b-to not filled with existing range: " + bt);
  if (((elements["b-status"] || {}).textContent || "").indexOf("已有范围") === -1) {
    problems.push("b-status refresh hint: " + ((elements["b-status"] || {}).textContent || ""));
  }
  if (!urls.some((u) => u.indexOf("/api/backtest/plan/XAUTUSDT") !== -1
    && u.indexOf("ts_from=2026-12-14T03%3A00%3A00%2B00%3A00") !== -1
    && u.indexOf("ts_to=2026-12-15T02%3A30%3A00%2B00%3A00") !== -1)) {
    problems.push("refresh did not re-plan with existing range: " + urls.filter((u) => u.indexOf("/api/backtest/plan/") !== -1).join(" | "));
  }
  if (urls.some((u) => u.indexOf("/api/backtest/plan/XAUTUSDT") !== -1 && u.indexOf("all=1") !== -1 && u.indexOf("ts_from=") === -1)) {
    problems.push("refresh should not use all=1 when existing range exists");
  }
  if (!elements["b-fill-existing"] || typeof elements["b-fill-existing"].onclick !== "function") {
    problems.push("b-fill-existing button missing in plan box");
  }
  // 门槛 input：改 min_fills_test → selection 样本偏少告警刷新
  elements["j-min-fills-test"].value = "4";
  if (typeof elements["j-min-fills-test"].onchange === "function") elements["j-min-fills-test"].onchange();
  else problems.push("min_fills_test change handler missing");
  const selHtml = (elements["j-selection"] || {})._html || "";
  ["样本偏少：train 已结算 5 / 门槛 5，test 已结算 3 / 门槛 4", "门槛 ≥5 / ≥4"].forEach((t) => {
    if (selHtml.indexOf(t) === -1) problems.push("min_fills_test warning missing: " + t);
  });
  elements["j-min-fills-test"].value = "2";
  elements["j-min-fills-test"].onchange();
  // 切到 LLM 模式
  elements["j-mode-llm"].onclick();
  if (elements["j-mode-llm"].className.indexOf("on") === -1) problems.push("llm tab not active");
  if (elements["j-mode-grid"].className.indexOf("on") !== -1) problems.push("grid tab still active");
  if (elements["j-llm-note"].style.display !== "block") problems.push("llm note not shown");
  if (((elements["j-run"] || {}).textContent || "").indexOf("LLM 提议") === -1) {
    problems.push("run label not switched: " + ((elements["j-run"] || {}).textContent || ""));
  }
  if (elements["j-include-grid"].checked !== false) problems.push("include_grid should default unchecked");
  let est = (elements["j-estimate"] || {})._html || "";
  ["1 次文本 LLM（不重读 read）", "LLM 网格 ≤60 + 候选 ≤5",
   "手填网格不参与（可勾选对照）", "评估秒级"].forEach((t) => {
    if (est.indexOf(t) === -1) problems.push("llm estimate missing: " + t);
  });
  // include_grid 勾选 → 预估显示同时对照当前网格（默认网格 3×2=6）
  elements["j-include-grid"].checked = true;
  elements["j-include-grid"].onchange();
  est = (elements["j-estimate"] || {})._html || "";
  if (est.indexOf("同时对照当前网格 6 个") === -1) problems.push("include_grid estimate: " + est.slice(0, 160));
  elements["j-include-grid"].checked = false;
  elements["j-include-grid"].onchange();
  est = (elements["j-estimate"] || {})._html || "";
  if (est.indexOf("手填网格不参与") === -1) problems.push("include_grid uncheck estimate: " + est.slice(0, 160));
  if (problems.length) { console.error(problems.join("; ")); process.exit(1); }
  // 运行 LLM 提议
  elements["j-run"].onclick();
}, 80);

setTimeout(() => {
  const problems = [];
  const confirmMsg = confirmMsgs[confirmMsgs.length - 1] || "";
  ["将调用 1 次文本 LLM（不重读 read）", "LLM 网格 ≤60 + 候选 ≤5", "手填网格不参与",
   "只出报告，不改配置", "继续？"].forEach((t) => {
    if (confirmMsg.indexOf(t) === -1) problems.push("llm confirm missing: " + t);
  });
  if (confirmMsg.indexOf("同时评估当前网格") !== -1) problems.push("llm confirm should not claim include_grid");
  const evolveUrl = urls.filter((u) => u.indexOf("/api/jobs/run?kind=evolve") !== -1);
  if (!evolveUrl.some((u) => u.indexOf("mode=llm") !== -1 && u.indexOf("min_fills=5") !== -1
    && u.indexOf("min_fills_test=2") !== -1 && u.indexOf("strategy=vp_trend") !== -1)) {
    problems.push("llm evolve url missing mode/min_fills: " + evolveUrl.join(" | "));
  }
  if (evolveUrl.some((u) => u.indexOf("include_grid=1") !== -1 || u.indexOf("grid=") !== -1 || u.indexOf("apply=") !== -1)) {
    problems.push("llm evolve url must not include grid/include_grid/apply: " + evolveUrl.join(" | "));
  }
  if (((elements["j-status"] || {}).textContent || "").indexOf("evolution 完成") === -1) {
    problems.push("j-status: " + ((elements["j-status"] || {}).textContent || ""));
  }
  if (((elements["b-status"] || {}).textContent || "").indexOf("进化完成") === -1) {
    problems.push("b-status: " + ((elements["b-status"] || {}).textContent || ""));
  }
  // ⓘ 证据范围：按钮切 hidden（内容固定在下方；按钮不挪位）
  if (!elements["j-llm-evidence-btn"] || typeof elements["j-llm-evidence-btn"].onclick !== "function") problems.push("llm evidence button not bound");
  else {
    elements["j-llm-evidence-btn"].onclick();
    if (elements["j-llm-evidence"].hidden !== false) problems.push("llm evidence did not open");
    elements["j-llm-evidence-btn"].onclick();
    if (elements["j-llm-evidence"].hidden !== true) problems.push("llm evidence did not close");
  }
  const report = reportHtml();
  ["LLM 诊断", "趋势策略在震荡段止损偏多", "提议网格", "围绕当前配置上下各取一档",
   "策略网格：", "Exit 网格：", "structural_buffer_atr", "∈ {1.5, 2.5}", "trail_distance_r",
   "LLM 网格", "网格", "带入网格", "样本脆弱", "应用采纳（写回配置）", "旧", "来源",
   "ACCEPTED 采纳", "未写回", "候选在样本外（test）也赢过基线", "chosen", "fitness", "2.80",
   "被拒提议", "stop_atr_mult 超出参数域", "model deepseek-flash", "advice_ref advice/20261215_130000.json",
   "chosen 来源：LLM 网格", "使用 48 / 总 48 decisions", "旧版本跳过 2",
   "当前配置与评估时一致", "test total R（基线 → chosen）", "test 成交 / 胜-负", "胜-负",
   "候选数 / 样本", "test（仅 chosen）"].forEach((t) => {
    if (report.indexOf(t) === -1) problems.push("llm report missing: " + t);
  });
  if (report.indexOf("建议采纳（未写回配置）") === -1) problems.push("accepted report missing writeback prompt");
  // T5.2 UX：诊断卡片（不是 .bt-meta .kv 等宽粗体行）；候选参数 chips 有间距（不粘连）
  ["diag-card", "diag-v", "诊断（为什么这么提议）", "网格说明（每个维度想验证什么）", "chg-list",
   "候选参数覆盖", "候选值", "类别", "展开候选排名", 'id="cand-rank-body" style="display:none"'].forEach((t) => {
    if (report.indexOf(t) === -1) problems.push("llm report ux token missing: " + t);
  });
  if (report.indexOf("1.5trail_distance_r") !== -1) problems.push("candidate params still glued");
  // 候选排名默认收起；点「展开候选排名」才显示明细（含显示全部/来源筛选），再点收起
  if (typeof elements["cand-rank-toggle"].onclick !== "function") problems.push("cand-rank-toggle not bound");
  else {
    elements["cand-rank-toggle"].onclick();
    const ro = reportHtml();
    if (ro.indexOf('id="cand-rank-body" style="display:none"') !== -1) problems.push("candidate ranking did not expand");
    if (ro.indexOf("收起候选排名") === -1) problems.push("candidate rank toggle label missing");
    if (ro.indexOf('data-cand-src="all"') === -1 && ro.indexOf("cand-toggle") === -1) problems.push("candidate details missing after expand");
    elements["cand-rank-toggle"].onclick();
    if (reportHtml().indexOf('id="cand-rank-body" style="display:none"') === -1) problems.push("candidate ranking did not collapse");
  }
  const hist = histHtml();
  ["20261215_130000", "20261214_180000", "ACCEPTED·未写回", "REJECTED", "已写回 0",
   "patch 历史", "2 条 · accepted 1", "LLM", "网格", "当前",
   "样本外（test）赢过基线 → 可采纳", "未采纳：test 未赢基线（可能过拟合）"].forEach((t) => {
    if (hist.indexOf(t) === -1) problems.push("llm history missing: " + t);
  });
  if (problems.length) { console.error(problems.join("; ")); process.exit(1); }
  // 带入网格
  if (typeof elements["j-copy-grid"].onclick !== "function") {
    console.error("j-copy-grid not bound"); process.exit(1);
  }
  elements["j-copy-grid"].onclick();
}, 180);

setTimeout(() => {
  const problems = [];
  const grow = (elements["j-grid-rows"] || {}).children || [];
  const gtxt = grow.map((r) => ((r.querySelector(".g-key") || {}).value || "") + "=" +
    ((r.querySelector(".g-vals") || {}).value || "")).join(";");
  ["structural_buffer_atr=1.5, 2.5", "target_source=macro, micro"].forEach((t) => {
    if (gtxt.indexOf(t) === -1) problems.push("grid editor not filled: " + gtxt);
  });
  const erow = (elements["j-exit-rows"] || {}).children || [];
  const etxt = erow.map((r) => ((r.querySelector(".g-key") || {}).value || "") + "=" +
    ((r.querySelector(".g-vals") || {}).value || "")).join(";");
  if (etxt.indexOf("trail_distance_r=1, 2") === -1) problems.push("exit editor not filled: " + etxt);
  if (elements["j-mode-grid"].className.indexOf("on") === -1) problems.push("copy-grid did not switch to grid mode");
  if (elements["j-mode-llm"].className.indexOf("on") !== -1) problems.push("llm tab still active after copy-grid");
  if (elements["j-llm-note"].style.display !== "none") problems.push("llm note still shown after copy-grid");
  if (((elements["j-run"] || {}).textContent || "").indexOf("运行 evolution") === -1) {
    problems.push("run label not restored: " + ((elements["j-run"] || {}).textContent || ""));
  }
  if (((elements["j-status"] || {}).textContent || "").indexOf("已把 LLM 网格带入网格编辑器（网格模式）") === -1) {
    problems.push("j-status copy-grid: " + ((elements["j-status"] || {}).textContent || ""));
  }
  const est = (elements["j-estimate"] || {})._html || "";
  if (est.indexOf("候选 <b>8</b> 个") === -1 || est.indexOf("8 × 33") === -1) {
    problems.push("grid estimate after copy wrong: " + est.slice(0, 180));
  }
  if (problems.length) { console.error(problems.join("; ")); process.exit(1); }
  // 切回 LLM 报告（历史「查看」）
  clickHistory("20261215_130000");
}, 230);

setTimeout(() => {
  const problems = [];
  const report = reportHtml();
  ["LLM 诊断", "应用采纳（写回配置）", "ACCEPTED 采纳"].forEach((t) => {
    if (report.indexOf(t) === -1) problems.push("reopened LLM report missing: " + t);
  });
  if (typeof elements["j-apply-btn"].onclick !== "function") problems.push("apply button not bound on reopened report");
  if (problems.length) { console.error(problems.join("; ")); process.exit(1); }
  elements["j-apply-btn"].onclick();
}, 280);

setTimeout(() => {
  const problems = [];
  const applyUrl = "/api/patches/XAUTUSDT/20261215_130000/apply";
  const applyCalls = calls.filter((c) => c.url.indexOf(applyUrl) !== -1);
  if (!applyCalls.length) problems.push("apply POST url missing");
  if (applyCalls.some((c) => c.method !== "POST")) problems.push("apply did not use POST");
  const confirmMsg = confirmMsgs[confirmMsgs.length - 1] || "";
  ["structural_buffer_atr → 1.5", "trail_distance_r → 2",
   "config/strategies/vp_trend/symbols/XAUTUSDT.yaml", "config/symbols/XAUTUSDT.yaml", "样本脆弱",
   "作用域：策略参数 = 仅 XAUTUSDT 的 symbol 覆盖", "global 默认不改", "exit = 仅 XAUTUSDT"].forEach((t) => {
    if (confirmMsg.indexOf(t) === -1) problems.push("apply confirm missing: " + t);
  });
  const report = reportHtml();
  ["已写回配置", "0.75 → 1.5", "config/strategies/vp_trend/symbols/XAUTUSDT.yaml",
   "config/symbols/XAUTUSDT.yaml", "sv2abc", "下一步：",
   "全量 计算（read 复用；只有未读 ts 会调 LLM）→ 审计",
   "影响 symbol XAUTUSDT",
   "跳过（已等于当前生效值）min_rr", "已写回"].forEach((t) => {
    if (report.indexOf(t) === -1) problems.push("applied report missing: " + t);
  });
  if (report.indexOf("建议采纳（未写回配置）") !== -1) problems.push("stale writeback prompt after apply");
  const hist = histHtml();
  ["ACCEPTED·已写回", "已写回 1", "patch 历史", "accepted 1"].forEach((t) => {
    if (hist.indexOf(t) === -1) problems.push("applied history missing: " + t);
  });
  if (((elements["j-status"] || {}).textContent || "").indexOf("已写回配置") === -1) {
    problems.push("j-status after apply: " + ((elements["j-status"] || {}).textContent || ""));
  }
  if (problems.length) { console.error(problems.join("; ")); process.exit(1); }
  console.log("ok");
}, 360);
'''


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_run_js_evolution_two_modes_and_apply(tmp_path):
    """Run 页 Evolution：网格 / LLM 两种模式、旧版本跳过告警 + 去全量刷新、LLM 报告、带入网格、应用采纳写回。"""
    harness = tmp_path / "evolution_harness.js"
    harness.write_text(EVOLUTION_HARNESS, encoding="utf-8")
    proc = subprocess.run([NODE, str(harness), str(APP_JS), str(RUN_JS)],
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


APP_CONN_HARNESS = r'''const appPath = process.argv[2];
process.on("uncaughtException", (e) => { console.error(e && e.stack || e); process.exit(1); });
process.on("unhandledRejection", (e) => { console.error(e && e.stack || e); process.exit(1); });
const elements = {};
function makeEl(id) {
  const el = { id, _html: "", style: {}, className: "", textContent: "", value: "", checked: false, disabled: false,
    onclick: null, hidden: false, attributes: {},
    setAttribute(k, v) { this.attributes[k] = String(v); }, getAttribute(k) { return this.attributes[k] == null ? null : this.attributes[k]; },
    addEventListener() {}, querySelectorAll() { return []; }, querySelector() { return null; },
    classList: { _s: {}, add(c) { this._s[c] = true; }, remove(c) { delete this._s[c]; }, toggle(c, v) { if (v) this._s[c] = true; else delete this._s[c]; }, contains(c) { return !!this._s[c]; } },
    appendChild(c) { return c; }, removeChild(c) { return c; }, insertAdjacentHTML() {},
  };
  Object.defineProperty(el, "innerHTML", { get() { return this._html; }, set(v) {
    this._html = v;
    if (this.id === "conn-banner") {
      if (v.indexOf('id="conn-retry"') !== -1) {
        const b = makeEl("conn-retry"); elements["conn-retry"] = b;
      } else { delete elements["conn-retry"]; }
    }
  } });
  return el;
}
global.window = global; global.addEventListener = () => {};
const anchors = [
  Object.assign(makeEl("a-live"), { getAttribute: (k) => (k === "data-nav" ? "/live" : null) }),
  Object.assign(makeEl("a-run"), { getAttribute: (k) => (k === "data-nav" ? "/run" : null) }),
];
global.document = {
  getElementById(id) { if (!elements[id]) elements[id] = makeEl(id); return elements[id]; },
  createElement(t) { return makeEl(t); }, createElementNS(n, x) { return makeEl("svg:" + x); },
  querySelectorAll(sel) { if (sel === "#app-nav a") return anchors; return []; },
  addEventListener() {}, hidden: false,
};
global.location = { pathname: "/run", search: "" };
global.setInterval = () => 0;
global.EventSource = undefined;
const MODE = process.argv[3] || "backtest";
let okNow = false;
const calls = [];
global.fetch = (url) => {
  const u = String(url); calls.push(u);
  if (!okNow) return Promise.reject(new Error("connect ECONNREFUSED"));
  let data = {};
  if (u.indexOf("/api/health") !== -1) data = {
    data_root: MODE === "backtest" ? "backtest" : "data", version: "26.12.15", commit: "abcdef1234567890",
    pulse: { age_seconds: 7200, at: "2026-12-15T06:00:00+00:00" },
    daemon: { running: MODE === "live" },
  };
  else if (u.indexOf("/api/gate") !== -1) data = { symbols: [] };
  return Promise.resolve({ ok: true, json: () => Promise.resolve(data) });
};
require(appPath);
let connEvents = [];
let handlerCalled = false;
setTimeout(() => {
  const p = [];
  const banner = elements["conn-banner"];
  if (!banner || banner.hidden !== false) p.push("conn banner should be visible on failure");
  if (((banner || {})._html || "").indexOf("无法连接服务") === -1) p.push("conn banner text missing restart hint");
  if (((banner || {})._html || "").indexOf("自动重试中") === -1) p.push("conn banner missing auto-retry hint");
  if (!elements["conn-retry"] || typeof elements["conn-retry"].onclick !== "function") p.push("conn retry button missing");
  // 重连：成功 → banner 隐藏 + onConn 回调 + nav aria-current
  window.BSv2.onConn((ok) => { connEvents.push(ok); });
  okNow = true;
  if (elements["conn-retry"] && typeof elements["conn-retry"].onclick === "function") elements["conn-retry"].onclick();
  setTimeout(() => {
    if (banner.hidden !== true) p.push("conn banner should hide after recovery");
    if (connEvents.indexOf(true) === -1) p.push("onConn(true) not called on recovery");
    if (anchors[1].attributes["aria-current"] !== "page") p.push("nav aria-current missing on active link");
    if (anchors[0].attributes["aria-current"] != null) p.push("inactive nav should not have aria-current");
    // 侧栏：不再显示「最新决策 N 前」（freshness 归 Backtest/Decisions）；改为数据根 + 运行代码短 commit + 时区
    if (elements["app-fresh"]) p.push("app-fresh should be removed from sidebar");
    const rootWant = MODE === "backtest" ? "backtest" : "data";
    if (((elements["app-env"] || {}).textContent || "") !== rootWant) p.push("sidebar data root: " + ((elements["app-env"] || {}).textContent || ""));
    if (((elements["app-version"] || {}).textContent || "").indexOf("v26.12.15") === -1) p.push("sidebar version: " + ((elements["app-version"] || {}).textContent || ""));
    const cm = elements["app-commit"] || {};
    if (cm.textContent !== "abcdef12") p.push("sidebar commit short hash: " + cm.textContent);
    if ((cm.title || "").indexOf("abcdef1234567890") === -1) p.push("sidebar commit title should carry full hash: " + (cm.title || ""));
    if (p.length) { console.error(p.join("; ")); process.exit(1); }
    console.log("ok");
  }, 80);
}, 80);
'''


@pytest.mark.skipif(NODE is None, reason="node not installed")
@pytest.mark.parametrize("mode", ["backtest", "data", "live"])
def test_app_connectivity_banner_and_reconnect(tmp_path, mode):
    """服务断连/重启：顶部 conn-banner 持续可见（自动重试中）+ 立即重试；恢复后隐藏、触发 onConn、nav aria-current；
    侧栏 = 数据根 + 运行代码短 commit（完整 hash/版本在 tooltip）+ 时区；不再显示「最新决策 N 前」。"""
    h = tmp_path / "app_conn_harness.js"
    h.write_text(APP_CONN_HARNESS, encoding="utf-8")
    proc = subprocess.run([NODE, str(h), str(APP_JS), mode], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


LOGS_REAL_HARNESS = r'''const fs = require("fs");
const logsPath = process.argv[2];
const P = JSON.parse(fs.readFileSync("/tmp/perf_logs.json", "utf8"));
process.on("uncaughtException", (e) => { console.error("EXC:", e && e.stack || e); process.exit(1); });
process.on("unhandledRejection", (e) => { console.error("REJ:", e && e.stack || e); process.exit(1); });
const elements = {};
function makeEl(id) {
  const el = { id, _html: "", children: [], style: {}, className: "", textContent: "", value: "", checked: false, disabled: false,
    onclick: null, onchange: null, oninput: null, _listeners: {},
    setAttribute() {}, getAttribute() { return null; }, removeAttribute() {}, appendChild(c) { this.children.push(c); return c; },
    removeChild(c) { const i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); return c; },
    addEventListener(type, fn) { this._listeners[type] = fn; },
    querySelector() { return null; }, querySelectorAll() { return []; },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } } };
  Object.defineProperty(el, "innerHTML", { get() { return this._html; }, set(v) { this._html = v; this.children = []; } });
  return el;
}
global.window = global;
global.document = { getElementById(id) { if (!elements[id]) elements[id] = makeEl(id); return elements[id]; },
  createElement(t) { return makeEl(t); }, createElementNS(n, x) { return makeEl("svg:" + x); },
  querySelectorAll() { return []; }, addEventListener() {}, hidden: false };
global.location = { pathname: "/logs", search: "" };
global.setInterval = () => 0;
let okNow = true;
const fetchLog = () => {
  if (!okNow) return Promise.reject(new Error("Failed to fetch"));
  return Promise.resolve(P.logs);
};
const listeners = {};
function esc(v) { return String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
window.BSv2 = { getJSON: fetchLog, util: { esc: esc }, onConn: (fn) => { listeners.conn = fn; }, getState: () => ({ health: P.health }), onState: (fn) => { listeners.state = fn; }, datasetBanner: () => {} };
elements["l-auto"] = makeEl("l-auto"); elements["l-auto"].checked = true;
elements["l-window"] = makeEl("l-window"); elements["l-window"].value = "525600";
elements["l-symbol"] = makeEl("l-symbol"); elements["l-symbol"].value = "";
elements["l-level"] = makeEl("l-level"); elements["l-level"].value = "";
elements["l-search"] = makeEl("l-search"); elements["l-search"].value = "";
require(logsPath);
// logs.js 初始化会把时间窗重置为 24h；本 harness 用历史日志样本（/tmp/perf_logs.json），
// 显式改成 1 年并刷新一次，避免测试随当前时间漂移（>24h 后旧日志被过滤）。
elements["l-window"].value = "525600";
if (elements["l-refresh"] && typeof elements["l-refresh"].onclick === "function") elements["l-refresh"].onclick();
const healthHtml = () => (elements["log-health"] || {})._html || "";
const bodyHtml = () => (elements["l-body"] || {})._html || "";
setTimeout(() => {
  const p = [];
  // ① 真实日志：job start 的 strategies 为字符串、decision start 为数组 → 不再崩（原来 .join is not a function）
  if (healthHtml().indexOf("加载日志失败") !== -1) p.push("unexpected load error: " + healthHtml().slice(0, 160));
  if (healthHtml().indexOf("渲染日志失败") !== -1) p.push("unexpected render error: " + healthHtml().slice(0, 160));
  if (bodyHtml().indexOf("vp_trend,vp_range") === -1) p.push("job start strategies string not rendered");
  if (bodyHtml().indexOf("vp_range, vp_trend") === -1) p.push("decision start strategies list not rendered");
  if (bodyHtml().indexOf("Job audit started") === -1) p.push("job start row missing");
  if (bodyHtml().indexOf("DECISION start") === -1) p.push("decision start row missing");
  if ((bodyHtml().match(/log-row/g) || []).length < 50) p.push("too few log rows rendered");
  // 日志路径跟随当前数据根（backtest/logs/app.jsonl，而不是写死 data/）
  var lp = (elements["log-path"] || {}).textContent || "";
  if (lp.indexOf("backtest/logs/app.jsonl") === -1) p.push("log path not root-aware: " + lp);
  if (p.length) { console.error(p.join("; ")); process.exit(1); }
  // ② 网络失败 → 错误文案 + 上次成功时间 + 立即重试；恢复后自动渲染回来
  okNow = false;
  elements["l-refresh"].onclick();
}, 120);

setTimeout(() => {
  const p = [];
  if (healthHtml().indexOf("加载日志失败（服务可能正在重启；自动重试中…）") === -1) p.push("network error message missing: " + healthHtml().slice(0, 160));
  if (healthHtml().indexOf("上次成功") === -1) p.push("last-ok time missing in error");
  if (!elements["log-retry"] || typeof elements["log-retry"].onclick !== "function") p.push("retry button missing");
  okNow = true;
  if (elements["log-retry"] && typeof elements["log-retry"].onclick === "function") elements["log-retry"].onclick();
}, 300);

setTimeout(() => {
  const p = [];
  if (healthHtml().indexOf("加载日志失败") !== -1 || healthHtml().indexOf("渲染日志失败") !== -1) p.push("error not cleared after retry: " + healthHtml().slice(0, 160));
  if (bodyHtml().indexOf("DECISION start") === -1) p.push("rows not restored after retry");
  if (p.length) { console.error(p.join("; ")); process.exit(1); }
  console.log("ok");
}, 500);
'''


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_run_js_logs_real_payload_and_retry(tmp_path):
    """Logs 页真实数据：job start 的 strategies 为字符串、decision start 为 list → 不再抛 `(r.strategies||[]).join is not a function`；
    日志路径随当前数据根（backtest/logs/app.jsonl）；网络失败 → 自动重试 + 立即重试；恢复后渲染回来。"""
    if not Path("/tmp/perf_logs.json").exists():
        pytest.skip("需要 /tmp/perf_logs.json（外部日志样本；由 perf 采集生成）")
    h = tmp_path / "logs_real_harness.js"
    h.write_text(LOGS_REAL_HARNESS, encoding="utf-8")
    proc = subprocess.run([NODE, str(h), str(LOGS_JS)], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


RUN_REFRESH_HARNESS = r'''const appPath = process.argv[2];
const runPath = process.argv[3];
process.on("uncaughtException", (e) => { console.error(e && e.stack || e); process.exit(1); });
process.on("unhandledRejection", (e) => { console.error(e && e.stack || e); process.exit(1); });
const elements = {};
function makeEl(id) {
  const el = { id, _html: "", children: [], style: {}, className: "", textContent: "", value: "", checked: false, disabled: false,
    onclick: null, onchange: null, oninput: null, clientWidth: 700,
    setAttribute() {}, setAttributeNS() {}, getAttribute() { return null; }, removeAttribute() {}, addEventListener() {},
    querySelectorAll(sel) { if (sel === ".grid-row") return this.children.slice(); return []; },
    querySelector() { return null; },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    appendChild(c) { this.children.push(c); return c; }, removeChild(c) { return c; }, firstChild: null,
    insertAdjacentHTML() {}, get lastElementChild() { return this.children[this.children.length - 1] || null; } };
  Object.defineProperty(el, "innerHTML", { get() { return this._html; }, set(v) { this._html = v; this.children = []; } });
  return el;
}
global.window = global; global.addEventListener = () => {};
global.document = { getElementById(id) { if (!elements[id]) elements[id] = makeEl(id); return elements[id]; },
  createElement(t) { return makeEl(t); }, createElementNS(n, x) { return makeEl("svg:" + x); },
  querySelectorAll(sel) {
    if (sel === "#b-strategies input:checked") return [{ value: "vp_trend" }, { value: "vp_range" }];
    if (sel === "#r-strategies input:checked") return [{ value: "vp_trend" }];
    return [];
  }, addEventListener() {} };
global.location = { pathname: "/run", search: "?symbol=XAUTUSDT&from=2026-12-14T03%3A00%3A00%2B00%3A00&to=2026-12-14T07%3A00%3A00%2B00%3A00&refresh=1" };
global.confirm = () => true; global.setInterval = () => 0; global.EventSource = undefined;
const urls = [];
const health = { supported_symbols: ["BTCUSDT", "XAUTUSDT"], strategies: ["vp_range", "vp_trend"], data_root: "backtest", version: "x" };
const plan = { symbol: "XAUTUSDT", root: "backtest",
  window: { from: "2026-12-14T03:00:00+00:00", to: "2026-12-14T07:00:00+00:00", days: 0.17, all: false, step: 2, step_minutes: 30, manifest_step: 2 },
  grid: { n: 9, requested: 9, skipped: 0, from: "2026-12-14T03:00:00+00:00", to: "2026-12-14T07:00:00+00:00" },
  history: { start: "2026-11-29T02:45:00+00:00", end: "2026-12-15T02:45:00+00:00", micro_bars: 1537, macro_bars: 385, covers: true, need_from: "2026-11-29T02:00:00+00:00", warmup_days: 14 },
  fetch: { from: "2026-11-29T02:00:00+00:00", to: "2026-12-14T07:00:00+00:00" },
  counts: { feature_new: 0, read_new: 0, read_reuse: 9, decision_new: 9, decision_reuse: 0 },
  estimate: { llm_calls: 0, avg_seconds: 9.0, llm_minutes: 0, orders_min: 1, orders_max: 3 },
  existing: { decisions: 48, orders: 13, audits: 13 },
  existing_range: { count: 48, from: "2026-12-14T03:00:00+00:00", to: "2026-12-15T02:30:00+00:00", span_days: 0.98 },
  preflight: { ok: true, llm_key_ok: true, errors: [], warnings: [] }, strategies: ["vp_range", "vp_trend"] };
const sel = { decisions: 39, orders: 13, audits: 13, closed: 3, orders_unresolved: 0,
  total_decisions: 48, range_decisions: 48, skipped_stale: 9, skipped_window: 0,
  range: { from: null, to: null, all: true }, split: { train: 27, test: 12, train_closed: 0, test_closed: 3 },
  min_fills: 5, min_fills_test: 2, margin: 1.0, exit_policy_hash: "016b9f2c7286", versions: {},
  existing_range: { count: 48, from: "2026-12-14T03:00:00+00:00", to: "2026-12-15T02:30:00+00:00", span_days: 0.98 } };
const currentConfig = { strategy: "vp_trend", strategy_version: "sv", scope: { strategy: "global", exit: "symbol:XAUTUSDT" },
  params: { min_rr: 1.0, target_source: "micro" }, param_docs: {}, other: {},
  exit: { effective: { breakeven_r: 1.5, trail_start_r: 1.0, trail_distance_r: 3.0 }, overrides: {}, exit_policy_hash: "016b9f2c7286", docs: {} },
  affected_symbols: ["BTCUSDT", "XAUTUSDT"] };
const ds = (sym) => ({ symbol: sym, decisions: 48, latest_ts: "2026-12-15T02:30:00+00:00", up_to_date: true,
  audit: { orders: 13, resolved: 13, open: 0 }, kinds: {}, stale: { strategy: 0, read: 0, distill: 0 }, stale_range: null, history: {} });
const auditStatus = { running: false, symbol: "XAUTUSDT", decisions: 48, hold: 35, orders: 13, resolved: 13, pending: 0, open: 0, total: 13, up_to_date: true, output: "" };
global.fetch = (url) => {
  const u = String(url); urls.push(u);
  let data = {};
  if (u.indexOf("/api/health") !== -1) data = health;
  else if (u.indexOf("/api/backtest/plan/") !== -1) data = plan;
  else if (u.indexOf("/api/dataset/status/") !== -1) data = ds(u.split("/api/dataset/status/")[1].split("?")[0]);
  else if (u.indexOf("/api/audits/status") !== -1) data = auditStatus;
  else if (u.indexOf("/api/audits/run") !== -1) data = { started: false, up_to_date: true };
  else if (u.indexOf("/api/audit-history/") !== -1) data = { audits: [] };
  else if (u.indexOf("/api/patches/") !== -1) data = { symbol: "XAUTUSDT", selection: sel, thresholds: { min_fills: 5, min_fills_test: 2, margin: 1.0 }, current_config: currentConfig, affected_symbols: currentConfig.affected_symbols, patches: [] };
  else if (u.indexOf("/api/history/") !== -1) data = { runs: [] };
  else if (u.indexOf("/api/jobs/status") !== -1) data = { running: false, kind: null, returncode: null, output: "" };
  return Promise.resolve({ ok: true, json: () => Promise.resolve(data) });
};
elements["b-symbol"] = makeEl("b-symbol"); elements["b-days"] = makeEl("b-days"); elements["b-days"].value = "1";
["r-symbol", "a-symbol", "j-symbol"].forEach((id) => { elements[id] = makeEl(id); });
elements["j-strategy"] = makeEl("j-strategy"); elements["j-strategy"].value = "vp_trend";
elements["j-min-fills"] = makeEl("j-min-fills"); elements["j-min-fills"].value = "5";
elements["j-min-fills-test"] = makeEl("j-min-fills-test"); elements["j-min-fills-test"].value = "2";
require(appPath); require(runPath);
setTimeout(() => {
  const p = [];
  // 旧版本横幅「刷新这 N 个」深链 → Run 页自动：选 symbol、填 From/To=旧版本范围、不勾全量、自动预检、提示怎么继续
  if (elements["b-symbol"].value !== "XAUTUSDT") p.push("b-symbol: " + elements["b-symbol"].value);
  if (elements["j-symbol"].value !== "XAUTUSDT") p.push("j-symbol: " + elements["j-symbol"].value);
  if (elements["b-all"].checked !== false) p.push("b-all should be unchecked");
  if (elements["b-from"].value !== "2026-12-14T03:00:00+00:00") p.push("b-from: " + elements["b-from"].value);
  if (elements["b-to"].value !== "2026-12-14T07:00:00+00:00") p.push("b-to: " + elements["b-to"].value);
  if (elements["b-days"].disabled !== false) p.push("b-days should be enabled");
  const plans = urls.filter((u) => u.indexOf("/api/backtest/plan/XAUTUSDT") !== -1);
  if (!plans.some((u) => u.indexOf("ts_from=2026-12-14T03%3A00%3A00%2B00%3A00") !== -1 && u.indexOf("ts_to=2026-12-14T07%3A00%3A00%2B00%3A00") !== -1)) p.push("plan not called with stale range: " + plans.join(" | "));
  if (plans.some((u) => u.indexOf("all=1") !== -1)) p.push("refresh deep-link should not use all=1");
  // 步长：深链/首次预检不能按默认 15m 切窗口；下拉应同步为 manifest 30m（step=2）
  if (plans.some((u) => u.indexOf("step=1") !== -1 || u.indexOf("step=0") !== -1)) p.push("refresh deep-link must not send default 15m step: " + plans.join(" | "));
  if (((elements["b-step"] || {}).value || "") !== "2") p.push("b-step not synced to manifest: " + (elements["b-step"] || {}).value);
  const st = (elements["b-status"] || {}).textContent || "";
  ["已填入旧版本范围（9 个 ts）", "read 新建 0", "decision 新建 9", "点「计算」", "审计"].forEach((t) => {
    if (st.indexOf(t) === -1) p.push("b-status missing: " + t + " | " + st);
  });
  const planHtml = (elements["b-plan-box"] || {})._html || "";
  ["本次遍历", "LLM 次数 = read 新建", "已有范围", "填入已有范围"].forEach((t) => {
    if (planHtml.indexOf(t) === -1) p.push("plan box missing: " + t);
  });
  if (p.length) { console.error(p.join("; ")); process.exit(1); }
  console.log("ok");
}, 260);
'''


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_run_js_url_refresh_deeplink_prefills_stale_range(tmp_path):
    """Decisions 旧版本横幅「刷新这 N 个」深链 → /run?symbol=…&from=…&to=…&refresh=1：
    自动选 symbol、填旧版本范围、不勾全量、预检、提示 read 新建 0/decision 新建 N → 点计算→审计。"""
    h = tmp_path / "run_refresh_harness.js"
    h.write_text(RUN_REFRESH_HARNESS, encoding="utf-8")
    proc = subprocess.run([NODE, str(h), str(APP_JS), str(RUN_JS)], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


RUN_STALE_WARN_HARNESS = r'''const appPath = process.argv[2];
const runPath = process.argv[3];
process.on("uncaughtException", (e) => { console.error(e && e.stack || e); process.exit(1); });
process.on("unhandledRejection", (e) => { console.error(e && e.stack || e); process.exit(1); });
const elements = {};
function makeEl(id) {
  const el = { id, _html: "", children: [], style: {}, className: "", textContent: "", value: "", checked: false, disabled: false,
    onclick: null, onchange: null, oninput: null, clientWidth: 700,
    setAttribute() {}, setAttributeNS() {}, getAttribute() { return null; }, removeAttribute() {}, addEventListener() {},
    querySelectorAll(sel) { if (sel === ".grid-row") return this.children.slice(); return []; },
    querySelector() { return null; },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    appendChild(c) { this.children.push(c); return c; }, removeChild(c) { return c; }, firstChild: null,
    insertAdjacentHTML() {}, get lastElementChild() { return this.children[this.children.length - 1] || null; } };
  Object.defineProperty(el, "innerHTML", { get() { return this._html; }, set(v) { this._html = v; this.children = []; } });
  return el;
}
global.window = global; global.addEventListener = () => {};
global.document = { getElementById(id) { if (!elements[id]) elements[id] = makeEl(id); return elements[id]; },
  createElement(t) { return makeEl(t); }, createElementNS(n, x) { return makeEl("svg:" + x); },
  querySelectorAll(sel) {
    if (sel === "#b-strategies input:checked") return [{ value: "vp_trend" }, { value: "vp_range" }];
    if (sel === "#r-strategies input:checked") return [{ value: "vp_trend" }];
    return [];
  }, addEventListener() {} };
global.location = { pathname: "/run", search: "?symbol=XAUTUSDT" };
global.confirm = () => true; global.setInterval = () => 0; global.EventSource = undefined;
const urls = [];
const health = { supported_symbols: ["BTCUSDT", "XAUTUSDT"], strategies: ["vp_range", "vp_trend"], data_root: "backtest", version: "x" };
const plan = { symbol: "XAUTUSDT", root: "backtest",
  window: { from: "2026-12-14T08:00:00+00:00", to: "2026-12-15T07:00:00+00:00", days: 1, all: false, step: 2, step_minutes: 30, manifest_step: 2 },
  grid: { n: 47, requested: 48, skipped: 1, from: "2026-12-14T08:00:00+00:00", to: "2026-12-15T07:00:00+00:00" },
  history: { start: "2026-11-29T02:45:00+00:00", end: "2026-12-15T02:45:00+00:00", micro_bars: 1537, macro_bars: 385, covers: true, need_from: "2026-11-29T02:00:00+00:00", warmup_days: 14 },
  fetch: { from: "2026-11-29T02:00:00+00:00", to: "2026-12-14T07:00:00+00:00" },
  counts: { feature_new: 0, read_new: 9, read_reuse: 38, decision_new: 9, decision_reuse: 38 },
  estimate: { llm_calls: 0, avg_seconds: 9.0, llm_minutes: 0, orders_min: 1, orders_max: 3 },
  existing: { decisions: 48, orders: 13, audits: 13 },
  existing_range: { count: 48, from: "2026-12-14T03:00:00+00:00", to: "2026-12-15T02:30:00+00:00", span_days: 0.98 },
  preflight: { ok: true, llm_key_ok: true, errors: [], warnings: [] }, strategies: ["vp_range", "vp_trend"] };
const sel = { decisions: 39, orders: 13, audits: 13, closed: 3, orders_unresolved: 0,
  total_decisions: 48, range_decisions: 48, skipped_stale: 9, skipped_window: 0,
  range: { from: null, to: null, all: true }, split: { train: 27, test: 12, train_closed: 0, test_closed: 3 },
  min_fills: 5, min_fills_test: 2, margin: 1.0, exit_policy_hash: "016b9f2c7286", versions: {},
  existing_range: { count: 48, from: "2026-12-14T03:00:00+00:00", to: "2026-12-15T02:30:00+00:00", span_days: 0.98 } };
const currentConfig = { strategy: "vp_trend", strategy_version: "sv", scope: { strategy: "global", exit: "symbol:XAUTUSDT" },
  params: { min_rr: 1.0, target_source: "micro" }, param_docs: {}, other: {},
  exit: { effective: { breakeven_r: 1.5, trail_start_r: 1.0, trail_distance_r: 3.0 }, overrides: {}, exit_policy_hash: "016b9f2c7286", docs: {} },
  affected_symbols: ["BTCUSDT", "XAUTUSDT"] };
const ds = (sym) => ({ symbol: sym, decisions: 57, latest_ts: "2026-12-15T07:00:00+00:00", up_to_date: false,
  audit: { orders: 13, resolved: 13, open: 0 }, kinds: {}, stale: { strategy: 9, read: 0, distill: 0 },
  stale_range: { from: "2026-12-14T03:00:00+00:00", to: "2026-12-14T07:00:00+00:00", from_ts: 1797217200000, to_ts: 1797231600000, count: 9 }, history: {} });
const auditStatus = { running: false, symbol: "XAUTUSDT", decisions: 48, hold: 35, orders: 13, resolved: 13, pending: 0, open: 0, total: 13, up_to_date: true, output: "" };
global.fetch = (url) => {
  const u = String(url); urls.push(u);
  let data = {};
  if (u.indexOf("/api/health") !== -1) data = health;
  else if (u.indexOf("/api/backtest/plan/") !== -1) data = plan;
  else if (u.indexOf("/api/dataset/status/") !== -1) data = ds(u.split("/api/dataset/status/")[1].split("?")[0]);
  else if (u.indexOf("/api/audits/status") !== -1) data = auditStatus;
  else if (u.indexOf("/api/audits/run") !== -1) data = { started: false, up_to_date: true };
  else if (u.indexOf("/api/audit-history/") !== -1) data = { audits: [] };
  else if (u.indexOf("/api/patches/") !== -1) data = { symbol: "XAUTUSDT", selection: sel, thresholds: { min_fills: 5, min_fills_test: 2, margin: 1.0 }, current_config: currentConfig, affected_symbols: currentConfig.affected_symbols, patches: [] };
  else if (u.indexOf("/api/history/") !== -1) data = { runs: [] };
  else if (u.indexOf("/api/jobs/status") !== -1) data = { running: false, kind: null, returncode: null, output: "" };
  return Promise.resolve({ ok: true, json: () => Promise.resolve(data) });
};
elements["b-symbol"] = makeEl("b-symbol"); elements["b-days"] = makeEl("b-days"); elements["b-days"].value = "1";
["r-symbol", "a-symbol", "j-symbol"].forEach((id) => { elements[id] = makeEl(id); });
elements["j-strategy"] = makeEl("j-strategy"); elements["j-strategy"].value = "vp_trend";
elements["j-min-fills"] = makeEl("j-min-fills"); elements["j-min-fills"].value = "5";
elements["j-min-fills-test"] = makeEl("j-min-fills-test"); elements["j-min-fills-test"].value = "2";
require(appPath); require(runPath);
setTimeout(() => {
  const p = [];
  // 默认窗口（最近 1 天 = 12-14 21:00→12-15 20:00 NZ）不含旧版本（16:00→20:00）→ 预检里明确警告 + 一键填旧版本范围
  const planHtml = (elements["b-plan-box"] || {})._html || "";
  ["该根还有 9 条旧版本", "不在本次窗口内", "本次计算不会刷新它们", "填入旧版本范围（9 个，0 LLM）"].forEach((t) => {
    if (planHtml.indexOf(t) === -1) p.push("stale-window warning missing: " + t);
  });
  if (!elements["b-fill-stale"] || typeof elements["b-fill-stale"].onclick !== "function") p.push("b-fill-stale button missing");
  if (p.length) { console.error(p.join("; ")); process.exit(1); }
  const before = urls.length;
  elements["b-fill-stale"].onclick();
  setTimeout(() => {
    const q = [];
    if (elements["b-all"].checked !== false) q.push("b-all should be unchecked");
    if (elements["b-from"].value !== "2026-12-14T03:00:00+00:00") q.push("b-from: " + elements["b-from"].value);
    if (elements["b-to"].value !== "2026-12-14T07:00:00+00:00") q.push("b-to: " + elements["b-to"].value);
    const plans = urls.slice(before).filter((u) => u.indexOf("/api/backtest/plan/XAUTUSDT") !== -1);
    if (!plans.some((u) => u.indexOf("ts_from=2026-12-14T03%3A00%3A00%2B00%3A00") !== -1 && u.indexOf("ts_to=2026-12-14T07%3A00%3A00%2B00%3A00") !== -1)) q.push("stale fill did not re-plan with stale range: " + plans.join(" | "));
    if (plans.some((u) => u.indexOf("step=1") !== -1 || u.indexOf("step=0") !== -1 || u.indexOf("all=1") !== -1)) q.push("stale fill plan must not send 15m/all=1");
    const st = (elements["b-status"] || {}).textContent || "";
    ["已填入旧版本范围（9 个 ts", "合法 9 个", "点「计算」", "审计"].forEach((t) => {
      if (st.indexOf(t) === -1) q.push("b-status missing: " + t + " | " + st);
    });
    if (q.length) { console.error(q.join("; ")); process.exit(1); }
    console.log("ok");
  }, 120);
}, 260);
'''


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_run_js_plan_warns_stale_outside_window(tmp_path):
    """旧版本不在当前窗口（如默认「最近 1 天」）时，预检框明确警告「本次计算不会刷新它们」+「填入旧版本范围（N 个，0 LLM）」：
    点击后取消全量、填 From/To=旧版本范围、重新预检（不发送 15m/all）、状态行提示确认「合法 N 个」→ 计算 → 审计。"""
    h = tmp_path / "run_stale_warn_harness.js"
    h.write_text(RUN_STALE_WARN_HARNESS, encoding="utf-8")
    proc = subprocess.run([NODE, str(h), str(APP_JS), str(RUN_JS)], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


RUN_DIRTY_PLAN_HARNESS = r'''const appPath = process.argv[2];
const runPath = process.argv[3];
process.on("uncaughtException", (e) => { console.error(e && e.stack || e); process.exit(1); });
process.on("unhandledRejection", (e) => { console.error(e && e.stack || e); process.exit(1); });
const elements = {};
function makeEl(id) {
  const el = { id, _html: "", children: [], style: {}, className: "", textContent: "", value: "", checked: false, disabled: false,
    onclick: null, onchange: null, oninput: null, clientWidth: 700,
    setAttribute() {}, setAttributeNS() {}, getAttribute() { return null; }, removeAttribute() {}, addEventListener() {},
    querySelectorAll() { return []; }, querySelector() { return null; },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    appendChild(c) { this.children.push(c); return c; }, removeChild(c) { return c; }, firstChild: null,
    insertAdjacentHTML() {}, get lastElementChild() { return this.children[this.children.length - 1] || null; } };
  Object.defineProperty(el, "innerHTML", { get() { return this._html; }, set(v) { this._html = v; this.children = []; } });
  return el;
}
global.window = global; global.addEventListener = () => {};
global.document = { getElementById(id) { if (!elements[id]) elements[id] = makeEl(id); return elements[id]; },
  createElement(t) { return makeEl(t); }, createElementNS(n, x) { return makeEl("svg:" + x); },
  querySelectorAll(sel) {
    if (sel === "#b-strategies input:checked") return [{ value: "vp_trend" }, { value: "vp_range" }];
    if (sel === "#r-strategies input:checked") return [{ value: "vp_trend" }];
    return [];
  }, addEventListener() {} };
global.location = { pathname: "/run", search: "?symbol=XAUTUSDT" };
global.confirm = () => true; global.setInterval = () => 0; global.EventSource = undefined;
const urls = [];
const health = { supported_symbols: ["BTCUSDT", "XAUTUSDT"], strategies: ["vp_range", "vp_trend"], data_root: "backtest", version: "x" };
function planFor(u) {
  const q = new URLSearchParams(u.split("?")[1] || "");
  const frm = q.get("ts_from") || q.get("from"), to = q.get("ts_to") || q.get("to") || "2026-12-15T08:00:00+00:00";
  const base = { symbol: "XAUTUSDT", root: "backtest",
    history: { start: "2026-11-29T02:45:00+00:00", end: "2026-12-15T08:30:00+00:00", micro_bars: 1560, macro_bars: 390, covers: false,
      need_from: "2026-11-01T23:00:00+00:00", warmup_days: 14 },
    estimate: { llm_calls: 0, avg_seconds: 9.0, llm_minutes: 0, orders_min: 18, orders_max: 34 },
    existing: { decisions: 96, orders: 23, audits: 22 },
    existing_range: { count: 57, from: "2026-12-14T03:00:00+00:00", to: "2026-12-15T07:00:00+00:00", span_days: 1.17 },
    preflight: { ok: true, llm_key_ok: true, errors: [], warnings: [] }, strategies: ["vp_range", "vp_trend"] };
  if (frm) {
    return Object.assign(base, {
      window: { from: frm, to: to, days: null, all: false, step: 2, step_minutes: 30, manifest_step: 2 },
      grid: { n: 1409, requested: 1409, skipped: 0, from: frm, to: to },
      fetch: { from: "2026-11-01T23:00:00+00:00", to: to },
      counts: { feature_new: 1361, read_new: 1361, read_reuse: 48, decision_new: 1370, decision_reuse: 39 },
    });
  }
  return Object.assign(base, {
    window: { from: "2026-12-14T09:00:00+00:00", to: "2026-12-15T08:30:00+00:00", days: 1, all: false, step: 2, step_minutes: 30, manifest_step: 2 },
    grid: { n: 48, requested: 48, skipped: 0, from: "2026-12-14T09:00:00+00:00", to: "2026-12-15T08:30:00+00:00" },
    fetch: { from: "2026-11-30T08:00:00+00:00", to: "2026-12-15T08:30:00+00:00" },
    counts: { feature_new: 3, read_new: 12, read_reuse: 36, decision_new: 12, decision_reuse: 36 },
  });
}
const ds = (sym) => ({ symbol: sym, decisions: 57, latest_ts: "2026-12-15T07:00:00+00:00", up_to_date: false,
  audit: { orders: 13, resolved: 13, open: 0 }, kinds: {}, stale: { strategy: 9, read: 0, distill: 0 }, stale_range: null,
  history: {} });
global.fetch = (url) => {
  const u = String(url); urls.push(u);
  let data = {};
  if (u.indexOf("/api/health") !== -1) data = health;
  else if (u.indexOf("/api/backtest/plan/") !== -1) data = planFor(u);
  else if (u.indexOf("/api/dataset/status/") !== -1) data = ds(u.split("/api/dataset/status/")[1].split("?")[0]);
  else if (u.indexOf("/api/jobs/run") !== -1) {
    const kind = u.indexOf("kind=history") !== -1 ? "history" : "run";
    data = { started: true, kind: kind, symbol: "XAUTUSDT" };
  }
  else if (u.indexOf("/api/jobs/status") !== -1) data = { running: false, kind: "history", returncode: 0, output: "" };
  else if (u.indexOf("/api/audits/status") !== -1) data = { running: false, pending: 0, orders: 13, resolved: 13 };
  else if (u.indexOf("/api/patches/") !== -1) data = { symbol: "XAUTUSDT", selection: { decisions: 0, orders: 0 }, patches: [] };
  else if (u.indexOf("/api/history/") !== -1) data = { runs: [] };
  return Promise.resolve({ ok: true, json: () => Promise.resolve(data) });
};
elements["b-symbol"] = makeEl("b-symbol");
elements["b-days"] = makeEl("b-days"); elements["b-days"].value = "1";
["r-symbol", "a-symbol", "j-symbol"].forEach((id) => { elements[id] = makeEl(id); });
require(appPath); require(runPath);
setTimeout(() => {
  const p = [];
  const planHtml0 = (elements["b-plan-box"] || {})._html || "";
  if (planHtml0.indexOf("拉 raw 范围") === -1) p.push("plan missing 拉 raw 范围 row");
  if (!/11[\/-]30 2[01]:/.test(planHtml0) && !/12[\/-]01 0[0-9]:/.test(planHtml0)) p.push("default 拉 raw 范围 missing: " + planHtml0.slice(0, 200));
  if (p.length) { console.error(p.join("; ")); process.exit(1); }
  // 改 From/To（不触发 change/不点预检）→ 直接点「拉 raw」：必须先按新 From/To 预检，且 history 用新 fetch 范围
  elements["b-from"].value = "2026-11-16T00:00:00Z";
  elements["b-to"].value = "2026-12-15T08:00:00Z";
  const before = urls.length;
  elements["b-raw"].onclick();
  setTimeout(() => {
    const q = [];
    const newUrls = urls.slice(before);
    const plans = newUrls.filter((u) => u.indexOf("/api/backtest/plan/") !== -1);
    if (!plans.some((u) => u.indexOf("ts_from=2026-11-16T00%3A00%3A00Z") !== -1 && u.indexOf("ts_to=2026-12-15T08%3A00%3A00Z") !== -1)) q.push("dirty 拉 raw did not re-plan with new From/To (ts_from/ts_to): " + newUrls.join(" | "));
    const hist = newUrls.filter((u) => u.indexOf("/api/jobs/run") !== -1 && u.indexOf("kind=history") !== -1);
    if (hist.length !== 1) q.push("history job count: " + hist.length);
    else if (hist[0].indexOf("ts_from=2026-11-01T23%3A00%3A00%2B00%3A00") === -1) q.push("history used stale fetch range: " + hist[0]);
    const box = (elements["b-plan-box"] || {})._html || "";
    if (box.indexOf("1409") === -1) q.push("plan box not refreshed to 1409 after dirty raw");
    if (q.length) { console.error(q.join("; ")); process.exit(1); }
    // 再改 From/To（不预检）→ 直接点「计算」：必须用新范围，不用旧 1409 网格
    elements["b-from"].value = "2026-11-20T00:00:00Z";
    elements["b-to"].value = "2026-12-15T07:00:00Z";
    const before2 = urls.length;
    elements["b-run"].onclick();
    setTimeout(() => {
      const q2 = [];
      const newUrls2 = urls.slice(before2);
      const plans2 = newUrls2.filter((u) => u.indexOf("/api/backtest/plan/") !== -1);
      if (!plans2.some((u) => u.indexOf("ts_from=2026-11-20T00%3A00%3A00Z") !== -1 && u.indexOf("ts_to=2026-12-15T07%3A00%3A00Z") !== -1)) q2.push("dirty 计算 did not re-plan: " + newUrls2.join(" | "));
      const runs = newUrls2.filter((u) => u.indexOf("/api/jobs/run") !== -1 && u.indexOf("kind=run") !== -1);
      if (runs.length !== 1) q2.push("run job count: " + runs.length);
      else {
        if (runs[0].indexOf("ts_from=2026-11-20T00%3A00%3A00") === -1) q2.push("run used stale grid.from: " + runs[0]);
        if (runs[0].indexOf("ts_to=2026-12-15T07%3A00%3A00") === -1) q2.push("run used stale grid.to: " + runs[0]);
        if (runs[0].indexOf("step=2") === -1) q2.push("run step missing: " + runs[0]);
      }
      if (q2.length) { console.error(q2.join("; ")); process.exit(1); }
      console.log("ok");
    }, 150);
  }, 180);
}, 260);
'''


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_run_js_dirty_from_to_replans_before_raw_and_run(tmp_path):
    """改 From/To 后不点预检直接点「拉 raw」/「计算」：必须先按当前 From/To 自动预检，再用新 fetch/网格范围
    （修复：onBRaw/onBRun 用上一次预检的 fetch/grid → 只补默认窗口尾部 / 跑错窗口）；预检框显示「拉 raw 范围」。"""
    h = tmp_path / "run_dirty_plan_harness.js"
    h.write_text(RUN_DIRTY_PLAN_HARNESS, encoding="utf-8")
    proc = subprocess.run([NODE, str(h), str(APP_JS), str(RUN_JS)], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


GRID_REQUIRED_HARNESS = r'''const appPath = process.argv[2];
const runPath = process.argv[3];
process.on("uncaughtException", (e) => { console.error(e && e.stack || e); process.exit(1); });
process.on("unhandledRejection", (e) => { console.error(e && e.stack || e); process.exit(1); });
const elements = {};
function makeEl(id) {
  const el = { id, _html: "", children: [], style: {}, className: "", textContent: "", value: "",
    checked: false, disabled: false, onclick: null, onchange: null, oninput: null, clientWidth: 700,
    setAttribute() {}, setAttributeNS() {}, getAttribute() { return null; }, removeAttribute() {},
    addEventListener() {},
    querySelectorAll(sel) {
      if (sel === ".grid-row") return this.children.slice();
      if (sel === "button[data-patch]") return this._patchBtns || [];
      return [];
    },
    querySelector() { return null; },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    appendChild(c) { this.children.push(c); return c; }, removeChild(c) { return c; }, firstChild: null,
    insertAdjacentHTML(pos, html) {
      this._html += html;
      const vals = [];
      String(html).replace(/value="([^"]*)"/g, (_, v) => { vals.push(v); return _; });
      const row = makeEl("row");
      row.querySelector = (sel) => sel === ".g-key" ? { value: vals[0] || "" }
        : sel === ".g-vals" ? { value: vals[1] || "" } : null;
      this.children.push(row);
    },
    get lastElementChild() { return this.children[this.children.length - 1] || null; },
  };
  Object.defineProperty(el, "innerHTML", { get() { return this._html; }, set(v) { this._html = v; this.children = []; } });
  return el;
}
global.window = global; global.addEventListener = () => {};
global.document = { getElementById(id) { if (!elements[id]) elements[id] = makeEl(id); return elements[id]; },
  createElement(tag) { return makeEl(tag); }, createElementNS(ns, name) { return makeEl("svg:" + name); },
  querySelectorAll(sel) {
    if (sel === "#b-strategies input:checked") return [{ value: "vp_trend" }, { value: "vp_range" }];
    return [];
  }, addEventListener() {} };
global.location = { pathname: "/run", search: "" };
const confirmMsgs = [];
global.confirm = (m) => { confirmMsgs.push(String(m || "")); return true; };
global.setInterval = () => 0;
global.EventSource = undefined;

const health = { supported_symbols: ["BTCUSDT"], strategies: ["vp_range", "vp_trend"],
  pulse: { at: "2026-12-15T06:00:00+00:00" }, daemon: { running: false }, data_root: "backtest", version: "26.12.15" };
const plan = { symbol: "BTCUSDT", root: "backtest",
  window: { from: "2026-12-12T06:00:00+00:00", to: "2026-12-15T06:00:00+00:00", days: 3, all: false, step: 2, step_minutes: 30, manifest_step: 2 },
  grid: { n: 145, requested: 145, skipped: 0, from: "2026-12-12T06:00:00+00:00", to: "2026-12-15T06:00:00+00:00" },
  history: { start: "2026-11-28T05:00:00+00:00", end: "2026-12-15T06:00:00+00:00", micro_bars: 1637, macro_bars: 409, covers: true, need_from: "2026-11-28T05:00:00+00:00", warmup_days: 14 },
  fetch: { from: "2026-11-28T05:00:00+00:00", to: "2026-12-15T06:00:00+00:00" },
  counts: { feature_new: 0, read_new: 0, read_reuse: 145, decision_new: 0, decision_reuse: 145 },
  estimate: { llm_calls: 0, avg_seconds: 8.6, llm_minutes: 0.0, orders_min: 20, orders_max: 40 },
  existing: { decisions: 145, orders: 27, audits: 25 }, preflight: { ok: true, llm_key_ok: true, errors: [], warnings: [] },
  strategies: ["vp_range", "vp_trend"] };
const sel = { decisions: 145, orders: 27, audits: 25, closed: 16, orders_unresolved: 2,
  total_decisions: 145, range_decisions: 145, skipped_stale: 0, skipped_window: 0,
  range: { from: null, to: null, all: true }, split: { train: 101, test: 44, train_closed: 12, test_closed: 4 },
  min_fills: 5, min_fills_test: 2, margin: 1.0, exit_policy_hash: "4e36f93e604d", versions: {} };
const ds = { symbol: "BTCUSDT", decisions: 145, latest_ts: "2026-12-15T06:00:00+00:00", up_to_date: true,
  audit: { orders: 27, resolved: 25, open: 2 }, kinds: { hold: 118, tp: 1, sl: 15, no_fill: 9, open: 2 },
  history: { start: "2026-11-28T05:00:00+00:00", end: "2026-12-15T06:00:00+00:00", micro_bars: 1637, macro_bars: 409 },
  stale: { strategy: 0, read: 0, distill: 0 } };
const auditStatus = { running: false, symbol: "BTCUSDT", decisions: 145, hold: 118, orders: 27,
  resolved: 25, pending: 2, open: 2, total: 27, up_to_date: false, output: "" };
let jobKind = null;
const urls = [];
global.fetch = (url) => {
  const u = String(url);
  urls.push(u);
  let data = {}, ok = true, status = 200;
  if (u.indexOf("/api/health") !== -1) data = health;
  else if (u.indexOf("/api/backtest/plan/") !== -1) data = plan;
  else if (u.indexOf("/api/dataset/status/") !== -1) data = ds;
  else if (u.indexOf("/api/audits/status") !== -1) data = auditStatus;
  else if (u.indexOf("/api/audits/run") !== -1) data = { started: false, up_to_date: true };
  else if (u.indexOf("/api/audit-history/") !== -1) data = { audits: [] };
  else if (u.indexOf("/api/patches/") !== -1) data = { symbol: "BTCUSDT", selection: sel,
      thresholds: { min_fills: 5, min_fills_test: 2, margin: 1.0 },
      grid_limits: { max_dims: 5, max_dim_values: 6, max_candidates: 60 },
      default_grid: { min_rr: [1.2] },
      patches: [] };
  else if (u.indexOf("/api/jobs/run") !== -1) {
    jobKind = u.indexOf("kind=evolve") !== -1 ? "evolve" : "run";
    data = { started: true, kind: jobKind, symbol: "BTCUSDT" };
  }
  else if (u.indexOf("/api/jobs/status") !== -1) data = { running: false, kind: jobKind, symbol: "BTCUSDT",
      cmd: "x", returncode: 0, started_at: new Date().toISOString(), output: "ok\n" };
  else if (u.indexOf("/api/history/") !== -1) data = { runs: [] };
  return Promise.resolve({ ok, status, json: () => Promise.resolve(data) });
};
elements["b-symbol"] = makeEl("b-symbol"); elements["b-symbol"].value = "BTCUSDT";
elements["b-days"] = makeEl("b-days"); elements["b-days"].value = "3";
["r-symbol", "a-symbol", "j-symbol"].forEach((id) => { elements[id] = makeEl(id); elements[id].value = "BTCUSDT"; });
elements["j-strategy"] = makeEl("j-strategy"); elements["j-strategy"].value = "vp_trend";
elements["j-min-fills"] = makeEl("j-min-fills"); elements["j-min-fills"].value = "5";
elements["j-min-fills-test"] = makeEl("j-min-fills-test"); elements["j-min-fills-test"].value = "2";
require(appPath); require(runPath);
const txt = (id) => ((elements[id] || {})._html || (elements[id] || {}).textContent || "");
setTimeout(() => {
  const p = [];
  // ① 启动后编辑器为空（即使 API 返回 default_grid 也不预填）
  const grow = elements["j-grid-rows"] || makeEl("j-grid-rows");
  if (grow.children.length !== 0) p.push("grid editor should start empty, got " + grow.children.length);
  // ② 网格模式：空网格 → 预估提示 + 运行按钮禁用 + 点击报错且不启动 job
  const est1 = txt("j-estimate");
  if (est1.indexOf("未填网格") === -1 || est1.indexOf("不再有默认网格") === -1) p.push("empty-grid estimate: " + est1.slice(0, 120));
  if (elements["j-run"].disabled !== true) p.push("j-run should be disabled with empty grid in grid mode");
  elements["j-run"].onclick();
  if (((elements["j-status"] || {}).textContent || "").indexOf("网格为空") === -1) p.push("empty-grid status: " + ((elements["j-status"] || {}).textContent || ""));
  if (urls.some((u) => u.indexOf("/api/jobs/run") !== -1)) p.push("job must not start with empty grid");
  // ③ 切 LLM 模式：不需要网格 → 按钮可用、预估提示手填网格不参与
  elements["j-mode-llm"].onclick();
  if (elements["j-run"].disabled !== false) p.push("j-run should be enabled in llm mode without grid");
  const est2 = txt("j-estimate");
  if (est2.indexOf("手填网格不参与") === -1) p.push("llm estimate: " + est2.slice(0, 120));
  // ④ 勾对照但网格为空 → 提示 + 禁用 + 点击报错
  elements["j-include-grid"].checked = true;
  elements["j-include-grid"].onchange();
  const est3 = txt("j-estimate");
  if (est3.indexOf("已勾选对照但网格为空") === -1) p.push("include_grid empty estimate: " + est3.slice(0, 140));
  if (elements["j-run"].disabled !== true) p.push("j-run should be disabled when include_grid without grid");
  elements["j-run"].onclick();
  if (((elements["j-status"] || {}).textContent || "").indexOf("同时评估当前网格") === -1) p.push("include_grid empty status: " + ((elements["j-status"] || {}).textContent || ""));
  if (urls.some((u) => u.indexOf("/api/jobs/run") !== -1)) p.push("job must not start with include_grid & empty grid");
  // ⑤ 用户自己填网格 → 对照可用；切回网格模式 → 预估/按钮可用
  const g = elements["j-grid-rows"];
  g.insertAdjacentHTML("beforeend", '<input class="g-key" value="min_rr"><input class="g-vals" value="1.2, 1.5">');
  elements["j-include-grid"].onchange();
  const est4 = txt("j-estimate");
  if (est4.indexOf("同时对照当前网格 2 个") === -1) p.push("include_grid estimate after fill: " + est4.slice(0, 140));
  if (elements["j-run"].disabled !== false) p.push("j-run should be enabled after filling grid");
  elements["j-include-grid"].checked = false;
  elements["j-include-grid"].onchange();
  elements["j-mode-grid"].onclick();
  const est5 = txt("j-estimate");
  if (est5.indexOf("候选 <b>2</b> 个") === -1 || est5.indexOf("2 × 101") === -1) p.push("grid estimate after fill: " + est5.slice(0, 140));
  if (elements["j-run"].disabled !== false) p.push("j-run should be enabled in grid mode after fill");
  // ⑥ 运行网格模式：URL 带用户填的 grid（不是默认）→ 任务完成
  elements["j-run"].onclick();
  setTimeout(() => {
    const evo = urls.filter((u) => u.indexOf("/api/jobs/run?kind=evolve") !== -1);
    if (!evo.some((u) => u.indexOf("mode=grid") !== -1 && u.indexOf("grid=") !== -1 && u.indexOf("min_rr") !== -1)) p.push("evolve url must carry user grid: " + evo.join(" | "));
    if (!confirmMsgs.some((m) => m.indexOf("候选 2 个") !== -1 && m.indexOf("只出报告") !== -1)) p.push("confirm missing candidate count/report-only: " + confirmMsgs.join(" | ").slice(0, 200));
    if (p.length) { console.error(p.join("; ")); process.exit(1); }
    console.log("ok");
  }, 120);
}, 160);
'''


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_run_js_evolution_grid_required_no_default(tmp_path):
    """不再有默认网格：编辑器不预填；网格模式空网格报错且不发 job；LLM 模式免网格；勾对照需非空网格；用户填网格后可跑（URL 带 grid）。"""
    h = tmp_path / "grid_required_harness.js"
    h.write_text(GRID_REQUIRED_HARNESS, encoding="utf-8")
    proc = subprocess.run([NODE, str(h), str(APP_JS), str(RUN_JS)],
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


CONFIG_GATE_HARNESS = r'''const appPath = process.argv[2];
const runPath = process.argv[3];
process.on("uncaughtException", (e) => { console.error(e && e.stack || e); process.exit(1); });
process.on("unhandledRejection", (e) => { console.error(e && e.stack || e); process.exit(1); });
const elements = {};
function makeEl(id) {
  const el = { id, _html: "", children: [], style: {}, className: "", textContent: "", value: "",
    checked: false, disabled: false, onclick: null, onchange: null, oninput: null, clientWidth: 700,
    setAttribute() {}, setAttributeNS() {}, getAttribute() { return null; }, removeAttribute() {},
    addEventListener() {},
    querySelectorAll(sel) {
      if (sel === ".grid-row") return this.children.slice();
      if (sel === "button[data-patch]") return this._patchBtns || [];
      if (sel === "[data-cand-src]") return this._candBtns || [];
      return [];
    },
    querySelector() { return null; },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    appendChild(c) { this.children.push(c); return c; }, removeChild(c) { return c; }, firstChild: null,
    insertAdjacentHTML() {}, get lastElementChild() { return this.children[this.children.length - 1] || null; },
  };
  Object.defineProperty(el, "innerHTML", { get() { return this._html; }, set(v) {
    this._html = v; this.children = [];
    if (this.id === "j-history") {
      const btns = [];
      String(v).replace(/<button[^>]*data-patch="([^"]*)"[^>]*>/g, (_, id) => {
        const b = makeEl("patch-btn"); b.getAttribute = (k) => (k === "data-patch" ? id : null); btns.push(b); return _;
      });
      this._patchBtns = btns;
    }
    if (this.id === "j-report") {
      const cbs = [];
      String(v).replace(/<button[^>]*data-cand-src="([^"]*)"[^>]*>/g, (_, id) => {
        const b = makeEl("cand-btn"); b.getAttribute = (k) => (k === "data-cand-src" ? id : null); cbs.push(b); return _;
      });
      this._candBtns = cbs;
    }
  } });
  return el;
}
global.window = global; global.addEventListener = () => {};
global.document = { getElementById(id) { if (!elements[id]) elements[id] = makeEl(id); return elements[id]; },
  createElement(t) { return makeEl(t); }, createElementNS(n, x) { return makeEl("svg:" + x); },
  querySelectorAll(sel) {
    if (sel === "#b-strategies input:checked") return [{ value: "vp_trend" }, { value: "vp_range" }];
    if (sel === "#r-strategies input:checked") return [{ value: "vp_trend" }];
    return [];
  }, addEventListener() {} };
global.location = { pathname: "/run", search: "" };
global.confirm = () => true; global.setInterval = () => 0; global.EventSource = undefined;
const urls = [];
const health = { supported_symbols: ["BTCUSDT", "XAUTUSDT"], strategies: ["vp_range", "vp_trend"], data_root: "backtest", version: "26.12.15" };
const plan = { symbol: "BTCUSDT", root: "backtest",
  window: { from: "2026-12-14T01:00:00+00:00", to: "2026-12-14T10:00:00+00:00", days: 0.38, all: false, step: 4, step_minutes: 60, manifest_step: 4 },
  grid: { n: 10, requested: 10, skipped: 0, from: "2026-12-14T01:00:00+00:00", to: "2026-12-14T10:00:00+00:00" },
  history: { start: "2026-12-13T00:00:00+00:00", end: "2026-12-14T10:00:00+00:00", micro_bars: 400, macro_bars: 300, covers: true, need_from: "2026-12-12T23:00:00+00:00", warmup_days: 14 },
  counts: { feature_new: 0, read_new: 0, read_reuse: 10, decision_new: 10, decision_reuse: 0 },
  estimate: { llm_calls: 0, avg_seconds: 9.0, llm_minutes: 0, orders_min: 2, orders_max: 4 },
  existing: { decisions: 10, orders: 4, audits: 4 },
  existing_range: { count: 10, from: "2026-12-14T01:00:00+00:00", to: "2026-12-14T10:00:00+00:00", span_days: 0.38 },
  preflight: { ok: true, llm_key_ok: true, errors: [], warnings: [] }, strategies: ["vp_range", "vp_trend"] };
const ds = { symbol: "BTCUSDT", decisions: 10, latest_ts: "2026-12-14T10:00:00+00:00", up_to_date: true,
  audit: { orders: 4, resolved: 4, open: 0 }, kinds: { hold: 6, tp: 1, sl: 1, no_fill: 2, open: 0 },
  history: { start: "2026-12-13T00:00:00+00:00", end: "2026-12-14T10:00:00+00:00", micro_bars: 400, macro_bars: 300 },
  stale: { strategy: 0, read: 0, distill: 0 } };
const auditStatus = { running: false, symbol: "BTCUSDT", decisions: 10, hold: 6, orders: 4, resolved: 4, pending: 0, open: 0, total: 4, up_to_date: true, output: "" };
const sel = { decisions: 10, orders: 4, audits: 4, closed: 4, orders_unresolved: 0,
  total_decisions: 10, range_decisions: 10, skipped_stale: 0, skipped_window: 0,
  range: { from: null, to: null, all: true }, split: { train: 7, test: 3, train_closed: 2, test_closed: 2 },
  min_fills: 5, min_fills_test: 2, margin: 1.0, exit_policy_hash: "currenthash12",
  existing_range: { count: 10, from: "2026-12-14T01:00:00+00:00", to: "2026-12-14T10:00:00+00:00", span_days: 0.38 } };
const currentConfig = { strategy: "vp_trend", strategy_version: "curver2222222",
  scope: { strategy: "symbol:BTCUSDT", exit: "symbol:BTCUSDT" },
  params: { min_rr: 1.1, structural_buffer_atr: 1.25, target_source: "micro" },
  params_global: { min_rr: 1.0, structural_buffer_atr: 1.25, target_source: "micro" },
  params_override: { min_rr: 1.1 },
  param_sources: { min_rr: "symbol", structural_buffer_atr: "global", target_source: "global" },
  param_docs: { min_rr: "盈亏比下限", structural_buffer_atr: "结构位缓冲", target_source: "TP 来源" },
  other: { enabled: true, allowed_macro: ["TREND_UP", "TREND_DOWN"] },
  exit: { effective: { breakeven_r: 1.0, trail_start_r: 0.5, trail_distance_r: 1.0, partial_tp: [] },
    overrides: { trail: { start_r: 0.5 } }, exit_policy_hash: "currenthash12",
    docs: { breakeven_r: "保本 R", trail_start_r: "追踪起点", trail_distance_r: "追踪距离" } },
  affected_symbols: ["BTCUSDT"] };
const baseSum = { orders: 6, fills: 6, closed: 6, wins: 3, win_rate: 0.5, avg_r: 0.2, total_r: 1.2 };
function cand(i, source, strategy) {
  return { source: source, strategy: strategy, exit: {},
    train: { orders: 6, fills: 6, closed: 6, wins: 3, win_rate: 0.5, avg_r: 0.2, total_r: 1.2 - i * 0.05 }, fitness: 1.2 - i * 0.05 };
}
const candidates = [
  cand(0, "llm_grid", { target_source: "micro" }),
  cand(1, "grid", { min_rr: 0.81 }), cand(2, "grid", { min_rr: 0.82 }), cand(3, "grid", { min_rr: 0.83 }),
  cand(4, "grid", { min_rr: 0.84 }), cand(5, "grid", { min_rr: 0.85 }), cand(6, "grid", { min_rr: 0.86 }),
  cand(7, "grid", { min_rr: 0.87 }), cand(8, "grid", { min_rr: 0.88 }),
  cand(9, "llm_grid", { min_rr: 1.11 }), cand(10, "llm_grid", { min_rr: 1.12 }),
  cand(11, "llm_candidate", { min_rr: 1.99 }),
];
function baseReport(run_id) {
  return { run_id: run_id, symbol: "BTCUSDT", strategy: "vp_trend", created_at: "2026-12-15T07:30:00+00:00",
    elapsed_ms: 1500, mode: "llm", grid_source: "llm", include_grid: false,
    selection: { used: 10, range_decisions: 10, total_decisions: 10, skipped_stale: 0, skipped_window: 0,
      train: 7, test: 3, train_closed: 2, test_closed: 2, train_fills: 6, test_fills: 3,
      range: { from: null, to: null, all: true }, min_fills: 5, min_fills_test: 2, margin: 1.0,
      exit_policy_hash: "currenthash12", versions: {} },
    thresholds: { min_fills: 5, min_fills_test: 2, margin: 1.0 },
    baseline: { train: { orders: 6, fills: 6, closed: 6, wins: 2, win_rate: 0.33, avg_r: 0.1, total_r: 0.6 },
      test: { orders: 3, fills: 3, closed: 3, wins: 1, win_rate: 0.33, avg_r: 0.1, total_r: 0.5 } },
    candidates: candidates, candidate_count: 12,
    chosen: { strategy: { target_source: "micro" }, exit: {} }, chosen_source: "llm_grid",
    split: { train: 7, test: 3 },
    test_result: { orders: 3, fills: 3, closed: 3, wins: 2, win_rate: 0.67, avg_r: 0.3, total_r: 2.0 },
    accepted: true, fragile: true, reason: "accepted: beats baseline on test",
    patch: { strategy: { target_source: "micro" }, exit_policy: {} }, applied: null,
    proposal: { diagnosis: "把 TP 改成近目标", grid: { target_source: ["micro"] }, exit_grid: {},
      candidates: [], rejected: [], model: "deepseek-flash", prompt_hash: "ph1", advice_ref: "advice/x.json" } };
}
const mismatchReport = (() => {
  const r = baseReport("r_mismatch");
  r.config_match = { ok: false, strategy_match: false, exit_match: true,
    recorded_strategy_version: "oldver111111", current_strategy_version: "curver2222222",
    recorded_exit_hash: "currenthash12", current_exit_hash: "currenthash12", applied_drift: null };
  return r;
})();
const driftReport = (() => {
  const r = baseReport("r_drift");
  r.chosen = { strategy: { min_rr: 1.0 }, exit: {} };
  r.config_match = { ok: true, strategy_match: true, exit_match: true,
    recorded_strategy_version: "curver2222222", current_strategy_version: "curver2222222",
    recorded_exit_hash: "currenthash12", current_exit_hash: "currenthash12", applied_drift: true };
  r.applied = { strategy: { min_rr: { old: 1.2, new: 1.0, scope: "symbol:BTCUSDT" } }, exit: {},
    skipped: { strategy: [], exit: [] },
    files: ["config/strategies/vp_trend/symbols/BTCUSDT.yaml"], new_strategy_version: "appliedver111",
    new_exit_policy_hash: "currenthash12", applied_at: "2026-12-15T07:00:00+00:00", apply_mode: "ui",
    scope: { strategy: "symbol:BTCUSDT", exit: "symbol:BTCUSDT" } };
  return r;
})();
const legacyReport = { run_id: "r_legacy", symbol: "BTCUSDT", strategy: "vp_trend", created_at: "2026-12-14T18:00:00+00:00",
  accepted: false, fragile: true, reason: "rejected: overfit",
  baseline: { train: { orders: 6, fills: 6, closed: 6, wins: 2, total_r: -1.0 }, test: { orders: 0, fills: 0, closed: 0, total_r: 0 } },
  candidates: [{ source: "grid", strategy: { structural_buffer_atr: 0.75, target_source: "micro" }, exit: {},
    train: { orders: 7, fills: 7, closed: 7, wins: 3, total_r: 1.5 }, fitness: 1.5 }],
  chosen: { strategy: { structural_buffer_atr: 0.75, target_source: "micro" }, exit: {} },
  test_result: { orders: 0, fills: 0, closed: 0, wins: 0 }, patch: {}, applied: null };
const patches = [mismatchReport, driftReport, legacyReport];
const reportPayload = { symbol: "BTCUSDT", selection: sel, thresholds: { min_fills: 5, min_fills_test: 2, margin: 1.0 },
  current_config: currentConfig, affected_symbols: currentConfig.affected_symbols, patches: patches };
global.fetch = (url) => {
  const u = String(url); urls.push(u);
  let data = {};
  if (u.indexOf("/api/health") !== -1) data = health;
  else if (u.indexOf("/api/backtest/plan/") !== -1) data = plan;
  else if (u.indexOf("/api/dataset/status/") !== -1) data = ds;
  else if (u.indexOf("/api/audits/status") !== -1) data = auditStatus;
  else if (u.indexOf("/api/audits/run") !== -1) data = { started: false, up_to_date: true };
  else if (u.indexOf("/api/audit-history/") !== -1) data = { audits: [] };
  else if (u.indexOf("/api/patches/") !== -1) data = reportPayload;
  else if (u.indexOf("/api/history/") !== -1) data = { runs: [] };
  else if (u.indexOf("/api/jobs/status") !== -1) data = { running: false, kind: null, returncode: null, output: "" };
  return Promise.resolve({ ok: true, json: () => Promise.resolve(data) });
};
elements["b-symbol"] = makeEl("b-symbol"); elements["b-symbol"].value = "BTCUSDT";
elements["b-days"] = makeEl("b-days"); elements["b-days"].value = "1";
["r-symbol", "a-symbol", "j-symbol"].forEach((id) => { elements[id] = makeEl(id); elements[id].value = "BTCUSDT"; });
elements["j-strategy"] = makeEl("j-strategy"); elements["j-strategy"].value = "vp_trend";
elements["j-min-fills"] = makeEl("j-min-fills"); elements["j-min-fills"].value = "5";
elements["j-min-fills-test"] = makeEl("j-min-fills-test"); elements["j-min-fills-test"].value = "2";
require(appPath); require(runPath);
const rh = () => (elements["j-report"] || {})._html || "";
const sh = () => (elements["j-selection"] || {})._html || "";
function clickHistory(id) {
  const btns = (elements["j-history"] || {}).querySelectorAll("button[data-patch]") || [];
  const b = btns.filter((x) => x.getAttribute("data-patch") === id)[0];
  if (!b || typeof b.onclick !== "function") throw new Error("history button missing: " + id);
  b.onclick();
}
function clickCand(src) {
  const btns = (elements["j-report"] || {}).querySelectorAll("[data-cand-src]") || [];
  const b = btns.filter((x) => x.getAttribute("data-cand-src") === src)[0];
  if (!b || typeof b.onclick !== "function") throw new Error("cand filter missing: " + src);
  b.onclick();
}
setTimeout(() => {
  const p = [];
  // ① 选择集：当前生效配置 chips（全局 vs 仅 BTC）+ 已有范围提示
  const selH = sh();
  ["当前生效配置", "仅 BTCUSDT", "生效参数", "global 默认 ⊕ 本 symbol 覆盖", "exit 生效值",
   "覆盖", "global", "min_rr", "target_source", "trail_start_r", "该根已有"].forEach((t) => {
    if (selH.indexOf(t) === -1) p.push("selection missing: " + t);
  });
  // ② 报告：配置已变 → 不能写回；apply 按钮停用
  const r1 = rh();
  ["配置已变：当前配置 ≠ 评估时", "策略版本（评估时 oldver11 → 当前 curver22）", "不能直接写回",
   "旧版报告" === "" ? "" : "候选排名", "显示全部 12 个", "test（仅 chosen）", "胜-负", "test total R（基线 → chosen）"].forEach((t) => {
    if (t && r1.indexOf(t) === -1) p.push("mismatch report missing: " + t);
  });
  if (r1.indexOf('id="j-apply-btn"') !== -1) p.push("apply button must be hidden when config changed");
  if (r1.indexOf("1.99") !== -1) p.push("candidate #12 should be hidden before show-all");
  // ②b 候选排名默认收起；展开后才看明细
  if (r1.indexOf('id="cand-rank-body" style="display:none"') === -1) p.push("candidate ranking should be collapsed by default");
  if (!elements["cand-rank-toggle"] || typeof elements["cand-rank-toggle"].onclick !== "function") p.push("cand-rank-toggle missing");
  else {
    elements["cand-rank-toggle"].onclick();
    const r1o = rh();
    if (r1o.indexOf('id="cand-rank-body" style="display:none"') !== -1) p.push("candidate ranking did not expand");
    if (r1o.indexOf("收起候选排名") === -1) p.push("candidate rank toggle label missing");
  }
  // ③ 候选：显示全部 → 第 12 个出现；来源筛选
  const toggle = elements["cand-toggle"];
  if (!toggle || typeof toggle.onclick !== "function") p.push("cand-toggle missing");
  else {
    toggle.onclick();
    if (rh().indexOf("1.99") === -1) p.push("show-all did not reveal candidate #12");
    if (rh().indexOf("收起（只看前 10）") === -1) p.push("show-all toggle label missing");
    clickCand("llm_candidate");
    if (rh().indexOf("1.99") === -1) p.push("source filter llm_candidate missing #12");
    if (rh().indexOf("0.81") !== -1) p.push("source filter should hide grid candidates");
    clickCand("all");
    if (rh().indexOf("1.99") !== -1) p.push("back to all should collapse to top 10");
  }
  // ④ 切到「已写回后被手动修改」报告：drift 提示 + 已写回 + 下一步
  clickHistory("r_drift");
  const r2 = rh();
  ["已写回后被手动修改", "当前配置 ≠ 写回记录", "已写回配置", "下一步：", "全量 计算（0 LLM）→ 审计"].forEach((t) => {
    if (r2.indexOf(t) === -1) p.push("drift report missing: " + t);
  });
  if (r2.indexOf("cand-rank-body") !== -1 && r2.indexOf('id="cand-rank-body" style="display:none"') === -1) {
    p.push("candidate ranking should reset collapsed when switching report");
  }
  // ⑤ 切到旧版报告：banner + 把「候选」写成 chosen（排名第 1 的候选）+ 基线成交
  clickHistory("r_legacy");
  const r3 = rh();
  ["旧版报告", "无选择集/版本元数据", "chosen（排名第 1 的候选）train 成交 7 笔（基线 6 笔；门槛 ≥5）",
   "test 成交 0 笔（基线 0 笔；门槛 ≥2）", "未改动任何配置"].forEach((t) => {
    if (r3.indexOf(t) === -1) p.push("legacy report missing: " + t);
  });
  // ⑥ Backtest 预检框：「填入已有范围」按钮 → 填 From/To、取消全量、按范围预检
  if (!elements["b-fill-existing"] || typeof elements["b-fill-existing"].onclick !== "function") p.push("b-fill-existing missing");
  else {
    elements["b-fill-existing"].onclick();
    setTimeout(() => {
      if (((elements["b-from"] || {}).value || "").indexOf("2026-12-14T01:00") !== 0) p.push("b-from not filled: " + (elements["b-from"] || {}).value);
      if (((elements["b-to"] || {}).value || "").indexOf("2026-12-14T10:00") !== 0) p.push("b-to not filled: " + (elements["b-to"] || {}).value);
      if (elements["b-all"].checked !== false) p.push("b-all should be unchecked by fill-existing");
      if (!urls.some((u) => u.indexOf("/api/backtest/plan/BTCUSDT") !== -1 && u.indexOf("from=2026-12-14T01%3A00%3A00%2B00%3A00") !== -1)) {
        p.push("fill-existing did not re-plan with existing range");
      }
      if (p.length) { console.error(p.join("; ")); process.exit(1); }
      console.log("ok");
    }, 80);
  }
}, 220);
'''


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_run_js_config_match_and_report_ux(tmp_path):
    """UX round 2：当前配置/已有范围 chips；配置已变 → 停用 apply；写回后被手改提示；旧版报告 banner + chosen 措辞；
    候选来源筛选/显示全部/test 列；Backtest「填入已有范围」一键填 From/To 并预检。"""
    h = tmp_path / "config_gate_harness.js"
    h.write_text(CONFIG_GATE_HARNESS, encoding="utf-8")
    proc = subprocess.run([NODE, str(h), str(APP_JS), str(RUN_JS)],
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


BACKTEST_HARNESS = r'''const appPath = process.argv[2];
const runPath = process.argv[3];
process.on("uncaughtException", (e) => { console.error(e && e.stack || e); process.exit(1); });
process.on("unhandledRejection", (e) => { console.error(e && e.stack || e); process.exit(1); });

const elements = {};
function makeEl(id) {
  const el = {
    id, _html: "", children: [], style: {}, className: "", textContent: "", value: "",
    onclick: null, clientWidth: 700, checked: false, disabled: false,
    setAttribute() {}, setAttributeNS() {}, getAttribute() { return null; },
    removeAttribute() {}, addEventListener() {},
    querySelectorAll() { return []; }, querySelector() { return null; },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    appendChild(c) { this.children.push(c); return c; }, removeChild(c) { return c; }, firstChild: null,
    insertAdjacentHTML() {},
  };
  Object.defineProperty(el, "innerHTML", { get() { return this._html; }, set(v) { this._html = v; } });
  return el;
}
global.window = global;
global.addEventListener = () => {};
global.document = {
  getElementById(id) { if (!elements[id]) elements[id] = makeEl(id); return elements[id]; },
  createElement(tag) { return makeEl(tag); },
  createElementNS(ns, name) { return makeEl("svg:" + name); },
  querySelectorAll(sel) {
    if (sel === "#b-strategies input:checked") return [{ value: "vp_range" }, { value: "vp_trend" }];
    if (sel === "#r-strategies input:checked") return [{ value: "vp_trend" }, { value: "vp_range" }];
    return [];
  },
  addEventListener() {},
};
global.location = { pathname: "/run", search: "" };
global.confirm = () => true;
global.setInterval = () => 0;
global.EventSource = undefined;

const health = { supported_symbols: ["BTCUSDT", "XAUTUSDT"], strategies: ["vp_range", "vp_trend"],
  pulse: { age_seconds: 60, interval_minutes: 15 }, daemon: { running: false }, data_root: "backtest", version: "26.12.15" };
const plan = {
  symbol: "XAUTUSDT", root: "backtest",
  window: { from: "2026-12-14T03:00:00+00:00", to: "2026-12-15T02:30:00+00:00", days: 1, all: false,
    step: 2, step_minutes: 30, manifest_step: 2 },
  grid: { n: 48, requested: 48, skipped: 0, from: "2026-12-14T03:00:00+00:00", to: "2026-12-15T02:30:00+00:00" },
  history: { start: "2026-11-29T02:45:00+00:00", end: "2026-12-15T02:45:00+00:00", micro_bars: 1537,
    macro_bars: 385, covers: false, need_from: "2026-11-30T02:00:00+00:00", warmup_days: 14 },
  fetch: { from: "2026-11-30T02:00:00+00:00", to: "2026-12-15T02:30:00+00:00" },
  counts: { feature_new: 48, read_new: 2, read_reuse: 46, decision_new: 48, decision_reuse: 0 },
  estimate: { llm_calls: 2, avg_seconds: 9.0, llm_minutes: 0.3, orders_min: 14, orders_max: 29 },
  existing: { decisions: 46, orders: 18, audits: 17 },
  preflight: { ok: true, llm_key_ok: true, errors: [], warnings: [] },
  strategies: ["vp_range", "vp_trend"],
};
const ds = (sym) => ({ symbol: sym, decisions: 48, latest_ts: "2026-12-15T02:30:00+00:00", up_to_date: true,
  audit: { orders: 18, resolved: 17, open: 1 },
  kinds: { hold: 30, tp: 4, sl: 4, no_fill: 9, open: 1 },
  history: { start: "2026-11-29T02:45:00+00:00", end: "2026-12-15T02:45:00+00:00", micro_bars: 1537, macro_bars: 385 },
  stale: { strategy: 0, read: 0, distill: 0 } });
const auditStatus = { running: false, symbol: "XAUTUSDT", decisions: 48, hold: 30, orders: 18,
  resolved: 17, pending: 0, open: 1, total: 18, up_to_date: true, output: "" };
const urls = [];
let lastJobKind = "run";
const statusFor = () => ({ running: false, kind: lastJobKind, symbol: "XAUTUSDT", cmd: "x",
  returncode: 0, started_at: new Date().toISOString(),
  output: lastJobKind === "history" ? "XAUTUSDT: fetched=12 | klines={}\n" : "[1/2] 20261215T023000Z reused\n[2/2] 20261215T020000Z built llm\nXAUTUSDT: built=2 reused=46 skipped=0 failed=0 (100ms)\n" });
global.fetch = (url) => {
  const u = String(url);
  urls.push(u);
  let data = {};
  if (u.indexOf("/api/health") !== -1) data = health;
  else if (u.indexOf("/api/backtest/plan/") !== -1) data = plan;
  else if (u.indexOf("/api/dataset/status/") !== -1) data = ds(u.split("/api/dataset/status/")[1]);
  else if (u.indexOf("/api/jobs/run") !== -1) {
    lastJobKind = u.indexOf("kind=history") !== -1 ? "history"
      : (u.indexOf("kind=evolve") !== -1 ? "evolve" : "run");
    data = { started: true, kind: lastJobKind, symbol: "XAUTUSDT" };
  } else if (u.indexOf("/api/jobs/status") !== -1) data = statusFor();
  else if (u.indexOf("/api/audits/status") !== -1) data = auditStatus;
  else if (u.indexOf("/api/audits/run") !== -1) data = { started: false, up_to_date: true };
  else if (u.indexOf("/api/audit-history/") !== -1) data = { audits: [] };
  else if (u.indexOf("/api/patches/") !== -1) data = { patches: [], selection: {} };
  else if (u.indexOf("/api/history/") !== -1) data = { runs: [] };
  return Promise.resolve({ ok: true, json: () => Promise.resolve(data) });
};

// 模拟 <select> 的初始选中项（真实浏览器里 innerHTML 后首个 option 自动选中）
elements["b-symbol"] = makeEl("b-symbol");
elements["b-symbol"].value = "XAUTUSDT";
elements["b-days"] = makeEl("b-days");
elements["b-days"].value = "1";
elements["j-strategy"] = makeEl("j-strategy");
elements["j-strategy"].value = "vp_trend";

require(appPath);
require(runPath);

setTimeout(() => {
  // ① 预检 + 数据集概览
  const planHtml = (elements["b-plan-box"] || {})._html || "";
  const over = (elements["b-overview"] || {})._html || "";
  const p = [];
  ["合法决策点", "新建 2 次", "≈ 0.3 分钟", "复用 46", "需拉取", "建议 ≤", "14 天",
   "feature 新建 48", "decision 新建 48", "该根已有", "46 decisions · 18 orders · 17 audits",
   "订单预估", "14–29 单"].forEach((t) => {
    if (planHtml.indexOf(t) === -1) p.push("plan missing: " + t);
  });
  ["数据集", "XAUTUSDT", "decisions 48", "orders 18", "resolved 17", "open 1", "no_fill 9", "最新"].forEach((t) => {
    if (over.indexOf(t) === -1) p.push("overview missing: " + t);
  });
  if (((elements["b-root"] || {}).textContent || "").indexOf("数据根 backtest") === -1) p.push("root badge missing");
  if (!urls.some((u) => u.indexOf("/api/backtest/plan/XAUTUSDT?") !== -1)) p.push("preview not fetched");
  if (!urls.some((u) => u.indexOf("/api/dataset/status/XAUTUSDT") !== -1)) p.push("overview fetch missing");
  // ② 拉 raw（点击）
  elements["b-raw"].onclick();
  setTimeout(() => {
    const rawStatus = (elements["b-status"] || {}).textContent || "";
    if (rawStatus.indexOf("拉 raw 完成") === -1) p.push("raw status: " + rawStatus);
    if (!urls.some((u) => u.indexOf("/api/jobs/run?kind=history") !== -1 && u.indexOf("ts_from=2026-11-30T02%3A00%3A00%2B00%3A00") !== -1)) p.push("history job url missing");
    // ③ 计算（read + decision）
    elements["b-run"].onclick();
    setTimeout(() => {
      const runStatus = (elements["b-status"] || {}).textContent || "";
      if (runStatus.indexOf("计算完成") === -1) p.push("run status: " + runStatus);
      if (!urls.some((u) => u.indexOf("/api/jobs/run?kind=run") !== -1 && u.indexOf("step=2") !== -1
        && u.indexOf("strategies=vp_range%2Cvp_trend") !== -1 && u.indexOf("ts_from=2026-12-14T03%3A00%3A00%2B00%3A00") !== -1)) p.push("run job url missing");
      const out = (elements["b-output"] || {}).textContent || "";
      if (out.indexOf("[2/2] 20261215T020000Z built llm") === -1) p.push("job output not shown");
      if (elements["b-stop"] && elements["b-stop"].disabled !== true) p.push("b-stop not disabled after run done");
      if (urls.some((u) => u.indexOf("/api/jobs/stop") !== -1)) p.push("stop called unexpectedly");
      // ④ 运行进化（窗口）：用户先自己填了网格（不再有默认网格）→ 把窗口 ts 填进 Evolution 并用下方配置直接运行
      const gr = document.getElementById("j-grid-rows");
      gr.querySelectorAll = (sel) => (sel === ".grid-row" ? gr.children.slice() : []);
      const row0 = makeEl("row");
      row0.querySelector = (sel) => sel === ".g-key" ? { value: "min_rr" } : sel === ".g-vals" ? { value: "1.2, 1.5" } : null;
      gr.children.push(row0);
      elements["b-evolve"].onclick();
      setTimeout(() => {
        if (elements["j-from"].value !== plan.grid.from) p.push("j-from not filled: " + elements["j-from"].value);
        if (elements["j-to"].value !== plan.grid.to) p.push("j-to not filled");
        if (elements["j-symbol"].value !== "XAUTUSDT") p.push("j-symbol not synced");
        if (((elements["b-status"] || {}).textContent || "").indexOf("进化完成") === -1) p.push("evolve status: " + ((elements["b-status"] || {}).textContent || ""));
        if (((elements["j-status"] || {}).textContent || "").indexOf("evolution 完成") === -1) p.push("evolution status: " + ((elements["j-status"] || {}).textContent || ""));
        const evoUrls = urls.filter((u) => u.indexOf("/api/jobs/run?kind=evolve") !== -1);
        if (!evoUrls.some((u) => u.indexOf("strategy=vp_trend") !== -1 && u.indexOf("mode=grid") !== -1
          && u.indexOf("min_fills=15") !== -1 && u.indexOf("min_fills_test=5") !== -1
          && u.indexOf("grid=") !== -1 && u.indexOf("min_rr") !== -1
          && u.indexOf("ts_from=2026-12-14T03%3A00%3A00%2B00%3A00") !== -1 && u.indexOf("ts_to=2026-12-15T02%3A30%3A00%2B00%3A00") !== -1)) p.push("evolve job url missing: " + evoUrls.join(" | "));
        if (evoUrls.some((u) => u.indexOf("apply=") !== -1 || u.indexOf("include_grid=") !== -1)) p.push("evolve job url must not send apply/include_grid in grid mode");
        // 步长：默认不传 step（按 manifest=30m）；下拉应被同步为 2（30m），不能把窗口错切成 15m
        if (((elements["b-step"] || {}).value || "") !== "2") p.push("b-step not synced to manifest 30m: " + (elements["b-step"] || {}).value);
        if (urls.some((u) => u.indexOf("/api/backtest/plan/XAUTUSDT?") !== -1 && (u.indexOf("step=1") !== -1 || u.indexOf("step=0") !== -1))) p.push("default plan must not send 15m step");
        if (urls.filter((u) => u.indexOf("/api/backtest/plan/XAUTUSDT?") !== -1).length < 2) p.push("preview not re-fetched after run");
        if (p.length) { console.error(p.join("; ")); process.exit(1); }
        console.log("ok");
      }, 80);
    }, 80);
  }, 80);
}, 80);
'''


BACKTEST_STOP_HARNESS = r'''const appPath = process.argv[2];
const runPath = process.argv[3];
process.on("uncaughtException", (e) => { console.error(e && e.stack || e); process.exit(1); });
process.on("unhandledRejection", (e) => { console.error(e && e.stack || e); process.exit(1); });
const elements = {};
function makeEl(id) {
  const el = { id, _html: "", children: [], style: {}, className: "", textContent: "", value: "",
    onclick: null, clientWidth: 700, checked: false, disabled: false,
    setAttribute() {}, setAttributeNS() {}, getAttribute() { return null; }, removeAttribute() {},
    addEventListener() {}, querySelectorAll() { return []; }, querySelector() { return null; },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    appendChild(c) { this.children.push(c); return c; }, removeChild(c) { return c; }, firstChild: null,
    insertAdjacentHTML() {} };
  Object.defineProperty(el, "innerHTML", { get() { return this._html; }, set(v) { this._html = v; } });
  return el;
}
global.window = global; global.addEventListener = () => {};
global.document = { getElementById(id) { if (!elements[id]) elements[id] = makeEl(id); return elements[id]; },
  createElement(tag) { return makeEl(tag); }, createElementNS(ns, name) { return makeEl("svg:" + name); },
  querySelectorAll(sel) {
    if (sel === "#b-strategies input:checked") return [{ value: "vp_trend" }, { value: "vp_range" }];
    if (sel === "#r-strategies input:checked") return [{ value: "vp_trend" }, { value: "vp_range" }];
    return [];
  }, addEventListener() {} };
global.location = { pathname: "/run", search: "" };
global.confirm = () => true;
global.setInterval = () => 0;
global.EventSource = undefined;

const health = { supported_symbols: ["BTCUSDT"], strategies: ["vp_range", "vp_trend"],
  pulse: { age_seconds: 60, interval_minutes: 15 }, daemon: { running: false }, data_root: "backtest", version: "26.12.15" };
const plan = {
  symbol: "BTCUSDT", root: "backtest",
  window: { from: "2026-12-12T06:00:00+00:00", to: "2026-12-15T05:30:00+00:00", days: 3, all: false,
    step: 2, step_minutes: 30, manifest_step: 2 },
  grid: { n: 144, requested: 144, skipped: 0, from: "2026-12-12T06:00:00+00:00", to: "2026-12-15T05:30:00+00:00" },
  history: { start: "2026-11-28T05:00:00+00:00", end: "2026-12-15T05:30:00+00:00", micro_bars: 1635,
    macro_bars: 409, covers: true, need_from: "2026-11-28T05:00:00+00:00", warmup_days: 14 },
  fetch: { from: "2026-11-28T05:00:00+00:00", to: "2026-12-15T05:30:00+00:00" },
  counts: { feature_new: 0, read_new: 0, read_reuse: 144, decision_new: 0, decision_reuse: 144 },
  estimate: { llm_calls: 0, avg_seconds: 8.6, llm_minutes: 0.0, orders_min: 30, orders_max: 50 },
  existing: { decisions: 100, orders: 30, audits: 24 },
  preflight: { ok: true, llm_key_ok: true, errors: [], warnings: [] },
  strategies: ["vp_range", "vp_trend"],
};
const ds = { symbol: "BTCUSDT", decisions: 100, latest_ts: "2026-12-15T03:30:00+00:00", up_to_date: true,
  audit: { orders: 30, resolved: 24, open: 6 }, kinds: { hold: 70, tp: 2, sl: 8, no_fill: 14, open: 6 },
  history: { start: "2026-11-28T05:00:00+00:00", end: "2026-12-15T05:30:00+00:00", micro_bars: 1635, macro_bars: 409 },
  stale: { strategy: 0, read: 0, distill: 0 } };
const auditStatus = { running: false, symbol: "BTCUSDT", decisions: 100, hold: 70, orders: 30,
  resolved: 24, pending: 6, open: 6, total: 30, up_to_date: false, output: "" };
const logLine = "2026-12-15 19:09:17,139 - src.analyzer.chart_generator - INFO - [BTCUSDT] chart rendered | interval=1h | file=/tmp/x.png";
const runOutput = "[12/144] 20261212T113000Z built llm\n" + logLine + "\n" +
  "2026-12-15 19:09:17,266 - src.analyzer.chart_generator - INFO - [BTCUSDT] chart rendered | interval=15m | file=/tmp/y.png\n";
let jobState = { running: true, kind: "run", symbol: "BTCUSDT", cmd: "x", returncode: null,
  started_at: new Date().toISOString(), output: runOutput };
let stopCalled = false;
const urls = [];
global.fetch = (url) => {
  const u = String(url);
  urls.push(u);
  let data = {}, ok = true, status = 200;
  if (u.indexOf("/api/health") !== -1) data = health;
  else if (u.indexOf("/api/backtest/plan/") !== -1) data = plan;
  else if (u.indexOf("/api/dataset/status/") !== -1) data = ds;
  else if (u.indexOf("/api/audits/status") !== -1) data = auditStatus;
  else if (u.indexOf("/api/audits/run") !== -1) data = { started: false, up_to_date: true };
  else if (u.indexOf("/api/audit-history/") !== -1) data = { audits: [] };
  else if (u.indexOf("/api/patches/") !== -1) data = { symbol: "BTCUSDT", selection: { decisions: 100 },
      thresholds: { min_fills: 5, min_fills_test: 2 }, patches: [] };
  else if (u.indexOf("/api/jobs/status") !== -1) data = jobState;
  else if (u.indexOf("/api/jobs/stop") !== -1) {
    stopCalled = true;
    jobState = Object.assign({}, jobState, { running: false, returncode: -9 });
    data = { running: false };
  }
  else if (u.indexOf("/api/history/") !== -1) data = { runs: [] };
  return Promise.resolve({ ok, status, json: () => Promise.resolve(data) });
};
elements["b-symbol"] = makeEl("b-symbol"); elements["b-symbol"].value = "BTCUSDT";
elements["b-days"] = makeEl("b-days"); elements["b-days"].value = "3";
require(appPath); require(runPath);

setTimeout(() => {
  const p = [];
  // ① 页面打开时任务还在跑（kind=run）→ 自动续上进度（显示进度行，而不是日志行；b-stop 可用）
  const st1 = (elements["b-status"] || {}).textContent || "";
  if (st1.indexOf("计算中…") === -1 || st1.indexOf("[12/144] 20261212T113000Z built llm") === -1) {
    p.push("resume progress missing: " + st1);
  }
  if (st1.indexOf("chart_generator") !== -1 || st1.indexOf("19:09:17") !== -1) p.push("progress shows log noise: " + st1);
  if ((elements["b-stop"] || {}).disabled !== false) p.push("b-stop should be enabled while running");
  // ② 点 Stop → 调 /api/jobs/stop；状态变已停止；b-stop 禁用；重新预检
  const planBefore = urls.filter((u) => u.indexOf("/api/backtest/plan/") !== -1).length;
  elements["b-stop"].onclick();
  setTimeout(() => {
    if (!stopCalled) p.push("stop endpoint not called");
    const st2 = (elements["b-status"] || {}).textContent || "";
    if (st2.indexOf("已停止") === -1 || st2.indexOf("再点继续只补缺") === -1) p.push("stopped status wrong: " + st2);
    if ((elements["b-stop"] || {}).disabled !== true) p.push("b-stop should be disabled after stop");
    const planAfter = urls.filter((u) => u.indexOf("/api/backtest/plan/") !== -1).length;
    if (planAfter <= planBefore) p.push("plan not refreshed after stop");
    if (p.length) { console.error(p.join("; ")); process.exit(1); }
    console.log("ok");
  }, 120);
}, 160);
'''


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_run_js_backtest_resume_progress_and_stop(tmp_path):
    """Backtest 窗口：刷新续跑进度（优先 [i/N] 进度行、剥日志噪声）+ Stop 按钮（/api/jobs/stop → 已停止 → 重新预检）。"""
    harness = tmp_path / "bt_stop_harness.js"
    harness.write_text(BACKTEST_STOP_HARNESS, encoding="utf-8")
    proc = subprocess.run([NODE, str(harness), str(APP_JS), str(RUN_JS)],
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_run_js_backtest_workflow(tmp_path):
    """Run 页 Backtest 区：预检（计数/预估/raw 提示）+ 概览 + 拉 raw → 计算（进度/输出）→ 运行进化（填 from/to 并按下方配置跑）。"""
    harness = tmp_path / "bt_harness.js"
    harness.write_text(BACKTEST_HARNESS, encoding="utf-8")
    proc = subprocess.run([NODE, str(harness), str(APP_JS), str(RUN_JS)],
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


RUN_HTML = Path(__file__).resolve().parents[2] / "src" / "dashboard" / "templates" / "run.html"
PERF_HTML = Path(__file__).resolve().parents[2] / "src" / "dashboard" / "templates" / "performance.html"
LOGS_HTML = Path(__file__).resolve().parents[2] / "src" / "dashboard" / "templates" / "logs.html"
APP_CSS = Path(__file__).resolve().parents[2] / "src" / "dashboard" / "static" / "app.css"


def test_run_template_evolution_modes_and_css():
    """Evolution 区模板：两种模式 tabs / include_grid / 门槛输入 / LLM 说明 / 无 run-time apply；CSS 有 tabs + source 样式。"""
    html = RUN_HTML.read_text(encoding="utf-8")
    need_ids = [
        "evolution-sec", "j-symbol", "j-strategy", "j-from", "j-to",
        "j-grid-rows", "j-exit-rows", "j-grid-add", "j-exit-add",
        "j-estimate", "j-run", "j-stop", "j-status", "j-output", "j-report", "j-history",
        "j-mode", "j-mode-grid", "j-mode-llm", "j-llm-note", "j-include-grid",
        "j-min-fills", "j-min-fills-test", "b-evolve", "b-stop",
    ]
    for i in need_ids:
        assert ('id="%s"' % i) in html, "missing id: " + i
    assert 'id="j-apply"' not in html, "j-apply checkbox must be removed"
    assert 'value="5"' in html and 'type="number"' in html
    assert 'value="2"' in html
    assert "网格搜索（0 LLM）" in html
    assert "LLM 复盘提议（1 次 LLM）" in html
    assert "同时评估当前网格（对照）" in html
    # LLM 说明框：默认只留 checkbox 一行；证据说明收进「ⓘ 证据范围」按钮（展开内容固定在下方，按钮不挪位）
    assert 'id="j-llm-evidence-btn"' in html and 'id="j-llm-evidence"' in html and "ⓘ 证据范围" in html
    assert 'id="j-llm-evidence" hidden' in html and 'aria-controls="j-llm-evidence"' in html
    assert "llm-evidence-fold" not in html
    assert "LLM 看到" in html and "不给 test 结果" in html and "不重读 read" in html
    assert 'id="j-llm-note"' in html and "display:none" in html
    assert "运行进化（窗口）" in html and "Stop" in html
    assert "不再有默认网格" in html and "网格模式必填" in html
    assert "只出报告，不改配置" in html and "LLM 模式会调 1 次文本 LLM" in html
    assert "不重读 read" in html and "不给 test 结果" in html
    logs_html = LOGS_HTML.read_text(encoding="utf-8")
    assert 'id="log-path"' in logs_html and "data/logs/app.jsonl" not in logs_html
    base_html = Path(__file__).resolve().parents[2].joinpath("src", "dashboard", "templates", "base.html").read_text(encoding="utf-8")
    assert 'id="app-commit"' in base_html and 'id="app-fresh"' not in base_html and 'id="app-env"' in base_html
    assert 'id="l-auto"' in logs_html and "自动刷新 10s" in logs_html and "默认关闭" in logs_html
    assert 'id="l-auto" checked' not in logs_html   # 自动刷新默认关闭
    perf_html = PERF_HTML.read_text(encoding="utf-8")
    assert 'id="p-show-hold"' in perf_html and 'id="p-hold-legend"' in perf_html
    assert "默认隐藏" in perf_html and "显示 HOLD" in perf_html
    # Decisions 统计条：紧凑文本行（非 pill 内联 padding），不再有内联 padding
    dec_html = Path(__file__).resolve().parents[2].joinpath("src", "dashboard", "templates", "decisions.html").read_text(encoding="utf-8")
    assert 'id="d-summary" class="d-summary"' in dec_html and 'padding:8px 14px' not in dec_html
    css2 = APP_CSS.read_text(encoding="utf-8")
    assert ".d-summary" in css2 and ".d-summary .badge" in css2 and "background: transparent" in css2
    # UX round 2: 无 emoji 图标（用 SVG）/ 术语帮助 / 全局 job bar / ARIA / UTC 标注
    for ch in ("🤖", "▶", "⏹"):
        assert ch not in html, "emoji icon left in run.html: " + ch
    # 口径速查（j-help）已完全删除：跨区块口径看 docs/backtest-sop.md；页面只保留各区块 hint/tooltip
    assert 'id="j-help"' not in html and "怎么读报告" not in html and "口径速查" not in html
    assert "glossary" not in html
    # Run once：移出主流程、默认收起的调试折叠（<details> 不带 open）；主流程只留 Backtest → Audit → Evolution
    assert 'id="runonce-fold"' in html and "单点试算（Run once" in html and "调试用" in html
    assert '<details class="card runonce-fold" id="runonce-fold">' in html   # 默认收起（无 open）
    assert "窗口：From 留空" in html and "只填 To → 以 To 为终点" in html
    assert html.index('id="backtest-sec"') < html.index('id="evolution-sec"') < html.index('id="runonce-fold"')
    assert 'id="job-bar"' in html and 'role="tablist"' in html and 'aria-selected="true"' in html
    assert 'aria-live="polite"' in html and "UTC ISO" in html
    assert "btn-ico" in html and "svg" in html
    css = APP_CSS.read_text(encoding="utf-8")
    for t in [".bt-tabs", ".bt-tab", ".bt-tab.on", ".bt-source"]:
        assert t in css, "css missing: " + t
