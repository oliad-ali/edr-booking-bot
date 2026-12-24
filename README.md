# EDR Interactive Booking Bot

Interactive Ethio-Djibouti Railway (EDR) ticket booking assistant starting from the **Available schedules** page, accepting user inputs directly in Telegram (URL if omitted, 16-digit Fayda FAN/FCN if omitted, 6-digit OTP, coach class, and coach/seat number).

## Setup Instructions
1. Create a new Telegram bot via `@BotFather` and copy the Bot Token.
2. Open the bot in Telegram and tap **Start** (every allowed user must tap **Start** once).
3. In GitHub, add repository secrets:
   - `TELEGRAM_BOT_TOKEN`: Your new Telegram bot token
   - `EDR_URL` *(optional)*: Default Available schedules / booking URL
4. Run **Actions → EDR Interactive Booking → Run workflow**.
