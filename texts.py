"""Все тексты сообщений бота (HTML-разметка Telegram)."""
from __future__ import annotations

import html
from typing import Optional

DIVIDER = "───────────────"
BLOCKED = "🚫 Ты больше не можешь отправлять сообщения по этой ссылке."
REPLY_PROMPT = "✍️ Ответ на анонку\n\nПришли текст или медиа одним сообщением. Бот доставит ответ автору в личку."
REPLY_TITLE = "💬 Ответ на твою анонку"


def formatted_reply(content: Optional[str]) -> str:
    header = f"<b>{REPLY_TITLE}</b>"
    return f"{header}\n\n<blockquote>{esc(content)}</blockquote>" if content else header


def blocks_screen(rows: list[dict], page: int, is_admin: bool) -> str:
    lines = ["<b>🚫 Заблокированные</b>"]
    if not rows:
        return lines[0] + "\n\nСписок пуст."
    previous = None
    for row in rows:
        chat_id = row['chat_id']
        if chat_id != previous or len(lines) == 1:
            title = (row['title'] or f'Чат {chat_id}') if chat_id else 'Моя ссылка'
            lines.append(f"\n<b>{esc(title[:100])}</b>")
            previous = chat_id
        if is_admin:
            label = user_label(row['first_name'], row['username'], row['sender_id'])
        else:
            label = f"Аноним · последняя анонка №{row['last_message']}"
        lines.append(f"• {label}")
    lines.append(f"\nСтраница {page + 1}")
    lines.append("Разблокировать: <code>/unblock ID</code> или <code>/unblock @username</code>")
    return "\n".join(lines)

# Заголовки для типов анонимных сообщений (в стиле «У тебя новое ...»)
KIND_LABELS = {
    "text": "У тебя новое анонимное сообщение!",
    "photo": "У тебя новое анонимное фото!",
    "video": "У тебя новое анонимное видео!",
    "animation": "У тебя новая анонимная GIF!",
    "audio": "У тебя новое анонимное аудио!",
    "document": "У тебя новый анонимный документ!",
    "voice": "У тебя новое анонимное голосовое!",
    "video_note": "У тебя новый анонимный кружок!",
    "sticker": "У тебя новый анонимный стикер!",
}

# Заголовки для публикаций в привязанный чат (канал/группа)
CHAT_KIND_LABELS = {
    "text": "Новое анонимное сообщение!",
    "photo": "Новое анонимное фото!",
    "video": "Новое анонимное видео!",
    "animation": "Новая анонимная GIF!",
    "audio": "Новое анонимное аудио!",
    "document": "Новый анонимный документ!",
    "voice": "Новое анонимное голосовое!",
    "video_note": "Новый анонимный кружок!",
    "sticker": "Новый анонимный стикер!",
}

SUPPORTED_TYPES_LINE = (
    "📝 текст · 🖼 фото · 🎬 видео · 🎞 GIF · 🎧 аудио\n"
    "🎤 голосовое · ⭕️ кружок · 😀 стикер · 📎 документ"
)


def esc(value: object) -> str:
    """Экранирует пользовательский текст для HTML-разметки Telegram."""
    return html.escape(str(value), quote=False)


# ---------------------------------------------------------------------- #
#  Главное меню и разделы
# ---------------------------------------------------------------------- #
def main_menu(first_name: Optional[str], is_admin: bool, is_owner: bool = False) -> str:
    name = esc(first_name) if first_name else "друг"
    text = (
        f"<b>👋 Привет, {name}!</b>\n\n"
        "Это бот <b>анонимных сообщений</b>.\n"
        "Получай сообщения по личной ссылке и отправляй их другим — "
        "без имён и юзернеймов.\n\n"
        "<blockquote>🔗 «Моя ссылка» — получить ссылку для приёма сообщений\n"
        "ℹ️ «Помощь» — как всё устроено</blockquote>"
    )
    if is_owner:
        text += (
            "\n\n👑 Ты <b>владелец бота</b>: видишь авторов сообщений и "
            "управляешь доступом администраторов."
        )
    elif is_admin:
        text += (
            "\n\n👑 У тебя есть <b>доступ администратора</b>: ты видишь авторов "
            "сообщений, но управлять доступом может только владелец."
        )
    return text


def link_screen(link: str) -> str:
    return (
        "<b>🔗 Твоя личная ссылка</b>\n\n"
        f"<code>{esc(link)}</code>\n\n"
        "<blockquote>Отправь ссылку друзьям или опубликуй в профиле — любой, "
        "кто перейдёт по ней, сможет написать тебе анонимно.</blockquote>\n\n"
        "💬 Сообщения приходят только тебе, имя отправителя скрыто."
    )


