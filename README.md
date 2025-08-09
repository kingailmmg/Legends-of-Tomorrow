# Legends of Tomorrow - Telegram Bot

This repository contains the Legends of Tomorrow Telegram game bot.

Features:
- 20 seeded mythical / supernatural characters
- Persistent storage (SQLite)
- Merge two owned characters of same type & level → new character with higher level (up to 9)
- Fight system (private messages), cooldown 3 minutes
- Commands: /start, /mychars, /listchars, /merge, /fight, /help

Quick start:
1. Copy `.env` is already included (contains BOT_TOKEN) — for safety you can remove token after deployment or rotate it.
2. Install dependencies:
   pip install -r requirements.txt
3. Run:
   python bot.py

Deploy:
- Recommended: Render (Background Worker) or Railway.
- Set environment variable BOT_TOKEN if you remove .env or for better security.
