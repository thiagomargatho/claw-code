"""Limite de tentativas de login.

Janela deslizante em memória. É suficiente para um servidor único, que é o
cenário de deploy documentado. Com mais de uma réplica da API cada processo
teria a própria contagem — nesse cenário isto precisa migrar para Redis, e o
ponto de troca é só esta classe.
"""

import time
from collections import defaultdict, deque


class SlidingWindowLimiter:
    def __init__(self, max_attempts: int, window_seconds: int) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str, now: float) -> deque[float]:
        hits = self._hits[key]
        limite = now - self.window_seconds
        while hits and hits[0] < limite:
            hits.popleft()
        return hits

    def check(self, key: str) -> bool:
        """True se a tentativa é permitida. Não consome cota."""
        return len(self._prune(key, time.monotonic())) < self.max_attempts

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        self._prune(key, now).append(now)

    def reset(self, key: str) -> None:
        """Chamado após login bem-sucedido: quem acertou a senha não é atacante."""
        self._hits.pop(key, None)

    def retry_after(self, key: str) -> int:
        hits = self._prune(key, time.monotonic())
        if len(hits) < self.max_attempts:
            return 0
        return max(1, int(self.window_seconds - (time.monotonic() - hits[0])))
