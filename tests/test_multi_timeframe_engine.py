from __future__ import annotations

from types import SimpleNamespace

from analysis.multi_timeframe_engine import MultiTimeframeAnalysisEngine


def report(score: float, signal: str = "NO_TRADE", *, quality: int = 80, confidence: float = 0.8, rr: float = 2.0):
    return SimpleNamespace(
        score=score,
        signal=signal,
        trade_quality=quality,
        confidence=confidence,
        risk_reward=rr,
        conflict_state="CONSENSUS",
        signal_decay="FRESH",
        portfolio_risk_blocked=False,
        symbol="BTCUSDT",
    )


def candles_by_timeframe():
    return {timeframe: [object()] for timeframe in MultiTimeframeAnalysisEngine.TIMEFRAME_ORDER}


class FakeEngine:
    def __init__(self, reports):
        self.reports = reports

    def analyze(self, candles, *, signal_max_age_seconds, macro_risk=None):
        timeframe = candles[0]
        result = self.reports[timeframe]
        if macro_risk is not None:
            result = SimpleNamespace(
                **{**result.__dict__, "macro_risk_level": macro_risk["risk_level"]}
            )
        return result


def test_multi_timeframe_requires_all_context_layers():
    engine = MultiTimeframeAnalysisEngine(FakeEngine({}))
    candles = candles_by_timeframe()
    candles.pop("W1")
    assert engine.analyze(candles) is None


def test_multi_timeframe_accepts_aligned_m15_setup_and_m5_confirmation():
    reports = {
        "W1": report(68),
        "D1": report(72),
        "H4": report(70),
        "H1": report(67),
        "M15": report(78, "BUY", quality=85, confidence=0.82, rr=2.4),
        "M5": report(66),
    }
    engine = MultiTimeframeAnalysisEngine(FakeEngine(reports))
    candles = {key: [key] for key in reports}
    result = engine.analyze(candles)
    assert result is not None
    assert result.direction == "BUY"
    assert result.alignment_score > 60
    assert result.lower_timeframe_score == 66


def test_multi_timeframe_rejects_higher_timeframe_conflict():
    reports = {
        "W1": report(30),
        "D1": report(35),
        "H4": report(32),
        "H1": report(70),
        "M15": report(78, "BUY", quality=85, confidence=0.82, rr=2.4),
        "M5": report(66),
    }
    engine = MultiTimeframeAnalysisEngine(FakeEngine(reports))
    candles = {key: [key] for key in reports}
    assert engine.analyze(candles) is None


def test_multi_timeframe_rejects_low_risk_reward():
    reports = {
        "W1": report(68),
        "D1": report(72),
        "H4": report(70),
        "H1": report(67),
        "M15": report(78, "BUY", quality=85, confidence=0.82, rr=1.2),
        "M5": report(66),
    }
    engine = MultiTimeframeAnalysisEngine(FakeEngine(reports))
    candles = {key: [key] for key in reports}
    assert engine.analyze(candles) is None



