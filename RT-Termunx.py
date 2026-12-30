"""Музыкальный Telegram-бот: выдаёт треки из канала по ID. 1.1.1"""
import json
import logging
import os
import random
import re
from html import escape
from pathlib import Path

from dotenv import load_dotenv
from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import TelegramError
from telegram.ext import (
    Application, CallbackQueryHandler, CommandHandler, ContextTypes,
    MessageHandler, filters,
)

load_dotenv()
logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
# httpx пишет в лог URL запросов вместе с токеном
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x}
DONATE_CARD = os.getenv("DONATE_CARD", "")
DB_FILE = Path(os.getenv("MUSIC_DB_FILE", "music_database.json"))
PAGE_SIZE = 8
LINK_RE = re.compile(r"^https://t\.me/([A-Za-z]\w{3,})/(\d+)$")


# ---------- База данных ----------
def load_db() -> dict:
    db = json.loads(DB_FILE.read_text(encoding="utf-8")) if DB_FILE.exists() else {}
    db.setdefault("music", [])
    db.setdefault("favorites", {})  # user_id -> [track_id]
    db.setdefault("users", [])
    return db


def save_db(db: dict) -> None:
    # Запись через временный файл, чтобы сбой не повредил базу
    tmp = DB_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(DB_FILE)


def find_track(db: dict, track_id: int) -> dict | None:
    return next((t for t in db["music"] if t["id"] == track_id), None)


# ---------- Клавиатуры и тексты ----------
def main_menu() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton("🎵 Поиск", callback_data="search"),
         InlineKeyboardButton("🎲 Случайный", callback_data="random")],
        [InlineKeyboardButton("📋 Все треки", callback_data="page:0"),
         InlineKeyboardButton("⭐ Избранное", callback_data="favs")],
        [InlineKeyboardButton("🔥 Топ-10", callback_data="top")],
    ]
    if DONATE_CARD:
        rows.append([InlineKeyboardButton("💳 Поддержать", callback_data="donate")])
    return InlineKeyboardMarkup(rows)


def track_buttons(tracks: list[dict]) -> list[list[InlineKeyboardButton]]:
    return [[InlineKeyboardButton(f"{t['id']}. {t['author']} — {t['title']}"[:60],
                                  callback_data=f"play:{t['id']}")] for t in tracks]


def page_view(tracks: list[dict], page: int) -> tuple[str, InlineKeyboardMarkup]:
    pages = max(1, (len(tracks) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(max(page, 0), pages - 1)
    rows = track_buttons(tracks[page * PAGE_SIZE:(page + 1) * PAGE_SIZE])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️", callback_data=f"page:{page - 1}"))
    if page < pages - 1:
        nav.append(InlineKeyboardButton("➡️", callback_data=f"page:{page + 1}"))
    if nav:
        rows.append(nav)
    return f"📋 Треки, страница {page + 1} из {pages}", InlineKeyboardMarkup(rows)


# ---------- Отправка трека ----------
async def send_track(update: Update, context: ContextTypes.DEFAULT_TYPE, track_id: int) -> None:
    message = update.effective_message
    track = find_track(load_db(), track_id)
    if not track:
        await message.reply_text(f"❌ Трек с ID {track_id} не найден", reply_markup=main_menu())
        return

    match = LINK_RE.match(track["channel_link"])
    if not match:
        await message.reply_text("❌ Некорректная ссылка на трек в базе")
        return

    try:
        await context.bot.forward_message(
            chat_id=update.effective_chat.id,
            from_chat_id=f"@{match[1]}",
            message_id=int(match[2]),
        )
    except TelegramError:
        logger.exception("Не удалось переслать трек %s", track_id)
        await message.reply_text("❌ Не удалось получить трек. Возможно, сообщение удалено или канал недоступен.")
        return

    db = load_db()
    track = find_track(db, track_id)
    if not track:
        return
    track["plays"] = track.get("plays", 0) + 1
    save_db(db)
    await message.reply_text(
        f"🎵 <b>{escape(track['author'])}</b> — {escape(track['title'])}\n🆔 {track_id}",
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("⭐ В избранное / убрать", callback_data=f"fav:{track_id}")
        ]]),
    )


# ---------- Обработчики ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = load_db()
    user = update.effective_user
    if user.id not in db["users"]:
        db["users"].append(user.id)
        save_db(db)
    await update.effective_message.reply_text(
        f"👋 Привет, {user.first_name}!\n\n"
        "Отправьте ID трека, имя исполнителя или название.\n"
        f"📊 Треков в базе: {len(db['music'])}",
        reply_markup=main_menu(),
    )


