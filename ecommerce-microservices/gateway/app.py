"""API Gateway (Spring Cloud Gateway equivalent): single entry point that routes /<prefix>/** to the matching
service via Consul discovery, with client-side load balancing, retries, a circuit breaker, rate limiting,
CORS, correlation ids and blocking of internal endpoints.

    /user/api/users/...  ->  user-service    /api/users/...      (StripPrefix=1)
    /product/products    ->  product-service /products
"""
import asyncio
import logging
import os
import time
from collections import defaultdict, deque
from pathlib import Path

import httpx
from fastapi import Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from common.app_factory import create_app
from common.config import Settings
from common.discovery import ServiceResolver
from common.logging_utils import request_id_var
from common.resilience import CircuitBreaker

log = logging.getLogger("gateway")
settings = Settings("gateway", 8091)

ROUTES = {
    "user": "user-service",
    "product": "product-service",
    "order": "order-service",
    "review": "review-service",
}
HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
              "transfer-encoding", "upgrade", "host", "content-length"}
STRIP_FROM_RESPONSE = HOP_BY_HOP | {"content-encoding"}
IDEMPOTENT = {"GET", "HEAD", "PUT", "DELETE", "OPTIONS"}
ATTEMPTS = 3
MAX_PRODUCT_IMAGE_REQUEST_SIZE = 5 * 1024 * 1024 + 64 * 1024

resolver = ServiceResolver(settings)
http = httpx.AsyncClient(timeout=10.0, follow_redirects=False)
breakers = defaultdict(lambda: None)
for _svc in ROUTES.values():
    breakers[_svc] = CircuitBreaker(_svc, failure_threshold=5, recovery_timeout=15.0)


class RateLimiter:
    """Sliding-window limiter per client IP (in-memory; use Redis if the gateway is scaled out)."""

    def __init__(self, limit: int, window: float = 60.0):
        self.limit, self.window = limit, window
        self.hits = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        q = self.hits[key]
        while q and q[0] <= now - self.window:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(now)
        return True


limiter = RateLimiter(int(os.environ.get("RATE_LIMIT_PER_MINUTE", "300")))


async def shutdown() -> None:
    await http.aclose()


app = create_app(settings, "API Gateway", shutdown=shutdown, register=False)
app.add_middleware(CORSMiddleware, allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
                   allow_methods=["*"], allow_headers=["*"], expose_headers=["X-Request-ID"])
frontend_dir = Path(__file__).resolve().parents[1] / "frontend"
app.mount("/assets", StaticFiles(directory=frontend_dir), name="frontend-assets")


@app.get("/", tags=["ops"])
async def index():
    return FileResponse(frontend_dir / "index.html")


@app.get("/admin", tags=["ops"])
async def admin():
    return FileResponse(frontend_dir / "admin.html")


@app.get("/admin/transactions", tags=["ops"])
async def admin_transactions():
    return FileResponse(frontend_dir / "transactions.html")


@app.get("/routes", tags=["ops"])
async def routes_status():
    out = {}
    for prefix, service in ROUTES.items():
        out[prefix] = {"service": service, "circuit": breakers[service].state,
                       "instances": await resolver.ainstances(service, refresh=True, client=http)}
    return out


@app.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"], include_in_schema=False)
async def proxy(full_path: str, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    if not limiter.allow(client_ip):
        return JSONResponse(status_code=429, content={"detail": "Too many requests"}, headers={"Retry-After": "60"})

    segments = [s for s in full_path.split("/") if s]  # also normalises trailing / double slashes
    if not segments or segments[0] not in ROUTES:
        return JSONResponse(status_code=404, content={"detail": "No route for this path", "routes": list(ROUTES)})
    service, rest_segments = ROUTES[segments[0]], segments[1:]
    if any(s.lower() in {"internal", ".", ".."} for s in rest_segments):
        return JSONResponse(status_code=403, content={"detail": "Forbidden"})
    rest = "/" + "/".join(rest_segments)

    breaker = breakers[service]
    if not breaker.allow():
        return JSONResponse(status_code=503, headers={"Retry-After": "15"},
                            content={"detail": f"{service} temporarily unavailable (circuit open)"})

    is_product_image_upload = (
        request.method == "POST"
        and len(rest_segments) == 3
        and rest_segments[0] == "products"
        and rest_segments[1].isdigit()
        and rest_segments[2] == "image"
    )
    if is_product_image_upload:
        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit() and int(content_length) > MAX_PRODUCT_IMAGE_REQUEST_SIZE:
            return JSONResponse(status_code=413, content={"detail": "Image upload request is too large"})
        chunks = bytearray()
        async for chunk in request.stream():
            if len(chunks) + len(chunk) > MAX_PRODUCT_IMAGE_REQUEST_SIZE:
                return JSONResponse(status_code=413, content={"detail": "Image upload request is too large"})
            chunks.extend(chunk)
        body = bytes(chunks)
    else:
        body = await request.body()
    headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP_BY_HOP}
    headers["X-Request-ID"] = request_id_var.get()
    headers["X-Forwarded-For"] = client_ip
    headers["X-Forwarded-Prefix"] = "/" + segments[0]
    params = request.query_params.multi_items()
    retry_unsafe = request.method in IDEMPOTENT

    for attempt in range(ATTEMPTS):
        urls = await resolver.ainstances(service, refresh=attempt > 0, client=http)
        if not urls:
            break
        target = resolver.pick(service, urls)  # round-robin; a retry lands on another instance
        try:
            upstream = await http.request(request.method, target + rest, params=params, content=body, headers=headers)
        except httpx.ConnectError as exc:
            log.warning("%s unreachable at %s (%s)", service, target, exc)
        except httpx.TransportError as exc:
            log.warning("%s transport error at %s: %s", service, target, type(exc).__name__)
            if not retry_unsafe:
                break
        else:
            if upstream.status_code in (502, 503, 504) and retry_unsafe and attempt < ATTEMPTS - 1:
                log.warning("%s answered %s from %s; retrying", service, upstream.status_code, target)
            else:
                breaker.failure() if upstream.status_code >= 500 else breaker.success()
                out = {k: v for k, v in upstream.headers.items() if k.lower() not in STRIP_FROM_RESPONSE}
                return Response(content=upstream.content, status_code=upstream.status_code, headers=out)
        await asyncio.sleep(0.1 * 2 ** attempt)

    breaker.failure()
    return JSONResponse(status_code=503, content={"detail": f"{service} is unavailable"}, headers={"Retry-After": "5"})
