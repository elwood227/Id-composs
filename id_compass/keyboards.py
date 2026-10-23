from aiogram.types import (
    KeyboardButton,
    KeyboardButtonRequestChat,
    KeyboardButtonRequestUsers,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
)


def main_menu(is_admin: bool = False) -> ReplyKeyboardMarkup:
    """Native Telegram pickers provide searchable, filtered lists."""
    keyboard = [
        [
            KeyboardButton(
                text="👤 Пользователи",
                request_users=KeyboardButtonRequestUsers(
                    request_id=101, user_is_bot=False, max_quantity=1,
                    request_name=True, request_username=True,
                ),
            ),
            KeyboardButton(
                text="🤖 Боты",
                request_users=KeyboardButtonRequestUsers(
                    request_id=102, user_is_bot=True, max_quantity=1,
                    request_name=True, request_username=True,
                ),
            ),
        ],
        [
            KeyboardButton(
                text="⭐ Premium",
                request_users=KeyboardButtonRequestUsers(
                    request_id=103, user_is_bot=False, user_is_premium=True, max_quantity=1,
                    request_name=True, request_username=True,
                ),
            ),
            KeyboardButton(
                text="👥 Группы",
                request_chat=KeyboardButtonRequestChat(
                    request_id=201, chat_is_channel=False, request_title=True, request_username=True
                ),
            ),
        ],
        [
            KeyboardButton(
                text="🏠 Мои группы",
                request_chat=KeyboardButtonRequestChat(
                    request_id=202, chat_is_channel=False, chat_is_created=True,
                    request_title=True, request_username=True,
                ),
            ),
            KeyboardButton(
                text="🗂 Форумы",
                request_chat=KeyboardButtonRequestChat(
                    request_id=203, chat_is_channel=False, chat_is_forum=True,
                    request_title=True, request_username=True,
                ),
            ),
        ],
        [
            KeyboardButton(
                text="📢 Каналы",
                request_chat=KeyboardButtonRequestChat(
                    request_id=204, chat_is_channel=True, request_title=True, request_username=True
                ),
            ),
            KeyboardButton(
                text="📣 Мои каналы",
                request_chat=KeyboardButtonRequestChat(
                    request_id=205, chat_is_channel=True, chat_is_created=True,
                    request_title=True, request_username=True,
                ),
            ),
        ],
        [
            KeyboardButton(
                text="🗂 Мои форумы",
                request_chat=KeyboardButtonRequestChat(
                    request_id=206, chat_is_channel=False, chat_is_forum=True,
                    chat_is_created=True, request_title=True, request_username=True,
                ),
            ),
            KeyboardButton(text="🆔 Мой ID"),
        ],
    ]
    if is_admin:
        keyboard.append([KeyboardButton(text="🛡 Админка")])
    return ReplyKeyboardMarkup(
        keyboard=keyboard,
        resize_keyboard=True,
        input_field_placeholder="Выберите список для поиска",
    )


def admin_panel() -> InlineKeyboardMarkup:
    return admin_menu(False)


def consent_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Понятно, продолжить", callback_data="consent:accept")]])


def admin_menu(subscriptions_on: bool = False) -> InlineKeyboardMarkup:
    gate = "⏸ Отключить обязательную подписку" if subscriptions_on else "▶️ Включить обязательную подписку"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👥 Пользователи", callback_data="adm:users:0"), InlineKeyboardButton(text="📢 Каналы", callback_data="adm:channels")],
        [InlineKeyboardButton(text=gate, callback_data="adm:toggle_gate")],
        [InlineKeyboardButton(text="✉️ Создать рассылку", callback_data="adm:broadcast")],
        [InlineKeyboardButton(text="📊 Статус бота", callback_data="adm:status"), InlineKeyboardButton(text="📋 Команды", callback_data="adm:commands")],
    ])


def channels_menu(channels) -> InlineKeyboardMarkup:
    rows = []
    for channel in channels:
        state = "✅" if channel.enabled else "⏸"
        rows.append([
            InlineKeyboardButton(text=f"{state} {channel.title[:28]}", callback_data=f"adm:channel_toggle:{channel.id}"),
            InlineKeyboardButton(text="✏️", callback_data=f"adm:channel_edit:{channel.id}"),
            InlineKeyboardButton(text="🗑", callback_data=f"adm:channel_delete:{channel.id}"),
        ])
    rows.extend([[InlineKeyboardButton(text="➕ Добавить канал", callback_data="adm:channel_add")],
                 [InlineKeyboardButton(text="↩️ В админ-панель", callback_data="adm:home")]])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def users_menu(users, offset: int, total: int) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=f"{(u.first_name or 'Пользователь')[:24]} · @{u.username or 'нет username'}", callback_data=f"adm:user:{u.telegram_id}")] for u in users]
    nav = []
    if offset > 0:
        nav.append(InlineKeyboardButton(text="⬅️", callback_data=f"adm:users:{max(0, offset - 10)}"))
    if offset + 10 < total:
        nav.append(InlineKeyboardButton(text="➡️", callback_data=f"adm:users:{offset + 10}"))
    if nav: rows.append(nav)
    rows.append([InlineKeyboardButton(text="↩️ В админ-панель", callback_data="adm:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def user_detail_menu(user) -> InlineKeyboardMarkup:
    label = "🔓 Разблокировать" if user.is_blocked else "🚫 Заблокировать"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=label, callback_data=f"adm:user_toggle:{user.telegram_id}")],
        [InlineKeyboardButton(text="📝 Изменить заметку", callback_data=f"adm:user_note:{user.telegram_id}")],
        [InlineKeyboardButton(text="↩️ К списку", callback_data="adm:users:0")],
    ])


def broadcast_confirm_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Отправить всем", callback_data="adm:broadcast_send")],
        [InlineKeyboardButton(text="❌ Отменить", callback_data="adm:broadcast_cancel")],
    ])
