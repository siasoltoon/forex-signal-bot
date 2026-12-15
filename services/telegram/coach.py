from __future__ import annotations

import asyncio
import html
import logging
from typing import Any

from ai.context import AIContextBuilder
from ai.orchestrator import AIOrchestrator
from ai.providers.openai_provider import OpenAIProvider
from analysis.report import AnalysisReport
from config.settings import Settings

logger = logging.getLogger(__name__)


_SIGNAL_ACTIONS = {
    "STRONG_BUY": "خرید قوی فقط با رعایت حد ضرر و اندازه موقعیت مجاز است.",
    "BUY": "سناریوی خرید غالب است؛ ورود را با سطح ورود و حد ضرر گزارش تطبیق دهید.",
    "SELL": "سناریوی فروش غالب است؛ ورود را با سطح ورود و حد ضرر گزارش تطبیق دهید.",
    "STRONG_SELL": "فروش قوی است؛ همچنان مدیریت ریسک الزامی است.",
    "WAIT": "بهتر است تا افزایش هم‌جهتی تحلیل‌ها صبر کنید.",
    "NO_TRADE": "شرایط برای معامله مناسب نیست؛ فعلاً معامله نکنید.",
}


def explain_report(
    report: AnalysisReport,
    journal_entries: list[dict] | None = None,
    language: str = "fa",
) -> str:
    """Deterministic coaching based on the analysis report and recorded journal outcomes."""
    english = language == "en"
    signal = str(report.signal).upper()
    actions_fa = {
        "STRONG_BUY": "ستاپ خرید قدرتمند است؛ فقط با تأیید قیمت و رعایت حد ضرر اقدام کنید.",
        "BUY": "شرایط خرید مناسب است؛ ورود را به تأیید قیمت و نسبت ریسک/بازده وابسته کنید.",
        "WAIT": "تا هم‌جهتی بهتر تایم‌فریم‌ها و تأیید قیمت صبر کنید.",
        "NO_TRADE": "فعلاً معامله نکنید؛ کیفیت ستاپ یا محدودیت ریسک اجازه ورود مطمئن نمی‌دهد.",
        "SELL": "شرایط فروش مناسب است؛ ورود را به تأیید قیمت و نسبت ریسک/بازده وابسته کنید.",
        "STRONG_SELL": "ستاپ فروش قدرتمند است؛ فقط با تأیید قیمت و رعایت حد ضرر اقدام کنید.",
    }
    actions_en = {
        "STRONG_BUY": "Strong buy setup; require price confirmation and respect the stop loss.",
        "BUY": "Buy conditions are favorable; require price confirmation and acceptable risk/reward.",
        "WAIT": "Wait for stronger timeframe alignment and price confirmation.",
        "NO_TRADE": "Do not trade now; setup quality or risk limits do not support a reliable entry.",
        "SELL": "Sell conditions are favorable; require price confirmation and acceptable risk/reward.",
        "STRONG_SELL": "Strong sell setup; require price confirmation and respect the stop loss.",
    }
    action = (actions_en if english else actions_fa).get(
        signal,
        "Review the setup before entering." if english else "پیش از ورود، ستاپ را دوباره بررسی کنید.",
    )
    lines = [
        "📘 <b>Analysis Coach</b>" if english else "📘 <b>مربی تحلیل</b>",
        "",
        f"{'Market' if english else 'بازار'}: <b>{html.escape(str(report.symbol), quote=False)}</b>",
        f"{'Timeframe' if english else 'تایم‌فریم'}: <b>{html.escape(str(report.timeframe), quote=False)}</b>",
        f"{'Decision' if english else 'تصمیم'}: <b>{html.escape(signal, quote=False)}</b>",
        f"{'Confidence' if english else 'اطمینان'}: <b>{report.confidence:.0%}</b>",
        f"{'Trade quality' if english else 'کیفیت معامله'}: <b>{html.escape(str(report.trade_grade), quote=False)}</b> ({report.trade_quality}/100)",
        f"{'Trend' if english else 'روند'}: <b>{html.escape(str(report.trend), quote=False)}</b>",
        f"{'Structure' if english else 'ساختار'}: <b>{html.escape(str(report.structure), quote=False)}</b>",
        f"{'Risk/reward' if english else 'ریسک/بازده'}: <b>{report.risk_reward}</b>",
        "",
        f"🧭 <b>{'Recommended action' if english else 'اقدام پیشنهادی'}</b>",
        html.escape(action, quote=False),
    ]
    if report.reasons:
        lines.extend(["", f"🧠 <b>{'Key reasons' if english else 'دلایل اصلی'}</b>"])
        lines.extend(f"• {html.escape(str(reason), quote=False)}" for reason in report.reasons[:6])
    if report.warnings:
        lines.extend(["", f"⚠️ <b>{'Cautions' if english else 'موارد احتیاط'}</b>"])
        lines.extend(f"• {html.escape(str(warning), quote=False)}" for warning in report.warnings[:5])
    if journal_entries is not None:
        valid_entries = [entry for entry in journal_entries if isinstance(entry, dict)]
        closed = [
            entry for entry in valid_entries
            if str(entry.get("status", "")).upper() == "CLOSED"
        ]
        stopless_open = sum(
            1 for entry in valid_entries
            if str(entry.get("status", "OPEN")).upper() == "OPEN" and entry.get("stop_loss") is None
        )
        stop_loss_closes = sum(1 for entry in closed if str(entry.get("result", "")).upper() == "SL")
        measured = [
            float(entry["pnl"]) for entry in closed
            if isinstance(entry.get("pnl"), (int, float)) and not isinstance(entry.get("pnl"), bool)
        ]
        wins = sum(1 for value in measured if value > 0)
        losses = sum(1 for value in measured if value < 0)
        lines.extend(["", f"📒 <b>{'Journal feedback' if english else 'بازخورد ژورنال معاملاتی'}</b>"])
        lines.append(
            f"• Closed trades: {len(closed)} | With exit price: {len(measured)}"
            if english else
            f"• معاملات بسته‌شده: {len(closed)} | دارای قیمت خروج: {len(measured)}"
        )
        if stopless_open:
            lines.append(
                f"• ⚠️ {stopless_open} open trade(s) have no stop loss recorded; define protection before continuing."
                if english else
                f"• ⚠️ {stopless_open} معامله باز بدون حد ضرر ثبت شده؛ قبل از ادامه، حد ضرر را مشخص کنید."
            )
        if stop_loss_closes >= 3:
            lines.append(
                f"• {stop_loss_closes} trades closed at stop loss; review entry timing and risk sizing."
                if english else
                f"• {stop_loss_closes} معامله با حد ضرر بسته شده؛ کیفیت نقطه ورود و اندازه ریسک را بازبینی کنید."
            )
        if measured:
            win_rate = wins / len(measured) * 100
            realized = sum(measured)
            lines.append(
                f"• Recorded win rate: {win_rate:.1f}% ({wins} wins / {losses} losses)"
                if english else
                f"• نرخ برد ثبت‌شده: {win_rate:.1f}% ({wins} برد / {losses} باخت)"
            )
            lines.append(
                f"• Aggregate price movement: {realized:+.5f} (price units, not cash P/L)"
                if english else
                f"• مجموع حرکت قیمت ثبت‌شده: {realized:+.5f} (واحد قیمت، نه سود/زیان نقدی)"
            )
            if losses > wins:
                lines.append(
                    "• Process review: losses exceed wins; review setup quality and stop discipline before the next entry."
                    if english else
                    "• الگوی قابل توجه: تعداد معاملات زیان‌ده از بردها بیشتر است؛ قبل از ورود بعدی، کیفیت ستاپ و رعایت حد ضرر را بازبینی کنید."
                )
            if len(measured) >= 4 and losses / len(measured) >= 0.5:
                lines.append(
                    "• Improvement idea: group recent trades by entry time, timeframe, and stop-loss discipline before changing the strategy."
                    if english else
                    "• پیشنهاد بهبود: پیش از تغییر استراتژی، معاملات اخیر را بر اساس زمان ورود، تایم‌فریم و رعایت حد ضرر دسته‌بندی کنید."
                )
        else:
            lines.append(
                "• Not enough measured exits yet; record exit prices to evaluate performance."
                if english else
                "• هنوز خروج‌های دارای قیمت کافی برای ارزیابی عملکرد ثبت نشده‌اند؛ ابتدا نتایج معاملات را در ژورنال ثبت کنید."
            )
    return "\n".join(lines)


