# EDR Interactive Booking Bot

Automated Ethio-Djibouti Railway (EDR) ticket booking assistant using **GitHub Actions**, **Playwright**, and a dedicated **Telegram Bot**.

## Repository Structure
```text
edr-booking-bot/
├── .github/
│   └── workflows/
│       └── edr-book.yml
├── edr_booker.py
├── requirements.txt
└── README.md
```

## Setup Instructions
1. Create a new Telegram bot via `@BotFather` and copy the Bot Token.
2. Open the bot in Telegram and tap **Start** (every allowed user must tap **Start** once).
3. In GitHub, go to **Settings → Secrets and variables → Actions → New repository secret** and add:
   - `TELEGRAM_BOT_TOKEN`: Your new Telegram bot token
   - `EDR_URL`: The starting URL of the EDR booking portal
4. Go to **Actions → EDR Interactive Booking → Run workflow** to test.
