from __future__ import annotations

from analysis.report import AnalysisReport


_SIGNAL_ACTIONS = {
    "STRONG_BUY": "خرید قوی فقط با رعایت حد ضرر و اندازه موقعیت مجاز است.",
    "BUY": "سناریوی خرید غالب است؛ ورود را با سطح ورود و حد ضرر گزارش تطبیق دهید.",
    "SELL": "سناریوی فروش غالب است؛ ورود را با سطح ورود و حد ضرر گزارش تطبیق دهید.",
    "STRONG_SELL": "فروش قوی است؛ همچنان مدیریت ریسک الزامی است.",
    "WAIT": "بهتر است تا افزایش هم‌جهتی تحلیل‌ها صبر کنید.",
    "NO_TRADE": "شرایط برای معامله مناسب نیست؛ فعلاً معامله نکنید.",
}


def explain_report(report: AnalysisReport, journal_entries: list[dict] | None = None) -> str:
    """Explain the current report and derive cautious feedback from recorded journal outcomes."""
    confidence = max(0.0, min(1.0, float(report.confidence))) * 100
    action = _SIGNAL_ACTIONS.get(str(report.signal).upper(), "فعلاً از ورود عجولانه خودداری کنید.")
    lines = [
        "🧠 <b>مربی تحلیل — توضیح تصمیم</b>",
        "",
        f"بازار: <b>{report.symbol}</b>",
        f"تایم‌فریم: <b>{report.timeframe}</b>",
        f"تصمیم: <b>{str(report.signal).upper()}</b>",
        f"اطمینان: <b>{confidence:.1f}%</b>",
        f"کیفیت معامله: <b>{report.trade_grade}</b> ({report.trade_quality}/100)",
        "",
        f"💡 <b>اقدام پیشنهادی:</b> {action}",
    ]
    if report.reasons:
        lines.extend(["", "📌 <b>چرا؟</b>"])
        lines.extend(f"• {reason}" for reason in report.reasons[:6])
    if report.warnings:
        lines.extend(["", "⚠️ <b>چیزهایی که باید مراقبشان باشید:</b>"])
        lines.extend(f"• {warning}" for warning in report.warnings[:5])
    if journal_entries is not None:
        closed = [
            entry for entry in journal_entries
            if isinstance(entry, dict) and str(entry.get("status", "")).upper() == "CLOSED"
        ]
        measured = [
            float(entry["pnl"]) for entry in closed
            if isinstance(entry.get("pnl"), (int, float)) and not isinstance(entry.get("pnl"), bool)
        ]
        wins = sum(1 for value in measured if value > 0)
        losses = sum(1 for value in measured if value < 0)
        lines.extend(["", "📒 <b>بازخورد ژورنال معاملاتی</b>"])
        lines.append(f"• معاملات بسته‌شده: {len(closed)} | دارای قیمت خروج: {len(measured)}")
        if measured:
            win_rate = wins / len(measured) * 100
            realized = sum(measured)
            lines.append(f"• نرخ برد ثبت‌شده: {win_rate:.1f}% ({wins} برد / {losses} باخت)")
            lines.append(f"• مجموع حرکت قیمت ثبت‌شده: {realized:+.5f}")
            if losses > wins:
                lines.append("• الگوی قابل توجه: تعداد معاملات زیان‌ده از بردها بیشتر است؛ قبل از ورود بعدی، کیفیت ستاپ و رعایت حد ضرر را بازبینی کنید.")
            elif wins and win_rate >= 60:
                lines.append("• روند ثبت‌شده مثبت است؛ اندازه ریسک را افزایش ندهید و همین انضباط را حفظ کنید.")
        else:
            lines.append("• هنوز خروج‌های دارای قیمت کافی برای ارزیابی عملکرد ثبت نشده‌اند؛ ابتدا نتایج معاملات را در ژورنال ثبت کنید.")
    lines.extend([
        "",
        "🛡 این مربی سود قطعی وعده نمی‌دهد و در صورت نبود شرایط مناسب، گزینه عدم معامله را حفظ می‌کند.",
    ])
    return "\n".join(lines)


__all__ = ["explain_report"]
