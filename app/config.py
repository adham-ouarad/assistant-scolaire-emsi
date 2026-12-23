from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ollama_url: str = "http://localhost:11434"
    chat_model: str = "llama3.2"
    quiz_model: str = "qwen2.5:7b"  # bigger model: QCM answers must be right; falls back to chat_model if missing
    embed_model: str = "nomic-embed-text"
    database_url: str = "sqlite:///./data/assistant.db"
    top_k: int = 4
    min_score: float = 0.45  # below this similarity, the assistant proposes a ticket
    chunk_size: int = 800
    chunk_overlap: int = 150
    admin_token: str = "change-me"

    # --- email notifications (SMTP). Empty smtp_host = emails only logged, not sent ---
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = True
    smtp_ssl: bool = False  # True for port 465
    mail_from: str = "assistant@ecole.local"
    staff_email: str = ""  # comma-separated list of staff addresses alerted on new tickets
    public_url: str = "http://127.0.0.1:8000"


settings = Settings()
