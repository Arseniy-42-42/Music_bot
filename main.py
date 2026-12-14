"""
Telegram-бот музыкального каталога с избранным.

Запуск:
1. В отдельном окне запустите API: py api.py
2. В другом окне задайте токен: set BOT_TOKEN=ВАШ_ТОКЕН
3. Запустите бота: py main.py

Избранные песни пользователей сохраняются в users.json.
"""

import asyncio
import json
import os
import random
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from telegram import ReplyKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)


API_URL = "http://127.0.0.1:5000/api"
BASE_DIR = Path(__file__).resolve().parent
USERS_FILE = BASE_DIR / "users.json"

MENU = ReplyKeyboardMarkup(
    [
        ["Все песни", "Случайная песня"],
        ["Поиск", "Исполнители"],
        ["Избранное", "Настройки"],
    ],
    resize_keyboard=True,
)


def load_users():
    """Загружает сохранённые данные пользователей."""
    if not USERS_FILE.exists():
        return {}

    try:
        with USERS_FILE.open("r", encoding="utf-8") as file:
            users = json.load(file)
    except (json.JSONDecodeError, OSError):
        return {}

    return users if isinstance(users, dict) else {}


def save_users(users):
    """Сохраняет данные пользователей в JSON-файл."""
    with USERS_FILE.open("w", encoding="utf-8") as file:
        json.dump(users, file, ensure_ascii=False, indent=2)


def get_user_favorites(user_id):
    """Возвращает список ID избранных песен пользователя."""
    users = load_users()
    user = users.get(str(user_id), {})
    favorites = user.get("favorites", [])
    return favorites if isinstance(favorites, list) else []


def add_favorite(user_id, song_id):
    """Добавляет песню в избранное пользователя."""
    users = load_users()
    user_key = str(user_id)
    user = users.setdefault(user_key, {"favorites": []})
    favorites = user.setdefault("favorites", [])

    if song_id in favorites:
        return False

    favorites.append(song_id)
    save_users(users)
    return True


def remove_favorite(user_id, song_id):
    """Удаляет песню из избранного пользователя."""
    users = load_users()
    user_key = str(user_id)
    user = users.get(user_key)

    if not user or song_id not in user.get("favorites", []):
        return False

    user["favorites"].remove(song_id)
    save_users(users)
    return True


def get_user_settings(user_id):
    """Возвращает настройки пользователя."""
    users = load_users()
    return users.get(str(user_id), {})


def set_favorite_artist(user_id, artist):
    """Сохраняет любимого исполнителя пользователя."""
    users = load_users()
    user_key = str(user_id)
    user = users.setdefault(user_key, {"favorites": []})
    user["favorite_artist"] = artist
    save_users(users)


def api_get(endpoint, params=None):
    """Отправляет GET-запрос к API и возвращает JSON-ответ."""
    url = f"{API_URL}{endpoint}"
    if params:
        url = f"{url}?{urlencode(params)}"

    request = Request(url, headers={"Accept": "application/json"})

    try:
        with urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        if error.code == 404:
            raise RuntimeError("Песня с таким ID не найдена.") from error
        raise RuntimeError(f"API вернул ошибку: {error.code}") from error
    except (URLError, TimeoutError) as error:
        raise RuntimeError(
            "Не удалось связаться с API. Проверьте, запущен ли api.py."
        ) from error
    except json.JSONDecodeError as error:
        raise RuntimeError("API вернул некорректный JSON.") from error


async def request_api(endpoint, params=None):
    """Выполняет запрос к API, не блокируя работу Telegram-бота."""
    return await asyncio.to_thread(api_get, endpoint, params)