async def explain_report_async(
    report: AnalysisReport,
    journal_entries: list[dict] | None = None,
    *,
    language: str = "fa",
    settings: Settings | None = None,
    orchestrator: Any | None = None,
) -> str:
    """Use optional AI to enrich deterministic coaching without changing the signal."""
    deterministic = explain_report(report, journal_entries=journal_entries, language=language)
    try:
        active_settings = settings or Settings.load()
    except Exception:
        logger.exception("AI coach configuration is invalid; deterministic coaching will be used.")
        fallback = (
            "⚠️ پیکربندی AI معتبر نیست؛ توضیح قطعی تحلیل نمایش داده شده است."
            if language == "fa"
            else "⚠️ AI configuration is invalid; deterministic analysis feedback is shown."
        )
        return deterministic + "\\n\\n" + fallback
    if not active_settings.ai_enabled or not active_settings.ai_api_key:
        return deterministic

    try:
        journal_snapshot = [
            {
                key: entry.get(key)
                for key in ("symbol", "side", "entry", "stop_loss", "take_profit", "take_profit_2", "take_profit_3", "status", "result", "exit_price", "pnl", "closed_at")
                if key in entry
            }
            for entry in (journal_entries or [])[:20]
            if isinstance(entry, dict)
        ]
        context = AIContextBuilder().build(
            symbol=report.symbol,
            timeframe=report.timeframe,
            market_regime=report.market_regime,
            market_trend=report.trend,
            volatility=report.market_condition or report.risk_level,
            confluence_direction=report.signal,
            confluence_confidence=float(report.confidence),
            confluence_agreement=float(report.agreement),
            bullish_score=float(report.bullish_votes),
            bearish_score=float(report.bearish_votes),
            neutral_score=float(report.neutral_votes),
            risk_reward_ratio=float(report.risk_reward or 0.0),
            analyses={
                "decision": report.signal,
                "reasons": list(report.reasons[:10]),
                "warnings": list(report.warnings[:10]),
                "macro_risk_level": report.macro_risk_level,
                "macro_events": list(report.macro_events[:10]),
                "journal_entries": journal_snapshot,
            },
            metadata={
                "response_language": "Persian" if language == "fa" else "English",
                "journal_pnl_unit": "price_points_not_account_currency",
                "execution_policy": "explain_only_never_execute_or_override_signal",
            },
        )
        active_orchestrator = orchestrator or AIOrchestrator(
            OpenAIProvider(
                api_key=active_settings.ai_api_key,
                model=active_settings.ai_model,
                temperature=active_settings.ai_temperature,
                timeout_seconds=float(active_settings.request_timeout),
            )
        )
        response = await asyncio.to_thread(active_orchestrator.analyze, context)
        summary = str(getattr(response, "summary", "") or "").strip()
        if not summary:
            raise RuntimeError("AI provider returned an empty coaching explanation.")
        summary = summary[:1800]
        title = "🤖 <b>توضیح هوشمند</b>" if language == "fa" else "🤖 <b>AI interpretation</b>"
        result = deterministic + "\n\n" + title + "\n" + html.escape(summary, quote=False)
        warnings = getattr(response, "warnings", []) or []
        if warnings:
            warning_title = "هشدار AI" if language == "fa" else "AI warnings"
            result += "\n\n⚠️ <b>" + warning_title + "</b>\n"
            result += "\n".join("• " + html.escape(str(item), quote=False) for item in warnings[:3])
        return result
    except Exception:
        logger.exception("Optional AI coaching failed; deterministic analysis coach will be used.")
        fallback = (
            "⚠️ سرویس توضیح هوشمند در دسترس نیست؛ توضیح قطعی تحلیل نمایش داده شده است."
            if language == "fa"
            else "⚠️ AI coaching is unavailable; deterministic analysis feedback is shown."
        )
        return deterministic + "\n\n" + fallback


__all__ = ["explain_report", "explain_report_async"]
