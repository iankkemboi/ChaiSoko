from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    DATABASE_URL: str
    JWT_SECRET: str = "change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_HOURS: int = 24
    FRONTEND_URL: str = "http://localhost:3000"
    PLAYWRIGHT_HEADLESS: bool = True

    class Config:
        env_file = ".env"


settings = Settings()
