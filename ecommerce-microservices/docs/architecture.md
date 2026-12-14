# E-Commerce Platform: Architecture and Design

This document describes the structure and runtime behaviour of the Python e-commerce platform. It is intended to
support development, demonstrations, and the lab report. The implementation uses FastAPI, SQLAlchemy, Consul,
RabbitMQ, PostgreSQL, and Docker Compose.

The storefront brand is **Bayong ni MG**, using **bay-X** as its compact logo mark.

Download the [Word edition](ecommerce_platform_architecture.docx). Its reusable diagrams are available separately:
[system architecture](images/system_architecture.png) · [API routing and responsibilities](images/api_routing_responsibilities.png) ·
[authentication](images/authentication_flow.png) · [checkout](images/checkout_sequence.png) ·
[event pipeline](images/event_pipeline.png). The complete class diagram, including model/schema attributes and
implemented methods, is documented in [class_diagram.md](class_diagram.md) and in the Word edition.

## 1. Goals and scope

The application demonstrates independently deployable services around an online shop:

- browse and search a product catalogue;
- register and authenticate customers;
- manage a customer-specific cart and place, track, or cancel orders;
- submit product reviews and calculate rating summaries;
- publish business events for asynchronous notifications.

The storefront and admin console are same-origin web clients served by the API gateway. The primary interfaces remain
the service REST APIs. This is a teaching/demo system, not a production commerce platform.

## 2. System context

```mermaid
flowchart LR
    Browser[Storefront / Admin console / API client] -->|HTTP :8091| Gateway
    Postman[Postman] -->|HTTP :8091| Gateway
    Gateway -->|/user/*| Users[User service]
    Gateway -->|/product/*| Products[Product service]
    Gateway -->|/order/*| Orders[Order service]
    Gateway -->|/review/*| Reviews[Review service]
    Orders -->|REST: product, reserve, release| Products
    Reviews -->|REST: verify product| Products
    Products -->|REST: rating summary| Reviews
    Users -->|events| Broker[(RabbitMQ)]
    Products -->|events| Broker
    Orders -->|events| Broker
    Reviews -->|events| Broker
    Broker -->|queues| Notifications[Notification consumer]
    Products --> ProductDB[(PostgreSQL)]
    Gateway -. register / discover .-> Consul[(Consul)]
    Users -. register .-> Consul
    Products -. register .-> Consul
    Orders -. register .-> Consul
    Reviews -. register .-> Consul
    Notifications -. register .-> Consul
```

In the Compose deployment, only the gateway is published as the application entry point. Consul and RabbitMQ publish
their administration ports for local development. Service-to-service traffic uses Consul registration and discovery
instead of fixed container addresses.

## 3. Components and ownership

| Component | Responsibility | State it owns |
|---|---|---|
| `gateway` | Public entry point, storefront/admin hosting, routing, rate limiting, discovery, retry and circuit-breaker policy | In-memory route resolver and rate-limit state |
| `user-service` | Registration, login, account details and role-based user administration | User records and PBKDF2 password hashes |
| `product-service` | Catalogue, search, product administration, cache, stock reservation/release | Product records and stock |
| `order-service` | Customer carts, checkout, order lifecycle and status history | Cart items, orders, order items and order events |
| `review-service` | Create/update/delete reviews and calculate product rating summaries | Reviews and their product/user identifiers |
| `notification-service` | Consume business events and display notification output | A bounded in-memory recent-event list and counters |
| Consul | Service registration, health checks and healthy-instance discovery | Service registry |
| RabbitMQ | Durable queues for asynchronous business events | Queued messages |
| PostgreSQL | Product service's Compose database | Product tables |
| Storefront and admin console | Customer shopping flows plus product/user management, order oversight and review moderation | JWT in browser `localStorage`; cart/order data stays server-side |

Services own their schemas. A service does not query another service's tables: it calls that service's API or consumes
its events. In Compose, products use PostgreSQL with the named `pgdata` volume. User, order, and review services use
separate SQLite databases in the named `user_data`, `order_data`, and `review_data` volumes. Accounts, carts, orders,
and reviews survive ordinary container recreation, `docker compose down`, and computer restarts. Notification-service
counters and its recent-message buffer remain in memory only. A customer's cart is keyed to the account; sign in again
if the browser's JWT has expired.

## 4. Request routing and API surface

