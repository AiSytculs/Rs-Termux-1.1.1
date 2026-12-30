[Русский](README.md) | **English**

# 🎵 Telegram Music Bot

The bot forwards tracks from a Telegram channel by ID, artist or title.
The bot's interface is in Russian.

## Features

- Search by ID, artist and title
- Random track, top 10, favorites
- Paginated track list
- Admin commands: add, delete, statistics, backup

## Requirements

- Python 3.10+
- python-telegram-bot 22.8+ (22.x branch)

## Installation

```bash
git clone https://github.com/USERNAME/REPO.git
cd REPO
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env           # Windows: copy .env.example .env
python bot.py
```

## Configuration (`.env`)

| Variable | Description |
|---|---|
| `BOT_TOKEN` | Token from [@BotFather](https://t.me/BotFather) |
| `ADMIN_IDS` | Comma-separated numeric Telegram IDs of admins |
| `DONATE_CARD` | Card number for donations (optional) |
| `MUSIC_DB_FILE` | Database path (default: `music_database.json`) |

Add the bot to the channel with your tracks (preferably as an administrator) so it can forward messages.

## Commands

| Command | Who | Action |
|---|---|---|
| `/start` | everyone | Main menu |
| `/add ID LINK "Artist" "Title"` | admin | Add a track |
| `/del ID` | admin | Delete a track |
| `/stats` | admin | Statistics |
| `/backup` | admin | Get the database file |

Example: `/add 244 https://t.me/SuduanMusic/3 "Artist" "Title"`

## Limitations

- The JSON database is designed for a single running instance. For a large audience, consider SQLite.
- Only public channels are supported.
- Only share music you have the right to distribute.
