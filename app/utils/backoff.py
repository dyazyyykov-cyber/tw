from dataclasses import dataclass


@dataclass
class ExponentialBackoff:
    base_seconds: float = 2
    max_seconds: float = 60
    factor: float = 2
    attempt: int = 0

    def next_delay(self) -> float:
        delay = min(self.base_seconds * (self.factor**self.attempt), self.max_seconds)
        self.attempt += 1
        return delay

    def reset(self) -> None:
        self.attempt = 0
