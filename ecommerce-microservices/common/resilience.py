"""Circuit breaker (Resilience4j / Hystrix equivalent)."""
import logging
import threading
import time

log = logging.getLogger("resilience")


class ServiceUnavailable(Exception):
    """Raised when a downstream service cannot be reached (no instances, retries exhausted, circuit open)."""


class CircuitBreaker:
    CLOSED, OPEN, HALF_OPEN = "CLOSED", "OPEN", "HALF_OPEN"

    def __init__(self, name: str, failure_threshold: int = 5, recovery_timeout: float = 15.0, clock=time.monotonic):
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self._clock = clock
        self._lock = threading.Lock()
        self.state = self.CLOSED
        self._failures = 0
        self._opened_at = 0.0
        self._probe_in_flight = False

    def allow(self) -> bool:
        with self._lock:
            if self.state == self.CLOSED:
                return True
            if self.state == self.OPEN:
                if self._clock() - self._opened_at >= self.recovery_timeout:
                    self.state = self.HALF_OPEN
                    self._probe_in_flight = True  # let exactly one trial request through
                    log.info("circuit %s -> HALF_OPEN", self.name)
                    return True
                return False
            if not self._probe_in_flight:  # HALF_OPEN
                self._probe_in_flight = True
                return True
            return False

    def success(self) -> None:
        with self._lock:
            if self.state != self.CLOSED:
                log.info("circuit %s -> CLOSED", self.name)
            self.state, self._failures, self._probe_in_flight = self.CLOSED, 0, False

    def failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self.state == self.HALF_OPEN or self._failures >= self.failure_threshold:
                if self.state != self.OPEN:
                    log.warning("circuit %s -> OPEN", self.name)
                self.state, self._opened_at, self._probe_in_flight = self.OPEN, self._clock(), False
