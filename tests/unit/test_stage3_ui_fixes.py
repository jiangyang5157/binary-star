"""Stage 3 Node VM regression tests covering /live, /tools, /decisions, /audits, /data, /logs UI fixes."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

STATIC_DIR = Path(__file__).resolve().parents[2] / "src" / "dashboard" / "static"


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_stage3_ui_bugfixes_and_ux_contracts() -> None:
    script = f"""
const fs = require('fs');
const vm = require('vm');
const path = require('path');
const staticDir = {str(STATIC_DIR)!r};
const read = (f) => fs.readFileSync(path.join(staticDir, f), 'utf8');

function makeEl(id) {{
  return {{
    id, value: '', innerHTML: '', textContent: '', checked: false, disabled: false, hidden: false,
    options: [], style: {{}},
    classList: {{
      _s: new Set(),
      add(c) {{ this._s.add(c); }},
      remove(c) {{ this._s.delete(c); }},
      toggle(c, f) {{ if (f === undefined) {{ if (this._s.has(c)) this._s.delete(c); else this._s.add(c); }} else if (f) this._s.add(c); else this._s.delete(c); }},
      contains(c) {{ return this._s.has(c); }},
    }},
    attrs: {{}},
    setAttribute(k, v) {{ this.attrs[k] = String(v); }},
    getAttribute(k) {{ return this.attrs[k] || null; }},
    hasAttribute(k) {{ return Object.prototype.hasOwnProperty.call(this.attrs, k); }},
    appendChild(o) {{ this.options.push(o); }},
    addEventListener() {{}},
    querySelectorAll() {{ return []; }},
    querySelector() {{ return null; }},
    contains() {{ return false; }},
  }};
}}

