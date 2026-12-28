"""Обработчики Telegram-бота."""
from __future__ import annotations

import logging
from typing import Optional

from telegram import LinkPreviewOptions, Message, ReplyParameters, Update
from telegram.error import BadRequest, TelegramError
from telegram.ext import ContextTypes

import keyboards
import texts
from config import CAPTION_LIMIT, OWNER_ID
from database import db

logger = logging.getLogger(__name__)

NO_PREVIEW = LinkPreviewOptions(is_disabled=True)

MEDIA_KINDS = (
    "photo",
    "video",
    "animation",
    "audio",
    "document",
    "voice",
    "video_note",
    "sticker",
)

# Запас длины под заголовок «📩 Анонимное ...» в подписи к медиа
CAPTION_RESERVE = 120


# ---------------------------------------------------------------------- #
#  Вспомогательные функции
# ---------------------------------------------------------------------- #
async def _reply(
    message: Message,
    text: str,
    keyboard=None,
) -> None:
    await message.reply_text(
        text,
        parse_mode="HTML",
        reply_markup=keyboard,
        link_preview_options=NO_PREVIEW,
    )


async def _edit_message(query, text: str, keyboard=None) -> None:
    """Редактирует сообщение с меню, а если не вышло — отправляет новое."""
    try:
        await query.message.edit_text(
            text,
            parse_mode="HTML",
            reply_markup=keyboard,
            link_preview_options=NO_PREVIEW,
        )
    except BadRequest as exc:
        if "not modified" in str(exc).lower():
            return
        await _reply(query.message, text, keyboard)
    except TelegramError:
        await _reply(query.message, text, keyboard)


async def _bot_username(context: ContextTypes.DEFAULT_TYPE) -> Optional[str]:
    username = context.bot_data.get("username")
    if not username:
        try:
            me = await context.bot.get_me()
        except TelegramError:
            return None
        username = me.username
        context.bot_data["username"] = username
    return username


async def _build_link(context: ContextTypes.DEFAULT_TYPE, code: str) -> str:
    username = await _bot_username(context) or "bot"
    return f"https://t.me/{username}?start={code}"


def _message_kind(message: Message) -> Optional[str]:
    if message.text:
        return "text"
    for kind in MEDIA_KINDS:
        if getattr(message, kind, None):
            return kind
    return None


def _media_file_id(message: Message, kind: str) -> Optional[str]:
    """Возвращает file_id медиа; для фото — самый большой размер (photo[-1])."""
    value = getattr(message, kind, None)
    if not value:
        return None
    if kind == "photo":
        # message.photo — это кортеж PhotoSize от меньшего к большему
        return value[-1].file_id
    return value.file_id


async def _send_media(
    bot,
    chat_id: int,
    kind: str,
    file_id: str,
    **kwargs,
):
    senders = {
        "photo": bot.send_photo,
        "video": bot.send_video,
        "animation": bot.send_animation,
        "audio": bot.send_audio,
        "document": bot.send_document,
        "voice": bot.send_voice,
        "video_note": bot.send_video_note,
        "sticker": bot.send_sticker,
    }
    return await senders[kind](chat_id=chat_id, **{kind: file_id}, **kwargs)


