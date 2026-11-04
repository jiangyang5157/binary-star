"""Open-interest delta must not be able to fabricate a maximum-strength signal.

The production log contains `oi_d=26.7215` — +2672% against an observed p99 of
0.014 — because `(cur_oi - hist_oi) / hist_oi` has no bound and one bad
historical reading is enough.  positioning_extreme caps strength at 1.0 above
0.03, so that single glitch produced a full-strength "positioning" signal and was
counted as an independent information source, polluting both confluence and the
`sources=` evidence used to judge the source-breadth gate.
"""
import logging

import pytest

from src.analyzer.market_observer import OI_DELTA_MAX_SANE, sane_oi_delta


class TestNormalReadingsPassThrough:

    def test_small_change_is_returned(self):
        assert sane_oi_delta(101.0, 100.0) == pytest.approx(0.01)

    def test_negative_change_is_returned(self):
        assert sane_oi_delta(99.0, 100.0) == pytest.approx(-0.01)

    def test_no_change_is_zero(self):
        assert sane_oi_delta(100.0, 100.0) == 0.0

    def test_largest_observed_real_value_is_kept(self):
        """BTC's real maximum over 18k pulses was 0.0895 — it must survive."""
        assert sane_oi_delta(108.95, 100.0) == pytest.approx(0.0895)


class TestCorruptReadingsAreRejected:

    def test_the_glitch_from_the_log_is_rejected(self, caplog):
        with caplog.at_level(logging.WARNING, logger="src.analyzer.market_observer"):
            got = sane_oi_delta(2772.15, 100.0)      # the logged +2672% case
        assert got == 0.0
        assert any("corrupt open-interest" in r.getMessage() for r in caplog.records)

    def test_the_bound_itself_is_inclusive(self):
        assert sane_oi_delta(100.0 * (1 + OI_DELTA_MAX_SANE), 100.0) == pytest.approx(OI_DELTA_MAX_SANE)

    def test_just_past_the_bound_is_rejected(self):
        assert sane_oi_delta(100.0 * (1 + OI_DELTA_MAX_SANE * 1.01), 100.0) == 0.0

    def test_missing_or_zero_history_yields_zero(self):
        assert sane_oi_delta(100.0, None) == 0.0
        assert sane_oi_delta(100.0, 0.0) == 0.0

    def test_missing_current_reading_yields_zero_without_a_warning(self, caplog):
        """A failed current-OI fetch passes 0.0.  That used to yield delta = -1.0,
        which the detector turned into a maximum-strength signal; it is missing
        data, not corruption, so it must be silent."""
        with caplog.at_level(logging.WARNING, logger="src.analyzer.market_observer"):
            assert sane_oi_delta(0.0, 100.0) == 0.0
        assert not any("corrupt" in r.getMessage() for r in caplog.records)

    def test_negative_history_yields_zero(self):
        assert sane_oi_delta(100.0, -5.0) == 0.0

    def test_the_bound_is_generous_enough_not_to_clip_real_data(self):
        """Guards against someone tightening it and silently deleting signal."""
        assert OI_DELTA_MAX_SANE >= 0.2
