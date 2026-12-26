import httpx

from core.config import (
    ANTHROPIC_API_KEY,
    GOOGLE_API_KEY,
    GROQ_API_KEY,
    LLM_MODEL,
    LLM_PROVIDER,
    OPENAI_API_KEY,
)
from core.logger import get_logger

logger = get_logger(__name__)
_llm_instance = None
_active_model_name: str | None = None
_excluded_models: set[str] = set()

# Ranked preference order for Groq tool-calling production chat models
_GROQ_MODEL_PREFERENCES = [
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "meta-llama/llama-4-maverick-17b-128e-instruct",
    "meta-llama/llama-4-scout-17b-16e-instruct",
    "qwen/qwen3-32b",
    "llama-3.1-8b-instant",
    "llama-3.3-70b-versatile",
]

_NON_CHAT_KEYWORDS = (
    "whisper",
    "tts",
    "playai",
    "orpheus",
    "guard",
    "safeguard",
    "embed",
    "rerank",
    "vision-preview",
)


def resolve_effective_provider() -> str:
    """Resolve configured LLM_PROVIDER, or auto-select whichever provider API key is present."""
    key_map = {
        "groq": GROQ_API_KEY,
        "gemini": GOOGLE_API_KEY,
        "openai": OPENAI_API_KEY,
        "anthropic": ANTHROPIC_API_KEY,
    }
    if key_map.get(LLM_PROVIDER):
        # Guard against an OpenAI 'sk-...' key accidentally pasted into GROQ_API_KEY
        if LLM_PROVIDER == "groq" and GROQ_API_KEY and GROQ_API_KEY.strip().startswith("sk-") and not OPENAI_API_KEY:
            return "openai"
        return LLM_PROVIDER
    for prov, key in key_map.items():
        if key:
            return prov
    return LLM_PROVIDER


def _discover_groq_model(api_key: str) -> str:
    """Query Groq's /openai/v1/models endpoint to pick an active tool-capable model accessible to this key."""
    if LLM_MODEL and LLM_MODEL not in _excluded_models:
        return LLM_MODEL

    try:
        resp = httpx.get(
            "https://api.groq.com/openai/v1/models",
            headers={"Authorization": f"Bearer {api_key.strip()}"},
            timeout=4.0,
        )
        if resp.status_code == 200:
            payload = resp.json()
            available = [
                str(item.get("id"))
                for item in (payload.get("data") or [])
                if item.get("id") and item.get("active", True) is not False
            ]
            available_set = set(available) - _excluded_models
            for preferred in _GROQ_MODEL_PREFERENCES:
                if preferred in available_set:
                    logger.info(f"Selected active Groq model: {preferred}")
                    return preferred

            # Fallback to any active chat model returned by Groq
            for mid in sorted(available_set):
                low = mid.lower()
                if not any(skip in low for skip in _NON_CHAT_KEYWORDS):
                    logger.info(f"Selected discovered Groq model: {mid}")
                    return mid
    except Exception as exc:
        logger.warning(f"Groq model discovery check skipped ({exc}); using preference fallback")

    for candidate in _GROQ_MODEL_PREFERENCES:
        if candidate not in _excluded_models:
            return candidate
    return "llama-3.1-8b-instant"


def get_active_model_name() -> str | None:
    return _active_model_name


def invalidate_llm_cache(failed_model: str | None = None) -> None:
    """Exclude a deprecated/404 model and clear the cached client so the next call picks a working model."""
    global _llm_instance, _active_model_name
    model_to_ban = failed_model or _active_model_name
    if model_to_ban:
        _excluded_models.add(model_to_ban)
        logger.warning(f"Excluded unavailable LLM model '{model_to_ban}'; will retry with next available model")
    _llm_instance = None
    _active_model_name = None


def get_llm():
    """Return a cached LangChain chat model for the effective LLM provider."""
    global _llm_instance, _active_model_name
    if _llm_instance is not None:
        return _llm_instance

    provider = resolve_effective_provider()

    if provider == "groq":
        from langchain_groq import ChatGroq

        model_id = _discover_groq_model(GROQ_API_KEY or "")
        _active_model_name = model_id
        _llm_instance = ChatGroq(model=model_id, api_key=GROQ_API_KEY)
    elif provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        model_id = LLM_MODEL if (LLM_MODEL and LLM_MODEL not in _excluded_models) else "gemini-2.5-flash"
        _active_model_name = model_id
        _llm_instance = ChatGoogleGenerativeAI(model=model_id, api_key=GOOGLE_API_KEY)
    elif provider == "openai":
        from langchain_openai import ChatOpenAI

        api_key = OPENAI_API_KEY or GROQ_API_KEY
        model_id = LLM_MODEL if (LLM_MODEL and LLM_MODEL not in _excluded_models) else "gpt-4o-mini"
        _active_model_name = model_id
        _llm_instance = ChatOpenAI(model=model_id, api_key=api_key)
    elif provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        model_id = LLM_MODEL if (LLM_MODEL and LLM_MODEL not in _excluded_models) else "claude-sonnet-4-6"
        _active_model_name = model_id
        _llm_instance = ChatAnthropic(model=model_id, api_key=ANTHROPIC_API_KEY)
    else:
        logger.warning(f"Unknown LLM_PROVIDER '{provider}', falling back to Groq")
        from langchain_groq import ChatGroq

        model_id = _discover_groq_model(GROQ_API_KEY or "")
        _active_model_name = model_id
        _llm_instance = ChatGroq(model=model_id, api_key=GROQ_API_KEY)

    return _llm_instance
