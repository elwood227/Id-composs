import asyncio
import json
import logging
import re
from html import escape
from urllib.parse import urlparse

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    BotCommand,
    BotCommandScopeChat,
    BotCommandScopeDefault,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    User as TgUser,
)
from sqlalchemy import select

from .config import is_admin, settings
from .db import (
    AppSetting,
    Consent,
    Session,
    User,
    accept_consent,
    count_users,
    create_broadcast,
    delete_user_data,
    finish_broadcast,
    get_broadcast_recipients,
    get_channels,
    get_user,
    get_user_page,
    has_consent,
    record_activity,
    remove_channel,
    required_subscriptions_enabled,
    set_required_subscriptions_enabled,
    set_user_blocked,
    set_user_note,
    toggle_channel,
    update_channel_details,
    upsert_channel,
)
from .keyboards import (
    admin_menu,
    broadcast_confirm_menu,
    channels_menu,
    consent_keyboard,
    main_menu,
    user_detail_menu,
    users_menu,
)
from .states import AdminFlow
from .subscriptions import check_memberships

router = Router()
log = logging.getLogger(__name__)
PUBLIC_USERNAME = re.compile(r"^@?[A-Za-z0-9_]{5,32}$")

CONSENT_TEXT = (
    "<b>Добро пожаловать в Id Compass</b> 🧭\n\n"
    "Бот помогает находить Telegram ID и получать доступные сведения о чатах. "
    "Для статистики он может сохранять ваш ID, имя, username, язык, время активности и тип действия. "
    "Текст сообщений, контакты и содержимое чатов бот не сохраняет. "
    "Согласие на сбор этой статистики добровольное. Подробности: /privacy."
)


async def set_bot_commands(bot: Bot) -> None:
    public_commands = [
        BotCommand(command="start", description="Открыть главное меню"),
        BotCommand(command="myid", description="Показать ваш Telegram ID"),
        BotCommand(command="chatid", description="Показать ID текущего чата"),
        BotCommand(command="resolve", description="Проверить публичный канал или группу"),
        BotCommand(command="inspect", description="Получить ID из ответа на сообщение"),
        BotCommand(command="botinfo", description="Информация о боте"),
        BotCommand(command="json", description="Показать данные в JSON"),
        BotCommand(command="privacy", description="Сбор и удаление данных"),
    ]
    admin_commands = [*public_commands, BotCommand(command="admin", description="Открыть панель")]
    await bot.set_my_commands(public_commands, scope=BotCommandScopeDefault())
    for value in settings.admin_ids.split(","):
        value = value.strip()
        if value.isdigit():
            await bot.set_my_commands(admin_commands, scope=BotCommandScopeChat(chat_id=int(value)))


async def track(message: Message, event: str) -> None:
    if message.from_user and await has_consent(message.from_user.id):
        await record_activity(message.from_user, message.chat, event)


def safe(value: str | None) -> str:
    return escape(value or "—")


def is_join_link(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme == "https" and parsed.netloc.lower() in {"t.me", "www.t.me", "telegram.me", "www.telegram.me"}


def parse_buttons(raw: str) -> list[dict[str, str]]:
    if raw.strip() in {"", "-"}:
        return []
    result = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        parts = [part.strip() for part in line.split("|", 1)]
        link = urlparse(parts[1]) if len(parts) == 2 else None
        if len(parts) != 2 or not parts[0] or link.scheme != "https" or not link.netloc:
            raise ValueError("Каждая кнопка должна быть отдельной строкой в формате: Текст | https://example.com")
        if len(parts[0]) > 64:
            raise ValueError("Текст кнопки должен быть не длиннее 64 символов.")
        result.append({"text": parts[0], "url": parts[1]})
    if len(result) > 8:
        raise ValueError("Можно добавить максимум 8 кнопок.")
    return result


def campaign_keyboard(buttons: list[dict[str, str]]) -> InlineKeyboardMarkup | None:
    if not buttons:
        return None
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=item["text"], url=item["url"])] for item in buttons
    ])


async def send_campaign(bot: Bot, chat_id: int, text: str, photo_id: str | None, markup) -> None:
    if photo_id:
        await send_with_retry(lambda: bot.send_photo(chat_id=chat_id, photo=photo_id))
        await asyncio.sleep(0.04)
    await send_with_retry(lambda: bot.send_message(chat_id=chat_id, text=text, reply_markup=markup))