(async () => {{
  // 1. dash_live.js: wait_peer renders "waiting HTF peer" (not "LLM thinking"), Re-check button on stopped open pos, text inputs
  {{
    const els = {{}};
    ['v2-banner', 'live-mode-bar', 'live-mode-note', 'live-updated', 'live-sections', 'live-account', 'live-batch-bar'].forEach(id => els[id] = makeEl(id));
    const win = {{ addEventListener: () => {{}}, setTimeout, clearTimeout, setInterval: () => 1, clearInterval: () => {{}}, confirm: () => true, alert: () => {{}} }};
    const doc = {{
      hidden: false, activeElement: null,
      getElementById: (id) => els[id] || null,
      querySelector: () => null, querySelectorAll: () => [],
      addEventListener: () => {{}},
    }};
    const ctx = vm.createContext({{
      window: win, document: doc, location: {{ pathname: '/live', search: '', hash: '' }},
      localStorage: {{ getItem: () => 'live', setItem: () => {{}} }},
      setTimeout, clearTimeout, setInterval: () => 1, clearInterval: () => {{}}, console,
      fetch: () => Promise.resolve({{
        ok: true, status: 200,
        text: () => Promise.resolve(JSON.stringify({{
          available: true,
          symbols: ['BTCUSDT', 'XAUTUSDT'],
          timeframe: {{ id: '15m_1h', micro: '15m', macro: '1h', macro_ms: 3600000 }},
          presets: {{ active_preset: 'default', symbols: {{ BTCUSDT: {{ risk_pct: 1.0, cap_usdt: 500, enabled: true }}, XAUTUSDT: {{ risk_pct: 1.0, cap_usdt: null, enabled: true }} }} }},
          live_sessions: {{
            BTCUSDT: {{
              symbol: 'BTCUSDT', mode: 'live', running: true, stopping: false,
              pipeline_trace: {{ state: 'running', in_flight: true, active_stage: 'wait_peer' }},
              equity_usdt: 991.5, equity_error: 'temporary equity glitch',
            }},
            XAUTUSDT: {{
              symbol: 'XAUTUSDT', mode: 'live', running: false, stopping: false,
              position: {{ side: 'LONG', qty: 0.1, entry: 4000.0 }},
            }},
          }},
          paper_sessions: {{}},
          sessions: {{
            BTCUSDT: {{
              symbol: 'BTCUSDT', mode: 'live', running: true, stopping: false,
              pipeline_trace: {{ state: 'running', in_flight: true, active_stage: 'wait_peer' }},
              equity_usdt: 991.5, equity_error: 'temporary equity glitch',
            }},
            XAUTUSDT: {{
              symbol: 'XAUTUSDT', mode: 'live', running: false, stopping: false,
              position: {{ side: 'LONG', qty: 0.1, entry: 4000.0 }},
            }},
          }},
          account: {{}},
        }})),
      }}),
    }});
    vm.runInContext(read('dash_core.js'), ctx);
    vm.runInContext(read('dash_live.js'), ctx);
    await win.BSDashPages.live();
    const html = els['live-sections'].innerHTML;
    if (!html.includes('waiting HTF peer')) throw new Error('Expected wait_peer badge, got: ' + html);
    if (html.includes('LLM thinking')) throw new Error('wait_peer must NOT fall back to LLM thinking');
    if (!html.includes('data-live-action="recheck"')) throw new Error('Expected Re-check exchange button on stopped unresolved loop');
    if (!html.includes('type="text"') || html.includes('type="number"')) throw new Error('Expected type="text" decimal inputs for Risk/Cap');
    if (!html.includes('temporary equity glitch')) throw new Error('Expected equity_error surfaced in alert');
  }}

  // 2. dash_core.js + dash_views.js: /decisions ACT vs SIM + NO FILL without —R + FALLBACK flag; /audits dynamic 1.5R & 1h & clean regime
  {{
    const els = {{}};
    ['v2-banner', 'a2-symbol', 'a2-basis', 'a2-outcome', 'a2-refresh', 'a2-run', 'a2-note', 'a2-count', 'a2-body', 'a2-pager', 'a2-detail',
     'a2-first', 'a2-prev', 'a2-next', 'a2-last', 'a2-pagesize'].forEach(id => els[id] = makeEl(id));
    els['a2-basis'].value = 'all';
    const win = {{ addEventListener: () => {{}}, setTimeout, clearTimeout }};
    const doc = {{
      getElementById: (id) => els[id] || null,
      createElement: () => ({{ value: '', textContent: '', selected: false }}),
      querySelectorAll: () => [],
      addEventListener: () => {{}},
    }};
    const auditRow = {{
      key: 'aud_1', source_key: 'llm_strategy_run:r1', symbol: 'BTCUSDT', ts: 1798776000000, exit_ts: 1798790400000,
      side: 'long', order_type: 'limit', exit_reason: 'be', pnl_r: 0.85, gross_r: 0.95, fee_r: 0.1,
      net_usdt: -10.25, fee_total: 1.5, partial_done: true, trigger_r: 1.5,
      partial_exit: {{ price: 105.0, new_sl: 100.5, partial_frac: 0.5, trigger_r: 1.5, runner_exit_price: 100.5 }},
      actual: false, basis: 'llm_counterfactual', regime_label: 'down / high',
      attribution: {{ regime: "{{'trend': 'down', 'huge': 'dict'}}", gate_triggers: ['breakout'] }},
      entry: 100, exit: 102.75, sl: 95, tp: 112, bars_held: 4,
    }};
    const ctx = vm.createContext({{
      window: win, document: doc, location: {{ pathname: '/audits', search: '?symbol=BTCUSDT&key=aud_1' }},
      URLSearchParams, console,
      fetch: () => Promise.resolve({{
        ok: true, status: 200,
        text: () => Promise.resolve(JSON.stringify({{
          total: 1, rows: [auditRow], symbols: ['BTCUSDT'],
          counts: {{ all: 1, actual: 0, llm: 1, limit_fill_rate: 0.5 }},
          profile: {{ id: '1h_4h', micro: '1h', macro: '4h', one_shot_trigger_r: 1.5 }},
        }})),
      }}),
    }});
    vm.runInContext(read('dash_core.js'), ctx);
    vm.runInContext(read('dash_views.js'), ctx);
    // Test decisionRows formatting directly
    const decHtml = win.BSDash.decisionRows([{{
      symbol: 'BTCUSDT', key: 'llm_strategy_run:r1', ts: 1798776000000,
      source_stage: 'llm_strategy_run', source_action: 'LIMIT', action: 'enter', side: 'long',
      llm: {{ status: 'ok', prompt_id: 'llm_strategy_v3', model: {{ id: 'deepseek-flash', fallback_used: true }}, hard_guard: {{ allowed: true }} }},
      audit: {{ actual: true, mode: 'live', filled: false, exit_reason: 'no_fill', pnl_r: null }},
    }}], true, true);
    if (!decHtml.includes('FALLBACK')) throw new Error('Expected FALLBACK badge in decisionRows');
    if (!decHtml.includes('ACT')) throw new Error('Expected ACT badge in decisionRows');
    if (decHtml.includes('—R')) throw new Error('no_fill must NOT print —R: ' + decHtml);
    // Test /audits detail on 1h_4h
    await win.BSDashPages.audits();
    const det = els['a2-detail'].innerHTML;
    if (!det.includes('+1.5R')) throw new Error('Expected dynamic +1.5R in One-Shot timeline, got: ' + det);
    if (!det.includes('closed 1h bars')) throw new Error('Expected dynamic closed 1h bars text, got: ' + det);
    if (!det.includes('-$10.25')) throw new Error('Expected -$10.25 formatting, got: ' + det);
    const detMain = det.split('<details')[0];
    if (!detMain.includes('down / high') || detMain.includes('huge')) throw new Error('Expected clean regime_label instead of raw dict: ' + detMain);
    if (!det.includes('View in Logs')) throw new Error('Expected View in Logs cross-link');
  }}

  // 3. dash_analytics.js /data: disabled One-Shot, stale TimesFM badge, OVERRIDE pill, API Key badge
  {{
    const els = {{}};
    ['v2-banner', 'data2-profile', 'data2-instruments', 'data2-symbols', 'data2-updated', 'data2-refresh'].forEach(id => els[id] = makeEl(id));
    const win = {{ addEventListener: () => {{}}, setTimeout, clearTimeout }};
    const doc = {{ getElementById: (id) => els[id] || null, addEventListener: () => {{}} }};
    const ctx = vm.createContext({{
      window: win, document: doc, location: {{ pathname: '/data', search: '' }}, console,
      fetch: () => Promise.resolve({{
        ok: true, status: 200,
        text: () => Promise.resolve(JSON.stringify({{
          profile: {{ id: '1h_4h', micro: '1h', macro: '4h' }},
          runtime: {{
            llm: {{ provider: 'gemini', model: 'g', prompt_id: 'v3', decision_posture: 'strict', api_key_configured: true, fallback: {{ enabled: true, provider: 'deepseek', model: 'd', api_key_configured: false }} }},
            light_gate: {{ min_micro_atr_pct: 30 }},
            exit_policy: {{ one_shot: {{ enabled: false, trigger_r: 1.5 }}, heartbeat: {{ idle_tick_seconds: 30, active_tick_seconds: 10 }} }},
            hard_guard: {{ max_fee_r: 0.25 }},
            overrides: {{ llm_strategy: ['decision_posture'], execution: ['heartbeat.idle_tick_seconds'] }},
          }},
          instruments: {{ BTCUSDT: {{ sl_slippage_buffer: 2.0, maker_fee_pct: 0.0, taker_fee_pct: 0.1 }} }},
          bindings: {{}},
          symbols: {{
            BTCUSDT: {{
              observations: 10, last: '20270101T000000', last_ms: 1798761600000,
              raw_last_micro: 1798761600000, raw_last_macro: 1798761600000,
              forecast: {{ targets_ready: 4, targets_total: 4, last: '20261229T000000', last_ms: 1798502400000, age_hours: 72, stale: true }},
              decisions: {{ llm_strategy_run: 10, llm_outcome_audit: 5, execution_outcome_audit: 2, actual_audits_total: 5, actual_filled: 2, actual_unfilled: 2, actual_paper: 1 }},
              ledger: {{ closed: 2, paper_closed: 1 }},
            }},
          }},
        }})),
      }}),
    }});
    vm.runInContext(read('dash_core.js'), ctx);
    vm.runInContext(read('dash_analytics.js'), ctx);
    await win.BSDashPages.data();
    const profHtml = els['data2-profile'].innerHTML;
    if (!profHtml.includes('OVERRIDE')) throw new Error('Expected OVERRIDE badge in /data config cards');
    if (!profHtml.includes('Key: OK') || !profHtml.includes('Key: MISSING')) throw new Error('Expected API Key readiness badges');
    if (!profHtml.includes('— (disabled)')) throw new Error('Disabled One-Shot must not print fake +1R defaults');
    const symHtml = els['data2-symbols'].innerHTML;
    if (!symHtml.includes('72h stale') || !symHtml.includes('badge bear')) throw new Error('Expected red stale badge for 72h-old TimesFM forecast');
    if (!symHtml.includes('2.0 USDT') && !els['data2-instruments'].innerHTML.includes('2 USDT')) throw new Error('Expected USDT unit on SL Slip Buffer');
  }}

  console.log('ALL_STAGE3_UI_CHECKS_OK');
}})().catch((e) => {{ console.error(e); process.exit(1); }});
"""
    proc = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"Node VM check failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "ALL_STAGE3_UI_CHECKS_OK" in proc.stdout
