"""Ограничение частоты в памяти процесса."""

from __future__ import annotations

import ipaddress
import time
from collections import deque
from collections.abc import Callable, Mapping


class SlidingWindow:
    def __init__(self, limit: int, seconds: float, clock: Callable[[], float] = time.monotonic):
        self.limit, self.seconds, self._clock = limit, seconds, clock
        self._hits: dict[str, deque[float]] = {}

    def _fresh(self, key: str) -> deque[float]:
        hits = self._hits.get(key, deque())
        while hits and hits[0] <= self._clock() - self.seconds:
            hits.popleft()
        if not hits:
            self._hits.pop(key, None)
        return hits

    def retry_after(self, key: str) -> int:
        """0, если можно; иначе через сколько секунд освободится место."""
        hits = self._fresh(key)
        if len(hits) < self.limit:
            return 0
        return max(1, round(hits[-self.limit] + self.seconds - self._clock()))

    def hit(self, key: str) -> None:
        hits = self._fresh(key)
        hits.append(self._clock())
        self._hits[key] = hits

    def sweep(self) -> None:
        for key in list(self._hits):
            self._fresh(key)


def client_key(peer: str | None, headers: Mapping[str, str], trusted_header: str | None) -> str:
    """IP игрока. Заголовку верим, только если он указан в настройках."""
    for raw in ((headers.get(trusted_header) if trusted_header else None), peer):
        try:
            address = ipaddress.ip_address((raw or "").strip())
        except ValueError:
            continue
        if address.version == 6:
            if address.ipv4_mapped:
                return str(address.ipv4_mapped)
            # У одного абонента целая сеть /64
            return str(ipaddress.ip_network(f"{address}/64", strict=False))
        return str(address)
    return "unknown"