async def send_with_retry(request):
    for attempt in range(3):
        try:
            return await request()
        except TelegramRetryAfter as exc:
            if attempt == 2:
                raise
            await asyncio.sleep(exc.retry_after + 0.2)


async def start_admin_broadcast(bot: Bot, admin_id: int, state: FSMContext, confirmation_message: Message) -> None:
    data = await state.get_data()
    text = data["broadcast_text"]
    photo_id = data.get("broadcast_photo")
    buttons = data.get("broadcast_buttons", [])
    recipients = await get_broadcast_recipients()
    broadcast_id = await create_broadcast(
        created_by=admin_id,
        message_html=text,
        photo_file_id=photo_id,
        buttons_json=json.dumps(buttons, ensure_ascii=False),
        recipients=len(recipients),
    )
    status_message = await confirmation_message.answer(f"⏳ Начинаю рассылку: {len(recipients)} получателей.")
    sent = failed = 0
    keyboard = campaign_keyboard(buttons)
    for index, recipient_id in enumerate(recipients, start=1):
        delivered = False
        try:
            await send_campaign(bot, recipient_id, text, photo_id, keyboard)
            delivered = True
        except TelegramAPIError as exc:
            log.info("Broadcast %s delivery failed (%s)", broadcast_id, type(exc).__name__)
        if delivered:
            sent += 1
        else:
            failed += 1
        await asyncio.sleep(0.04)
        if index % 50 == 0:
            try:
                await status_message.edit_text(f"⏳ Рассылка: {index}/{len(recipients)} · успешно {sent} · ошибок {failed}")
            except TelegramAPIError:
                pass
    await finish_broadcast(broadcast_id, sent, failed)
    await state.clear()
    await status_message.edit_text(
        f"✅ Рассылка завершена\nПолучателей: {len(recipients)}\nДоставлено: {sent}\nОшибок: {failed}"
    )


@router.message(CommandStart())
async def start(message: Message) -> None:
    if not message.from_user:
        return
    user = message.from_user
    if await has_consent(user.id):
        await track(message, "start")
    await message.answer(
        f"Привет, {safe(user.first_name)}! Я Id Compass — помогу найти Telegram ID.\n\n"
        f"🆔 <b>Ваш Telegram ID:</b> <code>{user.id}</code>\n\n"
        "Выберите категорию в меню. После выбора покажу карточку с данными.",
        reply_markup=main_menu(is_admin=is_admin(user.id)) if message.chat.type == ChatType.PRIVATE else None,
    )
    if not await has_consent(user.id):
        await message.answer(CONSENT_TEXT, reply_markup=consent_keyboard())


@router.callback_query(F.data == "sub:check")
async def subscription_check(callback: CallbackQuery) -> None:
    await callback.answer("Подписка подтверждена ✅")
    if callback.message:
        if callback.from_user and await has_consent(callback.from_user.id):
            await callback.message.answer("Спасибо! Главное меню:", reply_markup=main_menu(is_admin=is_admin(callback.from_user.id)))
        else:
            await callback.message.answer(CONSENT_TEXT, reply_markup=consent_keyboard())


@router.callback_query(F.data == "consent:accept")
async def consent_accept(callback: CallbackQuery) -> None:
    if not callback.from_user:
        return
    await accept_consent(callback.from_user)
    await callback.answer("Согласие сохранено")
    if callback.message:
        await callback.message.edit_text("Готово. Выберите инструмент:")
        await callback.message.answer("Главное меню:", reply_markup=main_menu(is_admin=is_admin(callback.from_user.id)))


@router.message(Command("menu"))
async def menu(message: Message) -> None:
    await track(message, "menu")
    await message.answer("Главное меню Id Compass:", reply_markup=main_menu(is_admin=is_admin(message.from_user.id if message.from_user else None)))


@router.message(Command("myid"))
@router.message(F.text == "🆔 Мой ID")
async def my_id(message: Message) -> None:
    await track(message, "myid")
    if message.from_user:
        await message.answer(f"🪪 Ваш Telegram ID: <code>{message.from_user.id}</code>")


