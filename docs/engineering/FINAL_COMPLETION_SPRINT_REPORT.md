# Final Completion Sprint — Engineering Report

## Scope delivered on this branch

This sprint is additive and is based on the current `main` branch. It does not merge the substantially diverged legacy `feature/reliability-layer-v1` branch.

### Live signal lifecycle
- Preserve active tracking after TP1 and TP2 so later targets remain monitored.
- Record each reached target once and preserve partial-target state across refreshes/restarts.
- Continue tracking after a candle crosses multiple configured targets.
- Retire an invalidated setup after its user notification has been sent.
- Add regression coverage for target progression, persistence, and invalidation.
- Register automatically-scanned signals for each successfully notified user; make registration idempotent so retries do not reset reached-target state.

### Provider reliability
- Bound provider candle requests with `PROVIDER_REQUEST_TIMEOUT_SECONDS` (default: 15 seconds).
- Keep existing retry, fallback, and cooldown behavior; timeouts follow the same failure/failover path.
- Expose per-provider success/failure counts, consecutive failures, last error type, last-success/failure timestamps, and HEALTHY/DEGRADED/COOLDOWN state.
- Do not expose raw provider error messages in health status, since SDK errors can contain request details.
- Add regression coverage for timeout/failover, health transitions, and timeout configuration.

### Macro/news risk
- Connect configured NewsAPI and FRED providers to market-aware analysis.
- Collect macro context off the async event loop and cache provider results for five minutes.
- Pass macro risk into the full decision engine and the automatic multi-timeframe scanner.
- ELEVATED macro risk blocks new directional MTF entries; CRISIS is handled by the existing NO_TRADE decision gate.
- If a configured macro provider is unavailable, degrade conservatively to ELEVATED/WAIT and surface a warning. A cached provider failure remains fail-closed.
- Macro integration is optional when no provider key is configured.

### Trading journal and coach
- Close journal entries using the same newest-first order shown in Telegram.
- Provide TP1, TP2, TP3, SL, and manual-close actions from the journal screen.
- Store exit price, close timestamp, and realized price movement when an exit price is known.
- Report wins, losses, measured outcomes, win rate, and aggregate price movement.
- Prevent duplicate insertion of the same active signal into a user's open journal.
- Feed recorded journal outcomes into deterministic coach feedback.
- When `AI_ENABLED=true` and `AI_API_KEY` is configured, optionally enrich the explanation through the OpenAI provider using the structured AI context/orchestrator.
- Bound AI requests with the configured request timeout; escape AI output before Telegram rendering and fall back to deterministic coaching on any AI error.
- Keep the supplied trading decision authoritative; AI cannot override signals or execute trades.

**P/L limitation:** realized movement is expressed in price units, not account-currency profit. The current journal does not store lot size/contract size or broker execution fills, so it must not present these values as cash P/L.

### Telegram experience
- Localize signal and multi-timeframe notification labels for Persian and English users.
- Expose safe provider health details through the system status command.
- Keep provider error messages and credentials out of user-facing health diagnostics.

## Configuration

Optional macro integrations:
- `NEWSAPI_API_KEY`
- `FRED_API_KEY`
- `FRED_SERIES_IDS` (default: `CPIAUCSL,FEDFUNDS,UNRATE`)

Provider request timeout:
- `PROVIDER_REQUEST_TIMEOUT_SECONDS` (default: `15`)
- `AI_ENABLED` (default: `false`), `AI_API_KEY`, `AI_MODEL` (default: `gpt-4.1-mini`), and `AI_TEMPERATURE`

These variables are documented in `.env.example`. Macro risk collection remains disabled when neither macro API key is configured.

## Verification status

For the application-code head `185256824f3c0205a12f6db05febcdc2888676aa`, GitHub Actions completed successfully:
- Full test suite: **998 passed**
- Production readiness: passed
- Production E2E contract: passed
- Activation validation: passed
- Activation gate: passed
- Dependency/security audit: passed
- Final integration gate: passed, including syntax/runtime checks and production Docker image build

The engineering report is committed in the same PR. The live Railway smoke/restart gate remains outstanding because it requires the deployment URL secret and a controlled operation against the actual Railway service.

## Explicitly not claimed as complete

The following require access to the actual deployed Railway service and cannot be proven by repository CI alone:
1. A successful live `GET /health` smoke against the deployed URL.
2. A controlled Railway restart/redeploy followed by a successful recovery check.
3. Confirmation that production secrets/provider accounts are valid and that the configured data sources are returning fresh candles/news.
4. Broker-side fill reconciliation and account-currency realized P/L; no live order execution is enabled by these changes.

Until live health smoke and restart/recovery evidence exist, the system remains **NOT LIVE-VERIFIED**. Do not enable live execution solely because CI is green.
