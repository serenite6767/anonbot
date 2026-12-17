"""Inline-клавиатуры бота."""
from __future__ import annotations

from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from config import OWNER_ID


def main_menu(is_admin: bool) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton("🔗 Моя ссылка", callback_data="menu:link")],
    ]
    if is_admin:
        rows.append(
            [
                InlineKeyboardButton("👑 Управление доступом", callback_data="menu:manage"),
                InlineKeyboardButton("📊 Статистика", callback_data="menu:stats"),
            ]
        )
    rows.append([InlineKeyboardButton("ℹ️ Помощь", callback_data="menu:help")])
    return InlineKeyboardMarkup(rows)


def back_to_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("🏠 В главное меню", callback_data="menu:back")]]
    )


def cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("❌ Отмена", callback_data="menu:back")]]
    )


def manage_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("➕ Выдать доступ", callback_data="admin:add"),
                InlineKeyboardButton("➖ Забрать доступ", callback_data="admin:remove"),
            ],
            [InlineKeyboardButton("📋 Список администраторов", callback_data="admin:list")],
            [InlineKeyboardButton("⬅️ Назад", callback_data="menu:back")],
        ]
    )


def after_send_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("✍️ Отправить ещё", callback_data="send:more")],
            [InlineKeyboardButton("🏠 В главное меню", callback_data="menu:back")],
        ]
    )


def admins_menu(admins: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for admin in admins:
        user_id = admin["user_id"]
        if user_id == OWNER_ID:
            continue
        name = admin.get("first_name") or f"ID {user_id}"
        rows.append(
            [
                InlineKeyboardButton(
                    f"❌ Снять доступ · {name}",
                    callback_data=f"admin:revoke:{user_id}",
                )
            ]
        )
    rows.append([InlineKeyboardButton("➕ Выдать доступ", callback_data="admin:add")])
    rows.append([InlineKeyboardButton("⬅️ Назад", callback_data="admin:manage")])
    return InlineKeyboardMarkup(rows)