@router.message(Command("chatid"))
async def chat_id(message: Message) -> None:
    await track(message, "chatid")
    chat = message.chat
    await message.answer(f"💬 ID чата: <code>{chat.id}</code>\nТип: <code>{chat.type}</code>\nНазвание: {safe(chat.title)}")


@router.message(Command("botinfo"))
async def bot_info(message: Message, bot: Bot) -> None:
    await track(message, "botinfo")
    me = await bot.get_me()
    await message.answer(
        "🤖 <b>Бот, с которым открыт чат</b>\n"
        f"ID: <code>{me.id}</code>\nИмя: {safe(me.full_name)}\nUsername: @{safe(me.username)}\n"
        f"Может присоединяться к группам: {'да' if me.can_join_groups else 'нет'}"
    )


@router.message(Command("resolve"))
async def resolve_chat(message: Message, bot: Bot) -> None:
    await track(message, "resolve")
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2 or not PUBLIC_USERNAME.fullmatch(parts[1].strip()):
        await message.answer("Укажите публичный канал или супергруппу: <code>/resolve @username</code>")
        return
    target = parts[1].strip().lstrip("@")
    try:
        chat = await bot.get_chat(f"@{target}")
    except TelegramAPIError as exc:
        log.info("get_chat failed (%s)", type(exc).__name__)
        await message.answer("Не удалось получить чат. Проверьте публичный username и права доступа бота.")
        return
    await message.answer(
        "🔎 <b>Найденный чат</b>\n"
        f"ID: <code>{chat.id}</code>\nТип: <code>{chat.type}</code>\n"
        f"Название: {safe(chat.title)}\nUsername: @{safe(chat.username)}"
    )


@router.message(Command("inspect"))
async def inspect_reply(message: Message, bot: Bot) -> None:
    await track(message, "inspect")
    reply = message.reply_to_message
    if reply is None:
        await message.answer("Используйте /inspect ответом на сообщение пользователя или перешлите сообщение сюда.")
        return
    sender: TgUser | None = reply.from_user
    if sender is None and reply.forward_origin:
        sender = getattr(reply.forward_origin, "sender_user", None)
    if sender is None:
        await message.answer("Telegram скрыл исходного автора или это сообщение канала. ID автора недоступен.")
        return
    status = "не проверен"
    if message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
        try:
            member = await bot.get_chat_member(message.chat.id, sender.id)
            status = member.status
        except TelegramAPIError:
            status = "нет доступа к статусу"
    await message.answer(
        "👤 <b>Пользователь из сообщения</b>\n"
        f"ID: <code>{sender.id}</code>\nИмя: {safe(sender.full_name)}\n"
        f"Username: @{safe(sender.username)}\nСтатус в этом чате: <code>{status}</code>"
    )


@router.message(Command("json"))
async def json_data(message: Message) -> None:
    await track(message, "json")
    user, chat = message.from_user, message.chat
    payload = {
        "user": {"id": user.id, "username": user.username, "first_name": user.first_name, "language_code": user.language_code} if user else None,
        "chat": {"id": chat.id, "type": chat.type, "title": chat.title, "username": chat.username},
    }
    await message.answer(f"<pre>{escape(json.dumps(payload, ensure_ascii=False, indent=2))}</pre>")


@router.message(Command("privacy"))
async def privacy(message: Message) -> None:
    await track(message, "privacy")
    await message.answer(
        "🔐 <b>Приватность</b>\nПосле согласия храним Telegram ID, имя, username, язык, время последней активности, "
        "доступные метаданные чатов и типы использованных команд. Тексты сообщений не записываются. "
        "Рассылки получают согласившиеся пользователи, кроме заблокированных."
    )


@router.message(Command("admin"))
@router.message(F.text == "🛡 Админка")
async def admin_command(message: Message) -> None:
    if not message.from_user or not is_admin(message.from_user.id):
        await message.answer("Не удалось выполнить запрос.")
        return
    enabled = await required_subscriptions_enabled()
    total = await count_users()
    await message.answer(f"🛠 <b>Id Compass · админ-панель</b>\nПользователей: {total}", reply_markup=admin_menu(enabled))