def own_link_notice(link: str) -> str:
    return (
        "🙂 <b>Это твоя собственная ссылка</b>\n\n"
        f"<code>{esc(link)}</code>\n\n"
        "<blockquote>Отправь её друзьям — анонимные сообщения будут "
        "приходить тебе.</blockquote>"
    )


def invalid_link() -> str:
    return (
        "⚠️ <b>Ссылка недействительна или устарела</b>\n\n"
        "<blockquote>Попроси у получателя новую ссылку или открой меню "
        "и создай свою.</blockquote>"
    )


def help_screen(is_admin: bool, is_owner: bool = False) -> str:
    text = (
        "<b>ℹ️ Как это работает</b>\n\n"
        "<blockquote>1. Нажми «🔗 Моя ссылка» — бот выдаст личную ссылку.\n"
        "2. Отправь ссылку друзьям или опубликуй её.\n"
        "3. Каждое сообщение по ссылке придёт тебе анонимно.</blockquote>\n\n"
        "<b>Что можно отправить:</b>\n"
        f"{SUPPORTED_TYPES_LINE}"
    )
    if is_owner:
        text += (
            "\n\n<b>👑 Владелец бота</b>\n"
            "<blockquote>Ты видишь авторов сообщений и управляешь доступом "
            "администраторов в разделе «Управление доступом».</blockquote>"
        )
    elif is_admin:
        text += (
            "\n\n<b>👑 Доступ администратора</b>\n"
            "<blockquote>Ты видишь авторов сообщений. Выдавать и забирать "
            "доступ может только владелец бота.</blockquote>"
        )
    return text


def stats_screen(stats: dict[str, int]) -> str:
    return (
        "<b>📊 Статистика</b>\n"
        f"{DIVIDER}\n"
        f"👥 Пользователей: <b>{stats['users']}</b>\n"
        f"👑 Администраторов: <b>{stats['admins']}</b>\n"
        f"📨 Сообщений всего: <b>{stats['messages']}</b>\n"
        f"📅 Сообщений сегодня: <b>{stats['messages_today']}</b>\n"
        f"🔗 Открытых диалогов: <b>{stats['pending']}</b>\n"
        f"{DIVIDER}\n"
        "<blockquote>«Открытые диалоги» — сколько людей прямо сейчас могут "
        "отправить анонимное сообщение по чужой ссылке.</blockquote>"
    )


def no_access() -> str:
    return (
        "🚫 <b>Недостаточно прав</b>\n\n"
        "<blockquote>Этот раздел доступен только администраторам.</blockquote>"
    )


def owner_only() -> str:
    return (
        "🔒 <b>Только для владельца</b>\n\n"
        "<blockquote>Выдавать доступ, забирать его и смотреть список "
        "администраторов может только владелец бота.</blockquote>"
    )


# ---------------------------------------------------------------------- #
#  Отправка анонимных сообщений
# ---------------------------------------------------------------------- #
def sender_prompt() -> str:
    return (
        "<b>✨ Анонимное сообщение</b>\n\n"
        "<blockquote>Ты пишешь человеку, который опубликовал эту ссылку. "
        "Он увидит сообщение, но не узнает, кто ты.</blockquote>\n\n"
        "<b>Можно отправить:</b>\n"
        f"{SUPPORTED_TYPES_LINE}\n\n"
        "👇 Напиши сообщение следующим сообщением."
    )


def send_more_prompt() -> str:
    return (
        "✍️ <b>Напиши следующее сообщение</b>\n\n"
        "<blockquote>Оно уйдёт тому же получателю — анонимно.</blockquote>"
    )


def sending_cancelled() -> str:
    return (
        "❌ <b>Отправка отменена</b>\n\n"
        "<blockquote>Выбери действие в меню ниже.</blockquote>"
    )


def sent_ok() -> str:
    return (
        "✅ <b>Отправлено анонимно!</b>\n\n"
        "<blockquote>Получатель не узнает, кто ты. Можно отправить ещё одно "
        "сообщение или вернуться в меню.</blockquote>"
    )


def no_target() -> str:
    return (
        "⚠️ <b>Нет активной ссылки</b>\n\n"
        "<blockquote>Чтобы отправить анонимное сообщение, перейди по чужой "
        "ссылке.</blockquote>"
    )


def expired_link() -> str:
    return (
        "⚠️ <b>Ссылка устарела</b>\n\n"
        "<blockquote>Открой ссылку получателя заново, чтобы продолжить "
        "переписку.</blockquote>"
    )


