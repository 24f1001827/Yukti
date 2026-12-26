from dotenv import load_dotenv
import os

load_dotenv()

def normalize_database_url(raw_url: str | None) -> str | None:
    """Normalize managed Postgres URLs (Neon/Supabase/Railway/Render) to SQLAlchemy psycopg v3 driver."""
    if not raw_url:
        return raw_url
    url = raw_url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


GROQ_API_KEY = os.getenv("GROQ_API_KEY")
DATABASE_URL = normalize_database_url(os.getenv("DATABASE_URL"))
E2B_API_KEY = os.getenv("E2B_API_KEY")
MLFLOW_TRACKING_URI = os.getenv("MLFLOW_TRACKING_URI")
SECRET_KEY = os.getenv("SECRET_KEY")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173")
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
]
RUN_SCHEDULER = os.getenv("RUN_SCHEDULER", "false").lower() == "true"
SCHEDULER_TIMEZONE = os.getenv("SCHEDULER_TIMEZONE", "Asia/Kolkata")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", str(FRONTEND_URL.startswith("https://"))).lower() == "true"
ALLOW_REGISTRATION = os.getenv("ALLOW_REGISTRATION", "false").lower() == "true"
INITIAL_ADMIN_EMAIL = os.getenv("INITIAL_ADMIN_EMAIL", "").strip().lower()
INITIAL_ADMIN_PASSWORD = os.getenv("INITIAL_ADMIN_PASSWORD", "")
INITIAL_ADMIN_NAME = os.getenv("INITIAL_ADMIN_NAME", "Administrator").strip()
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "groq").strip().lower()
LLM_MODEL = os.getenv("LLM_MODEL", "").strip()
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")

# Retraining thresholds
RETRAIN_NEW_DATA_THRESHOLD = float(os.getenv("RETRAIN_NEW_DATA_THRESHOLD", "0.08"))
RETRAIN_ERROR_THRESHOLD = float(os.getenv("RETRAIN_ERROR_THRESHOLD", "0.20"))
RETRAIN_DRIFT_THRESHOLD = float(os.getenv("RETRAIN_DRIFT_THRESHOLD", "0.50"))
MIN_RECORDS_TO_TRAIN = int(os.getenv("MIN_RECORDS_TO_TRAIN", "30"))

# Operational limits
TRAINING_STALE_MINUTES = int(os.getenv("TRAINING_STALE_MINUTES", "30"))
AUTH_RATE_LIMIT_PER_MINUTE = int(os.getenv("AUTH_RATE_LIMIT_PER_MINUTE", "20"))
DATA_DIR = os.getenv("DATA_DIR", "data")

# External Job Queue (Redis / RQ)
REDIS_URL = os.getenv("REDIS_URL", "").strip()
JOB_QUEUE_BACKEND = os.getenv("JOB_QUEUE_BACKEND", "auto").strip().lower()  # auto | redis | inline
JOB_QUEUE_NAME = os.getenv("JOB_QUEUE_NAME", "pricing-training").strip()

# Email / Outbound Delivery (HTTPS APIs work on Render Free where SMTP 587 is blocked)
BREVO_API_KEY = os.getenv("BREVO_API_KEY", "").strip()
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "").strip()
EMAIL_FROM_NAME = os.getenv("EMAIL_FROM_NAME", "Yukti Intelligence").strip()
SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").strip()
SMTP_FROM_EMAIL = os.getenv("SMTP_FROM_EMAIL", SMTP_USER or "alerts@yukti.local").strip()
SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() == "true"
EMAIL_NOTIFICATIONS_ENABLED = os.getenv(
    "EMAIL_NOTIFICATIONS_ENABLED",
    "true" if (BREVO_API_KEY or RESEND_API_KEY or SMTP_HOST) else "false",
).lower() == "true"

# Observability, Tracing & Error Reporting (all optional)
LOG_FORMAT = os.getenv("LOG_FORMAT", "text").strip().lower()  # text | json
SENTRY_DSN = os.getenv("SENTRY_DSN", "").strip()
SENTRY_TRACES_SAMPLE_RATE = float(os.getenv("SENTRY_TRACES_SAMPLE_RATE", "0.2"))
METRICS_TOKEN = os.getenv("METRICS_TOKEN", "").strip()
LANGCHAIN_TRACING_V2 = os.getenv("LANGCHAIN_TRACING_V2", "false").lower() == "true"
LANGCHAIN_API_KEY = os.getenv("LANGCHAIN_API_KEY", "").strip()
LANGCHAIN_PROJECT = os.getenv("LANGCHAIN_PROJECT", "yukti-pricing-platform").strip()

if LANGCHAIN_TRACING_V2 and LANGCHAIN_API_KEY:
    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ["LANGCHAIN_API_KEY"] = LANGCHAIN_API_KEY
    os.environ["LANGCHAIN_PROJECT"] = LANGCHAIN_PROJECT


def validate_runtime_config() -> None:
    """Fail fast on missing critical security/database settings."""
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL must be configured")
    if not SECRET_KEY or SECRET_KEY.startswith("replace-with"):
        raise RuntimeError("SECRET_KEY must be configured with a strong random secret")
