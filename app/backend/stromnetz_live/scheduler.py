"""Asynchroner Poll-Scheduler mit Fehlerisolation und Backoff."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Awaitable, Callable

import httpx

from .config import SOURCE_SPECS, VERSION, Settings
from .store import Store
from .sources import dwd, energy_charts, weather

logger = logging.getLogger("stromnetz_live.scheduler")

Fetcher = Callable[[httpx.AsyncClient, float], Awaitable[dict[str, Any]]]

DEFAULT_FETCHERS: dict[str, Fetcher] = {
    "power": energy_charts.fetch_power,
    "price": energy_charts.fetch_price,
    "flows": energy_charts.fetch_flows,
    "forecast": energy_charts.fetch_forecast,
    "signal": energy_charts.fetch_signal,
    "freq": energy_charts.fetch_freq,
    "dwd": dwd.fetch_dwd,
    "weather": weather.fetch_weather,
}


class Scheduler:
    def __init__(
        self,
        settings: Settings,
        store: Store,
        fetchers: dict[str, Fetcher] | None = None,
    ) -> None:
        self.settings = settings
        self.store = store
        self.fetchers = {**DEFAULT_FETCHERS, **(fetchers or {})}
        self._stop_event: asyncio.Event | None = None
        self._tasks: list[asyncio.Task[Any]] = []
        self._client: httpx.AsyncClient | None = None
        self._retry_after: dict[str, float] = {}

    async def start(self) -> None:
        if not self.settings.scheduler_enabled or self._tasks:
            return
        self._stop_event = asyncio.Event()
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self.settings.http_timeout),
            headers={
                "User-Agent": self.settings.user_agent,
                "Accept": "application/json, text/plain, */*",
            },
            follow_redirects=True,
        )
        for source in SOURCE_SPECS:
            task = asyncio.create_task(self._loop(source), name=f"stromnetz-live-{source}")
            self._tasks.append(task)
        logger.info("Scheduler gestartet (%s Quellen)", len(SOURCE_SPECS))

    async def stop(self) -> None:
        self._stop_event_set()
        tasks, self._tasks = self._tasks, []
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        if self._client is not None:
            try:
                await self._client.aclose()
            except Exception:  # pragma: no cover
                pass
            self._client = None

    def _stop_event_set(self) -> None:
        if self._stop_event is not None:
            self._stop_event.set()

    async def refresh(self, source: str) -> bool:
        fetcher = self.fetchers[source]
        client = self._client
        if client is None:
            client = httpx.AsyncClient(
                timeout=httpx.Timeout(self.settings.http_timeout),
                headers={"User-Agent": self.settings.user_agent},
                follow_redirects=True,
            )
            owns_client = True
        else:
            owns_client = False
        try:
            payload = await fetcher(client, time.time())
            self.store.save_success(source, payload, time.time())
            self._retry_after.pop(source, None)
            logger.info("Quelle %s aktualisiert", source)
            return True
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            message = f"{type(exc).__name__}: {exc}"
            retry_after = getattr(exc, "retry_after", None)
            if retry_after:
                self._retry_after[source] = float(retry_after)
            logger.warning("Quelle %s fehlgeschlagen: %s", source, message)
            self.store.save_failure(source, message, time.time())
            return False
        finally:
            if owns_client:
                await client.aclose()

    async def _loop(self, source: str) -> None:
        spec = SOURCE_SPECS[source]
        interval = max(2, int(spec["interval"]))
        failures = 0
        while self._stop_event is not None and not self._stop_event.is_set():
            ok = await self.refresh(source)
            if ok:
                failures = 0
                delay = interval
            else:
                failures += 1
                if source == "freq":
                    # Schneller erster Retry, danach sanftes Backoff bis 120 s.
                    delay = min(max(10, interval // 2) * failures, 120)
                elif failures == 1:
                    # Nach einem einzelnen Fehler (z. B. Kaltstart-Reset) schnell nachfassen.
                    delay = 15
                else:
                    delay = min(interval * (2 ** min(failures - 2, 3)), 300)
                retry_after = self._retry_after.get(source)
                if retry_after:
                    delay = max(delay, min(retry_after, 300))
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=delay)
            except asyncio.TimeoutError:
                pass


__all__ = ["Scheduler", "DEFAULT_FETCHERS", "VERSION"]
