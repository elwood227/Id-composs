from aiogram import BaseMiddleware, Bot
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from .config import is_admin
from .db import get_channels, required_subscriptions_enabled, user_is_blocked


def is_member_status(member) -> bool:
    status = getattr(member, "status", None)
    return status in {"creator", "administrator", "member"} or (
        status == "restricted" and bool(getattr(member, "is_member", False))
    )


async def check_memberships(bot: Bot, user_id: int) -> tuple[bool, str | None]:
    channels = await get_channels(enabled_only=True)
    for channel in channels:
        try:
            member = await bot.get_chat_member(channel.telegram_id, user_id)
        except Exception:
            return False, channel.title
        if not is_member_status(member):
            return False, channel.title
    return True, None


def subscription_keyboard(channels) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=f"📢 {channel.title[:48]}", url=channel.join_url)] for channel in channels]
    rows.append([InlineKeyboardButton(text="✅ Я подписался — проверить", callback_data="sub:check")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


class SubscriptionGate(BaseMiddleware):
    async def __call__(self, handler, event, data):
        user = getattr(event, "from_user", None)
        if user is None or is_admin(user.id):
            return await handler(event, data)

        # Users can always remove their stored data, including while blocked.
        is_delete = isinstance(event, Message) and (event.text or "").startswith("/delete_me")
        if not is_delete and await user_is_blocked(user.id):
            if isinstance(event, Message):
                await event.answer("Доступ к боту отключён администратором.")
            elif isinstance(event, CallbackQuery):
                await event.answer("Доступ к боту отключён администратором.", show_alert=True)
            return

        if not await required_subscriptions_enabled():
            return await handler(event, data)

        if isinstance(event, CallbackQuery) and event.data == "sub:check":
            ok, failed_title = await check_memberships(data["bot"], user.id)
            if ok:
                return await handler(event, data)
            channels = await get_channels(enabled_only=True)
            await event.answer("Подписка ещё не найдена. Если уже подписались, подождите и проверьте ещё раз.", show_alert=True)
            if event.message:
                warning = f"Не удалось проверить канал «{failed_title}». Убедитесь, что бот добавлен администратором." if failed_title else "Пожалуйста, подпишитесь на все каналы ниже."
                await event.message.answer(warning, reply_markup=subscription_keyboard(channels))
            return

        ok, failed_title = await check_memberships(data["bot"], user.id)
        if ok or is_delete:
            return await handler(event, data)

        channels = await get_channels(enabled_only=True)
        if isinstance(event, Message):
            text = "Чтобы продолжить, подпишитесь на каналы:" if failed_title is None else (
                f"Не удалось проверить подписку на «{failed_title}». Администратор должен добавить бота в канал."
            )
            await event.answer(text, reply_markup=subscription_keyboard(channels))
        elif isinstance(event, CallbackQuery):
            await event.answer("Сначала подпишитесь на каналы и нажмите «Проверить».", show_alert=True)
            if event.message:
                await event.message.answer("Подпишитесь на каналы:", reply_markup=subscription_keyboard(channels))
