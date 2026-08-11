import secrets
from pydantic_settings import BaseSettings
from pydantic import Field, field_validator
from typing import List

class Settings(BaseSettings):
    app_name: str = Field(default="MTS TenderPro AI")
    app_env: str = Field(default="development")
    app_debug: bool = Field(default=False)
    secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    jwt_secret: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    jwt_algorithm: str = Field(default="HS256")
    jwt_expire_minutes: int = Field(default=60)
    timezone: str = Field(default="Africa/Windhoek")
    currency: str = Field(default="NAD")
    country: str = Field(default="NA")

    database_url: str = Field(default="sqlite:///./tenderpro.db")
    redis_url: str = Field(default="redis://localhost:6379/0")

    storage_provider: str = Field(default="local")
    storage_local_path: str = Field(default="./storage")
    s3_endpoint: str = Field(default="http://localhost:9000")
    s3_bucket: str = Field(default="tenderpro-documents")
    s3_access_key: str = Field(default="minioadmin")
    s3_secret_key: str = Field(default="minioadmin")
    s3_region: str = Field(default="us-east-1")
    max_upload_mb: int = Field(default=50)

    ai_provider: str = Field(default="mock")
    ocr_provider: str = Field(default="mock")
    price_search_provider: str = Field(default="mock")

    # OCR / scanner tuning (§8 preprocessing, §35 camera scanner)
    ocr_dpi: int = Field(default=300)
    ocr_lang: str = Field(default="eng")
    ocr_preprocess: bool = Field(default=True)
    ocr_auto_deskew: bool = Field(default=True)
    ocr_blur_threshold: float = Field(default=100.0)

    cors_origins: str = Field(default="http://localhost:5173,http://localhost:3000")
    rate_limit_per_minute: int = Field(default=60)
    encryption_key: str = Field(default="")
    log_level: str = Field(default="INFO")
    bcrypt_rounds: int = Field(default=12)

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False

    @field_validator("encryption_key")
    @classmethod
    def validate_encryption_key(cls, v: str) -> str:
        if not v or len(v) < 16:
            raise ValueError(
                "ENCRYPTION_KEY must be at least 16 characters. "
                "Generate one with: python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
            )
        return v

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

settings = Settings()