def format_song(song):
    """Формирует текст карточки песни."""
    fields = [
        f"🎵 {song.get('title', 'Без названия')}",
        f"Исполнитель: {song.get('artist', 'Не указан')}",
        f"Альбом: {song.get('album') or 'Не указан'}",
        f"Год: {song.get('year') or 'Не указан'}",
        f"Жанр: {song.get('genre') or 'Не указан'}",
        f"Длительность: {song.get('duration') or 'Не указана'}",
    ]

    description = song.get("description")
    if description:
        fields.extend(["", description])

    quote = song.get("quote")
    if quote:
        fields.extend(["", f"Цитата: {quote}"])

    fields.extend([
        "",
        f"ID песни: {song.get('id')}",
        f"Добавить в избранное: /favorite {song.get('id')}",
    ])
    return "\n".join(fields)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обрабатывает команду /start."""
    context.user_data["waiting_for_search"] = False
    await update.message.reply_text(
        "Привет! Это музыкальный каталог.\n"
        "Здесь можно просматривать песни, искать композиции "
        "и сохранять любимые треки.\n\n"
        "Команды:\n"
        "/songs — все песни\n"
        "/search — поиск\n"
        "/random — случайная песня\n"
        "/artists — список исполнителей\n"
        "/song ID — карточка песни\n"
        "/favorite ID — добавить в избранное\n"
        "/favorites — показать избранное\n"
        "/unfavorite ID — убрать из избранного\n"
        "/settings — настройки пользователя\n"
        "/setartist ИСПОЛНИТЕЛЬ — выбрать любимого исполнителя",
        reply_markup=MENU,
    )


async def show_songs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает список песен из каталога."""
    try:
        result = await request_api("/songs")
        songs = result.get("songs", [])

        if not songs:
            await update.message.reply_text("Каталог пока пуст.")
            return

        lines = [f"Каталог: {result.get('count', len(songs))} песен."]
        for song in songs:
            lines.append(
                f"{song.get('id')}. {song.get('title')} — "
                f"{song.get('artist')}"
            )

        message = "\n".join(lines)
        for start_index in range(0, len(message), 3500):
            await update.message.reply_text(
                message[start_index:start_index + 3500]
            )

        await update.message.reply_text(
            "Чтобы открыть карточку песни: /song ID"
        )
    except RuntimeError as error:
        await update.message.reply_text(str(error))


