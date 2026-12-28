"""Точка входа бота анонимных сообщений."""
from __future__ import annotations

import logging

from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    filters,
)

import handlers
from config import BOT_TOKEN

logging.basicConfig(
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def main() -> None:
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", handlers.cmd_start))
    app.add_handler(CommandHandler("help", handlers.cmd_help))
    app.add_handler(CommandHandler("cancel", handlers.cmd_cancel))
    app.add_handler(CommandHandler("bind", handlers.cmd_bind))
    app.add_handler(CommandHandler("unblock", handlers.cmd_unblock, filters.ChatType.PRIVATE))
    app.add_handler(CallbackQueryHandler(handlers.button_handler))
    app.add_handler(
        MessageHandler(
            filters.UpdateType.MESSAGE
            & filters.ChatType.PRIVATE
            & ~filters.COMMAND,
            handlers.handle_message,
        )
    )
    app.add_error_handler(handlers.on_error)

    logger.info("Бот запущен и слушает сообщения...")
    app.run_polling(allowed_updates=["message", "callback_query"])


if __name__ == "__main__":
    main()
