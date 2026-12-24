# EDR Interactive Booking Bot

Automated Ethio-Djibouti Railway (EDR) ticket booking assistant starting from the **Available schedules** page using **GitHub Actions**, **Playwright**, and a dedicated **Telegram Bot**.

## Behavior
- Runs on `ubuntu-24.04` for compatibility with Playwright `1.51.0` and Chromium dependency installation.
- Opens `schedule_url` (workflow input) or falls back to `EDR_URL` secret.
- Checks if tickets are available; if fully booked, sends a Telegram notification and stops immediately.
- Prompts in Telegram for coach class choice (`1` Regular Seat, `2` Economy Bed, `3` VIP Bed, or `OK`), Fayda 6-digit OTP, and coach/seat number.
- Clicks **Confirm and pay** and notifies the user to complete payment via the SMS link.

## Setup Instructions
1. Create a new Telegram bot via `@BotFather` and copy the Bot Token.
2. Open the bot in Telegram and tap **Start** (every allowed user must tap **Start** once).
3. In GitHub, add repository secrets:
   - `TELEGRAM_BOT_TOKEN`: Your new Telegram bot token
   - `EDR_URL`: Default Available schedules / booking URL
4. Run **Actions → EDR Interactive Booking → Run workflow**.
