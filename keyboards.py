"""Inline-клавиатуры бота."""
from __future__ import annotations

from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from config import OWNER_ID


def main_menu(is_admin: bool, is_owner: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton("🔗 Моя ссылка", callback_data="menu:link")],
    ]
    if is_owner:
        rows.append(
            [
                InlineKeyboardButton("👑 Управление доступом", callback_data="menu:manage"),
                InlineKeyboardButton("📢 Каналы и группы", callback_data="menu:chats"),
            ]
        )
    admin_row: list[InlineKeyboardButton] = []
    if is_admin:
        admin_row.append(
            InlineKeyboardButton("📊 Статистика", callback_data="menu:stats")
        )
    if admin_row:
        rows.append(admin_row)
    rows.append([InlineKeyboardButton("ℹ️ Помощь", callback_data="menu:help")])
    return InlineKeyboardMarkup(rows)


def anonymous_actions() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("💬 Ответить", callback_data="anon:reply"),
        InlineKeyboardButton("🚫 Заблокировать", callback_data="anon:block"),
    ]])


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


def chats_menu(targets: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for target in targets:
        title = target.get("title") or f"Чат {target['chat_id']}"
        rows.append(
            [
                InlineKeyboardButton(
                    f"❌ Отвязать · {title}",
                    callback_data=f"chat:unlink:{target['chat_id']}",
                )
            ]
        )
    rows.append([InlineKeyboardButton("➕ Привязать чат", callback_data="chat:add")])
    rows.append([InlineKeyboardButton("⬅️ Назад", callback_data="menu:back")])
    return InlineKeyboardMarkup(rows)
