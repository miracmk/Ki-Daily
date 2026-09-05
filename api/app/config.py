import os
from functools import lru_cache
from typing import Optional
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Configuration from environment variables"""

    # API Configuration
    SITE_BASE: str = os.getenv('KIDAILY_SITE_BASE', 'https://daily.kibusiness.co')
    DB_PATH: str = os.getenv('KIDAILY_DB_PATH', '/app/data/kidaily.db')
    LOG_LEVEL: str = os.getenv('KIDAILY_LOG_LEVEL', 'INFO')

    # Token Configuration
    HMAC_KEY: str = os.getenv('KIDAILY_HMAC_KEY', '')
    NONCE_SEED: str = os.getenv('KIDAILY_NONCE_SEED', '')
    INTERNAL_TOKEN: str = os.getenv('KIDAILY_INTERNAL_TOKEN', '')

    # Token TTL (seconds)
    TOKEN_TTL_CONFIRM: int = 60 * 60 * 24 * 3  # 3 days
    TOKEN_TTL_LOGIN: int = 60 * 15  # 15 minutes
    TOKEN_TTL_UNSUBSCRIBE: Optional[int] = None  # Infinite

    # Mail Configuration (loaded from kidaily-mail.env)
    MAIL_IMAP: str = os.getenv('KIDAILY_MAIL_IMAP', '')
    MAIL_SMTP: str = os.getenv('KIDAILY_MAIL_SMTP', '')
    MAIL_ADDRESS: str = os.getenv('KIDAILY_MAIL_ADDRESS', '')
    MAIL_PASSWORD: str = os.getenv('KIDAILY_MAIL_PASSWORD', '')
    MAIL_FROM_NAME: str = os.getenv('KIDAILY_MAIL_FROM_NAME', 'Ki Business Daily')

    # Admin Configuration
    ADMIN_EMAIL: str = os.getenv('KIDAILY_ADMIN_EMAIL', '')
    ADMIN_PASSWORD_SALT: str = os.getenv('KIDAILY_ADMIN_PASSWORD_SALT', '')
    ADMIN_PASSWORD_HASH: str = os.getenv('KIDAILY_ADMIN_PASSWORD_HASH', '')

    # Bounce Configuration (Dalga D'de doldurulacak)
    BOUNCE_MAILBOX: str = os.getenv('KIDAILY_BOUNCE_MAILBOX', 'INBOX')
    BOUNCE_LOOKBACK_DAYS: int = int(os.getenv('KIDAILY_BOUNCE_LOOKBACK_DAYS', '7'))

    class Config:
        env_file = '/opt/credentials/kidaily-api.env'
        env_file_encoding = 'utf-8'


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance"""
    # Load from kidaily-api.env
    if os.path.exists('/opt/credentials/kidaily-api.env'):
        with open('/opt/credentials/kidaily-api.env') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    os.environ[key] = value

    # Load from kidaily-mail.env
    if os.path.exists('/opt/credentials/kidaily-mail.env'):
        with open('/opt/credentials/kidaily-mail.env') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    os.environ[key] = value

    return Settings()
