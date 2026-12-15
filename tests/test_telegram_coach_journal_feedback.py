from types import SimpleNamespace

from services.telegram.coach import explain_report


def _report():
    return SimpleNamespace(
        confidence=0.75,
        signal="WAIT",
        symbol="EURUSD",
        timeframe="M15",
        trade_grade="B",
        trade_quality=72.0,
        reasons=["Higher timeframe is aligned."],
        warnings=["Wait for confirmation."],
        agreement=0.7,
        bullish_votes=4,
        bearish_votes=2,
        neutral_votes=1,
        risk_reward=2.0,
        market_regime="TRENDING",
        trend="bullish",
        structure="BOS",
        market_condition="NORMAL",
        risk_level="normal",
        macro_risk_level="NORMAL",
        macro_events=[],
    )


def test_coach_uses_closed_journal_outcomes_without_inventing_currency_pnl():
    journal = [
        {"status": "CLOSED", "pnl": 0.0025},
        {"status": "CLOSED", "pnl": -0.0010},
        {"status": "OPEN", "pnl": None},
        {"status": "CLOSED", "pnl": None},
    ]

    text = explain_report(_report(), journal_entries=journal)

    assert "بازخورد ژورنال معاملاتی" in text
    assert "نرخ برد ثبت‌شده: 50.0%" in text
    assert "مجموع حرکت قیمت ثبت‌شده: +0.00150" in text
    assert "معاملات زیان‌ده از بردها بیشتر است" not in text


def test_coach_reports_insufficient_journal_history():
    text = explain_report(_report(), journal_entries=[{"status": "OPEN", "pnl": None}])

    assert "هنوز خروج‌های دارای قیمت کافی" in text


def test_async_coach_uses_ai_only_when_explicitly_enabled_and_escapes_output():
    import asyncio
    from ai.provider import AIResponse
    from config.settings import Settings
    from services.telegram.coach import explain_report_async

    class FakeOrchestrator:
        def __init__(self):
            self.context = None

        def analyze(self, context):
            self.context = context
            return AIResponse(
                provider="fake",
                model="test",
                summary="<script>alert(1)</script> AI explanation",
                direction="SELL",
                confidence=1.0,
                reasoning=[],
                warnings=[],
                metadata={},
            )

    orchestrator = FakeOrchestrator()
    settings = Settings(ai_enabled=True, ai_api_key="test-key", ai_model="test-model")

    rendered = asyncio.run(
        explain_report_async(
            _report(),
            journal_entries=[{"status": "CLOSED", "pnl": 0.01}],
            language="en",
            settings=settings,
            orchestrator=orchestrator,
        )
    )

    assert "AI interpretation" in rendered
    assert "<script>" not in rendered
    assert "&lt;script&gt;" in rendered
    assert orchestrator.context.metadata["response_language"] == "English"
    assert orchestrator.context.metadata["journal_pnl_unit"] == "price_points_not_account_currency"


def test_async_coach_keeps_deterministic_fallback_when_ai_is_disabled():
    import asyncio
    from config.settings import Settings
    from services.telegram.coach import explain_report_async

    class MustNotRun:
        def analyze(self, context):
            raise AssertionError("AI must remain disabled")

    rendered = asyncio.run(
        explain_report_async(
            _report(),
            language="fa",
            settings=Settings(ai_enabled=False),
            orchestrator=MustNotRun(),
        )
    )

    assert "مربی تحلیل" in rendered
    assert "AI interpretation" not in rendered


def test_deterministic_coach_escapes_dynamic_analysis_text():
    report = _report()
    report.symbol = "<b>EURUSD</b>"
    report.reasons = ["<script>unsafe</script>"]

    rendered = explain_report(report)

    assert "<b>EURUSD</b>" not in rendered
    assert "&lt;b&gt;EURUSD&lt;/b&gt;" in rendered
    assert "<script>" not in rendered
    assert "&lt;script&gt;" in rendered


def test_async_coach_falls_back_when_optional_ai_provider_fails():
    import asyncio
    from config.settings import Settings
    from services.telegram.coach import explain_report_async

    class BrokenOrchestrator:
        def analyze(self, context):
            raise TimeoutError("provider timeout")

    rendered = asyncio.run(
        explain_report_async(
            _report(),
            language="en",
            settings=Settings(ai_enabled=True, ai_api_key="test-key", ai_model="test-model"),
            orchestrator=BrokenOrchestrator(),
        )
    )

    assert "AI coaching is unavailable" in rendered
    assert "Wait" in rendered


def test_async_coach_preserves_deterministic_feedback_when_ai_configuration_is_invalid(monkeypatch):
    import asyncio
    from config.settings import Settings
    from services.telegram.coach import explain_report_async

    def fail_load():
        raise ValueError("AI_API_KEY is required")

    monkeypatch.setattr(Settings, "load", staticmethod(fail_load))
    rendered = asyncio.run(explain_report_async(_report(), language="en"))

    assert "Wait" in rendered
    assert "AI configuration is invalid" in rendered


def test_coach_detects_missing_stops_and_recurring_stop_losses():
    journal = [
        {"status": "OPEN", "stop_loss": None, "pnl": None},
        {"status": "CLOSED", "result": "SL", "pnl": -0.01},
        {"status": "CLOSED", "result": "SL", "pnl": -0.02},
        {"status": "CLOSED", "result": "SL", "pnl": -0.03},
        {"status": "CLOSED", "result": "TP", "pnl": 0.02},
    ]

    rendered = explain_report(_report(), journal_entries=journal)

    assert "بدون حد ضرر" in rendered
    assert "معامله با حد ضرر بسته شده" in rendered
    assert "پیشنهاد بهبود" in rendered


def test_deterministic_coach_localizes_english_users():
    rendered = explain_report(_report(), language="en")

    assert "Analysis Coach" in rendered
    assert "Recommended action" in rendered
    assert "Wait for stronger timeframe alignment" in rendered
    assert "مربی تحلیل" not in rendered
