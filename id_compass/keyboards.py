from aiogram.types import (
    KeyboardButton,
    KeyboardButtonRequestChat,
    KeyboardButtonRequestUsers,
    ReplyKeyboardMarkup,
)


def main_menu() -> ReplyKeyboardMarkup:
    """Native Telegram pickers provide searchable, filtered lists."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(
                    text="👤 Пользователи",
                    request_users=KeyboardButtonRequestUsers(
                        request_id=101, max_quantity=10, request_name=True, request_username=True
                    ),
                ),
                KeyboardButton(
                    text="🤖 Боты",
                    request_users=KeyboardButtonRequestUsers(
                        request_id=102, user_is_bot=True, max_quantity=10,
                        request_name=True, request_username=True,
                    ),
                ),
            ],
            [
                KeyboardButton(
                    text="⭐ Premium",
                    request_users=KeyboardButtonRequestUsers(
                        request_id=103, user_is_premium=True, max_quantity=10,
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
            [KeyboardButton(text="ℹ️ Помощь")],
        ],
        resize_keyboard=True,
        input_field_placeholder="Выберите список для поиска",
    )
