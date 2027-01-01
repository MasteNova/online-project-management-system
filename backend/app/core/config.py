from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    PROJECT_NAME: str = "AMU Final-Year Project System"
    API_V1_STR: str = "/api/v1"
    DATABASE_URL: str = "postgresql+psycopg://amu_user:amu_password@localhost:5433/amu_fyp"
    SECRET_KEY: str = "super-secret-key-change-in-production-1234567890"
    ENABLE_DEV_ENDPOINTS: bool = False
    DEFENSE_MINUTES: int = 60
    MARK_MAX_ADVISOR: float = 40
    MARK_MAX_INTERNAL: float = 30
    MARK_MAX_EXTERNAL: float = 30
    COOKIE_SECURE: bool = False
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_MB: int = 20
    MAX_TEAM_MEMBERS: int = 5          # FR-TITLE-01 (configurable)
    SIMILARITY_THRESHOLD: float = 0.35 # FR-TITLE-03 default 35%

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
