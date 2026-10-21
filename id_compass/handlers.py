import json
import logging
import re
from html import escape

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandStart
from aiogram.types import BotCommand, Message, User as TgUser

from .keyboards import main_menu

router = Router()
log = logging.getLogger(__name__)
PUBLIC_USERNAME = re.compile(r"^@?[A-Za-z0-9_]{5,32}$")
USER_FILTERS = {
    101: "Пользователь",
    102: "Бот",
    103: "Пользователь из списка Premium",
}
CHAT_FILTERS = {
    201: "Группа",
    202: "Ваша группа",
    203: "Форум",
    204: "Канал",
    205: "Ваш канал",
    206: "Ваш форум",
}


async def set_bot_commands(bot: Bot) -> None:
    await bot.set_my_commands([
        BotCommand(command="start", description="Начать работу"),
        BotCommand(command="myid", description="Показать ваш Telegram ID"),
        BotCommand(command="chatid", description="Показать ID чата"),
        BotCommand(command="resolve", description="Найти публичный канал или группу"),
        BotCommand(command="inspect", description="Узнать ID автора сообщения"),
        BotCommand(command="botinfo", description="Показать информацию о боте"),
        BotCommand(command="json", description="Показать данные сообщения в JSON"),
        BotCommand(command="help", description="Список команд и подсказки"),
    ])


def safe(value: str | None) -> str:
    return escape(value or "—")


@router.message(CommandStart())
async def start(message: Message) -> None:
    await message.answer(
        "Привет! Я Id Compass. Выберите список — Telegram откроет поиск с подходящим фильтром. "
        "После выбора я покажу доступный ID.\n\nКоманды и ограничения: /help",
        reply_markup=main_menu() if message.chat.type == ChatType.PRIVATE else None,
    )


@router.message(Command("myid"))
@router.message(F.text == "🆔 Мой ID")
async def my_id(message: Message) -> None:
    if message.from_user:
        await message.answer(f"Ваш Telegram ID: <code>{message.from_user.id}</code>")
    else:
        await message.answer("Не удалось определить отправителя этого сообщения.")


@router.message(Command("chatid"))
async def chat_id(message: Message) -> None:
    chat = message.chat
    await message.answer(
        f"ID чата: <code>{chat.id}</code>\n"
        f"Тип: <code>{chat.type}</code>\n"
        f"Название: {safe(chat.title)}"
    )


@router.message(Command("botinfo"))
async def bot_info(message: Message, bot: Bot) -> None:
    me = await bot.get_me()
    username = f"@{safe(me.username)}" if me.username else "—"
    await message.answer(
        "Информация об Id Compass:\n"
        f"ID: <code>{me.id}</code>\n"
        f"Имя: {safe(me.full_name)}\n"
        f"Username: {username}"
    )


@router.message(Command("resolve"))
async def resolve_chat(message: Message, bot: Bot) -> None:
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2 or not PUBLIC_USERNAME.fullmatch(parts[1].strip()):
        await message.answer("Напишите username публичного канала или группы: <code>/resolve @username</code>")
        return

    target = parts[1].strip().lstrip("@")
    try:
        chat = await bot.get_chat(f"@{target}")
    except TelegramAPIError as exc:
        log.info("get_chat failed (%s)", type(exc).__name__)
        await message.answer(
            "Не получилось найти этот чат. Проверьте username. Telegram разрешает получать таким способом "
            "ID публичных каналов и групп; произвольные личные аккаунты бот искать не может."
        )
        return

    username = f"@{safe(chat.username)}" if chat.username else "—"
    await message.answer(
        "Найденный чат:\n"
        f"ID: <code>{chat.id}</code>\n"
        f"Тип: <code>{chat.type}</code>\n"
        f"Название: {safe(chat.title)}\n"
        f"Username: {username}"
    )


@router.message(Command("inspect"))
async def inspect_reply(message: Message, bot: Bot) -> None:
    reply = message.reply_to_message
    if reply is None:
        await message.answer("Ответьте командой /inspect на сообщение пользователя, чтобы узнать его ID.")
        return

    sender: TgUser | None = reply.from_user
    if sender is None and reply.forward_origin:
        sender = getattr(reply.forward_origin, "sender_user", None)
    if sender is None:
        await message.answer("Telegram скрыл автора или это сообщение канала. Узнать ID автора нельзя.")
        return

    status = "не проверен"
    if message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
        try:
            member = await bot.get_chat_member(message.chat.id, sender.id)
            status = member.status
        except TelegramAPIError:
            status = "нет доступа к статусу"

    username = f"@{safe(sender.username)}" if sender.username else "—"
    await message.answer(
        "Автор сообщения:\n"
        f"ID: <code>{sender.id}</code>\n"
        f"Имя: {safe(sender.full_name)}\n"
        f"Username: {username}\n"
        f"Статус в этом чате: <code>{status}</code>"
    )


@router.message(Command("json"))
async def json_data(message: Message) -> None:
    user, chat = message.from_user, message.chat
    payload = {
        "user": {
            "id": user.id,
            "username": user.username,
            "first_name": user.first_name,
            "language_code": user.language_code,
        } if user else None,
        "chat": {
            "id": chat.id,
            "type": chat.type,
            "title": chat.title,
            "username": chat.username,
        },
    }
    await message.answer(f"<pre>{escape(json.dumps(payload, ensure_ascii=False, indent=2))}</pre>")


@router.message(Command("help"))
@router.message(F.text == "ℹ️ Помощь")
async def help_message(message: Message) -> None:
    await message.answer(
        "<b>Id Compass — списки и команды</b>\n\n"
        "Кнопки открывают встроенный список Telegram. В нём можно искать и выбирать пользователей, "
        "ботов, Premium-пользователей, группы, каналы и форумы. Выбранные ID бот только показывает "
        "в ответ и нигде не сохраняет.\n\n"
        "/myid — ваш ID\n"
        "/chatid — ID текущего чата\n"
        "/resolve @username — ID публичного канала или группы\n"
        "/inspect — ответьте этой командой на сообщение, чтобы узнать ID автора\n"
        "/botinfo — ID и имя этого бота\n"
        "/json — данные отправителя и чата в JSON\n\n"
        "Списки выбора работают в личном чате. Telegram показывает только доступные вам элементы; "
        "бот не может просматривать весь аккаунт или искать произвольные аккаунты."
    )


@router.message(F.users_shared)
async def users_shared(message: Message) -> None:
    selection = message.users_shared
    if selection is None:
        return
    category = USER_FILTERS.get(selection.request_id, "Пользователь")
    lines = [f"<b>{category} · выбрано: {len(selection.users)}</b>"]
    for person in selection.users:
        name = " ".join(part for part in (person.first_name, person.last_name) if part) or "Имя не передано"
        username = f"@{escape(person.username)}" if person.username else "username не передан"
        lines.append(f"\n{name}\nID: <code>{person.user_id}</code>\n{username}")
    await message.answer("\n".join(lines))


@router.message(F.chat_shared)
async def chat_shared(message: Message) -> None:
    selection = message.chat_shared
    if selection is None:
        return
    category = CHAT_FILTERS.get(selection.request_id, "Чат")
    title = escape(selection.title or "Название не передано")
    username = f"@{escape(selection.username)}" if selection.username else "username отсутствует"
    await message.answer(
        f"<b>{category}</b>\n"
        f"Название: {title}\n"
        f"ID: <code>{selection.chat_id}</code>\n"
        f"{username}"
    )


@router.message(F.chat.type == ChatType.PRIVATE)
async def unknown_private_message(message: Message) -> None:
    await message.answer("Выберите категорию в меню или посмотрите команды: /help")
