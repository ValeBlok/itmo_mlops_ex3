"""Пауза облака (circuit breaker) и ограничитель локальной модели."""
import asyncio
import time
from contextlib import asynccontextmanager

from . import config
from .llm import LLMError


class CloudBreaker:
    """closed → open(until) → half_open (ровно один пробный запрос) → closed / open."""

    def __init__(self):
        self.state = "closed"
        self.until = 0.0
        self.reason = ""
        self.probe_in_flight = False
        self.config_error: str | None = None
        self.counters = {"rate_limit": 0, "quota": 0, "server": 0, "timeout": 0, "network": 0,
                         "broken": 0, "auth": 0, "config": 0}
        self._lock = asyncio.Lock()

    async def acquire(self) -> tuple[bool, bool, str]:
        """→ (можно в облако, это пробный запрос, причина)."""
        async with self._lock:
            if self.state == "closed":
                return True, False, "cloud_default"
            if time.time() < self.until:
                return False, False, f"cloud_paused:{self.reason}"
            if self.probe_in_flight:
                return False, False, f"probe_in_flight:{self.reason}"
            self.probe_in_flight = True
            self.state = "half_open"
            return True, True, "probe"

    async def success(self):
        async with self._lock:
            self.state, self.reason, self.until = "closed", "", 0.0
            self.probe_in_flight = False
            self.config_error = None

    async def failure(self, err: LLMError):
        if err.kind == "rate_limit":
            pause = err.retry_after if err.retry_after is not None else config.PAUSE_RATE_LIMIT
        elif err.kind == "quota":
            pause = err.retry_after if err.retry_after is not None else config.PAUSE_QUOTA
        elif err.kind in ("auth", "config"):
            pause = config.PAUSE_CONFIG
        else:
            pause = config.PAUSE_ERROR
        async with self._lock:
            self.state = "open"
            self.until = time.time() + pause
            self.reason = err.kind
            self.probe_in_flight = False
            self.counters[err.kind] = self.counters.get(err.kind, 0) + 1
            if err.kind in ("auth", "config"):
                self.config_error = f"Ошибка настройки облака: HTTP {err.status} {err.detail}".strip()

    async def release_probe(self):
        """Пробный запрос не состоялся (отмена) — вернуть право на пробу."""
        async with self._lock:
            if self.state == "half_open":
                self.state = "open"
                self.probe_in_flight = False

    async def reset(self):
        await self.success()

    def snapshot(self) -> dict:
        left = max(0.0, self.until - time.time()) if self.state != "closed" else 0.0
        return {"state": self.state, "reason": self.reason, "pause_left_s": round(left, 1),
                "probe_in_flight": self.probe_in_flight, "config_error": self.config_error,
                "failures": dict(self.counters)}


class LocalBusy(Exception):
    pass


class LocalGate:
    """Один слот генерации и одно место ожидания; сверх лимита — LocalBusy (→ search_only)."""

    def __init__(self, slots: int = 1, queue: int = 1):
        self._sem = asyncio.Semaphore(slots)
        self._max = slots + queue
        self._inside = 0

    @asynccontextmanager
    async def enter(self, wait_timeout: float):
        if self._inside >= self._max:
            raise LocalBusy()
        self._inside += 1
        try:
            try:
                await asyncio.wait_for(self._sem.acquire(), wait_timeout)
            except asyncio.TimeoutError as e:
                raise LocalBusy() from e
            try:
                yield
            finally:
                self._sem.release()
        finally:
            self._inside -= 1


breaker = CloudBreaker()
local_gate = LocalGate()