def unsupported() -> str:
    return (
        "🤷 <b>Этот тип сообщения не поддерживается</b>\n\n"
        f"<blockquote>Поддерживаются:\n{SUPPORTED_TYPES_LINE}</blockquote>"
    )


def delivery_failed() -> str:
    return (
        "❌ <b>Не удалось доставить сообщение</b>\n\n"
        "<blockquote>Похоже, получатель заблокировал бота или удалил "
        "аккаунт.</blockquote>"
    )


def sender_card_for_chat(
    first_name: Optional[str],
    username: Optional[str],
    user_id: int,
) -> str:
    """Карточка отправителя для публикации в привязанный чат."""
    name = esc(first_name) if first_name else "<i>скрыто</i>"
    uname = f"@{esc(username)}" if username else "<i>нет</i>"
    return (
        "<b>🕵️ Данные отправителя</b>\n"
        f"{DIVIDER}\n"
        f"👤 <b>Имя:</b> {name}\n"
        f"🔗 <b>Юзернейм:</b> {uname}\n"
        f"🆔 <b>ID:</b> <code>{user_id}</code>"
    )


def anonymous_message(label: str, content: Optional[str]) -> str:
    """Оформляет анонимное сообщение как на фото: заголовок + цитата."""
    header = esc(label)
    if content:
        return f"{header}\n<blockquote>{esc(content)}</blockquote>"
    return header


def sender_card(
    first_name: Optional[str],
    username: Optional[str],
    user_id: int,
    source: Optional[str] = None,
) -> str:
    """Карточка отправителя для администраторов."""
    name = esc(first_name) if first_name else "<i>скрыто</i>"
    uname = f"@{esc(username)}" if username else "<i>нет</i>"
    source_line = f"📢 <b>Чат:</b> {esc(source)}\n" if source else ""
    return (
        "<b>🕵️ Данные отправителя</b>\n"
        f"{DIVIDER}\n"
        + source_line
        + f"👤 <b>Имя:</b> {name}\n"
        f"🔗 <b>Юзернейм:</b> {uname}\n"
        f"🆔 <b>ID:</b> <code>{user_id}</code>\n"
        f"{DIVIDER}\n"
        "<blockquote>Ты видишь эти данные, потому что у тебя есть доступ "
        "администратора.</blockquote>"
    )


# ---------------------------------------------------------------------- #
#  Управление доступом
# ---------------------------------------------------------------------- #
def manage_screen() -> str:
    return (
        "<b>👑 Управление доступом</b>\n\n"
        "<blockquote>Администраторы видят, кто пишет анонимные сообщения. "
        "Выдавать и забирать доступ может только владелец бота.</blockquote>\n\n"
        "Выбери действие 👇"
    )


def user_label(
    first_name: Optional[str],
    username: Optional[str],
    user_id: int,
) -> str:
    """Короткая подпись пользователя: Имя @username id."""
    parts: list[str] = []
    if first_name:
        parts.append(f"<b>{esc(first_name)}</b>")
    if username:
        parts.append(f"@{esc(username)}")
    parts.append(f"<code>{user_id}</code>")
    return " ".join(parts)


def admin_line(
    user_id: int,
    first_name: Optional[str],
    username: Optional[str],
    is_owner: bool,
) -> str:
    parts: list[str] = []
    if first_name:
        parts.append(f"<b>{esc(first_name)}</b>")
    if username:
        parts.append(f"@{esc(username)}")
    parts.append(f"<code>{user_id}</code>")
    if is_owner:
        parts.append("👑 <i>владелец</i>")
    return "• " + " ".join(parts)


def admins_screen(lines: list[str]) -> str:
    body = "\n".join(lines) if lines else "<i>Список пуст.</i>"
    return (
        "<b>👑 Администраторы</b>\n"
        f"{DIVIDER}\n"
        f"{body}\n"
        f"{DIVIDER}\n"
        "<blockquote>Администраторы видят авторов анонимных сообщений. "
        "Снять доступ у владельца нельзя.</blockquote>"
    )


_AWAIT_TITLES = {
    "add": "Кому выдать доступ?",
    "remove": "У кого забрать доступ?",
}


def await_admin_id(mode: str) -> str:
    title = _AWAIT_TITLES.get(mode, "Кому изменить доступ?")
    return (
        f"🆔 <b>{title}</b>\n\n"
        "Отправь ID или @username пользователя.\n\n"
        "Пример: <code>123456789</code> или <code>@username</code>."
    )


