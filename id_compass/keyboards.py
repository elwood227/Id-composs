from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🪪 Мой ID", callback_data="tool:myid"), InlineKeyboardButton(text="💬 ID чата", callback_data="tool:chatid")],
        [InlineKeyboardButton(text="🤖 Информация о боте", callback_data="tool:botinfo"), InlineKeyboardButton(text="🧰 Инструменты", callback_data="tool:help")],
        [InlineKeyboardButton(text="🔐 Данные и приватность", callback_data="tool:privacy")],
    ])


def consent_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Понятно, продолжить", callback_data="consent:accept")]])


def admin_menu(subscriptions_on: bool) -> InlineKeyboardMarkup:
    gate = "⏸ Отключить обязательную подписку" if subscriptions_on else "▶️ Включить обязательную подписку"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👥 Пользователи", callback_data="adm:users:0"), InlineKeyboardButton(text="📢 Каналы", callback_data="adm:channels")],
        [InlineKeyboardButton(text=gate, callback_data="adm:toggle_gate")],
        [InlineKeyboardButton(text="✉️ Создать рассылку", callback_data="adm:broadcast")],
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
    rows.extend([
        [InlineKeyboardButton(text="➕ Добавить канал", callback_data="adm:channel_add")],
        [InlineKeyboardButton(text="↩️ В админ-панель", callback_data="adm:home")],
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def users_menu(users, offset: int, total: int) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=f"{u.first_name[:24]} · @{u.username or 'нет username'}", callback_data=f"adm:user:{u.telegram_id}")] for u in users]
    nav = []
    if offset > 0:
        nav.append(InlineKeyboardButton(text="⬅️", callback_data=f"adm:users:{max(0, offset - 10)}"))
    if offset + 10 < total:
        nav.append(InlineKeyboardButton(text="➡️", callback_data=f"adm:users:{offset + 10}"))
    if nav:
        rows.append(nav)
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
