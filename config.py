"""Настройки бота анонимных сообщений."""
from __future__ import annotations

import os
from pathlib import Path

# Папка проекта и файл базы данных
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "bot.db"

# Токен бота: можно переопределить переменной окружения BOT_TOKEN,
# иначе используется встроенный токен.
BOT_TOKEN = os.getenv(
    "BOT_TOKEN",
    "9020878321:AAE_0bgvxUMqZj79tXZTxW9TZ62LEAVn26U",
)

# Владелец бота: его доступ нельзя снять, он всегда администратор.
OWNER_ID = int(os.getenv("OWNER_ID", "8940835512"))

# Максимальная длина подписи к медиа в Telegram
CAPTION_LIMIT = 1024
