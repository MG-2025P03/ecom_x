# E-Commerce Platform – Python Microservices

Python (FastAPI) implementation of the lab *"Microservices-based web application development"*. The lab allows another
stack ("It is possible to use another technological stack"), so each Spring component is replaced by its Python/infra
equivalent:

| Lab (Spring) | This project |
|---|---|
| Spring Boot + Spring Data JPA | FastAPI + SQLAlchemy 2 + Pydantic |
| H2 / PostgreSQL | SQLite (users, orders, reviews) and **PostgreSQL** (products, in Docker) |
| Caffeine + `@Cacheable`/`@CacheEvict` | `cachetools` TTL cache with stats (`common/cache.py`) |
| Eureka | **Consul** (registration + health checks + client-side round-robin) |
| Spring Cloud Gateway (`lb://`) | Custom FastAPI gateway (`gateway/app.py`) |
| RabbitMQ + `@RabbitListener` | RabbitMQ + `pika` |
| Docker | One parameterised `Dockerfile` + `docker-compose.yml` |
| Config Server | Environment variables from a shared `.env` (12-factor), see *Limitations* |
| Hystrix / Resilience4j | Own circuit breaker + retry/backoff + timeouts + fallbacks |
| JWT + Spring Security | PyJWT, PBKDF2 password hashing, role checks in every service |

## Architecture

```mermaid
flowchart LR
  C[Client / Postman] -->|:8091| GW[API Gateway]
  GW -->|/user| US[User & Auth :8080]
  GW -->|/product| PS[Product :8081]
  GW -->|/order| OS[Order & Cart :8082]
  GW -->|/review| RS[Review :8083]
  OS -- REST + circuit breaker --> PS
  RS -- REST --> PS
  PS -- REST, fallback if down --> RS
  US & PS & OS & RS -. publish events .-> MQ[(RabbitMQ)]
  MQ -.-> NS[Notification :8084]
  PS --- PG[(PostgreSQL)]
  GW & US & PS & OS & RS -. register / look up .-> CO[(Consul)]
```

Only the gateway is published to the host. Services find each other through Consul, never through hard-coded hosts.

### Services

| Service | Port | Responsibilities |
|---|---|---|
| gateway | 8091 | routing `/<prefix>/**`, discovery, load balancing, retries, circuit breaker, rate limit, CORS, blocks `/internal` |
| user-service | 8080 | register, login (JWT), user CRUD, roles `CUSTOMER`/`ADMIN` |
| product-service | 8081 | product CRUD, search, cache, aggregate rating on product details, internal stock reserve/release |
| order-service | 8082 | cart, checkout, order tracking (status history), cancellation |
| review-service | 8083 | rate & review (one per user/product), rating summary |
| notification-service | 8084 | RabbitMQ consumer for `UserQueue`, `ProductQueue`, `OrderQueue`, `ReviewQueue` (prints to console) |

### Main flows

* **Auth** – `POST /user/api/users/login` returns a JWT (`sub`, `email`, `role`). Every service validates the token itself
  with the shared secret, so the gateway is not the only line of defence.
* **Product page** – `GET /product/products/{id}` → product-service reads DB/cache, then asks review-service for the rating
  summary through the resilient client. If reviews are down you still get the product (`"rating_available": false`).
* **Checkout** – order-service (1) loads the cart, (2) re-validates price and stock with product-service, (3) reserves
  stock with an *atomic conditional UPDATE* (`WHERE stock >= qty`, so no overselling), (4) stores the order and empties the
  cart. If anything fails after reservation, reservations are released (saga-style compensation). Cancelling an order also
  releases stock.
* **Events** – after a successful write, services publish an event *after* the HTTP response (FastAPI background task).
  Broker problems are logged and never break the request. The notification service consumes and prints them, e.g.
  `[NOTIFICATION][UserQueue] User added: 12, Demo User`.

## Run it

```bash
docker compose up --build                      # first start takes a few minutes
./scripts/demo.sh                              # scripted walk-through (needs curl + jq)
docker compose logs -f notification-service    # watch the events arrive
docker compose up -d --scale product-service=3 # horizontal scaling; Consul + gateway balance across replicas
```

The storefront UI is served by the gateway at **http://localhost:8091/**. It includes product search and categories,
sign-in/registration, a server-backed shopping bag, checkout, order tracking/cancellation, and product reviews. It uses
the gateway APIs directly, so the other services do not need to be exposed to the host. Sign in with
`john.kowalski@sampledomain.com` / `password123`, or create an account in the UI.

Other useful pages: API docs at http://localhost:8091/docs · Consul http://localhost:8500 · RabbitMQ
http://localhost:15672 (guest/guest) · gateway `GET /routes` shows the discovered instances and circuit state.

Without Docker (no Consul/RabbitMQ; services pinned by URL, events disabled):

```bash
python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
./scripts/run_local.sh          # gateway on http://localhost:8091, each service has /docs
```

Seed accounts: `admin@shop.example` / `admin12345` (ADMIN); the lab's ten sample users with password `password123`.
Ten sample products are seeded as well.

### Tests

```bash
pip install -r requirements.txt -r requirements-dev.txt
pytest
```