The gateway removes the first URL segment before forwarding the request:

| Public path | Destination | Service path |
|---|---|---|
| `/user/api/users/...` | `user-service` | `/api/users/...` |
| `/product/products/...` | `product-service` | `/products/...` |
| `/order/cart/...` | `order-service` | `/cart/...` |
| `/order/orders/...` | `order-service` | `/orders/...` |
| `/review/reviews/...` | `review-service` | `/reviews/...` |

Common operations through the gateway:

| Operation | Request |
|---|---|
| Register / sign in | `POST /user/api/users/register` / `POST /user/api/users/login` |
| Browse / search | `GET /product/products` / `GET /product/products/search` |
| Product detail with rating | `GET /product/products/{id}` |
| Cart | `GET /order/cart`, `POST /order/cart/items`, `DELETE /order/cart/items/{productId}` |
| Checkout / view orders | `POST /order/orders`, `GET /order/orders` |
| Cancel / progress an order | `POST /order/orders/{id}/cancel`, `PATCH /order/orders/{id}/status` |
| Review / rating | `POST /review/reviews`, `GET /review/reviews/product/{id}`, `GET /review/reviews/product/{id}/summary` |

### Admin console endpoint coverage

The gateway serves the admin console at `/admin` and the transaction register at `/admin/transactions`. The UIs use the same bearer token as the storefront. Protected
operations are authorized by the owning service; public user registration is the exception and always creates a
`CUSTOMER` account.

| Resource | Console actions and gateway routes | API limits |
|---|---|---|
| Products | List `GET /product/products`; detail `GET /product/products/{id}`; create `POST /product/products`; edit `PUT /product/products/{id}`; disable `DELETE /product/products/{id}`; status `PATCH /product/products/{id}/status` | Delete disables instead of removing the record. Disabled products are excluded from public list/search/detail and stock reservation; admins can list them with `include_disabled=true` and re-enable them. Inventory is `stock`; zero stock prevents add-to-cart |
| Users | List `GET /user/api/users`; detail `GET /user/api/users/{id}`; create `POST /user/api/users/register`; edit `PUT /user/api/users/{id}`; disable `DELETE /user/api/users/{id}`; status `PATCH /user/api/users/{id}/status` | Delete disables instead of removing the record. Disabled users cannot log in; admins can list them with `include_disabled=true` and re-enable them. List/status require ADMIN; detail/update allow self or ADMIN. Registration is public and creates CUSTOMER |
| Orders | All orders `GET /order/orders?all=true`; detail `GET /order/orders/{id}`; status `PATCH /order/orders/{id}/status`; cancel `POST /order/orders/{id}/cancel` | `all=true` and status updates require ADMIN; detail/cancel require owner or ADMIN. Checkout creates orders; there is no delete endpoint |
| Reviews | Product list `GET /review/reviews/product/{id}`; summary `GET /review/reviews/product/{id}/summary`; upsert `POST /review/reviews`; delete `DELETE /review/reviews/{review_id}` | Reads are public; upsert requires sign-in and only edits the caller's review; delete allows owner or ADMIN |

Orders are created through customer checkout. The UI does not offer actions that the APIs cannot perform, such as
deleting orders or editing a review belonging to another user.

### Transaction and disable history

The admin transaction register at `/admin/transactions` filters checkout events, later order-status updates, and
recorded user or product disable times by day, month, or year. Each checkout row lists the order's product names,
quantities, and order total; it does not imply payment, since the platform has no payment scheme. The page fetches
paginated records through the owning services and does not read their databases directly. Disabled user and product
records remain in storage and are shown in the report. Re-enabling a record does not erase its first `disabled_at`
timestamp, so its disable entry remains available in the register.

Each service also has `/health`. The gateway exposes `/routes` for the current discovered instances and circuit states.
FastAPI's `/docs` on the gateway describes gateway operations; the downstream service routes are not aggregated into
that OpenAPI document. Service docs are available when running a service directly or from a network that can reach its
container port.

## 5. Main user and service flows

### 5.1 Registration and authentication

1. The browser sends registration or login to the gateway, which routes the request to `user-service`.
2. Registration normalizes the email and stores a PBKDF2-SHA256 password hash with a random salt.
3. Login verifies the supplied password and returns an HS256 JWT with subject (user ID), email, role, issue time, and
   expiry.
