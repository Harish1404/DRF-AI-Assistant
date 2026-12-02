from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):

    APP_NAME: str = "Company AI"
    ENVIRONMENT: str = "development"

    SUPABASE_URI: str

    GEMINI_API_KEY: str | None = None
    GROQ_API_KEY: str | None = None

    GOOGLE_MAPS_API_KEY: str | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )


settings = Settings()

