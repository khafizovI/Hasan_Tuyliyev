# Hasan Tuyliyev Referral Bot (Aiogram 3.x)

Referral + forced-subscription Telegram bot built with Aiogram 3.x and SQLite.

## Features
- Forced subscription to a single channel defined by `CHANNEL_ID` with inline re-check button “✅ A'zo bo'ldim”.
- Saves users on /start and supports deep-link referrals: `t.me/<your_bot>?start=<user_id>`.
- Points = referral count + channel join bonus (1 point for joining channel).
- User menu:
  - 🔗 Referal havolam
  - 🎯 Ballarim
  - 🎁 Sovrinlar
  - 🏆 Top 10 ishtirokchi (NEW - leaderboard with medals)
  - 🌐 Internetda biz
  - 👤 Hasan Tuyliyevga yozish
- Admin panel (only for `ADMIN_IDS`):
  - 👥 Jami foydalanuvchilar (enhanced with 24h stats and top 5)
  - 📣 Hisobotni yuborish (to `REPORT_CHAT_ID`)
  - ✉️ Xabar yuborish (broadcast)
  - 🎁 Sovrin matnini sozlash
  - 📊 Google Sheets export (NEW - CSV export)
  - 🏆 Eng yaxshi 20 ishtirokchi
  - `/clear_admin_points` command to reset admin points
- Optional daily report loop
- SQLite storage at `data/bot.db`
## Setup
1. Python 3.10+ recommended.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Create your `.env`:
   ```bash
   copy .env.example .env   # on Windows
   # or
   cp .env.example .env     # on macOS/Linux
   ```
4. Edit `.env`:
   - `BOT_TOKEN` — token from @BotFather
   - `ADMIN_IDS` — comma-separated Telegram user IDs with admin access
   - `DATABASE_PATH` — SQLite DB path (default: `data/bot.db`)
   - `CHANNEL_ID` — channel to require (use `@username` for public, or numeric `-100...` for private)
   - `SUBSCRIPTION_TEXT` — public or invite link used for the join button
   - `REWARDS_TEXT` — default text for "🎁 Sovrinlar"
   - `TAPLINK_URL` — URL for "🌐 Internetda biz" button
   - `REPORT_CHAT_ID` — numeric ID of the group/channel to receive reports
   - `DAILY_REPORT_ENABLED` — `true`/`false` to enable daily report
   - `DAILY_REPORT_HOUR` / `DAILY_REPORT_MINUTE` — send time
5. Add the bot as an administrator of the channel specified by `CHANNEL_ID` (Telegram requires this for membership checks).

## Run
```bash
python main.py
```

## How referrals work
- When an existing user presses "🔗 My Referral Link", they get `https://t.me/<bot_username>?start=<their_user_id>`.
- If a new user starts the bot using that link for the first time, the referrer gets +1 (counted from DB).
- Re-joining or reusing the link does not add points.

## Admin Panel
- If your Telegram ID is listed in `ADMIN_IDS`, use `/admin` to open the admin menu.
- Inside:
  - "👥 Jami foydalanuvchilar" — shows total users
  - "📣 Hisobotni yuborish" — sends daily report now to `REPORT_CHAT_ID`
  - "✉️ Xabar yuborish" — broadcast to all users
  - "🎁 Sovrin matnini sozlash" — update the text shown in "🎁 Sovrinlar"
  - Optional: send the text "🏆 Eng yaxshi 20 ishtirokchi" to get top 20 by referrals

## Data Export
- **CSV Export**: Admins can use "📊 Google Sheets export" to download all user data as CSV
- **Ready for Google Sheets**: CSV format is optimized for direct import into Google Sheets
- **Comprehensive Data**: Includes User ID, Username, Names, Referrer, Join Date, Points

## Example .env
```env
BOT_TOKEN=123456:ABC-DEF
ADMIN_IDS=111111111,222222222
DATABASE_PATH=data/bot.db

# Forced subscription
CHANNEL_ID=@YourChannelUsername              # or -1001234567890 for private
SUBSCRIPTION_TEXT=https://t.me/YourChannelUsername  # or private invite link

# Optional
REWARDS_TEXT=Konkurs sovrinlari matni shu yerda
TAPLINK_URL=https://taplink.cc/hasantuyliyev
REPORT_CHAT_ID=-1001234567890
DAILY_REPORT_ENABLED=true
DAILY_REPORT_HOUR=9
DAILY_REPORT_MINUTE=0
```

## Troubleshooting
- **Subscribed but bot says not subscribed**:
  - Make the bot an admin of the channel in `CHANNEL_ID`.
  - For private channels use the numeric ID `-100...` in `CHANNEL_ID` and keep the bot as admin.
  - Restart the bot after changing `.env`.
  - Test with a non-admin user; admins in `ADMIN_IDS` bypass the gate by default.
- **No subscribe prompt appears**:
  - Ensure `CHANNEL_ID` is set in `.env` and the bot was restarted.
- **Callback doesn’t re-check**:
  - You must press the inline button labeled “✅ A'zo bo'ldim”; sending a text message won’t trigger the check.