4. The storefront keeps the token in browser `localStorage` and attaches it as a bearer token to subsequent requests.
5. Each protected service validates the JWT locally. Requests do not require a user-service lookup on every call.

Login failures use the same response for unknown email and wrong password. Customer tokens cannot access admin-only
operations; service authorization is enforced independently of the gateway. The user service rejects login and `/me`
for disabled accounts. Because tokens are stateless, an already-issued token can still be accepted by other services
until its expiry; immediate cross-service token revocation is not implemented.

### 5.2 Catalogue and product detail

Catalogue and search requests are handled by `product-service`. The catalogue endpoint uses a bounded in-process TTL
cache (maximum 500 entries, 600 seconds). Product writes and stock updates clear that instance's cache.

For a product detail, the product service loads the product and, unless `include_rating=false`, requests the aggregate
rating from `review-service`. If the review service is unavailable, product data is still returned and the response
sets `rating_available` to `false`. Checkout and review verification set `include_rating=false` because they need
product data, not a rating.

Products also support an optional `image_url`. Admins can save an HTTP(S) image URL with product data or upload a
JPEG, PNG, or WebP image (maximum 5 MB) with `POST /product/products/{id}/image` using multipart field `file`.
Uploaded files are stored under the `product_images` Compose volume and served publicly at
`/product/images/{filename}`; they survive container recreation and laptop restarts like the database volumes.
Product cards and details fall back to the existing category/name icon if no image is set or an image cannot load.
Image URLs are validated to allow HTTP(S) and generated same-origin upload paths; the service does not fetch remote
URLs itself.

### 5.3 Cart and checkout

Adding a cart item asks `product-service` for current product details. The order service rejects the item if the
requested quantity exceeds the reported stock and stores a price/name snapshot in the cart. The cart does not reserve
stock; checkout revalidates the current price and stock.

Checkout is a synchronous, saga-style flow:

```mermaid
sequenceDiagram
    participant Client
    participant Order as order-service
    participant Product as product-service
    participant DB as Order database
    Client->>Order: POST /orders (JWT)
    Order->>Product: Read current price and stock for each cart item
    Product-->>Order: Product details
    loop Each cart item
        Order->>Product: POST /internal/products/{id}/reserve
        Product->>Product: Conditional stock decrement (stock >= quantity)
        Product-->>Order: Reserved / conflict
    end
    Order->>DB: Save order, items and PLACED history; remove cart rows
    DB-->>Order: Commit
    Order-->>Client: 201 order response
    Order--)Order: Publish ORDER_PLACED in a background task
```

Stock is reserved with one conditional database update, so concurrent checkouts cannot decrement a product below zero.
If a later reservation or order persistence fails, the order service rolls back its database transaction and attempts
to release reservations already confirmed by the product service. Customer/admin cancellation and the distinct
`SHOP_CANCELLED` status are allowed only from `PLACED` or `CONFIRMED` and release stock. Status history records each
transition; the Admin Orders dropdown labels `SHOP_CANCELLED` as “Shop Cancellation” and offers `SHIPPED` and
`DELIVERED` in sequence.

This compensation is best effort, not a distributed transaction. If a reserve call times out after the product
service commits but before the order service receives the response, the reservation may be ambiguous. A failed
compensation is logged for manual reconciliation. Production-grade checkout would need idempotency keys, durable
saga state, and reconciliation.

### 5.4 Reviews and ratings

Before creating or updating a review, `review-service` checks that the product exists through the product API. A unique
database constraint on `(product_id, user_id)` enforces one review per user per product; another submission updates
that review. Rating summaries are calculated by grouping reviews by score and returning an average, count, and
distribution from one to five stars.

Product detail favors availability and can omit ratings during a review-service outage. Review creation favors
consistency and returns an error when it cannot verify that the product exists.

### 5.5 Asynchronous notifications

Successful writes schedule an event publish using FastAPI background tasks. The publisher declares a durable queue and
sends a persistent JSON message to one of `UserQueue`, `ProductQueue`, `OrderQueue`, or `ReviewQueue`. The
notification service consumes each queue, acknowledges handled messages, and prints a readable notification to its
container log. The business request does not wait for notification handling.