@router.callback_query(F.data.startswith("adm:"))
async def admin_action(callback: CallbackQuery, bot: Bot, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("Не удалось выполнить действие.", show_alert=True)
        return
    action = (callback.data or "").split(":")
    await callback.answer()
    if not callback.message:
        return
    if action[1] == "home":
        enabled = await required_subscriptions_enabled()
        await callback.message.answer("Админ-панель:", reply_markup=admin_menu(enabled))
    elif action[1] == "status":
        from .db import engine
        me = await bot.get_me()
        webhook = await bot.get_webhook_info()
        active_channels = await get_channels(enabled_only=True)
        gate_enabled = await required_subscriptions_enabled()
        await callback.message.answer(
            "📊 <b>Статус бота</b>\n"
            f"Бот: @{safe(me.username)} · ID <code>{me.id}</code>\n"
            f"Режим: {'Webhook' if webhook.url else 'Long polling'}\n"
            f"Пользователей: {await count_users()}\n"
            f"Обязательная подписка: {'включена' if gate_enabled else 'отключена'}\n"
            f"Активных каналов для проверки: {len(active_channels)}\n"
            f"Состояние проверки: {'готова' if not gate_enabled or active_channels else 'ошибка настройки — нет активных каналов'}\n"
            f"База: SQLite ({safe(str(engine.url.database))})"
        )
    elif action[1] == "commands":
        await callback.message.answer(
            "📋 <b>Команды и инструменты</b>\n\n"
            "/myid — ваш ID\n/chatid — ID текущего чата\n"
            "/resolve @username — публичный канал или группа\n"
            "/inspect — ID автора (ответом на его сообщение)\n"
            "/botinfo — информация о боте\n/json — данные отправителя и чата\n"
            "/privacy — сведения о сохранении данных\n"
            "/admin — открыть эту панель\n\n"
            "Пользовательские аккаунты нельзя искать произвольно по username."
        )
    elif action[1] == "toggle_gate":
        target_enabled = not await required_subscriptions_enabled()
        prompt = "Включить обязательную подписку? Пользователи без подписки не смогут пользоваться ботом." if target_enabled else "Отключить обязательную подписку для всех пользователей?"
        await callback.message.answer(
            prompt,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="Подтвердить", callback_data=f"adm:gate_confirm:{int(target_enabled)}")],
                [InlineKeyboardButton(text="Отмена", callback_data="adm:home")],
            ]),
        )
    elif action[1] == "gate_confirm":
        enabled = action[2] == "1"
        if enabled and not await get_channels(enabled_only=True):
            await callback.message.answer(
                "Нельзя включить проверку: сначала добавьте и активируйте хотя бы один канал.",
                reply_markup=channels_menu(await get_channels()),
            )
            return
        await set_required_subscriptions_enabled(enabled)
        await callback.message.answer("Обязательная подписка включена." if enabled else "Обязательная подписка отключена.", reply_markup=admin_menu(enabled))
    elif action[1] == "channels":
        channels = await get_channels()
        await callback.message.answer("📢 Каналы. Нажатие по каналу включает или отключает его проверку:", reply_markup=channels_menu(channels))
    elif action[1] == "channel_add":
        await state.set_state(AdminFlow.add_channel)
        await callback.message.answer(
            "Отправьте публичный username и, если нужно, ссылку для вступления:\n"
            "<code>@channelname | https://t.me/channelname</code>\n"
            "Для приватного канала: <code>-1001234567890 | https://t.me/+invite</code>. "
            "Бот должен быть добавлен туда администратором. /cancel отменяет действие."
        )
    elif action[1] == "channel_toggle":
        await toggle_channel(int(action[2]))
        await callback.message.answer("Состояние канала обновлено.", reply_markup=channels_menu(await get_channels()))
    elif action[1] == "channel_edit":
        channel_id = int(action[2])
        channel = next((item for item in await get_channels() if item.id == channel_id), None)
        if channel is None:
            await callback.message.answer("Канал не найден.")
            return
        await state.update_data(edit_channel_id=channel_id)
        await state.set_state(AdminFlow.edit_channel)
        await callback.message.answer(
            f"Текущее название: {safe(channel.title)}\nОтправьте новое название и ссылку для вступления:\n"
            "<code>Название | https://t.me/ссылка</code>"
        )
    elif action[1] == "channel_delete":
        await callback.message.answer(
            "Удалить канал из списка подписки?",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="Удалить", callback_data=f"adm:channel_delete_confirm:{int(action[2])}"),
                 InlineKeyboardButton(text="Отмена", callback_data="adm:channels")]
            ]),
        )
    elif action[1] == "channel_delete_confirm":
        await remove_channel(int(action[2]))
        await callback.message.answer("Канал удалён из списка проверки.", reply_markup=channels_menu(await get_channels()))
    elif action[1] == "users":
        offset = int(action[2])
        total = await count_users()
        users = await get_user_page(offset)
        await callback.message.answer(f"👥 Пользователи с согласием: {total}\nСтраница с {offset + 1}", reply_markup=users_menu(users, offset, total))
    elif action[1] == "user":
        user = await get_user(int(action[2]))
        if user is None:
            await callback.message.answer("Пользователь не найден или удалил данные.")
            return
        await callback.message.answer(
            f"👤 <b>{safe(user.first_name)} {safe(user.last_name)}</b>\n"
            f"ID: <code>{user.telegram_id}</code>\nUsername: @{safe(user.username)}\n"
            f"Язык: {safe(user.language_code)}\nПоследняя активность: {user.last_seen_at}\n"
            f"Статус: {'заблокирован' if user.is_blocked else 'активен'}\nЗаметка: {safe(user.admin_note)}",
            reply_markup=user_detail_menu(user),
        )
    elif action[1] == "user_toggle":
        user_id = int(action[2])
        user = await get_user(user_id)
        if user:
            operation = "разблокировать" if user.is_blocked else "заблокировать"
            await callback.message.answer(
                f"Подтвердить действие: {operation} пользователя <code>{user.telegram_id}</code>?",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="Подтвердить", callback_data=f"adm:user_toggle_confirm:{user_id}"),
                     InlineKeyboardButton(text="Отмена", callback_data=f"adm:user:{user_id}")]
                ]),
            )
    elif action[1] == "user_toggle_confirm":
        user_id = int(action[2])
        user = await get_user(user_id)
        if user:
            await set_user_blocked(user_id, not user.is_blocked)
        refreshed = await get_user(user_id)
        if refreshed:
            await callback.message.answer("Статус пользователя обновлён.", reply_markup=user_detail_menu(refreshed))
    elif action[1] == "user_note":
        await state.update_data(edit_user_id=int(action[2]))
        await state.set_state(AdminFlow.edit_user_note)
        await callback.message.answer("Отправьте заметку до 500 символов. Чтобы очистить заметку, отправьте <code>-</code>.")
    elif action[1] == "broadcast":
        await state.clear()
        await state.set_state(AdminFlow.broadcast_text)
        await callback.message.answer(
            "✍️ Отправьте текст рассылки. Можно использовать HTML Telegram: <code>&lt;b&gt;жирный&lt;/b&gt;</code>, "
            "<code>&lt;i&gt;курсив&lt;/i&gt;</code>, <code>&lt;a href=\"https://t.me/...\"&gt;ссылка&lt;/a&gt;</code>. "
            "Максимум 4096 символов. /cancel отменяет создание."
        )
    elif action[1] == "broadcast_photo":
        await state.set_state(AdminFlow.broadcast_photo)
        await callback.message.answer("Пришлите одно фото или нажмите «Без фото».", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Без фото", callback_data="adm:broadcast_no_photo")
        ]]))
    elif action[1] == "broadcast_no_photo":
        await state.update_data(broadcast_photo=None)
        await state.set_state(AdminFlow.broadcast_buttons)
        await callback.message.answer("Теперь можно добавить кнопки: по одной на строку в формате <code>Текст | https://t.me/ссылка</code>. Отправьте <code>-</code>, если кнопки не нужны.")
    elif action[1] == "broadcast_buttons":
        await state.set_state(AdminFlow.broadcast_buttons)
        await callback.message.answer("Отправьте кнопки ссылок по одной на строку: <code>Текст | https://t.me/ссылка</code>. Или <code>-</code>, чтобы пропустить.")
    elif action[1] == "broadcast_cancel":
        await state.clear()
        await callback.message.answer("Черновик рассылки отменён.")
    elif action[1] == "broadcast_send":
        if await state.get_state() != AdminFlow.broadcast_confirm.state:
            await callback.message.answer("Черновик уже закрыт. Создайте новую рассылку через /admin.")
            return
        await start_admin_broadcast(bot, callback.from_user.id, state, callback.message)


