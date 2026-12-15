# Wispbyte deployment

Wispbyte's documented workflow is to create a server with a Python Docker image, connect/upload the project, configure Startup, install Python packages, and set environment variables. Do not assume the panel builds this repository's Dockerfile as a custom image.

## Setup

1. Create a Wispbyte server and select the **Python** Docker image.
2. Connect the GitHub repository using Wispbyte's GitHub integration where available, or upload the project files through the Files page.
3. Use the repository root as the working directory.
4. In Startup, set the command to:

   ```bash
   python -m pip install --no-cache-dir -r requirements-runtime.txt && python main.py
   ```

   If the panel has a separate package-install field, install the packages from `requirements-runtime.txt` there and set the startup command to `python main.py`.
5. Configure the environment variables listed in [the common deployment guide](../README.md). At minimum, set `TELEGRAM_BOT_TOKEN`, one market-data provider key, `ENVIRONMENT=production`, and `DEBUG=false`.
6. Set `PORT` to the port expected by the hosting panel if it injects one. The app health endpoint binds to `0.0.0.0` and defaults to port `8080`.
7. Set `TELEGRAM_AUTO_SCANNER_ENABLED=true` only when this is the one active runtime for the bot.
8. Start the server from Console and inspect Logs. A healthy startup should show successful Telegram authentication, Telegram polling started, and the continuous scanner task created (if enabled).

## Resource and persistence checks

The Wispbyte free tier is currently documented as 512 MB RAM, 1 GB disk, and 35% of one vCPU during normal use (with a short startup CPU boost). Free servers require a client-panel login at least once every 14 days; otherwise they are stopped. Wispbyte also documents sustained high CPU use as a reason a server may be stopped. Check the current plan and panel before relying on these limits: [Getting Started](https://wispbyte.com/kb/getting-started), [Server Management](https://wispbyte.com/kb/server-management), [Why Was My Server Stopped?](https://wispbyte.com/kb/stopped-or-suspended).

This application depends on NumPy, pandas, SciPy, and scikit-learn as well as Telegram and provider clients. The dependency install and steady-state memory/CPU use may exceed the free tier. Install and start it as a trial first; monitor RAM, disk, CPU, and restart behavior. Do not treat it as production-capable until it remains stable under a realistic scan.

The application writes scanner, tracker, journal, and worker-queue state to local files. Confirm the selected Wispbyte server retains files across restarts and create regular backups. If the panel/plan offers persistent storage, use it for the state paths. Do not assume a shared volume exists or that data is shared with Railway/GitHub Actions.

## Health check

The application exposes `GET /health` on `PORT` (default `8080`). If the panel supports an HTTP health check, configure the path as `/health`.

## Switching from Railway

1. Stop the Railway service first so it no longer polls Telegram.
2. Back up the application state files from Railway.
3. Restore compatible state on Wispbyte.
4. Start Wispbyte and verify Telegram authentication, provider health, scanner activity, and `/health`.
5. Keep Railway stopped until you intentionally switch back.

Only one host should poll the bot token at a time. This deployment is not active-active and does not provide automatic failover.
