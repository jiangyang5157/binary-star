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
  data_root: "data/prod", version: "26.12.12", supported_symbols: ["XAUTUSDT"],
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
  pulse: { age_seconds: 10, interval_minutes: 2 }, data_root: "data/prod", version: "26.12.12",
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
  loop_updated_at: new Date().toISOString(), loop_error: "",
  loop_events: [{ tick: 1, price: 3709, event: "hold", detail: { reason: "no decision" } }],
  position: { net_qty: 0.5, status: "open", direction: "SHORT", entry_price: 3700, tp_price: 3720, sl_price: 3690, active_orders: 2 } }] };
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
                "连接正常", "查看决策", "/decisions/abc123def456"];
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
    { ts: now, level: "error", component: "live", event: "error", symbol: "XAUTUSDT", error: "boom" },
    { ts: now, level: "info", component: "llm", event: "call", symbol: "XAUTUSDT", model: "deepseek-flash", elapsed_ms: 5200, macro: "TREND_DOWN", micro: "SHORT_LIMIT" },
    { ts: now, level: "info", component: "live", event: "hold", symbol: "XAUTUSDT", px: 3685.58, reason: "no decision" },
    { ts: now, level: "info", component: "live", event: "hold", symbol: "XAUTUSDT", px: 3647.85, reason: "no decision" },
  ],
  summary: {
    now, window_minutes: 60,
    last: {
      server: { ts: now, version: "26.12.12", commit: "0ee12d33", port: 8091, data_root: "data/prod" },
      live: { ts: now, event: "hold", symbol: "XAUTUSDT" },
      llm: { ts: now, event: "call", symbol: "XAUTUSDT" },
      job: { ts: now, kind: "audit", event: "done", symbol: "XAUTUSDT", returncode: 0, elapsed_ms: 1200 },
    },
    counts: { live: 3, llm: 1 }, levels: { info: 3, warn: 0, error: 1 },
    errors: 1, warnings: 0,
    error_samples: [{ ts: now, level: "error", component: "live", event: "error", symbol: "XAUTUSDT", error: "boom" }],
    llm: { calls: 1, errors: 0, fallbacks: 0, avg_ms: 5200, max_ms: 5200 },
  },
  live: { running: ["XAUTUSDT"], dry_run: true },
  components: ["live", "llm", "job", "server"],
};
global.BSv2 = {
  util: { esc: (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])) },
  getJSON: (url) => Promise.resolve(logsData),
};

require(logsPath);

setTimeout(() => {
  const health = (elements["log-health"] || {})._html || "";
  const body = (elements["l-body"] || {})._html || "";
  const needHealth = ["SERVER", "v26.12.12", "运行中", "dry-run", "1 次调用", "ERRORS", "1", "boom"];
  for (const token of needHealth) {
    if (health.indexOf(token) === -1) {
      console.error("health card missing: " + token + "\n" + health.slice(0, 800));
      process.exit(1);
    }
  }
  const needBody = ["LLM deepseek-flash", "5.2s", "TREND_DOWN / SHORT_LIMIT", "HOLD", "px 3,685.58", "boom", "×2"];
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