Unit/API tests use FastAPI's `TestClient`, temporary SQLite files, and a fake product service for the order and review
tests, so no infrastructure is needed. Postman: import `postman/ecommerce.postman_collection.json` and run the folders in
order (logins store tokens as collection variables; each request carries a status assertion).

## API cheat-sheet (through the gateway, `http://localhost:8091`)

| Method & path | Auth | Notes |
|---|---|---|
| `POST /user/api/users/register` · `/login` | – | login returns `access_token` |
| `GET /user/api/users/me` | user | |
| `GET/PUT/DELETE /user/api/users[/{id}]` | admin (self for get/put) | |
| `GET /product/products` | – | paginated, cached |
| `GET /product/products/search?q=&category=&min_price=&max_price=&sort=&order=` | – | |
| `GET /product/products/{id}` | – | includes rating summary |
| `POST/PUT/DELETE /product/products[/{id}]` | admin | evicts cache |
| `GET /product/products/cache/stats` | admin | hits / misses / hit rate |
| `GET /order/cart` · `POST /order/cart/items` · `DELETE /order/cart/items/{productId}` · `DELETE /order/cart` | user | |
| `POST /order/orders` | user | checkout |
| `GET /order/orders[?all=true]` · `GET /order/orders/{id}` | user (admin sees all) | status history = tracking |
| `PATCH /order/orders/{id}/status` | admin | `PLACED→CONFIRMED→SHIPPED→DELIVERED`, cancel from `PLACED/CONFIRMED` |
| `POST /order/orders/{id}/cancel` | owner/admin | releases stock |
| `POST /review/reviews` · `GET /review/reviews/mine` | user | one review per user & product (re-post updates) |
| `GET /review/reviews/product/{id}` · `/summary` | – | average + distribution |

## Lab concepts → where to find them

| # | Concept | Implementation |
|---|---|---|
| 1 | Basic microservice | `services/*/app.py` (routers → SQLAlchemy models → Pydantic schemas) |
| 2 | Persistence & caching | PostgreSQL for products; `common/cache.py`, used in `product_service` (`SLOW_QUERY_SECONDS=5` reproduces the lab's "first call is slow" demo) |
| 3 | Service discovery | `common/discovery.py` (Consul registration with health check, resolver with round-robin) |
| 4 | API gateway | `gateway/app.py` |
| 5 | Inter-service communication | REST (`common/http_client.py`) and RabbitMQ events (`common/messaging.py`, `notification_service`) |
| 6 | Containerisation | `Dockerfile`, `docker-compose.yml` |
| 7 | Centralised configuration | `common/config.py` + shared `.env` (see limitations) |
| 8 | AuthN/AuthZ | `common/security.py` (JWT, roles) |
| 9 | Resilience | `common/resilience.py` (circuit breaker), retries with exponential backoff, timeouts, fallback for ratings, compensation on checkout |
| 10 | Tracing | `X-Request-ID` generated at the gateway, propagated on every call, printed in every log line |
| 11 | Event-driven | four queues, producers decoupled from the notification consumer |
| 12 | Load balancing | client-side round-robin in resolver; try `--scale product-service=3` |
| 13 | Testing | `tests/` |
| 14 | Monitoring & logging | `/health` on each service (used by Consul), structured access logs, `/routes`, cache stats |
| 15 | API versioning | *not implemented*, see below |
| 16 | Deployment & scaling | `docker compose --scale`; Kubernetes manifests not included |
| 17 | Security practices | PBKDF2 hashing, no user enumeration on login, `/internal/**` blocked at gateway + shared key, non-root containers, rate limiting, 404 instead of 403 for other users' orders, pinned dependency ranges |

## Design choices worth defending in the report

* **Database per service** – no service reads another's tables; data crosses boundaries only via APIs/events.
* **Sync where the answer is needed now, async where it isn't** – checkout needs stock *now* (REST), notifications don't (queue).
* **Different failure policies on purpose** – product page degrades gracefully without ratings; creating a review fails
  with 503 when it can't verify the product, because consistency matters more there.
* **Retry safety** – connection errors are retried for every method (the request never arrived); timeouts and 5xx are
  retried only for idempotent methods, so a `POST` is never duplicated.
* **Stateless auth** – JWT validated locally, so no call to the user service per request and no single point of failure.

## Limitations / next steps (be upfront about these in the report)

* **Config**: `.env` is shared by all containers, but changes still need a container restart. Spring Cloud Config's
  "no redeploy" behaviour would need Consul KV (watch + reload) or similar.
* **Cache**: in-process, so with several replicas each has its own copy (up to 10 minutes stale after a write on a
  *different* replica). Use Redis for a shared cache.
* **Events** are at-least-once with a new connection per publish and no outbox; a crash between DB commit and publish
  loses the event. Fine for notifications; use the transactional-outbox pattern for anything critical.
* **Checkout** compensation is best effort; a failed release is logged for manual reconciliation. A timeout during
  `reserve` can leave stock reserved without an order.
* **Gateway** rate limiting is in-memory per instance. The demo secrets in `.env` must be replaced, and TLS should be
  terminated in front of the gateway in a real deployment.
* **Not done**: API versioning (add `/v1` prefixes in the gateway routes), Kubernetes manifests, OpenTelemetry/Zipkin
  (the correlation id is the lightweight stand-in), Alembic migrations (`create_all` is used at startup).
