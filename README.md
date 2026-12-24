# EDR TeleBotHost + GitHub Actions Booking System

Interactive `/book` flow where **TeleBotHost** owns the Telegram conversation and dispatches step-by-step **GitHub Actions** Playwright workers on `ubuntu-24.04`.

## Files
- `telebothost_bot.py`: Webhook handler for TeleBotHost (`/book`, inline route/class/berth buttons, FAN, OTP, coach, seat, CONFIRM).
- `.github/workflows/edr-step-worker.yml`: Step-based GitHub Actions workflow.
- `state_store.py`: Restores and saves per-session state (`storage_state.json`, `state.json`, screenshots) to the `bot-state` branch.
- `edr_worker.py`: Playwright step runner (`scan_dates`, `request_otp`, `submit_otp`, `select_seat`, `confirm_pay`).
- `requirements.txt`: Python dependencies.

## GitHub Secrets Required
- `TELEGRAM_BOT_TOKEN`
- `EDR_URL`

## TeleBotHost Env Vars Required
- `TELEGRAM_BOT_TOKEN`
- `GITHUB_TOKEN` (fine-grained PAT with **Actions: Read and write** and **Contents: Read and write** on the repo)
- `GITHUB_REPO` (`owner/repo`)
- `WORKFLOW_FILE` (`edr-step-worker.yml`)
