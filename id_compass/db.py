from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text, event, func, inspect, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .config import settings

if settings.database_url.startswith("sqlite"):
    # Ensure the parent folder exists for local and Docker deployments.
    sqlite_path = settings.database_url.split("///", 1)[-1].split("?", 1)[0]
    if sqlite_path and sqlite_path != ":memory:":
        Path(sqlite_path).parent.mkdir(parents=True, exist_ok=True)

engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    connect_args={"timeout": 30} if settings.database_url.startswith("sqlite") else {},
)
Session = async_sessionmaker(engine, expire_on_commit=False)


if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine.sync_engine, "connect")
    def _configure_sqlite(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    first_name: Mapped[str] = mapped_column(String(128), default="")
    last_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    language_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    admin_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    consented_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Chat(Base):
    __tablename__ = "chats"
    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    chat_type: Mapped[str] = mapped_column(String(32))
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True)
    chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class Consent(Base):
    __tablename__ = "consents"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id", ondelete="CASCADE"), primary_key=True)
    accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class SubscriptionChannel(Base):
    __tablename__ = "subscription_channels"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    title: Mapped[str] = mapped_column(String(255))
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    join_url: Mapped[str] = mapped_column(String(512))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(255))


class Broadcast(Base):
    __tablename__ = "broadcasts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_by: Mapped[int] = mapped_column(BigInteger)
    message_html: Mapped[str] = mapped_column(Text)
    photo_file_id: Mapped[str | None] = mapped_column(String(512), nullable=True)
    buttons_json: Mapped[str] = mapped_column(Text, default="[]")
    status: Mapped[str] = mapped_column(String(32), default="draft")
    recipients: Mapped[int] = mapped_column(Integer, default=0)
    sent: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


async def init_db() -> None:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        if settings.database_url.startswith("sqlite"):
            # Add columns to databases created by earlier MVP versions.
            def upgrade_sqlite(sync_connection) -> None:
                columns = {column["name"] for column in inspect(sync_connection).get_columns("users")}
                if "is_blocked" not in columns:
                    sync_connection.execute(text(
                        "ALTER TABLE users ADD COLUMN is_blocked BOOLEAN NOT NULL DEFAULT 0"
                    ))
                if "admin_note" not in columns:
                    sync_connection.execute(text("ALTER TABLE users ADD COLUMN admin_note TEXT"))

            await connection.run_sync(upgrade_sqlite)


async def close_db() -> None:
    await engine.dispose()


async def has_consent(user_id: int) -> bool:
    async with Session() as session:
        return await session.get(Consent, user_id) is not None


async def record_activity(user, chat, event_type: str) -> bool:
    """Store only account/chat metadata and event type, never message text."""
    now = datetime.now(timezone.utc)
    async with Session.begin() as session:
        if await session.get(Consent, user.id) is None:
            return False
        profile = await session.get(User, user.id)
        values = {
            "first_name": user.first_name or "",
            "last_name": user.last_name,
            "username": user.username,
            "language_code": user.language_code,
            "last_seen_at": now,
        }
        if profile is None:
            session.add(User(telegram_id=user.id, **values))
        else:
            for key, value in values.items():
                setattr(profile, key, value)
        if chat is not None:
            existing_chat = await session.get(Chat, chat.id)
            chat_values = {
                "chat_type": chat.type,
                "title": getattr(chat, "title", None),
                "username": getattr(chat, "username", None),
                "last_seen_at": now,
            }
            if existing_chat is None:
                session.add(Chat(telegram_id=chat.id, **chat_values))
            else:
                for key, value in chat_values.items():
                    setattr(existing_chat, key, value)
        session.add(Event(user_id=user.id, chat_id=chat.id if chat else None, event_type=event_type[:64]))
    return True


async def accept_consent(user) -> None:
    async with Session.begin() as session:
        profile = await session.get(User, user.id)
        if profile is None:
            session.add(User(
                telegram_id=user.id,
                first_name=user.first_name or "",
                last_name=user.last_name,
                username=user.username,
                language_code=user.language_code,
            ))
            # The consent row references users.telegram_id, so persist the
            # profile first when SQLite foreign-key enforcement is enabled.
            await session.flush()
        if await session.get(Consent, user.id) is None:
            session.add(Consent(user_id=user.id))


