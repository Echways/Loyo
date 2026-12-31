from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    BOT_TOKEN: SecretStr
    DB_DSN: SecretStr
    REDIS_DSN: SecretStr = SecretStr("redis://redis:6379/0")
    RANKS_FILE: Path = Path("data/ranks.json")
    CATALOG_FILE: Path = Path("data/catalog.json")
    ADMINS: str = ""
    NALOGO_INN: SecretStr = SecretStr("")
    NALOGO_PASSWORD: SecretStr = SecretStr("")
    NALOGO_CASH_PRODUCTS: str = ""

    def admin_ids(self) -> tuple[int, ...]:
        parts = self.ADMINS.replace(",", " ").split()
        if any(
            not p.isascii()
            or not p.isdecimal()
            or len(p) > 16
            or not 0 < int(p) < 2**52
            for p in parts
        ):
            raise ValueError("ADMINS must contain positive Telegram user IDs")
        return tuple(dict.fromkeys(map(int, parts)))
