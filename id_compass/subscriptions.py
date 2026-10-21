import logging

from aiogram import BaseMiddleware, Bot
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from .config import is_admin
from .db import get_channels, required_subscriptions_enabled, user_is_blocked

log = logging.getLogger(__name__)


def is_member_status(member) -> bool:
    status = getattr(member, "status", None)
    return status in {"creator", "administrator", "member"} or (
        status == "restricted" and bool(getattr(member, "is_member", False))
    )


async def check_memberships(bot: Bot, user_id: int) -> tuple[bool, str | None, str | None]:
    channels = await get_channels(enabled_only=True)
    if not channels:
        # Fail closed if the gate was enabled but no active channels remain.
        return False, None, "no_channels"
    for channel in channels:
        try:
            member = await bot.get_chat_member(channel.telegram_id, user_id)
        except Exception as exc:
            log.warning("Subscription lookup failed for channel_id=%s (%s)", channel.telegram_id, type(exc).__name__)
            return False, channel.title, "lookup_failed"
        if not is_member_status(member):
            return False, channel.title, None
    return True, None, None


def subscription_keyboard(channels) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=f"📢 {channel.title[:48]}", url=channel.join_url)] for channel in channels]
    rows.append([InlineKeyboardButton(text="✅ Я подписался — проверить", callback_data="sub:check")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


class SubscriptionGate(BaseMiddleware):
    async def __call__(self, handler, event, data):
        user = getattr(event, "from_user", None)
        if user is None or is_admin(user.id):
            return await handler(event, data)

        if await user_is_blocked(user.id):
            if isinstance(event, Message):
                await event.answer("Доступ к боту отключён администратором.")
            elif isinstance(event, CallbackQuery):
                await event.answer("Доступ к боту отключён администратором.", show_alert=True)
            return

        if not await required_subscriptions_enabled():
            return await handler(event, data)

        if isinstance(event, CallbackQuery) and event.data == "sub:check":
            ok, failed_title, failure = await check_memberships(data["bot"], user.id)
            if ok:
                return await handler(event, data)
            channels = await get_channels(enabled_only=True)
            alert = "Проверка подписки ещё не настроена." if failure == "no_channels" else (
                "Не удалось проверить канал. Попробуйте позже." if failure == "lookup_failed" else
                "Подписка ещё не найдена. Если уже подписались, проверьте ещё раз."
            )
            await event.answer(alert, show_alert=True)
            if event.message:
                warning = f"Не удалось получить статус канала «{failed_title}». Убедитесь, что бот остаётся администратором." if failure == "lookup_failed" else (
                    "Список каналов для проверки пуст. Попробуйте позже." if failure == "no_channels" else
                    f"Подпишитесь на канал «{failed_title}» и нажмите проверку ещё раз."
                )
                await event.message.answer(warning, reply_markup=subscription_keyboard(channels) if channels else None)
            return

        ok, failed_title, failure = await check_memberships(data["bot"], user.id)
        if ok:
            return await handler(event, data)

        channels = await get_channels(enabled_only=True)
        if isinstance(event, Message):
            text = "Список каналов для проверки пока не настроен. Попробуйте позже." if failure == "no_channels" else (
                f"Не удалось получить статус канала «{failed_title}». Проверка временно недоступна."
                if failure == "lookup_failed" else
                f"Чтобы продолжить, подпишитесь на канал «{failed_title}»."
            )
            if failure == "lookup_failed":
                text += " Убедитесь, что бот добавлен туда администратором."
            await event.answer(text, reply_markup=subscription_keyboard(channels) if channels else None)
        elif isinstance(event, CallbackQuery):
            await event.answer("Сначала подпишитесь на каналы и нажмите «Проверить».", show_alert=True)
            if event.message:
                await event.message.answer("Подпишитесь на каналы:", reply_markup=subscription_keyboard(channels) if channels else None)
