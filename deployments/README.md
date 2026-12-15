# Deployment targets

The application has one codebase and three supported hosting targets:

| Target | Start command | Runtime shape | Best use |
|---|---|---|---|
| Railway | `python main.py` (existing Dockerfile supported) | Continuous service | Primary always-on runtime |
| Wispbyte | `python main.py` (Python server image) | Continuous Python/Docker service | Alternative always-on runtime |
| GitHub Actions | `.github/workflows/bounded-runtime.yml` | Manually started, time-bounded session | Temporary runtime, smoke checks, or fallback |

## Important: run only one Telegram polling instance

All three targets use the same Telegram bot token and the current application uses Telegram long polling. Telegram does not support multiple concurrent polling consumers for the same bot token. Therefore:

1. Stop the currently active runtime before starting another target.
2. Do not run Railway, Wispbyte, and GitHub Actions concurrently with the same token.
3. Treat the runtime selector as an operator choice, not as active-active load balancing.
4. Before moving a deployment, preserve or migrate the persistent application data (including scanner deduplication state and journal/tracker files). The local filesystem on one host is not automatically shared with the others.

The current scanner and journal persistence are file-backed. A shared database/lock layer is a separate prerequisite before safe active-active execution or unattended automatic failover can be enabled.

## Common environment

Set the same application secrets/configuration on the selected target:

- Required: `TELEGRAM_BOT_TOKEN`
- At least one real market provider key: `OANDA_API_KEY`, `FINNHUB_API_KEY`, `ALPHAVANTAGE_API_KEY`, or `TWELVEDATA_API_KEY`
- Optional: `NEWSAPI_API_KEY`, `FRED_API_KEY`, `AI_API_KEY`
- User access: `TELEGRAM_ALLOWED_USER_IDS`
- Automatic scanner recipients: `TELEGRAM_AUTO_SCAN_CHAT_IDS`
- Scanner: `TELEGRAM_AUTO_SCANNER_ENABLED=true`, `TELEGRAM_AUTO_SCAN_INTERVAL_SECONDS=60`
- Production: `ENVIRONMENT=production`, `DEBUG=false`

Never commit real tokens or API keys. Configure them as environment variables/secrets in the hosting dashboard.

## Data persistence

The application currently stores some scanner, tracker, journal, and worker-queue state on the local filesystem. For continuous hosts, mount/attach persistent storage if the provider offers it and point the corresponding `*_FILE` / `*_PATH` variables to that mount. Keep a backup before moving between providers. GitHub-hosted runners are ephemeral and do not provide durable application storage between runs.

## Verification

A successful CI run verifies code and packaging, not that a live provider account, Telegram token, or hosting deployment is healthy. After deployment, check the host logs and `GET /health`, then perform a controlled restart and confirm recovery.