Publishing uses a new RabbitMQ connection per event and does not use a transactional outbox or publisher confirms.
Consequently, a process failure between database commit and publish can lose an event; consumer redelivery can also
result in repeated handling. Notifications are illustrative, not a durable audit record.

## 6. Discovery, gateway and resilience

At startup, each service registers its name, container address, port, and `/health` check with Consul. Registration is
renewed periodically and removed on orderly shutdown. The resolver caches healthy instances briefly and selects them
round-robin. The gateway routes by service name, not by container IP, so multiple product-service replicas can be
balanced.

The gateway and shared HTTP client apply timeouts, retries, and per-service circuit breakers. Retry behaviour avoids
duplicating writes: connection errors are retried because the request did not reach the server; timeouts and 5xx
responses are retried only for idempotent methods. The circuit breaker opens after repeated failures, allows a single
probe after its recovery period, and closes again on success. The gateway also applies an in-memory per-client-IP
sliding-window rate limit.

Each inbound request receives an `X-Request-ID` if one was not supplied. The ID is propagated to downstream requests
and included in application logs and event envelopes, making it possible to follow one request across services.

## 7. Security model

- Passwords are stored as PBKDF2-SHA256 hashes with random salts; plaintext passwords are not returned by APIs.
- JWTs are signed with HS256 and validated by each service. The JWT secret must be identical across services.
- Admin routes use role checks. Customer order lookups return 404 for another customer's order to avoid confirming its
  existence.
- Product stock reserve/release endpoints require `X-Internal-Key`. The gateway rejects paths containing `internal`,
  while the API key remains required for service-to-service calls.
- The gateway removes hop-by-hop headers, applies a configurable request rate limit, and supports configurable CORS.
- Containers run as a non-root user.

The `.env` values are demo credentials, not production secrets. This configuration has no TLS termination, distributed
rate-limit store, secret manager, or fine-grained service identity. Do not expose a demo deployment to an untrusted
network without replacing secrets and adding appropriate perimeter controls.

## 8. Configuration, persistence and deployment

Configuration is supplied through environment variables and the shared Compose `.env`; there is no dynamic config
server. Most services default to individual SQLite databases for a local run. Compose overrides the product service
database with PostgreSQL and persists that database in `pgdata`.

Start the platform from this directory:

```powershell
docker compose up --build
```

The storefront is at `http://localhost:8091/`; the admin console is at `http://localhost:8091/admin`. Sign in to the
console with an ADMIN account (the demo account is `admin@shop.example` / `admin12345`). Consul is at
`http://localhost:8500/`, and RabbitMQ management is at `http://localhost:15672/` (`guest` / `guest` in the demo
configuration). Follow notification output with:

```powershell
docker compose logs -f notification-service
```

To stop the stack, use `docker compose down`. The named PostgreSQL, user, order, and review volumes remain. Do not use
`docker compose down -v` for routine shutdown: it removes those database volumes and their data. Back up volumes
before deleting them or moving the project to another machine.
`docker compose up -d --scale product-service=3` demonstrates Consul discovery and gateway load balancing across
product replicas.

## 9. Storefront and admin console

The frontend is intentionally framework-free: `frontend/index.html`, `frontend/styles.css`, and `frontend/app.js` are
static assets copied into the gateway image. The admin console is served at `/admin` from `frontend/admin.html`,
`frontend/admin.css`, and `frontend/admin.js`; its transaction register uses `frontend/transactions.html` and
`frontend/transactions.js`. The gateway serves `/`, `/admin`, `/admin/transactions`, and `/assets/*`; API routes remain
same-origin under `/user`, `/product`, `/order`, and `/review`. This avoids a separate frontend build and CORS setup.

The browser stores only the login token and display account context; carts and orders are retrieved from their owning
services. The app includes product/category search, sign-in and registration, product details and reviews, cart
management, checkout, and order history. Product stock is the available inventory count; zero stock is marked out of
stock and add-to-cart controls are disabled. The admin console provides product and user disable/enable actions,
inventory and product-image editing (HTTP(S) URL or JPEG/PNG/WebP upload up to 5 MB), order detail/status/cancellation,
review moderation, and a date-filtered order/disable history. Product files are stored in the `product_images` named
volume; image URLs are served through the gateway.
Admin navigation is shown only to an ADMIN session, but service-side
role checks remain the security boundary. The API has no order-delete action and does not allow editing another user's
review. The demo does not include payment processing, shipping addresses, or inventory reservation before checkout.

