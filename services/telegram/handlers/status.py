from __future__ import annotations

from telegram import Update
from telegram.ext import ContextTypes

from services.telegram.scanner import _provider_readiness, get_scanner_provider_manager


async def status_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if not update.message:
        return

    readiness = _provider_readiness()
    configured = len(readiness.configured_providers)
    lines = [
        "🟢 وضعیت سیستم",
        "",
        "Telegram: Online",
        "Application: Running",
    ]

    if not configured:
        lines.append("🟠 Market data: Not configured")
    else:
        lines.append(f"🟢 Market data: Ready ({configured} provider(s) configured)")
        try:
            manager = get_scanner_provider_manager(context.application)
            health = manager.status().get("health", {})
            for provider in manager.providers:
                item = health.get(provider, {})
                state = str(item.get("state", "UNKNOWN"))
                successes = int(item.get("total_successes", 0))
                failures = int(item.get("total_failures", 0))
                cooldown = float(item.get("cooldown_remaining_seconds", 0.0))
                cooldown_text = f", cooldown {cooldown:.0f}s" if cooldown > 0 else ""
                lines.append(
                    f"• {provider}: {state} "
                    f"(success {successes}, failure {failures}{cooldown_text})"
                )
        except Exception:
            # Status must remain available even if provider diagnostics cannot
            # be constructed; never expose raw provider exceptions to users.
            lines.append("🟠 Provider health details are temporarily unavailable.")

    if readiness.unavailable_providers:
        lines.extend([
            "",
            "Unconfigured providers: " + ", ".join(readiness.unavailable_providers),
        ])

    await update.message.reply_text("\\n".join(lines))