async def show_random_song(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Показывает случайную песню из каталога."""
    try:
        result = await request_api("/songs")
        songs = result.get("songs", [])

        if not songs:
            await update.message.reply_text("Каталог пока пуст.")
            return

        await update.message.reply_text(format_song(random.choice(songs)))
    except RuntimeError as error:
        await update.message.reply_text(str(error))


async def search_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Включает режим поиска песен."""
    context.user_data["waiting_for_search"] = True
    await update.message.reply_text(
        "Напиши название песни, исполнителя или альбом для поиска."
    )


async def search_songs(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Ищет песни по тексту, полученному от пользователя."""
    query = update.message.text.strip()
    context.user_data["waiting_for_search"] = False

    if not query:
        await update.message.reply_text("Пустой запрос. Попробуй ещё раз.")
        return

    try:
        result = await request_api("/songs", {"q": query})
        songs = result.get("songs", [])

        if not songs:
            await update.message.reply_text("Ничего не найдено.")
            return

        lines = [f"Найдено: {len(songs)}."]
        for song in songs:
            lines.append(
                f"{song.get('id')}. {song.get('title')} — "
                f"{song.get('artist')}"
            )

        await update.message.reply_text("\n".join(lines))
        await update.message.reply_text("Для подробностей используй /song ID.")
    except RuntimeError as error:
        await update.message.reply_text(str(error))


async def show_artists(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Показывает исполнителей, представленных в каталоге."""
    try:
        result = await request_api("/artists")
        artists = result.get("artists", [])

        if not artists:
            await update.message.reply_text("Исполнителей пока нет.")
            return

        await update.message.reply_text(
            "Исполнители в каталоге:\n" + "\n".join(artists)
        )
    except RuntimeError as error:
        await update.message.reply_text(str(error))


async def show_song(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Показывает песню по её числовому ID."""
    if not context.args:
        await update.message.reply_text("Укажи ID песни. Например: /song 1")
        return

    try:
        song_id = int(context.args[0])
        if song_id <= 0:
            raise ValueError
    except ValueError:
        await update.message.reply_text("ID должен быть положительным числом.")
        return

    try:
        song = await request_api(f"/songs/{song_id}")
        await update.message.reply_text(format_song(song))
    except RuntimeError as error:
        await update.message.reply_text(str(error))


async def add_favorite_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Добавляет песню в избранное текущего пользователя."""
    if not context.args:
        await update.message.reply_text(
            "Укажи ID песни. Например: /favorite 1"
        )
        return

    try:
        song_id = int(context.args[0])
        if song_id <= 0:
            raise ValueError
    except ValueError:
        await update.message.reply_text("ID должен быть положительным числом.")
        return

    try:
        song = await request_api(f"/songs/{song_id}")
        added = add_favorite(update.effective_user.id, song_id)

        if added:
            await update.message.reply_text(
                f"⭐ «{song.get('title')}» добавлена в избранное!"
            )
        else:
            await update.message.reply_text(
                "Эта песня уже есть в твоём избранном."
            )
    except RuntimeError as error:
        await update.message.reply_text(str(error))
    except OSError:
        await update.message.reply_text(
            "Не удалось сохранить избранное. "
            "Проверьте доступ к файлу users.json."
        )


async def show_favorites(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Показывает избранные песни пользователя."""
    favorite_ids = get_user_favorites(update.effective_user.id)

    if not favorite_ids:
        await update.message.reply_text(
            "Избранное пока пусто.\nДобавь песню командой /favorite ID."
        )
        return

    try:
        lines = ["⭐ Твоё избранное:"]
        for song_id in favorite_ids:
            try:
                song = await request_api(f"/songs/{song_id}")
                lines.append(
                    f"{song_id}. {song.get('title')} — {song.get('artist')}"
                )
            except RuntimeError:
                lines.append(f"{song_id}. Песня больше недоступна в каталоге")

        await update.message.reply_text("\n".join(lines))
        await update.message.reply_text(
            "Убрать песню можно командой /unfavorite ID."
        )
    except RuntimeError as error:
        await update.message.reply_text(str(error))


async def remove_favorite_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Удаляет песню из избранного текущего пользователя."""
    if not context.args:
        await update.message.reply_text(
            "Укажи ID песни. Например: /unfavorite 1"
        )
        return

    try:
        song_id = int(context.args[0])
        if song_id <= 0:
            raise ValueError
    except ValueError:
        await update.message.reply_text("ID должен быть положительным числом.")
        return

    try:
        removed = remove_favorite(update.effective_user.id, song_id)
        if removed:
            await update.message.reply_text("Песня удалена из избранного.")
        else:
            await update.message.reply_text(
                "Этой песни нет в твоём избранном."
            )
    except OSError:
        await update.message.reply_text(
            "Не удалось обновить users.json. Проверьте доступ к файлу."
        )


async def show_settings(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Показывает сохранённые настройки пользователя."""
    settings = get_user_settings(update.effective_user.id)
    favorite_artist = settings.get("favorite_artist", "Не выбран")
    favorites = settings.get("favorites", [])

    await update.message.reply_text(
        "⚙️ Твои настройки\\n"
        f"Любимый исполнитель: {favorite_artist}\\n"
        f"Песен в избранном: {len(favorites)}\\n\\n"
        "Изменить любимого исполнителя: /setartist название\\n"
        "Например: /setartist Кино"
    )


async def set_artist_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Проверяет и сохраняет любимого исполнителя."""
    if not context.args:
        await update.message.reply_text(
            "Укажи исполнителя после команды. Например: /setartist Кино"
        )
        return

    requested_artist = " ".join(context.args).strip()

    try:
        result = await request_api("/artists")
        artists = result.get("artists", [])
    except RuntimeError as error:
        await update.message.reply_text(str(error))
        return

    matched_artist = next(
        (
            artist for artist in artists
            if artist.casefold() == requested_artist.casefold()
        ),
        None,
    )

    if not matched_artist:
        await update.message.reply_text(
            "Такого исполнителя нет в каталоге.\\n"
            "Доступные исполнители: " + ", ".join(artists)
        )
        return

    try:
        set_favorite_artist(update.effective_user.id, matched_artist)
        await update.message.reply_text(
            f"❤️ Любимый исполнитель сохранён: {matched_artist}"
        )
    except OSError:
        await update.message.reply_text(
            "Не удалось сохранить настройки в users.json."
        )


async def handle_menu(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Обрабатывает нажатия кнопок и текстовые поисковые запросы."""
    text = update.message.text

    if context.user_data.get("waiting_for_search"):
        await search_songs(update, context)
    elif text == "Все песни":
        await show_songs(update, context)
    elif text == "Случайная песня":
        await show_random_song(update, context)
    elif text == "Поиск":
        await search_command(update, context)
    elif text == "Исполнители":
        await show_artists(update, context)
    elif text == "Избранное":
        await show_favorites(update, context)
    elif text == "Настройки":
        await show_settings(update, context)
    else:
        await update.message.reply_text(
            "Не понял команду. Выбери действие в меню или отправь /start."
        )


def main():
    """Создаёт приложение и запускает Telegram-бота."""
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError(
            "Не задан BOT_TOKEN. Сначала добавь токен бота "
            "в переменную окружения."
        )

    application = Application.builder().token(token).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("songs", show_songs))
    application.add_handler(CommandHandler("random", show_random_song))
    application.add_handler(CommandHandler("search", search_command))
    application.add_handler(CommandHandler("artists", show_artists))
    application.add_handler(CommandHandler("song", show_song))
    application.add_handler(
        CommandHandler("favorite", add_favorite_command)
    )
    application.add_handler(CommandHandler("favorites", show_favorites))
    application.add_handler(
        CommandHandler("unfavorite", remove_favorite_command)
    )
    application.add_handler(CommandHandler("settings", show_settings))
    application.add_handler(CommandHandler("setartist", set_artist_command))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_menu)
    )

    print("Telegram-бот запущен.")
    application.run_polling()


if __name__ == "__main__":
    main()