## 10. Testing and operational checks

The pytest suite uses FastAPI's `TestClient`, isolated temporary SQLite data, and fake downstream product calls for
order/review tests. It checks service APIs, authorization, cache behaviour, order compensation and state transitions,
review aggregation, resilience, and storefront asset delivery. Run it with:

```powershell
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q
```

Useful runtime checks:

- `GET /health` on each service: process liveness used by Consul;
- `GET /routes` on the gateway: registered instances and circuit state;
- `GET /product/products/cache/stats`: product cache counters (admin JWT required);
- `docker compose logs -f notification-service`: notification consumer output. The notification service also has
  `/notifications` and `/notifications/stats` endpoints on its internal port, but they are not routed by the gateway
  or published to the host.

`/health` is a liveness check, not a full downstream dependency/readiness check. Consult container logs and `/routes`
when a dependency is unavailable.

### Postman service smoke tests

Import [`postman/service-smoke-tests.postman_collection.json`](../postman/service-smoke-tests.postman_collection.json)
into Postman. Start the stack with `docker compose up -d` and run the collection folders in order. The default
`baseUrl` is `http://localhost:8091`. In Docker Compose, only the gateway is published to the host, so the User,
Product, Order, and Review folders address each owning API through its gateway prefix. This exercises those services
independently without exposing their container ports.

The User Service folder logs in as a customer and admin, saves each JWT to a collection variable, then checks
authenticated access, missing-token `401`, and customer-to-admin `403` authorization. The Product Service folder
checks the catalogue, product detail, and admin cache statistics. Product detail includes a `rating` aggregate and a
`rating_available` boolean; when Review Service is healthy, the aggregate has `average_rating`, `review_count`, and a
one-to-five `distribution`. If the review service is unavailable, the product endpoint deliberately returns product
data with `rating_available: false`. The Review Service folder separately checks the public review list and aggregate
summary. Order Service checks authenticated cart and order reads.

Collection variables default to the seeded demo accounts and product ID `5`; adjust them for a different database.
If the database has no seeded product with that ID, set `productId` to an existing product. The Notification Service
folder is only for `scripts/run_local.sh`, which exposes port 8084. Under Compose, inspect the consumer with
`docker compose logs -f notification-service`; it is intentionally not routed through the gateway or host-published.
The existing [`postman/ecommerce.postman_collection.json`](../postman/ecommerce.postman_collection.json) covers the
broader CRUD/checkout flow and writes data, so use a disposable development database when running it.

For direct service API exploration without Compose, run `scripts/run_local.sh`; Swagger UI is available at
`http://localhost:8080/docs` (User), `:8081/docs` (Product), `:8082/docs` (Order), `:8083/docs` (Review), and
`:8084/docs` (Notification).

## 11. Design choices and known limitations

| Choice | Reason | Trade-off / next step |
|---|---|---|
| Database per service | Preserves ownership and avoids cross-service table access | Named volumes persist data locally; they still need backups and are deleted by `docker compose down -v` |
| REST for checkout and product verification | Caller needs an immediate answer about price, existence, or stock | Synchronous dependencies increase latency and propagate failures |
| RabbitMQ for notifications | Notification delivery should not block core writes | No outbox/confirm; events can be lost or repeated |
| Local JWT validation | Avoids an auth-service call on every API request | Revocation is not immediate; all services share a signing secret |
| In-process product cache | Small, dependency-free demonstration of caching | Each replica has a separate cache; cross-replica invalidation is absent |
| In-memory gateway rate limit | Demonstrates gateway throttling with no additional service | Limits reset on restart and are not shared across replicas |
| `create_all` on startup | Keeps the lab easy to run without a migration step | Schema evolution should use Alembic migrations |
| Correlation IDs and structured logs | Lightweight request tracing for the lab | Not a replacement for distributed tracing; OpenTelemetry can be added |
| Compose deployment | Repeatable local multi-service environment | Kubernetes manifests and production deployment configuration are not included |
| Unversioned service paths | Keeps the introductory API simple | Add a `/v1` route strategy before introducing breaking API changes |

Other production extensions include Redis for shared cache/rate limits, a secrets manager, TLS, automated off-host
backups for service volumes, idempotent checkout operations, transactional outbox processing, centralized
metrics, and explicit readiness probes.