def test_multi_timeframe_m15_diagnostics_expose_precise_rejection_details():
    base = report(47, "NO_TRADE", quality=23, confidence=0.41)
    values = dict(base.__dict__)
    values.update(
        trend="bearish",
        structure="NORMAL",
        decision_bias="bearish",
        agreement=0.54,
        bullish_votes=3,
        bearish_votes=4,
        neutral_votes=3,
        trade_grade="D",
        conflict_state="CONFLICT",
        scenario="NO_TRADE",
        signal_decay="FRESH",
        component_scores={
            "smart_money_score": 30.0,
            "structure_score": 20.0,
            "price_action_score": -10.0,
        },
        decision_contributions={
            "smart_money": 13.0,
            "structure": 11.0,
            "price_action": 6.75,
        },
        directional_contributions={
            "smart_money": 3.0,
            "structure": 1.5,
            "price_action": -0.75,
        },
        reasons=["Execution blocked by insufficient directional agreement"],
    )
    m15 = SimpleNamespace(**values)
    reports = {
        "W1": report(68),
        "D1": report(72),
        "H4": report(70),
        "H1": report(67),
        "M15": m15,
        "M5": report(66),
    }
    engine = MultiTimeframeAnalysisEngine(FakeEngine(reports))
    candles = {key: [key] for key in reports}
    decision, diagnostics = engine.analyze_with_diagnostics(candles)
    assert decision is None
    assert "m15_signal=NO_TRADE" in diagnostics
    assert "m15_raw_score_signal=NEUTRAL" in diagnostics
    assert "m15_score=47.0" in diagnostics
    assert "m15_thresholds=BUY>=60.0,SELL<=40.0" in diagnostics
    assert "m15_gap_to_buy=13.0" in diagnostics
    assert "m15_gap_to_sell=7.0" in diagnostics
    assert "m15_votes=bull:3,bear:4,neutral:3" in diagnostics
    assert "m15_market_regime=UNKNOWN" in diagnostics
    assert "m15_risk_level=UNKNOWN" in diagnostics
    assert "m15_volatility=none" in diagnostics
    assert "m15_portfolio_risk_blocked=false" in diagnostics
    assert "m15_score_delta=-3.00" in diagnostics
    assert "m15_score_contributions=smart_money=+13.00,structure=+11.00,price_action=+6.75" in diagnostics
    assert "m15_directional_contributions=smart_money=+3.00,structure=+1.50,price_action=-0.75" in diagnostics
    assert "m15_directional_total=+3.75" in diagnostics
    assert "m15_directional_positive=smart_money:+3.00,structure:+1.50" in diagnostics
    assert "m15_directional_negative=price_action:-0.75" in diagnostics
    assert "m15_contribution_total=30.75" in diagnostics
    assert "m15_components=smart_money_score=30.0,structure_score=20.0,price_action_score=-10.0" in diagnostics
    assert "m15_execution_blockers=Execution blocked by insufficient directional agreement" in diagnostics
    assert "m15_blockers=Execution blocked by insufficient directional agreement" in diagnostics
    assert "m15_reasons=Execution blocked by insufficient directional agreement" in diagnostics
    assert len(diagnostics) >= 20


def test_multi_timeframe_diagnostics_explain_missing_context():
    engine = MultiTimeframeAnalysisEngine(FakeEngine({}))
    candles = candles_by_timeframe()
    candles.pop("M5")
    decision, diagnostics = engine.analyze_with_diagnostics(candles)
    assert decision is None
    assert diagnostics == ("missing_timeframes=M5",)


def test_multi_timeframe_diagnostics_explain_non_executable_m15():
    reports = {
        "W1": report(68),
        "D1": report(72),
        "H4": report(70),
        "H1": report(67),
        "M15": report(50, "NO_TRADE", quality=85, confidence=0.82, rr=2.4),
        "M5": report(66),
    }
    engine = MultiTimeframeAnalysisEngine(FakeEngine(reports))
    candles = {key: [key] for key in reports}
    decision, diagnostics = engine.analyze_with_diagnostics(candles)
    assert decision is None
    assert diagnostics[0] == "m15_signal=NO_TRADE"


def test_multi_timeframe_allows_daily_correction_when_weekly_macro_context_holds():
    reports = {
        "W1": report(72),
        "D1": report(42),
        "H4": report(58),
        "H1": report(67),
        "M15": report(78, "BUY", quality=85, confidence=0.82, rr=2.4),
        "M5": report(66),
    }
    engine = MultiTimeframeAnalysisEngine(FakeEngine(reports))
    candles = {key: [key] for key in reports}
    result = engine.analyze(candles)
    assert result is not None
    assert result.direction == "BUY"
    assert result.role_scores["macro"] == 60.0
    assert result.role_scores["context"] == 61.6
    assert "D1 non-bearish correction" in result.market_story[0]


def test_multi_timeframe_waits_when_m5_trigger_is_not_confirmed():
    reports = {
        "W1": report(72),
        "D1": report(68),
        "H4": report(58),
        "H1": report(67),
        "M15": report(78, "BUY", quality=85, confidence=0.82, rr=2.4),
        "M5": report(50),
    }
    engine = MultiTimeframeAnalysisEngine(FakeEngine(reports))
    candles = {key: [key] for key in reports}
    decision, diagnostics = engine.analyze_with_diagnostics(candles)
    assert decision is None
    assert any(item.startswith("execution_trigger=50.0") for item in diagnostics)


def test_multi_timeframe_does_not_treat_lower_timeframe_as_directional_vote():
    reports = {
        "W1": report(72),
        "D1": report(68),
        "H4": report(58),
        "H1": report(67),
        "M15": report(78, "BUY", quality=85, confidence=0.82, rr=2.4),
        "M5": report(44),
    }
    engine = MultiTimeframeAnalysisEngine(FakeEngine(reports))
    candles = {key: [key] for key in reports}
    assert engine.analyze(candles) is None