# ---------------------------------------------------------------------- #
#  Доставка анонимных сообщений
# ---------------------------------------------------------------------- #
async def _deliver_anonymous(
    bot,
    message: Message,
    target_id: int,
    kind: str,
    chat_mode: bool = False,
) -> Optional[Message]:
    """Отправляет получателю сообщение без данных об отправителе.

    chat_mode=True — заголовок для публикации в привязанный чат.
    Возвращает первое отправленное сообщение (для ответа карточкой).
    """
    labels = texts.CHAT_KIND_LABELS if chat_mode else texts.KIND_LABELS
    keyboard = keyboards.anonymous_actions()
    label = labels[kind]
    content = message.text if kind == "text" else message.caption

    if kind == "text":
        return await bot.send_message(
            chat_id=target_id,
            text=texts.anonymous_message(label, content),
            reply_markup=keyboard,
            parse_mode="HTML",
            link_preview_options=NO_PREVIEW,
        )

    file_id = _media_file_id(message, kind)

    # Медиа, к которому Telegram не позволяет прикрепить подпись
    if kind in ("voice", "video_note", "sticker"):
        sent = await _send_media(bot, target_id, kind, file_id, reply_markup=keyboard)
        if content:
            await bot.send_message(
                chat_id=target_id,
                text=texts.anonymous_message(label, content),
                parse_mode="HTML",
                link_preview_options=NO_PREVIEW,
            )
        return sent

    # Медиа с подписью: если подпись длинная — отправляем её отдельным сообщением
    if content and len(content) <= CAPTION_LIMIT - CAPTION_RESERVE:
        return await _send_media(
            bot,
            target_id,
            kind,
            file_id,
            caption=texts.anonymous_message(label, content),
            reply_markup=keyboard,
            parse_mode="HTML",
        )

    sent = await _send_media(bot, target_id, kind, file_id, reply_markup=keyboard)
    if content:
        await bot.send_message(
            chat_id=target_id,
            text=texts.anonymous_message(label, content),
            parse_mode="HTML",
            link_preview_options=NO_PREVIEW,
        )
    return sent


async def _send_admin_card(
    bot, message: Message, target_id: int, delivered: Message
) -> None:
    sender = message.from_user

    card = texts.sender_card(sender.first_name, sender.username, sender.id)
    reply_parameters = (
        ReplyParameters(message_id=delivered.message_id)
        if delivered is not None
        else None
    )
    await bot.send_message(
        chat_id=target_id,
        text=card,
        parse_mode="HTML",
        reply_parameters=reply_parameters,
        link_preview_options=NO_PREVIEW,
    )


async def _send_sender_card_to_chat(
    bot, message: Message, chat_id: int, delivered: Optional[Message]
) -> None:
    """Публикует карточку отправителя в привязанный чат (ответом на сообщение)."""
    sender = message.from_user
    card = texts.sender_card_for_chat(
        sender.first_name, sender.username, sender.id
    )
    reply_parameters = (
        ReplyParameters(message_id=delivered.message_id)
        if delivered is not None
        else None
    )
    await bot.send_message(
        chat_id=chat_id,
        text=card,
        parse_mode="HTML",
        reply_parameters=reply_parameters,
        link_preview_options=NO_PREVIEW,
    )


