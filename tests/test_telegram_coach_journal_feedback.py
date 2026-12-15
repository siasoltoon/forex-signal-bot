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