@router.message(Command("cancel"))
async def cancel_admin_flow(message: Message, state: FSMContext) -> None:
    if message.from_user and is_admin(message.from_user.id) and await state.get_state():
        await state.clear()
        await message.answer("Действие отменено.")


@router.message(AdminFlow.add_channel)
async def add_channel(message: Message, bot: Bot, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    target, sep, supplied_url = raw.partition("|")
    target = target.strip()
    supplied_url = supplied_url.strip()
    if not (PUBLIC_USERNAME.fullmatch(target) or re.fullmatch(r"-100\d{5,20}", target)):
        await message.answer("Формат не распознан. Укажите @username или ID вида -1001234567890.")
        return
    try:
        chat = await bot.get_chat(target if target.startswith("-") else f"@{target.lstrip('@')}")
        if chat.type not in {ChatType.CHANNEL, ChatType.SUPERGROUP}:
            await message.answer("Поддерживаются только каналы и супергруппы.")
            return
        me = await bot.get_me()
        member = await bot.get_chat_member(chat.id, me.id)
        if member.status not in {"creator", "administrator"}:
            await message.answer("Добавьте бота в канал/группу администратором и отправьте данные ещё раз.")
            return
    except TelegramAPIError as exc:
        log.info("channel setup failed (%s)", type(exc).__name__)
        await message.answer("Не удалось проверить этот чат. Убедитесь, что бот уже добавлен туда администратором.")
        return
    join_url = supplied_url or (f"https://t.me/{chat.username}" if chat.username else "")
    if not is_join_link(join_url):
        await message.answer("Для приватного канала укажите ссылку-приглашение Telegram после символа |.")
        return
    await upsert_channel(chat.id, chat.title or chat.username or str(chat.id), chat.username, join_url)
    await state.clear()
    await message.answer("Канал добавлен в список обязательной подписки.", reply_markup=channels_menu(await get_channels()))


@router.message(AdminFlow.edit_channel)
async def edit_channel(message: Message, state: FSMContext) -> None:
    title, sep, join_url = (message.text or "").partition("|")
    title, join_url = title.strip(), join_url.strip()
    if not sep or not title or len(title) > 255 or not is_join_link(join_url):
        await message.answer("Формат: <code>Название | https://t.me/ссылка</code>. Название — до 255 символов.")
        return
    data = await state.get_data()
    await update_channel_details(int(data["edit_channel_id"]), title, join_url)
    await state.clear()
    await message.answer("Настройки канала обновлены.", reply_markup=channels_menu(await get_channels()))


@router.message(AdminFlow.edit_user_note)
async def edit_user_note(message: Message, state: FSMContext) -> None:
    note = (message.text or "").strip()
    if len(note) > 500:
        await message.answer("Заметка должна быть не длиннее 500 символов.")
        return
    data = await state.get_data()
    await set_user_note(int(data["edit_user_id"]), None if note == "-" else note)
    await state.clear()
    await message.answer("Заметка обновлена.")


@router.message(AdminFlow.broadcast_text)
async def broadcast_text(message: Message, state: FSMContext) -> None:
    text = message.text or message.caption or ""
    if not text.strip() or len(text) > 4096:
        await message.answer("Пришлите текст длиной от 1 до 4096 символов.")
        return
    await state.update_data(broadcast_text=text)
    await state.set_state(AdminFlow.broadcast_photo)
    await message.answer("Добавить фото к рассылке? Пришлите фото или нажмите «Без фото».", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Без фото", callback_data="adm:broadcast_no_photo")
    ]]))


