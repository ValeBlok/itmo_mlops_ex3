"""Конфигурация портала из переменных окружения (ConfigMap + Secret)."""
import os


def _f(name: str, default: float) -> float:
    return float(os.getenv(name, default))


def _b(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).lower() in ("1", "true", "yes")


INSTANCE = os.getenv("INSTANCE", "portal")

CLOUD_ENABLED = _b("CLOUD_ENABLED", True)
CLOUD_BASE_URL = os.getenv("CLOUD_BASE_URL", "https://api.llm7.io/v1")
CLOUD_MODEL = os.getenv("CLOUD_MODEL", "default")
CLOUD_API_KEY = os.getenv("LLM7_API_KEY", "")  # пусто = анонимный бесплатный доступ
CLOUD_TIMEOUT = _f("CLOUD_TIMEOUT", 8)
CLOUD_QUOTA_CODES = {c.strip() for c in os.getenv("CLOUD_QUOTA_CODES", "quota_exceeded,insufficient_quota").split(",")}

LOCAL_BASE_URL = os.getenv("LOCAL_BASE_URL", "http://llm-local:11434/v1")
LOCAL_MODEL = os.getenv("LOCAL_MODEL", "line-local")
LOCAL_TIMEOUT = _f("LOCAL_TIMEOUT", 75)  # включая ожидание в очереди

MCP_URL = os.getenv("MCP_URL", "http://kb-mcp:8000/mcp")
MCP_TIMEOUT = _f("MCP_TIMEOUT", 3)

MAX_TOKENS = int(os.getenv("MAX_TOKENS", "160"))
CONTEXT_BUDGET = int(os.getenv("CONTEXT_BUDGET", "1500"))  # токенов на шаблон + вопрос + отрывки
MAX_EXCERPTS = int(os.getenv("MAX_EXCERPTS", "4"))
REQUIRE_CITATIONS = _b("REQUIRE_CITATIONS", True)

# Паузы облака (секунды)
PAUSE_RATE_LIMIT = _f("PAUSE_RATE_LIMIT", 60)   # 429 без Retry-After
PAUSE_QUOTA = _f("PAUSE_QUOTA", 1800)           # квота без известного времени восстановления
PAUSE_ERROR = _f("PAUSE_ERROR", 30)             # 5xx, таймаут, обрыв, испорченный ответ
PAUSE_CONFIG = _f("PAUSE_CONFIG", 300)          # 401/403/model_not_found — до проверки конфигурации

ADMIN_ENABLED = _b("ADMIN_ENABLED", False)      # сброс паузы — только для стенда испытаний

STATUS_ACTIVE = "Действует"
STATUS_ARCHIVE = "Архив"
STATUS_DRAFT = "Черновик"
