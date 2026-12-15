# Railway deployment

Railway remains a supported continuous runtime. The repository's Dockerfile starts the application with `python main.py` and exposes the built-in health endpoint on `PORT` (default `8080`).

## Configure

1. Deploy this repository/branch as a Railway service.
2. Use the repository Dockerfile, or set the start command to `python main.py` with dependencies installed from `requirements-runtime.txt`.
3. Configure the common environment variables from [../README.md](../README.md), especially `TELEGRAM_BOT_TOKEN` and at least one market-data provider key.
4. Attach persistent storage for local scanner, tracker, journal, and worker-queue state if the service uses those file-backed stores. Set the corresponding path variables to the mounted directory.
5. Confirm `GET /health` succeeds and review startup logs.

## Switching to another runtime

Stop the Railway service before starting Wispbyte or GitHub Actions with the same Telegram bot token. Back up and migrate the file-backed state first. Do not run multiple polling instances concurrently.
