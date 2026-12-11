"""Service discovery on top of Consul (the Eureka equivalent).

* Registration  - each service registers itself (with an HTTP health check) and de-registers on shutdown.
* ServiceResolver - looks up healthy instances and round-robins between them (client-side load balancing,
  the same idea as Spring Cloud's `lb://SERVICE-NAME`).

For running without Consul, set e.g. PRODUCT_SERVICE_URL=http://localhost:8081 to pin a service.
"""
import itertools
import logging
import os
import socket
import threading
import time
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

import httpx

from common.config import Settings

log = logging.getLogger("discovery")


class Registration:
    def __init__(self, settings: Settings):
        self.s = settings
        self.host = settings.advertise_host or self._local_ip()
        self.service_id = f"{settings.service_name}-{socket.gethostname()}-{settings.port}"
        self._stop = threading.Event()
        self._registered = False
        self._thread: Optional[threading.Thread] = None

    @staticmethod
    def _local_ip() -> str:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"

    def _payload(self) -> dict:
        return {
            "ID": self.service_id,
            "Name": self.s.service_name,
            "Address": self.host,
            "Port": self.s.port,
            "Check": {
                "HTTP": f"http://{self.host}:{self.s.port}/health",
                "Interval": "10s",
                "Timeout": "3s",
                "DeregisterCriticalServiceAfter": "1m",
            },
        }

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                r = httpx.put(f"{self.s.consul_url}/v1/agent/service/register", json=self._payload(), timeout=3.0)
                r.raise_for_status()
                if not self._registered:
                    log.info("registered in Consul as %s (%s:%s)", self.service_id, self.host, self.s.port)
                self._registered = True
                self._stop.wait(30)  # re-register periodically: survives a Consul restart
            except httpx.HTTPError as exc:
                self._registered = False
                log.warning("Consul registration failed (%s); retrying in 3s", exc)
                self._stop.wait(3)

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="consul-registration", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._registered:
            try:
                httpx.put(f"{self.s.consul_url}/v1/agent/service/deregister/{self.service_id}", timeout=2.0)
                log.info("de-registered %s", self.service_id)
            except httpx.HTTPError:
                pass


class ServiceResolver:
    def __init__(self, settings: Settings, ttl: float = 5.0):
        self.s = settings
        self.ttl = ttl
        self._cache: Dict[str, Tuple[float, List[str]]] = {}
        self._counters: Dict[str, itertools.count] = defaultdict(itertools.count)
        self._lock = threading.Lock()

    @staticmethod
    def _override(name: str) -> Optional[List[str]]:
        value = os.environ.get(name.upper().replace("-", "_") + "_URL")
        return [value.rstrip("/")] if value else None

    @staticmethod
    def _parse(entries: list) -> List[str]:
        urls = []
        for e in entries:
            svc = e["Service"]
            host = svc.get("Address") or e["Node"]["Address"]
            urls.append(f"http://{host}:{svc['Port']}")
        return sorted(urls)

    def _fresh(self, name: str) -> Optional[List[str]]:
        with self._lock:
            entry = self._cache.get(name)
            return entry[1] if entry and entry[0] > time.monotonic() else None

    def _stale(self, name: str) -> List[str]:
        with self._lock:
            entry = self._cache.get(name)
            return entry[1] if entry else []

    def _store(self, name: str, urls: List[str]) -> List[str]:
        with self._lock:
            self._cache[name] = (time.monotonic() + self.ttl, urls)
        return urls

    def _url(self, name: str) -> str:
        return f"{self.s.consul_url}/v1/health/service/{name}"

    def instances(self, name: str, refresh: bool = False) -> List[str]:
        override = self._override(name)
        if override:
            return override
        if not self.s.discovery_enabled:
            return []
        if not refresh:
            cached = self._fresh(name)
            if cached is not None:
                return cached
        try:
            r = httpx.get(self._url(name), params={"passing": "true"}, timeout=2.0)
            r.raise_for_status()
            return self._store(name, self._parse(r.json()))
        except httpx.HTTPError as exc:
            log.warning("Consul lookup for %s failed: %s", name, exc)
            return self._stale(name)

    async def ainstances(self, name: str, refresh: bool = False, client: Optional[httpx.AsyncClient] = None) -> List[str]:
        override = self._override(name)
        if override:
            return override
        if not self.s.discovery_enabled:
            return []
        if not refresh:
            cached = self._fresh(name)
            if cached is not None:
                return cached
        try:
            c = client or httpx.AsyncClient(timeout=2.0)
            try:
                r = await c.get(self._url(name), params={"passing": "true"}, timeout=2.0)
            finally:
                if client is None:
                    await c.aclose()
            r.raise_for_status()
            return self._store(name, self._parse(r.json()))
        except httpx.HTTPError as exc:
            log.warning("Consul lookup for %s failed: %s", name, exc)
            return self._stale(name)

    def pick(self, name: str, urls: List[str]) -> str:
        """Round-robin load balancing."""
        with self._lock:
            i = next(self._counters[name])
        return urls[i % len(urls)]
