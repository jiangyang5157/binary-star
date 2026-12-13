"""Pin the effective pre-AI gate values for BTC/XAUT.

Why this test exists
--------------------
`min_active_non_trend` was introduced on 2026-07-18 with value 2, then flipped
five times (2→3, 3→2, 2→3, 3→2, 2→3) up to 2026-08-26 — each time without A/B
evidence and without updating the inline comment.  That is exactly why the
comment in `symbol_config.yaml` read "从 3 降回 2" while the value was 3.

None of those flips came from `src/cli/patch.py`: across 23 stored evolution
proposals (61 patch entries) not one targeted a `sniper.*` path.  So the guard
belongs here — at the *effective resolved value* — rather than in the patch
pipeline, where it would only cover one of several possible writers.

The history of the value is in the inline comment in `config/symbol_config.yaml`
(2026-09-05 → 09-17, 3158 pulses): lowering to 2 multiplied wakes 1.28 → 9.7/day
(XAUT) and 0.16 → 2.96/day (BTC), and the ≥3 cohort was the *worst* measured
cohort (MAE −1.47 ATR, 56% would hit −1 ATR first) — 3 is a volume cap, not a
quality filter.

2026-12-14: intentionally relaxed 3 → 1.  The gate is a cost/throttle valve, and
the per-session LLM cost dropped to a single small classify call, so more
candidate sessions are affordable.  This is observe-first data gathering; there
is no A/B evidence yet, so if the extra wakes are negative-EV, revert to 3.

To change these values intentionally: update EXPECTED below and record the
rationale/measurement in the same commit.
"""
import pytest

EXPECTED = {
    'XAUTUSDT': {'min_active_non_trend': 1, 'min_active_trend': 1},
    'BTCUSDT': {'min_active_non_trend': 1, 'min_active_trend': 1},
}


def _effective_gate(symbol):
    from src.utils.pipeline_utils import load_global_config
    from src.config.symbol_resolver import resolve_config

    resolved = resolve_config(load_global_config(), symbol)
    return resolved['sniper']['signal_stack']['gate']


@pytest.mark.parametrize('symbol', sorted(EXPECTED))
def test_effective_gate_values_are_pinned(symbol):
    gate = _effective_gate(symbol)
    got = {key: gate.get(key) for key in EXPECTED[symbol]}
    assert got == EXPECTED[symbol], (
        f"[{symbol}] effective pre-AI gate changed: {got} != {EXPECTED[symbol]}. "
        "This value is frozen pending A/B evidence — see "
        "docs/sniper_gate_review_and_plan_20260917.md. If the change is "
        "intentional, update EXPECTED in this test and attach the measurement."
    )


# ── Detector thresholds tuned on 2026-11-04 ───────────────────────────────────
# These were moved to make declared-but-unreachable detector paths reachable.
# Each value carries its measurement in config/symbol_config.yaml and
# config/global_config.yaml next to the key.  Pinned here for the same reason the
# gate values above are pinned: this file exists because a sniper parameter was
# flipped five times without evidence, and the comment drifted from the value.
# Change a number only together with a fresh measurement in the same commit.

IMBALANCE_EXPECTED = {
    'XAUTUSDT': 1.30,   # was 1.5, which its `ls` never reached (max 1.34 / 9109 pulses)
    'BTCUSDT': 1.80,    # was 2.0, covering only 2.85% of pulses (3.29% at 1.80)
}

VAH_VAL_ATR_EXPECTED = 1.20      # was 0.70; boundary_test fired on 0.14% of pulses
OI_SURGE_MIN_DELTA_EXPECTED = 0.02   # 0.015 was tried and reverted (bogus measurement)


@pytest.mark.parametrize('symbol', sorted(IMBALANCE_EXPECTED))
def test_detector_thresholds_are_pinned(symbol):
    from src.sniper.trigger import OI_SURGE_MIN_DELTA, SniperTrigger

    trigger = SniperTrigger(symbol=symbol)
    imbalance = trigger.regime_cfg['imbalance']['long_short_imbalance_ratio']
    assert imbalance == IMBALANCE_EXPECTED[symbol], (
        f"[{symbol}] long_short_imbalance_ratio changed: {imbalance} != "
        f"{IMBALANCE_EXPECTED[symbol]}. See the comment beside the key in "
        "config/symbol_config.yaml and update this pin with a measurement."
    )
    prox = trigger.sniper_cfg['proximity']['vah_val_atr']
    assert prox == VAH_VAL_ATR_EXPECTED, (
        f"[{symbol}] sniper.proximity.vah_val_atr changed: {prox} != {VAH_VAL_ATR_EXPECTED}"
    )
    assert OI_SURGE_MIN_DELTA == OI_SURGE_MIN_DELTA_EXPECTED, (
        f"OI_SURGE_MIN_DELTA changed: {OI_SURGE_MIN_DELTA} != {OI_SURGE_MIN_DELTA_EXPECTED}"
    )


def test_funding_path_is_not_revivable_by_config_alone():
    """The funding-extreme path was deleted from the detector because funding is
    quantised to {0.0000, 0.0001} against a 0.0005 threshold.

    The config key stays (the agents and the analyzer read it), so this pins that
    the key is still there, then checks the *behaviour*: funding 20x above the
    threshold must not produce a signal.  Asserting on the source text would pass
    as long as the string was absent and would break on a comment; the detector is
    cheap to call directly.
    """
    from datetime import datetime, timezone

    from src.sniper.trigger import SniperTrigger

    trigger = SniperTrigger(symbol='XAUTUSDT')
    assert trigger.regime_cfg['micro_sentiment']['funding_extreme_threshold'] == 0.0005

    metrics = {
        'sentiment_signals': {
            'ls_ratio_micro': 1.0,        # neutral, so P1 cannot fire
            'funding_rate': 0.01,         # 20x the threshold
            'oi_delta_micro': 0.0,
        },
        'price_dynamics': {'current_price': 4400.0},
    }
    card = trigger._detect_positioning_extreme(metrics, None, datetime.now(timezone.utc))
    assert card is None, (
        f"funding-extreme path is back: it produced {card.evidence if card else None}"
    )
