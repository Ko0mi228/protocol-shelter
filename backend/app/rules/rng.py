"""Детерминированная случайность на HMAC.

Не random.Random: его результат зависит от версии Python, а состояние можно
восстановить по увиденным картам и предсказать чужие.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Sequence
from typing import TypeVar

T = TypeVar("T")


def derive(key: bytes, *parts: object) -> bytes:
    message = json.dumps(parts, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hmac.new(key, message.encode("utf-8"), hashlib.sha256).digest()


class Stream:
    def __init__(self, key: bytes):
        self._key, self._counter = key, 0

    def _next64(self) -> int:
        block = hmac.new(self._key, self._counter.to_bytes(8, "big"), hashlib.sha256).digest()
        self._counter += 1
        return int.from_bytes(block[:8], "big")

    def below(self, limit: int) -> int:
        """Равномерно 0..limit-1, без перекоса от остатка."""
        if limit <= 0:
            raise ValueError("limit должен быть больше 0")
        ceiling = 2**64 - 2**64 % limit
        while (value := self._next64()) >= ceiling:
            pass
        return value % limit

    def between(self, low: int, high: int) -> int:
        return low + self.below(high - low + 1)

    def choice(self, items: Sequence[T]) -> T:
        return items[self.below(len(items))]

    def weighted(self, items: Sequence[T], weights: Sequence[int]) -> T:
        point = self.below(sum(weights))
        for item, weight in zip(items, weights, strict=True):
            if point < weight:
                return item
            point -= weight
        raise AssertionError("недостижимо")