async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    action, _, value = query.data.partition(":")
    db = load_db()
    user_id = str(query.from_user.id)

    if action == "fav":
        favs = db["favorites"].setdefault(user_id, [])
        track_id = int(value)
        if track_id in favs:
            favs.remove(track_id)
            note = "Убрано из избранного"
        else:
            favs.append(track_id)
            note = "Добавлено в избранное"
        save_db(db)
        await query.answer(note)
        return

    await query.answer()
    message = query.message

    if action == "search":
        await message.reply_text("Отправьте ID, исполнителя или название трека")
    elif action == "play":
        await send_track(update, context, int(value))
    elif action == "random":
        if db["music"]:
            await send_track(update, context, random.choice(db["music"])["id"])
        else:
            await message.reply_text("📋 База пока пуста")
    elif action == "page":
        if not db["music"]:
            await message.reply_text("📋 База пока пуста")
            return
        text, keyboard = page_view(db["music"], int(value))
        await query.edit_message_text(text, reply_markup=keyboard)
    elif action == "favs":
        favs = db["favorites"].get(user_id, [])
        tracks = [t for t in db["music"] if t["id"] in favs][-50:]
        if tracks:
            await message.reply_text("⭐ Избранное:", reply_markup=InlineKeyboardMarkup(track_buttons(tracks)))
        else:
            await message.reply_text("⭐ В избранном пока пусто")
    elif action == "top":
        tracks = sorted((t for t in db["music"] if t.get("plays")), key=lambda t: t["plays"], reverse=True)[:10]
        if tracks:
            await message.reply_text("🔥 Топ-10:", reply_markup=InlineKeyboardMarkup(track_buttons(tracks)))
        else:
            await message.reply_text("🔥 Пока нет прослушиваний")
    elif action == "donate" and DONATE_CARD:
        await message.reply_text(
            f"💳 Поддержать проект:\n<code>{escape(DONATE_CARD)}</code>\n\nСпасибо! ❤️",
            parse_mode=ParseMode.HTML,
        )


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = update.effective_message.text.strip()
    if text.isdecimal():
        await send_track(update, context, int(text))
        return
    needle = text.casefold()
    found = [t for t in load_db()["music"] if needle in f"{t['author']} {t['title']}".casefold()][:10]
    if found:
        await update.effective_message.reply_text(
            "🔎 Найдено:", reply_markup=InlineKeyboardMarkup(track_buttons(found)))
    else:
        await update.effective_message.reply_text("❌ Ничего не найдено", reply_markup=main_menu())


# ---------- Команды администратора ----------
async def add_music(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    # Telegram на телефонах часто заменяет " на «» или “”
    text = re.sub(r"[«»“”„]", '"', message.text)
    match = re.match(r'^/add(?:@\w+)?\s+(\d+)\s+(\S+)\s+"([^"]+)"\s+"([^"]+)"\s*$', text)
    if not match or not LINK_RE.match(match[2]):
        await message.reply_text('Формат:\n/add 244 https://t.me/SuduanMusic/3 "Артист" "Название"')
        return
    db = load_db()
    track_id = int(match[1])
    if find_track(db, track_id):
        await message.reply_text("❌ Такой ID уже есть")
        return
    db["music"].append({"id": track_id, "channel_link": match[2],
                        "author": match[3], "title": match[4]})
    save_db(db)
    await message.reply_text(f"✅ Добавлено: {match[3]} — {match[4]} (ID {track_id})")


async def delete_music(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) != 1 or not context.args[0].isdecimal():
        await update.effective_message.reply_text("Формат: /del 244")
        return
    db = load_db()
    track = find_track(db, int(context.args[0]))
    if not track:
        await update.effective_message.reply_text("❌ Трек не найден")
        return
    db["music"].remove(track)
    for favs in db["favorites"].values():
        if track["id"] in favs:
            favs.remove(track["id"])
    save_db(db)
    await update.effective_message.reply_text("🗑 Удалено")


async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = load_db()
    await update.effective_message.reply_text(
        f"👥 Пользователей: {len(db['users'])}\n"
        f"🎵 Треков: {len(db['music'])}\n"
        f"▶️ Прослушиваний: {sum(t.get('plays', 0) for t in db['music'])}")


async def backup(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not DB_FILE.exists():
        await update.effective_message.reply_text("📋 База ещё не создана")
        return
    # Отправляем только в личку админу, даже если команда пришла из группы
    with DB_FILE.open("rb") as f:
        await context.bot.send_document(chat_id=update.effective_user.id, document=f)


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error("Ошибка при обработке обновления", exc_info=context.error)


async def post_init(app: Application) -> None:
    await app.bot.set_my_commands([BotCommand("start", "Главное меню")])


def build_app(token: str) -> Application:
    app = Application.builder().token(token).post_init(post_init).build()
    admin = filters.User(user_id=ADMIN_IDS)  # пустой список = никто
    app.add_handler(CommandHandler("start", start))
    for name, func in (("add", add_music), ("del", delete_music), ("stats", stats), ("backup", backup)):
        app.add_handler(CommandHandler(name, func, filters=admin))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    app.add_error_handler(on_error)
    return app


def main() -> None:
    if not BOT_TOKEN:
        raise SystemExit("Не задан BOT_TOKEN. Заполните файл .env")
    build_app(BOT_TOKEN).run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()