def invalid_id() -> str:
    return (
        "⚠️ Не удалось определить пользователя. Отправь числовой ID или @username. "
        "Для поиска по имени пользователь должен сначала написать боту /start."
    )


def owner_protected() -> str:
    return (
        "🛡 <b>Владелец неприкосновенен</b>\n\n"
        "<blockquote>С владельца бота нельзя снять доступ, и повторно выдать "
        "его тоже нельзя.</blockquote>"
    )


def admin_added(label: str) -> str:
    return (
        f"✅ {label} теперь <b>администратор</b>.\n\n"
        "<blockquote>Он получит уведомление и сможет видеть авторов "
        "сообщений и управлять привязанными чатами.</blockquote>"
    )


def admin_removed(label: str) -> str:
    return f"✅ С пользователя {label} снят <b>доступ администратора</b>."


def already_admin(label: str) -> str:
    return f"ℹ️ {label} уже администратор."


def not_admin(label: str) -> str:
    return f"ℹ️ У пользователя {label} нет доступа администратора."


def admin_granted_notice() -> str:
    return (
        "👑 <b>Тебе выдан доступ администратора</b>\n\n"
        "<blockquote>Теперь ты видишь авторов анонимных сообщений. "
        "Привязывать и отвязывать чаты можно в меню → "
        "«📢 Каналы и группы».</blockquote>"
    )


def admin_revoked_notice() -> str:
    return (
        "🔒 <b>Доступ администратора снят</b>\n\n"
        "<blockquote>Анонимные сообщения снова приходят без данных "
        "об отправителе.</blockquote>"
    )


# ---------------------------------------------------------------------- #
#  Каналы и группы (ссылки для чатов)
# ---------------------------------------------------------------------- #
def chats_screen(lines: list[str]) -> str:
    body = "\n".join(lines) if lines else "<i>Пока ни один чат не привязан.</i>"
    return (
        "<b>📢 Каналы и группы</b>\n"
        f"{DIVIDER}\n"
        f"{body}\n"
        f"{DIVIDER}\n"
        "<blockquote>Сообщения по ссылке для чата бот публикует в привязанный "
        "чат вместе с данными автора. В личку администраторам они не "
        "дублируются.</blockquote>"
    )


def chat_line(title: Optional[str], chat_id: int, link: str) -> str:
    name = esc(title) if title else f"Чат {chat_id}"
    return (
        f"• <b>{name}</b> · <code>{chat_id}</code>\n"
        f"  🔗 <code>{esc(link)}</code>"
    )


def chat_add_prompt(bot_username: Optional[str]) -> str:
    uname = esc(bot_username) if bot_username else "bot"
    return (
        "<b>➕ Привязка группы или канала</b>\n\n"
        "Выбери любой способ:\n\n"
        "<blockquote>1. <b>Команда в чате</b> — добавь бота в группу или "
        f"сделай его администратором канала и отправь там "
        f"<code>/bind@{uname}</code>.\n"
        "2. <b>Пересылка</b> — перешли сюда любое сообщение из канала "
        "(для каналов).\n"
        "3. <b>ID или @username</b> — отправь ID чата "
        "(например <code>-1001234567890</code>) или его публичный "
        "<code>@username</code>.</blockquote>\n\n"
        "⚠️ Без прав на публикацию в чате бот не сможет присылать туда "
        "сообщения."
    )


def chat_linked(title: Optional[str], chat_id: int, link: str) -> str:
    name = esc(title) if title else f"Чат {chat_id}"
    return (
        f"✅ Чат <b>{name}</b> привязан!\n\n"
        f"🔗 Ссылка для анонимных сообщений:\n<code>{esc(link)}</code>\n\n"
        "<blockquote>Отправь ссылку тем, кто хочет задать анонимный вопрос — "
        "всё, что по ней напишут, бот опубликует в этот чат.</blockquote>"
    )


def chat_not_recognized() -> str:
    return (
        "⚠️ <b>Не получилось определить чат</b>\n\n"
        "<blockquote>Перешли сообщение именно из канала, либо отправь ID вида "
        "<code>-1001234567890</code> или <code>@username</code>.</blockquote>"
    )


def chat_unavailable() -> str:
    return (
        "⚠️ <b>Нет доступа к чату</b>\n\n"
        "<blockquote>Добавь бота в эту группу или сделай его администратором "
        "канала, а потом попробуй снова.</blockquote>"
    )


def chat_bind_private_only() -> str:
    return (
        "ℹ️ <b>Команда для чата</b>\n\n"
        "<blockquote>Отправь <code>/bind</code> в самой группе или канале, "
        "куда бот должен присылать анонимные сообщения.</blockquote>"
    )
