"""Resilient service-to-service HTTP client: discovery + load balancing + timeout + retry/backoff + circuit breaker."""
import logging
import time
from typing import Dict, Optional

import httpx

from common.config import Settings
from common.discovery import ServiceResolver
from common.logging_utils import request_id_var
from common.resilience import CircuitBreaker, ServiceUnavailable

log = logging.getLogger("http-client")
IDEMPOTENT = {"GET", "HEAD", "PUT", "DELETE", "OPTIONS"}


class ServiceClient:
    def __init__(self, settings: Settings, timeout: float = 3.0, retries: int = 3, backoff: float = 0.2):
        self.resolver = ServiceResolver(settings)
        self.retries = retries
        self.backoff = backoff
        self._http = httpx.Client(timeout=timeout)
        self._breakers: Dict[str, CircuitBreaker] = {}

    def breaker(self, service: str) -> CircuitBreaker:
        return self._breakers.setdefault(service, CircuitBreaker(service))

    def call(self, service: str, method: str, path: str, *, json=None, params=None,
             headers: Optional[dict] = None) -> httpx.Response:
        method = method.upper()
        br = self.breaker(service)
        if not br.allow():
            raise ServiceUnavailable(f"circuit open for {service}")
        hdrs = {"X-Request-ID": request_id_var.get(), **(headers or {})}
        last_error = "unknown error"
        for attempt in range(self.retries):
            urls = self.resolver.instances(service, refresh=attempt > 0)
            if not urls:
                br.failure()
                raise ServiceUnavailable(f"no healthy instances of {service}")
            base = self.resolver.pick(service, urls)  # next attempt hits a different instance
            retry_ok = True
            try:
                resp = self._http.request(method, base + path, json=json, params=params, headers=hdrs)
                if resp.status_code < 500:
                    br.success()
                    return resp
                last_error = f"HTTP {resp.status_code} from {base}"
                retry_ok = method in IDEMPOTENT
                if not retry_ok or attempt == self.retries - 1:
                    br.failure()
                    return resp
            except httpx.ConnectError as exc:  # request never reached the server: always safe to retry
                last_error = f"connect error to {base}: {exc}"
            except httpx.TransportError as exc:  # timeout etc.: only retry idempotent calls
                last_error = f"{type(exc).__name__} calling {base}"
                retry_ok = method in IDEMPOTENT
            if not retry_ok:
                break
            log.warning("%s %s%s failed (%s); retry %d/%d", method, service, path, last_error, attempt + 1, self.retries)
            time.sleep(self.backoff * 2 ** attempt)
        br.failure()
        raise ServiceUnavailable(f"{service} unavailable: {last_error}")
