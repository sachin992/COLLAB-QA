from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone


@dataclass
class CircuitBreaker:
    failure_threshold: int = 5
    cooldown_seconds: int = 60
    consecutive_failures: int = 0
    state: str = "closed"
    opened_at: datetime | None = None
    half_open_in_flight: bool = field(default=False)

    def can_attempt(self) -> bool:
        if self.state == "closed":
            return True
        if self.state == "open":
            if self.opened_at is None:
                return False
            if datetime.now(tz=timezone.utc) - self.opened_at >= timedelta(seconds=self.cooldown_seconds):
                self.state = "half_open"
                self.half_open_in_flight = False
                return True
            return False
        if self.state == "half_open":
            if self.half_open_in_flight:
                return False
            self.half_open_in_flight = True
            return True
        return False

    def on_success(self) -> None:
        self.consecutive_failures = 0
        self.state = "closed"
        self.opened_at = None
        self.half_open_in_flight = False

    def on_failure(self) -> None:
        self.consecutive_failures += 1
        if self.state == "half_open" or self.consecutive_failures >= self.failure_threshold:
            self.state = "open"
            self.opened_at = datetime.now(tz=timezone.utc)
        self.half_open_in_flight = False
