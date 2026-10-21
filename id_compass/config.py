from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    bot_token: str
    admin_ids: str = ""
    log_level: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def database_url(self) -> str:
        # Always use local SQLite. This deliberately ignores a stale
        # DATABASE_URL left in an older PostgreSQL .env file.
        return "sqlite+aiosqlite:///./data/id_compass.db"


settings = Settings()


def is_admin(user_id: int | None) -> bool:
    if user_id is None:
        return False
    return str(user_id) in {item.strip() for item in settings.admin_ids.split(",") if item.strip()}