@router.message(AdminFlow.broadcast_photo, F.photo)
async def broadcast_photo(message: Message, state: FSMContext) -> None:
    await state.update_data(broadcast_photo=message.photo[-1].file_id)
    await state.set_state(AdminFlow.broadcast_buttons)
    await message.answer("Фото добавлено. Теперь отправьте кнопки по одной на строку: <code>Текст | https://t.me/ссылка</code>. Или <code>-</code>, чтобы пропустить.")


@router.message(AdminFlow.broadcast_photo)
async def broadcast_photo_invalid(message: Message) -> None:
    await message.answer("Нужна фотография или кнопка «Без фото».")


@router.message(AdminFlow.broadcast_buttons)
async def broadcast_buttons(message: Message, state: FSMContext) -> None:
    try:
        buttons = parse_buttons(message.text or "")
    except ValueError as exc:
        await message.answer(str(exc))
        return
    data = await state.get_data()
    text = data["broadcast_text"]
    photo_id = data.get("broadcast_photo")
    await state.update_data(broadcast_buttons=buttons)
    await state.set_state(AdminFlow.broadcast_confirm)
    preview_keyboard = campaign_keyboard(buttons)
    try:
        if photo_id:
            await message.answer_photo(photo=photo_id, caption="🖼 Предпросмотр фото")
        await message.answer(text, reply_markup=preview_keyboard)
    except TelegramAPIError as exc:
        await state.set_state(AdminFlow.broadcast_buttons)
        await message.answer(f"Не удалось показать предпросмотр ({type(exc).__name__}). Исправьте HTML и попробуйте снова.")
        return
    total = len(await get_broadcast_recipients())
    await message.answer(
        f"👁 <b>Предпросмотр готов</b>\nПолучателей: {total}\nФото: {'есть' if photo_id else 'нет'}\nКнопок: {len(buttons)}\n\nОтправить рассылку?",
        reply_markup=broadcast_confirm_menu(),
    )


