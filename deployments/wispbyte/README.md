# Wispbyte deployment

The repository already includes a production Dockerfile that installs runtime dependencies and starts the application with `python main.py`. Use the Dockerfile/custom-container deployment path if it is available for your Wispbyte server. Otherwise select a Python 3.12 runtime, install `requirements-runtime.txt`, and use the same start command.

## Setup

1. Create a Python/Docker application in Wispbyte.
2. Connect this repository and deploy the branch containing the deployment changes (after its pull request is reviewed/merged).
3. Set the working directory to the repository root.
4. Set the start command to `python main.py` when using a native Python runtime. If using the repository Dockerfile, keep its existing CMD.
5. Configure the environment variables listed in [the common deployment guide](../README.md). At minimum, set `TELEGRAM_BOT_TOKEN`, one market-data provider key, `ENVIRONMENT=production`, and `DEBUG=false`.
6. Set `PORT` to the port expected by the hosting panel if it injects one. The app health endpoint binds to `0.0.0.0`.
7. Set `TELEGRAM_AUTO_SCANNER_ENABLED=true` only when this is the one active runtime for the bot.
8. Deploy and inspect startup logs. A healthy startup should show successful Telegram authentication, Telegram polling started, and the continuous scanner task created (if enabled).

## Storage and resource checks

- The bot writes local state files. Confirm the selected Wispbyte plan preserves the server filesystem across restarts, or attach persistent storage and set paths such as `TELEGRAM_AUTO_SCAN_STATE_FILE` and `WORKER_QUEUE_DATABASE_PATH` to that mount.
- Back up journal/tracker/scanner state before replacing or recreating the server.
- The dependency set includes NumPy, pandas, SciPy, and scikit-learn. The free/shared plan's RAM, disk, CPU, build limits, and uptime policy must be checked in the Wispbyte panel before treating it as production-capable. A successful image build alone does not prove the container fits its runtime memory limit.
- Do not assume the free plan provides a durable volume or guaranteed 24/7 availability; verify those properties against the current plan terms.

## Health check

The application exposes `GET /health` on `PORT` (default `8080`). The Dockerfile includes a health check. If the Wispbyte panel supports health checks, configure the path as `/health`.

## Switching from Railway

1. Stop the Railway service first so it no longer polls Telegram.
2. Back up the persistent data directory from Railway.
3. Restore compatible state on Wispbyte if persistent storage is available.
4. Start Wispbyte and verify Telegram authentication, market-provider health, scanner activity, and `/health`.
5. Keep Railway stopped until you intentionally switch back.

Only one host should poll the bot token at a time. This deployment is not active-active and does not provide automatic failover.
