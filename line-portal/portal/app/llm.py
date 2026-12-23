"""OpenAI-совместимый клиент (llm7.io, Ollama, cloud-mock). Одна попытка, без автоповторов."""
import asyncio
import re
import time
from email.utils import parsedate_to_datetime

import httpx

from . import config


class LLMError(Exception):
    """kind: rate_limit | quota | server | timeout | network | broken | auth | config | busy"""

    def __init__(self, kind: str, status: int | None = None, retry_after: float | None = None, detail: str = ""):
        super().__init__(f"{kind} {status or ''} {detail}".strip())
        self.kind, self.status, self.retry_after, self.detail = kind, status, retry_after, detail


def parse_retry_after(value) -> float | None:
    """Retry-After: секунды или HTTP-дата."""
    if value is None:
        return None
    value = str(value).strip()
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
    except (TypeError, ValueError):
        return None


def classify(resp: httpx.Response) -> LLMError:
    try:
        body = resp.json()
    except ValueError:
        body = {}
    err = body.get("error") if isinstance(body, dict) else None
    if not isinstance(err, dict):
        err = {}
    code, etype = str(err.get("code") or ""), str(err.get("type") or "")
    retry_after = (parse_retry_after(resp.headers.get("Retry-After"))
                   or parse_retry_after(err.get("retry_after"))
                   or (parse_retry_after(body.get("retry_after")) if isinstance(body, dict) else None))
    is_quota = code in config.CLOUD_QUOTA_CODES or etype in config.CLOUD_QUOTA_CODES
    s = resp.status_code
    if s == 429:
        return LLMError("quota" if is_quota else "rate_limit", s, retry_after, code)
    if s in (401, 403):
        return LLMError("quota" if is_quota else "auth", s, retry_after, code)
    if s == 404 or code == "model_not_found":
        return LLMError("config", s, None, code or "model_not_found")
    if s >= 500:
        return LLMError("server", s, retry_after, code)
    if is_quota:
        return LLMError("quota", s, retry_after, code)
    return LLMError("config", s, None, code)


_THINK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def strip_think(text: str) -> str:
    text = _THINK.sub("", text)
    if "</think>" in text:
        text = text.split("</think>")[-1]
    if "<think>" in text:  # рассуждение не закрыто — финального ответа нет
        text = text.split("<think>")[0]
    return text.strip()


async def chat(base_url: str, api_key: str, model: str, messages: list[dict], timeout: float) -> str:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    payload = {"model": model, "messages": messages, "max_tokens": config.MAX_TOKENS,
               "temperature": 0.1, "stream": False}
    transport = httpx.AsyncHTTPTransport(retries=0)
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=min(5.0, timeout)),
                                     transport=transport) as client:
            resp = await asyncio.wait_for(
                client.post(base_url.rstrip("/") + "/chat/completions", json=payload, headers=headers), timeout)
    except (asyncio.TimeoutError, httpx.TimeoutException) as e:
        raise LLMError("timeout") from e
    except httpx.HTTPError as e:
        raise LLMError("network", detail=type(e).__name__) from e

    if resp.status_code != 200:
        raise classify(resp)
    try:
        content = resp.json()["choices"][0]["message"]["content"] or ""
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise LLMError("broken", 200, detail="bad_json") from e
    content = strip_think(content)
    if not content:
        raise LLMError("broken", 200, detail="empty_answer")
    return content