@router.callback_query(F.data.startswith("tool:"))
async def menu_action(callback: CallbackQuery, bot: Bot) -> None:
    if callback.from_user and await has_consent(callback.from_user.id):
        await record_activity(callback.from_user, callback.message.chat if callback.message else None, callback.data or "menu")
    action = (callback.data or "").split(":", 1)[1]
    await callback.answer()
    if not callback.message:
        return
    if action == "myid":
        await callback.message.answer(f"🪪 Ваш Telegram ID: <code>{callback.from_user.id}</code>")
    elif action == "chatid":
        chat = callback.message.chat
        await callback.message.answer(f"💬 ID чата: <code>{chat.id}</code>\nТип: <code>{chat.type}</code>")
    elif action == "botinfo":
        me = await bot.get_me()
        await callback.message.answer(f"🤖 @{safe(me.username)}\nID: <code>{me.id}</code>\nПубличное имя: {safe(me.full_name)}")
    elif action == "privacy":
        await callback.message.answer("Сохраняются базовые данные профиля и типы действий только после согласия. Команда /privacy.")
    else:
        await callback.message.answer("/resolve @username · /inspect ответом на сообщение · /json")


CHAT_FILTERS = {201: "Группа", 202: "Ваша группа", 203: "Форум", 204: "Канал", 205: "Ваш канал", 206: "Ваш форум"}


@router.message(F.users_shared)
async def users_shared(message: Message) -> None:
    selection = message.users_shared
    if selection is None or not selection.users:
        return
    await track(message, "users_shared")
    person = selection.users[0]
    name = " ".join(part for part in (person.first_name, person.last_name) if part) or "Имя не передано"
    username = f"@{escape(person.username)}" if person.username else "не указан"
    await message.answer(
        f"👤 <b>{escape(name)}</b>\n🆔 <code>{person.user_id}</code>\n🔗 {username}"
    )


@router.message(F.chat_shared)
async def chat_shared(message: Message) -> None:
    selection = message.chat_shared
    if selection is None:
        return
    await track(message, "chat_shared")
    title = escape(selection.title or "Без названия")
    username = f"@{escape(selection.username)}" if selection.username else "не указан"
    await message.answer(
        f"📂 <b>{CHAT_FILTERS.get(selection.request_id, 'Чат')}</b> · {title}\n"
        f"🆔 <code>{selection.chat_id}</code>\n🔗 {username}"
    )


@router.message(F.chat.type == ChatType.PRIVATE)
async def unknown_private_message(message: Message) -> None:
    await message.answer("Выберите нужную категорию в меню или отправьте /start.")