def test_multi_timeframe_evaluates_contextual_m15_bias_before_raw_signal_gate():
    reports = {
        "W1": report(72),
        "D1": report(68),
        "H4": report(58),
        "H1": report(67),
        "M15": SimpleNamespace(**{**report(53.7).__dict__, "decision_bias": "bullish"}),
        "M5": report(54),
    }
    engine = MultiTimeframeAnalysisEngine(FakeEngine(reports))
    candles = {key: [key] for key in reports}
    decision, diagnostics = engine.analyze_with_diagnostics(candles)
    assert decision is not None
    assert decision.direction == "BUY"
    assert "setup_direction_source=decision_bias" in decision.reasons
    assert decision.role_scores["macro"] == 70.4
    assert decision.role_scores["context"] == 61.6


def test_multi_timeframe_rejects_contextual_setup_when_higher_context_blocks_it():
    reports = {
        "W1": report(42),
        "D1": report(35),
        "H4": report(58),
        "H1": report(67),
        "M15": SimpleNamespace(**{**report(53.7).__dict__, "decision_bias": "bullish"}),
        "M5": report(54),
    }
    engine = MultiTimeframeAnalysisEngine(FakeEngine(reports))
    candles = {key: [key] for key in reports}
    decision, diagnostics = engine.analyze_with_diagnostics(candles)
    assert decision is None
    assert any(item.startswith("role_context=blocked") for item in diagnostics)
    assert "setup_direction=BUY" in diagnostics


def test_multi_timeframe_waits_for_m5_after_contextual_m15_setup():
    reports = {
        "W1": report(72),
        "D1": report(68),
        "H4": report(58),
        "H1": report(67),
        "M15": SimpleNamespace(**{**report(53.7).__dict__, "decision_bias": "bullish"}),
        "M5": report(50),
    }
    engine = MultiTimeframeAnalysisEngine(FakeEngine(reports))
    candles = {key: [key] for key in reports}
    decision, diagnostics = engine.analyze_with_diagnostics(candles)
    assert decision is None
    assert "setup_direction=BUY" in diagnostics
    assert any(item.startswith("execution_trigger=50.0") for item in diagnostics)


def test_multi_timeframe_reports_exact_failed_higher_timeframe_gate():
    reports = {
        "W1": report(55),
        "D1": report(60),
        "H4": report(56),
        "H1": report(54),
        "M15": SimpleNamespace(**{**report(53.7).__dict__, "decision_bias": "bullish"}),
        "M5": report(54),
    }
    engine = MultiTimeframeAnalysisEngine(FakeEngine(reports))
    candles = {key: [key] for key in reports}
    decision, diagnostics = engine.analyze_with_diagnostics(candles)
    assert decision is None
    blocked = next(item for item in diagnostics if item.startswith("role_context=blocked"))
    assert "direction=BUY" in blocked
    assert "W1=55.0>=55.0" in blocked
    assert "D1=60.0>35.0" in blocked
    assert "H4=56.0>=50.0" in blocked
    assert "H1=54.0>=55.0" in blocked
    assert "failed=H1_failed" in blocked


def test_multi_timeframe_blocks_executable_setup_when_macro_risk_is_elevated():
    reports = {
        "W1": report(72),
        "D1": report(68),
        "H4": report(58),
        "H1": report(67),
        "M15": report(78, "BUY", quality=85, confidence=0.82, rr=2.4),
        "M5": report(66),
    }
    engine = MultiTimeframeAnalysisEngine(FakeEngine(reports))
    candles = {key: [key] for key in reports}

    decision, diagnostics = engine.analyze_with_diagnostics(
        candles,
        macro_risk={"risk_level": "ELEVATED", "events": []},
    )

    assert decision is None
    assert "macro_risk=ELEVATED" in diagnostics


def test_multi_timeframe_allows_executable_setup_when_macro_risk_is_normal():
    reports = {
        "W1": report(72),
        "D1": report(68),
        "H4": report(58),
        "H1": report(67),
        "M15": report(78, "BUY", quality=85, confidence=0.82, rr=2.4),
        "M5": report(66),
    }
    engine = MultiTimeframeAnalysisEngine(FakeEngine(reports))
    candles = {key: [key] for key in reports}

    decision, diagnostics = engine.analyze_with_diagnostics(
        candles,
        macro_risk={"risk_level": "NORMAL", "events": []},
    )

    assert decision is not None
    assert decision.direction == "BUY"
