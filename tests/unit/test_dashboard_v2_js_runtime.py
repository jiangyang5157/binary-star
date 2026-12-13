"""Run the v2 JS against stub DOMs to catch runtime wiring regressions.

`node --check` only validates syntax; it cannot see a ReferenceError from a
helper that was accidentally deleted (which blanked every v2 page once).
"""
import shutil
import subprocess
from pathlib import Path

import pytest

NODE = shutil.which("node")
APP_JS = Path(__file__).resolve().parents[2] / "src" / "dashboard" / "static" / "v2" / "app.js"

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
global.location = { pathname: "/v2" };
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


LIVE_JS = Path(__file__).resolve().parents[2] / "src" / "dashboard" / "static" / "v2" / "live.js"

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
global.location = { pathname: "/v2/live" };
global.setInterval = () => 0;
global.EventSource = undefined;

const pulse = [];
for (let i = 0; i < 5; i++) {
  pulse.push({ at: "2026-12-13T0" + i + ":00:00+00:00", confluence_score: 0.1 + i * 0.05, threshold: 0.34, direction: "BEARISH" });
}
const health = { daemon: { running: true, symbols: ["XAUTUSDT"], uptime_seconds: 60, pid: 1, risk_per_trade: 0.01 },
  pulse: { age_seconds: 10, interval_minutes: 2 }, data_root: "data/prod", version: "26.12.12",
  supported_symbols: ["XAUTUSDT"] };
const gate = { all_sources: ["flow"], symbols: [{ symbol: "XAUTUSDT", price: 3709, atr: 1.2, regime: "ranging",
  confluence_score: 0.2, threshold: 0.34, direction: "BEARISH", gate_result: "SKIPPED",
  gate_reason: "BELOW_THRESHOLD (conf=0.20 < thr=0.340)", signals: [],
  sources: ["flow"], cooldown_active: false,
  position: { net_qty: 0.5, entry_price: 3700, tp_price: 3720, sl_price: 3690, active_orders: 2 } }] };
global.fetch = (url) => {
  const u = String(url);
  const data = u.indexOf("health") !== -1 ? health
    : u.indexOf("gate") !== -1 ? gate
    : u.indexOf("pulse-history") !== -1 ? { series: { XAUTUSDT: pulse } }
    : { series: {}, events: [] };
  return Promise.resolve({ ok: true, json: () => Promise.resolve(data) });
};

require(appPath);
require(livePath);

setTimeout(() => {
  const spark = elements["spark-XAUTUSDT"];
  if (!spark || spark.children.length === 0) {
    console.error("sparkline was not drawn after the gate card rendered");
    process.exit(1);
  }
  console.log("ok");
}, 120);
'''


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_live_js_renders_sparkline_after_gate_card(tmp_path):
    """The gate card rebuilds every ~2s; the sparkline must be redrawn with it."""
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