async def delete_user_data(user_id: int) -> None:
    async with Session.begin() as session:
        profile = await session.get(User, user_id)
        if profile is not None:
            await session.delete(profile)


async def user_is_blocked(user_id: int) -> bool:
    async with Session() as session:
        user = await session.get(User, user_id)
        return bool(user and user.is_blocked)


async def required_subscriptions_enabled() -> bool:
    async with Session() as session:
        setting = await session.get(AppSetting, "subscriptions_enabled")
        return setting is not None and setting.value == "true"


async def set_required_subscriptions_enabled(enabled: bool) -> None:
    async with Session.begin() as session:
        setting = await session.get(AppSetting, "subscriptions_enabled")
        if setting is None:
            session.add(AppSetting(key="subscriptions_enabled", value="true" if enabled else "false"))
        else:
            setting.value = "true" if enabled else "false"


async def get_channels(enabled_only: bool = False) -> list[SubscriptionChannel]:
    async with Session() as session:
        query = select(SubscriptionChannel).order_by(SubscriptionChannel.id)
        if enabled_only:
            query = query.where(SubscriptionChannel.enabled.is_(True))
        return list((await session.scalars(query)).all())


async def upsert_channel(telegram_id: int, title: str, username: str | None, join_url: str) -> None:
    async with Session.begin() as session:
        channel = await session.scalar(select(SubscriptionChannel).where(SubscriptionChannel.telegram_id == telegram_id))
        if channel is None:
            session.add(SubscriptionChannel(telegram_id=telegram_id, title=title, username=username, join_url=join_url))
        else:
            channel.title, channel.username, channel.join_url, channel.enabled = title, username, join_url, True


async def toggle_channel(channel_id: int) -> None:
    async with Session.begin() as session:
        channel = await session.get(SubscriptionChannel, channel_id)
        if channel:
            channel.enabled = not channel.enabled


async def remove_channel(channel_id: int) -> None:
    async with Session.begin() as session:
        channel = await session.get(SubscriptionChannel, channel_id)
        if channel:
            await session.delete(channel)


async def set_user_blocked(user_id: int, blocked: bool) -> None:
    async with Session.begin() as session:
        user = await session.get(User, user_id)
        if user:
            user.is_blocked = blocked


async def set_user_note(user_id: int, note: str | None) -> None:
    async with Session.begin() as session:
        user = await session.get(User, user_id)
        if user:
            user.admin_note = note


async def update_channel_details(channel_id: int, title: str, join_url: str) -> None:
    async with Session.begin() as session:
        channel = await session.get(SubscriptionChannel, channel_id)
        if channel:
            channel.title, channel.join_url = title, join_url


async def count_users() -> int:
    async with Session() as session:
        return int(await session.scalar(select(func.count()).select_from(User)) or 0)


async def get_user_page(offset: int, limit: int = 10) -> list[User]:
    async with Session() as session:
        query = select(User).order_by(User.last_seen_at.desc()).offset(offset).limit(limit)
        return list((await session.scalars(query)).all())


async def get_user(user_id: int) -> User | None:
    async with Session() as session:
        return await session.get(User, user_id)


async def get_broadcast_recipients() -> list[int]:
    async with Session() as session:
        query = select(User.telegram_id).join(Consent, Consent.user_id == User.telegram_id).where(User.is_blocked.is_(False))
        return list((await session.scalars(query)).all())


async def create_broadcast(created_by: int, message_html: str, photo_file_id: str | None, buttons_json: str, recipients: int) -> int:
    async with Session.begin() as session:
        item = Broadcast(created_by=created_by, message_html=message_html, photo_file_id=photo_file_id,
                         buttons_json=buttons_json, status="sending", recipients=recipients)
        session.add(item)
        await session.flush()
        return item.id


async def finish_broadcast(broadcast_id: int, sent: int, failed: int) -> None:
    async with Session.begin() as session:
        item = await session.get(Broadcast, broadcast_id)
        if item:
            item.sent, item.failed, item.status = sent, failed, "completed"

