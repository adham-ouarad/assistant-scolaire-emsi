from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ollama_url: str = "http://127.0.0.1:11434"  # not "localhost": on Windows it tries IPv6 first and loses ~2 s per call
    chat_model: str = "llama3.2"
    quiz_model: str = "qwen2.5:7b"  # bigger model: QCM answers must be right; falls back to chat_model if missing
    embed_model: str = "nomic-embed-text"
    database_url: str = "sqlite:///./data/assistant.db"
    top_k: int = 2  # passages given to the model: 2 instead of 4 halves the wait, same score on app.evaluate
    # speed of the chat model on a small GPU (4 GB): 2560 tokens of context lets llama3.2 sit entirely in GPU memory
    chat_num_ctx: int = 2560
    chat_max_tokens: int = 450   # longest answer, in tokens (about 300 words)
    keep_alive: str = "1h"       # keep models loaded between questions (Ollama's default unloads after 5 min)
    warm_up: bool = True         # load the models when the server starts

    # --- protections for a server reachable from the internet (app/security.py) ---
    api_docs: bool = False        # /docs and /openapi.json list every route: off unless developing
    chat_per_minute: int = 12     # questions per student (or address) per minute
    quiz_per_minute: int = 6      # quiz requests per student per minute (the quiz model is slow)
    max_upload_mb: int = 50

    # --- daily backup (app/backup.py) ---
    backup_enabled: bool = True
    backup_keep_days: int = 14
    backup_dir: str = ""          # empty: data/backups. Another disk or a synced folder is safer.
    general_answers: bool = True  # questions outside the documents: answer from the model's own knowledge, labelled as such
    verify_answers: bool = True  # check each answer sentence against the passages (app/verify.py)
    search_mode: str = "hybrid"  # embeddings + keywords (BM25); "semantic" = embeddings only (old)
    min_score: float = 0.45  # below this similarity, the assistant proposes a ticket
    chunk_size: int = 800
    chunk_overlap: int = 150
    admin_token: str = "change-me"

    # --- student sign-in with an emailed code (app/auth.py) ---
    require_login: bool = True
    allowed_email_domains: str = ""  # e.g. "emsi-edu.ma"; empty = any address
    session_secret: str = ""         # empty = random secret kept in data/secret.key
    auth_show_code: bool = False     # demo only: show the code on screen when the email cannot be sent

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
