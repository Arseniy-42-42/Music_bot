"""
Простой API музыкального каталога для Telegram-бота.

Запуск:
    pip install -r requirements.txt
    python api.py

По умолчанию API запускается на http://127.0.0.1:5000
"""

import json
from pathlib import Path

from flask import Flask, jsonify, request


app = Flask(__name__)

BASE_DIR = Path(__file__).resolve().parent
DATA_PATHS = (
    BASE_DIR / "data" / "songs.json",
    BASE_DIR / "songs.json",
)


def load_songs():
    """Загружает список песен из JSON-файла."""
    for data_path in DATA_PATHS:
        if data_path.exists():
            try:
                with data_path.open("r", encoding="utf-8") as file:
                    catalog = json.load(file)
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Ошибка формата JSON в файле {data_path}: {error}"
                ) from error

            songs = catalog.get("songs")
            if not isinstance(songs, list):
                raise ValueError(
                    f"В файле {data_path} отсутствует список 'songs'."
                )

            return songs

    raise FileNotFoundError(
        "Не найден songs.json. Положите файл в папку data "
        "или рядом с api.py."
    )


def normalize(value):
    """Приводит строку к виду, удобному для поиска."""
    return str(value).strip().casefold()


@app.route("/api/health", methods=["GET"])
def health_check():
    """Проверяет, работает ли API и доступен ли каталог."""
    try:
        songs = load_songs()
    except (FileNotFoundError, ValueError) as error:
        return jsonify({
            "status": "error",
            "message": str(error),
        }), 500

    return jsonify({
        "status": "ok",
        "songs_count": len(songs),
    })


@app.route("/api/songs", methods=["GET"])
def get_songs():
    """Возвращает каталог песен с необязательными фильтрами."""
    try:
        songs = load_songs()
    except (FileNotFoundError, ValueError) as error:
        return jsonify({"error": str(error)}), 500

    query = normalize(request.args.get("q", ""))
    artist = normalize(request.args.get("artist", ""))
    album = normalize(request.args.get("album", ""))

    filtered_songs = songs

    if query:
        filtered_songs = [
            song for song in filtered_songs
            if query in normalize(song.get("title", ""))
            or query in normalize(song.get("artist", ""))
            or query in normalize(song.get("album", ""))
        ]

    if artist:
        filtered_songs = [
            song for song in filtered_songs
            if artist in normalize(song.get("artist", ""))
        ]

    if album:
        filtered_songs = [
            song for song in filtered_songs
            if album in normalize(song.get("album", ""))
        ]

    limit_value = request.args.get("limit")
    if limit_value:
        try:
            limit = int(limit_value)
            if limit <= 0:
                raise ValueError
        except ValueError:
            return jsonify({
                "error": (
                    "Параметр limit должен быть положительным "
                    "целым числом."
                ),
            }), 400

        filtered_songs = filtered_songs[:limit]

    return jsonify({
        "count": len(filtered_songs),
        "songs": filtered_songs,
    })


@app.route("/api/songs/<int:song_id>", methods=["GET"])
def get_song(song_id):
    """Возвращает одну песню по её идентификатору."""
    try:
        songs = load_songs()
    except (FileNotFoundError, ValueError) as error:
        return jsonify({"error": str(error)}), 500

    for song in songs:
        if song.get("id") == song_id:
            return jsonify(song)

    return jsonify({
        "error": "Песня с таким ID не найдена.",
    }), 404


@app.route("/api/artists", methods=["GET"])
def get_artists():
    """Возвращает список исполнителей в каталоге."""
    try:
        songs = load_songs()
    except (FileNotFoundError, ValueError) as error:
        return jsonify({"error": str(error)}), 500

    artists = sorted({
        song.get("artist")
        for song in songs
        if song.get("artist")
    })

    return jsonify({
        "count": len(artists),
        "artists": artists,
    })


@app.errorhandler(404)
def page_not_found(_error):
    """Возвращает понятный ответ для неизвестного адреса API."""
    return jsonify({"error": "Такой адрес API не найден."}), 404


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