# ---------------------------------------------------------------------- #
#  Команды
# ---------------------------------------------------------------------- #
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    user = update.effective_user
    if message is None or user is None:
        return

    context.user_data.pop("reply_to", None)
    context.user_data.pop("awaiting", None)
    context.user_data.pop("awaiting_chat_link", None)
    db.touch_user(user.id, user.first_name, user.username)
    is_admin = db.is_admin(user.id)
    is_owner = user.id == OWNER_ID

    code = context.args[0] if context.args else None
    if code:
        if db.blocked(code, user.id):
            db.clear_pending(user.id)
            await _reply(message, texts.BLOCKED, keyboards.back_to_menu())
            return
        target = db.get_target_by_code(code)
        if target is not None:
            db.set_pending(user.id, target["chat_id"], kind="chat")
            await _reply(message, texts.sender_prompt(), keyboards.cancel_keyboard())
            return

        owner_id = db.get_owner_by_code(code)
        if owner_id is None:
            db.clear_pending(user.id)
            await _reply(message, texts.invalid_link(), keyboards.back_to_menu())
            return
        if owner_id == user.id:
            db.clear_pending(user.id)
            link = await _build_link(context, code)
            await _reply(
                message, texts.own_link_notice(link), keyboards.back_to_menu()
            )
            return
        db.set_pending(user.id, owner_id)
        await _reply(message, texts.sender_prompt(), keyboards.cancel_keyboard())
        return

    db.clear_pending(user.id)
    await _reply(
        message,
        texts.main_menu(user.first_name, is_admin, is_owner),
        keyboards.main_menu(is_admin, is_owner),
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    user = update.effective_user
    if message is None or user is None:
        return

    db.touch_user(user.id, user.first_name, user.username)
    await _reply(
        message,
        texts.help_screen(db.is_admin(user.id), user.id == OWNER_ID),
        keyboards.back_to_menu(),
    )


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    user = update.effective_user
    if message is None or user is None:
        return

    context.user_data.pop("reply_to", None)
    context.user_data.pop("awaiting", None)
    context.user_data.pop("awaiting_chat_link", None)
    db.clear_pending(user.id)
    is_admin = db.is_admin(user.id)
    is_owner = user.id == OWNER_ID
    await _reply(
        message,
        texts.sending_cancelled(),
        keyboards.main_menu(is_admin, is_owner),
    )


async def _resolve_user(context, raw: str) -> Optional[int]:
    if raw.isascii() and raw.isdigit() and len(raw) <= 16:
        value = int(raw)
        return value if 0 < value < 2**52 else None
    if not raw.startswith("@") or not raw.isascii() or not 2 <= len(raw) <= 33:
        return None
    name = raw[1:].lower()
    # Telegram не ищет личные профили по @username. Проверяем актуальность по ID.
    for candidate in db.username_candidates(name):
        try:
            chat = await context.bot.get_chat(candidate)
        except TelegramError:
            continue
        if chat.type == "private" and (chat.username or "").lower() == name:
            return candidate
    return None


async def cmd_unblock(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    actor = update.effective_user.id
    args = context.args or []
    if len(args) not in (1, 2):
        await _reply(message, "Используй <code>/unblock 123456789</code> или <code>/unblock @username</code>.")
        return
    sender = await _resolve_user(context, args[0])
    if sender is None:
        await _reply(message, texts.invalid_id())
        return
    options = db.unblock_options(actor, sender)
    if len(args) == 2:
        options = [r for r in options if args[1] == str(r['chat_id'] or 'me')]
    if len(options) > 1:
        lines = ["Выбери ссылку и отправь соответствующую команду:"]
        for row in options:
            title = row['title'] or ('Чат' if row['chat_id'] else 'Моя ссылка')
            scope = row['chat_id'] or 'me'
            lines.append(f"{texts.esc(title[:80])}\n<code>/unblock {args[0]} {scope}</code>")
            if len(lines) == 16:
                await _reply(message, "\n\n".join(lines))
                lines = []
        if lines:
            await _reply(message, "\n\n".join(lines))
        return
    if options and db.unblock(actor, sender, options[0]['code']):
        await _reply(message, "✅ Пользователь снова может писать по этой ссылке.")
    else:
        await _reply(message, "Блокировка не найдена или нет доступа к ссылке.")


async def cmd_bind(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Привязка чата администратором бота."""
    message = update.message
    user = update.effective_user
    chat = update.effective_chat
    if message is None or user is None or chat is None:
        return
    if not db.is_admin(user.id):
        return

    if chat.type == "private":
        await _reply(
            message, texts.chat_bind_private_only(), keyboards.cancel_keyboard()
        )
        return

    title = chat.title or f"Чат {chat.id}"
    code = db.create_target_code(chat.id, title, user.id)
    link = await _build_link(context, code)
    text = texts.chat_linked(title, chat.id, link)

    # Отправляем ссылку тому, кто вызвал /bind.
    try:
        await context.bot.send_message(
            chat_id=user.id,
            text=text,
            parse_mode="HTML",
            link_preview_options=NO_PREVIEW,
        )
    except TelegramError:
        await _reply(message, text)


# ---------------------------------------------------------------------- #
#  Inline-кнопки
# ---------------------------------------------------------------------- #
async def button_handler(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    user = query.from_user
    data = query.data or ""
    db.touch_user(user.id, user.first_name, user.username)
    is_admin = db.is_admin(user.id)
    is_owner = user.id == OWNER_ID

    parts = data.split(":")
    section = parts[0]
    action = parts[1] if len(parts) > 1 else ""

    if section == "anon":
        msg = query.message
        item = db.delivery(msg.chat.id, msg.message_id) if msg else None
        if not item:
            await query.answer("Сообщение недоступно", show_alert=True)
            return
        code = item["code"]
        target = db.get_target_by_code(code)
        allowed = (target["chat_id"] == msg.chat.id) if target else (
            user.id == msg.chat.id == db.get_owner_by_code(code)
        )
        if not allowed:
            await query.answer("Нет доступа к этой ссылке", show_alert=True)
            return
        if action == "block":
            if target and not is_admin:
                await query.answer(
                    "Блокировать отправителей могут только администраторы бота.",
                    show_alert=True,
                )
                return
            db.block_sender(code, item["sender_id"])
            if context.user_data.get("reply_to") == item:
                context.user_data.pop("reply_to")
            await query.answer("🚫 Отправитель заблокирован по этой ссылке", show_alert=True)
            return
        if action != "reply" or db.blocked(code, item["sender_id"]):
            await query.answer("Ответ недоступен", show_alert=True)
            return
        try:
            await context.bot.send_message(
                chat_id=user.id, text=texts.REPLY_PROMPT,
                reply_markup=keyboards.cancel_keyboard(),
                reply_parameters=None if target else ReplyParameters(message_id=msg.message_id),
            )
        except TelegramError:
            await query.answer("Открой личку с ботом и нажми /start", show_alert=True)
            return
        db.clear_pending(user.id)
        context.user_data.pop("awaiting", None)
        context.user_data.pop("awaiting_chat_link", None)
        context.user_data["reply_to"] = item
        await query.answer("Ответь в личке бота" if target else None)
        return

    if section == "blocks":
        if not query.message or query.message.chat.id != user.id:
            await query.answer("Открой меню в личке бота", show_alert=True)
            return
        await query.answer()
        context.user_data.pop("reply_to", None)
        page = int(action) if action.isdecimal() and len(action) <= 8 else 0
        size = 8
        rows = db.list_blocks(user.id, page * size, size + 1)
        await _edit_message(
            query, texts.blocks_screen(rows[:size], page, is_admin),
            keyboards.blocks_menu(page, len(rows) > size),
        )
        return

    if section in ("menu", "admin", "chat", "send"):
        context.user_data.pop("reply_to", None)

    if section == "menu":
        await query.answer()
        await _handle_menu(query, context, user, action, is_admin, is_owner)
        return

    if section == "admin":
        if not is_owner:
            await query.answer(
                "Только владелец может управлять доступом", show_alert=True
            )
            return
        await _handle_admin_action(query, context, user, action, parts)
        return

    if section == "chat":
        if not is_admin:
            await query.answer(
                "Только администраторы бота могут управлять чатами", show_alert=True
            )
            return
        await _handle_chat_action(query, context, user, action, parts)
        return

    if section == "send" and action == "more":
        await query.answer()
        if db.get_pending(user.id):
            await _edit_message(
                query, texts.send_more_prompt(), keyboards.cancel_keyboard()
            )
        else:
            await _edit_message(
                query, texts.expired_link(), keyboards.back_to_menu()
            )
        return

    await query.answer()


async def _handle_menu(
    query,
    context,
    user,
    action: str,
    is_admin: bool,
    is_owner: bool = False,
) -> None:
    if action == "link":
        code = db.get_or_create_code(user.id)
        link = await _build_link(context, code)
        await _edit_message(
            query, texts.link_screen(link), keyboards.main_menu(is_admin, is_owner)
        )
    elif action == "help":
        await _edit_message(
            query,
            texts.help_screen(is_admin, is_owner),
            keyboards.back_to_menu(),
        )
    elif action == "stats":
        if not is_admin:
            await _edit_message(query, texts.no_access(), keyboards.back_to_menu())
            return
        await _edit_message(query, texts.stats_screen(db.stats()), keyboards.back_to_menu())
    elif action == "manage":
        if not is_owner:
            await _edit_message(query, texts.owner_only(), keyboards.back_to_menu())
            return
        context.user_data.pop("awaiting", None)
        context.user_data.pop("awaiting_chat_link", None)
        await _edit_message(query, texts.manage_screen(), keyboards.manage_menu())
    elif action == "chats":
        if not is_admin:
            await _edit_message(query, texts.no_access(), keyboards.back_to_menu())
            return
        context.user_data.pop("awaiting", None)
        context.user_data.pop("awaiting_chat_link", None)
        await _show_chats(context, query)
    elif action == "back":
        context.user_data.pop("awaiting", None)
        context.user_data.pop("awaiting_chat_link", None)
        db.clear_pending(user.id)
        await _edit_message(
            query,
            texts.main_menu(user.first_name, is_admin, is_owner),
            keyboards.main_menu(is_admin, is_owner),
        )


# ---------------------------------------------------------------------- #
#  Управление доступом
# ---------------------------------------------------------------------- #
async def _fetch_profile(context, user_id: int) -> tuple[Optional[str], Optional[str]]:
    """Пробует получить имя и юзернейм пользователя через Telegram."""
    try:
        chat = await context.bot.get_chat(user_id)
    except TelegramError:
        return None, None
    first_name, username = chat.first_name, chat.username
    if first_name is not None or username is not None:
        db.touch_user(user_id, first_name, username)
    return first_name, username


async def _handle_admin_action(query, context, user, action: str, parts: list[str]) -> None:
    if user.id != OWNER_ID:
        await query.answer(
            "Только владелец может управлять доступом", show_alert=True
        )
        return
    if action in ("add", "remove"):
        await query.answer()
        context.user_data.pop("awaiting_chat_link", None)
        context.user_data["awaiting"] = action
        await _edit_message(
            query, texts.await_admin_id(action), keyboards.cancel_keyboard()
        )
    elif action == "list":
        await query.answer()
        await _show_admins(context, query)
    elif action == "manage":
        await query.answer()
        context.user_data.pop("awaiting", None)
        await _edit_message(query, texts.manage_screen(), keyboards.manage_menu())
    elif action == "revoke" and len(parts) > 2 and parts[2].isdigit():
        await _revoke_admin(query, context, int(parts[2]))
    else:
        await query.answer()


async def _show_admins(context, query) -> None:
    admins = db.list_admins()
    for admin in admins:
        if not admin.get("first_name"):
            first_name, username = await _fetch_profile(context, admin["user_id"])
            admin["first_name"] = admin.get("first_name") or first_name
            admin["username"] = admin.get("username") or username

    owner = db.get_user(OWNER_ID)
    owner_name = owner["first_name"] if owner else None
    owner_username = owner["username"] if owner else None
    if not owner_name:
        fetched_name, fetched_username = await _fetch_profile(context, OWNER_ID)
        owner_name = owner_name or fetched_name
        owner_username = owner_username or fetched_username

    lines = [texts.admin_line(OWNER_ID, owner_name, owner_username, True)]
    for admin in admins:
        if admin["user_id"] == OWNER_ID:
            continue
        lines.append(
            texts.admin_line(
                admin["user_id"],
                admin.get("first_name"),
                admin.get("username"),
                False,
            )
        )

    await _edit_message(
        query, texts.admins_screen(lines), keyboards.admins_menu(admins)
    )


async def _revoke_admin(query, context, target_id: int) -> None:
    if target_id == OWNER_ID:
        await query.answer("Владельца трогать нельзя", show_alert=True)
        return

    target = db.get_user(target_id)
    if not target or target["role"] != "admin":
        await query.answer("У пользователя нет доступа", show_alert=True)
        return

    db.set_role(target_id, "user")
    await query.answer()
    try:
        await context.bot.send_message(
            target_id, texts.admin_revoked_notice(), parse_mode="HTML"
        )
    except TelegramError:
        pass
    await _show_admins(context, query)


# ---------------------------------------------------------------------- #
#  Каналы и группы
# ---------------------------------------------------------------------- #
async def _show_chats(context, query) -> None:
    targets = db.list_targets()
    lines: list[str] = []
    for target in targets:
        link = await _build_link(context, target["code"])
        lines.append(
            texts.chat_line(target.get("title"), target["chat_id"], link)
        )
    await _edit_message(
        query, texts.chats_screen(lines), keyboards.chats_menu(targets)
    )


async def _unlink_chat(query, context, chat_id: int) -> None:
    target = db.get_target_by_chat(chat_id)
    if target is None:
        await query.answer("Чат уже отвязан", show_alert=True)
        return
    db.delete_target(chat_id)
    await query.answer("Чат отвязан")
    await _show_chats(context, query)


async def _handle_chat_action(
    query, context, user, action: str, parts: list[str]
) -> None:
    if action == "add":
        await query.answer()
        db.clear_pending(user.id)
        context.user_data.pop("awaiting", None)
        context.user_data["awaiting_chat_link"] = True
        username = await _bot_username(context)
        await _edit_message(
            query, texts.chat_add_prompt(username), keyboards.cancel_keyboard()
        )
    elif action == "unlink" and len(parts) > 2 and parts[2].lstrip("-").isdigit():
        await _unlink_chat(query, context, int(parts[2]))
    else:
        await query.answer()


async def _handle_chat_link_input(context, message: Message, user) -> None:
    """Привязка чата по пересланному сообщению, ID или @username."""
    chat_id: Optional[int] = None
    title: Optional[str] = None

    origin = getattr(message, "forward_origin", None)
    if origin is not None:
        # Пересылка из канала/группы (MessageOriginChannel / MessageOriginChat)
        chat = getattr(origin, "chat", None) or getattr(origin, "sender_chat", None)
        if chat is None:
            await _reply(
                message, texts.chat_not_recognized(), keyboards.cancel_keyboard()
            )
            return
        chat_id = chat.id
        title = getattr(chat, "title", None)
    else:
        raw = (message.text or "").strip()
        if not raw:
            await _reply(
                message, texts.chat_not_recognized(), keyboards.cancel_keyboard()
            )
            return
        if raw.lstrip("-").isdigit():
            chat_id = int(raw)
        elif raw.startswith("@"):
            try:
                chat = await context.bot.get_chat(raw)
            except TelegramError:
                await _reply(
                    message, texts.chat_unavailable(), keyboards.cancel_keyboard()
                )
                return
            chat_id = chat.id
            title = getattr(chat, "title", None)
        else:
            await _reply(
                message, texts.chat_not_recognized(), keyboards.cancel_keyboard()
            )
            return

    try:
        chat = await context.bot.get_chat(chat_id)
    except TelegramError:
        await _reply(
            message, texts.chat_unavailable(), keyboards.cancel_keyboard()
        )
        return

    if chat.type not in ("group", "supergroup", "channel"):
        await _reply(message, texts.chat_not_recognized(), keyboards.cancel_keyboard())
        return
    title = title or getattr(chat, "title", None) or f"Чат {chat_id}"
    code = db.create_target_code(chat_id, title, user.id)
    link = await _build_link(context, code)
    context.user_data.pop("awaiting_chat_link", None)
    await _reply(
        message,
        texts.chat_linked(title, chat_id, link),
        keyboards.main_menu(True, user.id == OWNER_ID),
    )


# ---------------------------------------------------------------------- #
#  Входящие сообщения
# ---------------------------------------------------------------------- #
async def _handle_admin_input(context, message: Message, user, mode: str) -> None:
    target_id = await _resolve_user(context, (message.text or "").strip())
    if target_id is None:
        await _reply(message, texts.invalid_id(), keyboards.cancel_keyboard())
        return

    if target_id == OWNER_ID:
        await _reply(message, texts.owner_protected(), keyboards.cancel_keyboard())
        return

    profile = db.get_user(target_id)
    first_name = profile["first_name"] if profile else None
    username = profile["username"] if profile else None
    if not first_name and not username:
        first_name, username = await _fetch_profile(context, target_id)

    label = texts.user_label(first_name, username, target_id)

    if mode == "add":
        if db.is_admin(target_id):
            await _reply(message, texts.already_admin(label), keyboards.manage_menu())
        else:
            db.set_role(target_id, "admin")
            await _reply(message, texts.admin_added(label), keyboards.manage_menu())
            try:
                await context.bot.send_message(
                    target_id, texts.admin_granted_notice(), parse_mode="HTML"
                )
            except TelegramError:
                pass
    else:
        if not db.is_admin(target_id):
            await _reply(message, texts.not_admin(label), keyboards.manage_menu())
        else:
            db.set_role(target_id, "user")
            await _reply(message, texts.admin_removed(label), keyboards.manage_menu())
            try:
                await context.bot.send_message(
                    target_id, texts.admin_revoked_notice(), parse_mode="HTML"
                )
            except TelegramError:
                pass

    context.user_data.pop("awaiting", None)


async def _deliver_reply(bot, message: Message, item: dict, kind: str) -> None:
    destination = dict(
        chat_id=item["sender_id"],
        reply_parameters=ReplyParameters(
            message_id=item["original_id"], allow_sending_without_reply=True
        ),
    )
    content = message.text if kind == "text" else message.caption
    limit = 4096 if kind == "text" else CAPTION_LIMIT
    separate = kind in ("sticker", "video_note") or len(content or "") > limit - CAPTION_RESERVE
    if separate or kind == "text":
        await bot.send_message(
            **destination, text=texts.formatted_reply(None if separate else content),
            parse_mode="HTML", link_preview_options=NO_PREVIEW,
        )
        if not separate:
            return
    options = {} if separate else dict(caption=texts.formatted_reply(content), parse_mode="HTML")
    await bot.copy_message(
        **destination, from_chat_id=message.chat.id, message_id=message.message_id, **options
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    user = update.effective_user
    if message is None or user is None:
        return

    db.touch_user(user.id, user.first_name, user.username)

    if context.user_data.get("awaiting_chat_link"):
        if not db.is_admin(user.id):
            context.user_data.pop("awaiting_chat_link", None)
            await _reply(message, texts.no_access(), keyboards.back_to_menu())
            return
        await _handle_chat_link_input(context, message, user)
        return

    awaiting = context.user_data.get("awaiting")
    if awaiting and user.id == OWNER_ID:
        await _handle_admin_input(context, message, user, awaiting)
        return

    item = context.user_data.get("reply_to")
    if item:
        kind = _message_kind(message)
        if not kind:
            await _reply(message, texts.unsupported(), keyboards.cancel_keyboard())
            return
        context.user_data.pop("reply_to")
        if db.blocked(item["code"], item["sender_id"]):
            await _reply(message, "🚫 Этот отправитель заблокирован.")
            return
        try:
            await _deliver_reply(context.bot, message, item, kind)
        except TelegramError:
            await _reply(message, texts.delivery_failed(), keyboards.back_to_menu())
            return
        await _reply(message, "✅ Ответ отправлен!", keyboards.back_to_menu())
        return

    pending = db.get_pending(user.id)
    if pending is None:
        is_admin = db.is_admin(user.id)
        is_owner = user.id == OWNER_ID
        await _reply(
            message, texts.no_target(), keyboards.main_menu(is_admin, is_owner)
        )
        return

    kind = _message_kind(message)
    if kind is None:
        await _reply(message, texts.unsupported())
        return

    target_id = pending["id"]
    chat_mode = pending["kind"] == "chat"
    target = db.get_target_by_chat(target_id) if chat_mode else db.get_user(target_id)
    code = target and target["code" if chat_mode else "link_code"]
    if not code or db.blocked(code, user.id):
        db.clear_pending(user.id)
        await _reply(message, texts.BLOCKED if code else texts.expired_link(), keyboards.back_to_menu())
        return
    try:
        delivered = await _deliver_anonymous(
            context.bot, message, target_id, kind, chat_mode=chat_mode
        )
        db.save_delivery(target_id, delivered.message_id, code, user.id, message.message_id)
        if chat_mode:
            await _send_sender_card_to_chat(
                context.bot, message, target_id, delivered
            )
        elif db.is_admin(target_id):
            await _send_admin_card(context.bot, message, target_id, delivered)
    except TelegramError as exc:
        logger.warning("Ошибка доставки %s -> %s: %s", user.id, target_id, exc)
        await _reply(message, texts.delivery_failed(), keyboards.after_send_menu())
        return
    except Exception:
        logger.exception(
            "Непредвиденная ошибка доставки %s -> %s", user.id, target_id
        )
        await _reply(message, texts.delivery_failed(), keyboards.after_send_menu())
        return

    db.log_message(user.id, target_id, kind)
    await _reply(message, texts.sent_ok(), keyboards.after_send_menu())


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error(
        "Ошибка при обработке обновления: %s",
        context.error,
        exc_info=context.error,
    )

