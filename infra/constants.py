


# Fallback order: primary_llm (Groq) -> llm2 (Gemini)
GROQ_CHAT_MODEL = "openai/gpt-oss-20b"
GEMINI_CHAT_MODEL = "gemini-3.5-flash-lite"

LLM_TEMPERATURE = 1.0
LLM_TIMEOUT = 60  

# Local model: no API limits, and it's CPU-bound, so run one batch at a time
ELIGIBLE_EMBEDDING_SETTINGS = {
    "batch_size": 32,
    "max_concurrency": 1,
    "requests_per_minute": None,
    "tokens_per_minute": None,
    "max_retries": 1,
}

# gemini-embedding-001: kept below the reported free tier limits of
# 100 requests/min and 30k tokens/min. Check the real limits in AI Studio.
EXECUTIVE_EMBEDDING_SETTINGS = {
    "batch_size": 20,
    "max_concurrency": 2,
    "requests_per_minute": 80,
    "tokens_per_minute": 25_000,
    "max_retries": 5,
}

BATCH_BASE_RETRY_DELAY = 5.0                # seconds, first retry waits up to this long
BATCH_MAX_RETRY_DELAY = 60.0                # seconds, longest possible wait between retries
RATE_LIMIT_WINDOW = 60.0                    # seconds, the "per minute" window for the limits
CHARS_PER_TOKEN = 4                         # rough estimate: 1 token is about 4 characters


