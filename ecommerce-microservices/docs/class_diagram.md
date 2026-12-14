# Class diagram: attributes and methods

This diagram documents the implemented Python classes and service-module operations. FastAPI route functions are shown
as operations on their owning service module because the codebase uses routers and module-level functions rather than
instantiated service classes. Pydantic request/response models list their validated fields. ORM model associations
marked with `user_id` or `product_id` across services are logical references; they are not cross-database foreign keys.
Framework base classes and generated framework methods are omitted.

## Domain entities

![Domain entities and their attributes](images/class_diagram_domain.png)

```mermaid
classDiagram
    direction LR

    class User {
        +int id
        +str name
        +str email
        +str password_hash
        +str role
        +datetime created_at
        +bool is_active
        +datetime? disabled_at
    }
    class Product {
        +int id
        +str name
        +str description
        +str category
        +float price
        +int stock
        +str? image_url
        +bool is_active
        +datetime? disabled_at
    }
    class CartItem {
        +int id
        +int user_id
        +int product_id
        +str product_name
        +float unit_price
        +int quantity
    }
    class Order {
        +int id
        +int user_id
        +str status
        +float total
        +datetime created_at
        +datetime updated_at
        +List~OrderItem~ items
        +List~OrderEvent~ history
    }
    class OrderItem {
        +int id
        +int order_id
        +int product_id
        +str product_name
        +float unit_price
        +int quantity
    }
    class OrderEvent {
        +int id
        +int order_id
        +str status
        +str note
        +datetime created_at
    }
    class Review {
        +int id
        +int product_id
        +int user_id
        +str user_email
        +int rating
        +str comment
        +datetime created_at
    }

    Order "1" *-- "0..*" OrderItem : items
    Order "1" *-- "0..*" OrderEvent : history
    User "1" .. "0..*" CartItem : user_id (logical)
    User "1" .. "0..*" Order : user_id (logical)
    User "1" .. "0..*" Review : user_id (logical)
    Product "1" .. "0..*" CartItem : product_id (logical)
    Product "1" .. "0..*" OrderItem : product_id (logical)
    Product "1" .. "0..*" Review : product_id (logical)
```

The order-to-item and order-to-event links are SQLAlchemy relationships with delete-orphan cascading. User and product
IDs are stored by the order/review services as identifiers; service databases remain independent.

## User service classes and operations

![User service schemas, fields, and operations](images/class_diagram_user_service.png)

```mermaid
classDiagram
    direction LR
    class User {
        +int id
        +str name
        +str email
        +str password_hash
        +str role
        +datetime created_at
        +bool is_active
        +datetime? disabled_at
    }
    class RegisterIn {
        +str name
        +str email
        +str password
    }
    class LoginIn {
        +str email
        +str password
    }
    class UserUpdate {
        +str? name
        +str? email
        +str? role
    }
    class UserStatusIn {
        +bool is_active
    }
    class UserOut {
        +int id
        +str name
        +str email
        +str role
        +bool is_active
        +datetime? disabled_at
    }
    class TokenOut {
        +str access_token
        +str token_type
        +int expires_in
    }
    class UserService {
        <<module>>
        +Settings settings
        +Engine engine
        +SessionLocal
        +get_db: Dependency
        +get_current_user: Dependency
        +require_admin: Dependency
        +APIRouter router
        +register(RegisterIn) UserOut
        +login(LoginIn) TokenOut
        +me(CurrentUser) UserOut
        +list_users(skip, limit, include_disabled) List~UserOut~
        +get_user(user_id, CurrentUser) UserOut
        +update_user(user_id, UserUpdate, CurrentUser) UserOut
        +delete_user(user_id) None
        +update_user_status(user_id, UserStatusIn) UserOut
        +_self_or_admin(user_id, CurrentUser) None
        +seed() None
        +startup() None
    }
    UserService ..> User : persists
    UserService ..> RegisterIn : accepts
    UserService ..> LoginIn : accepts
    UserService ..> UserUpdate : accepts
    UserService ..> UserStatusIn : accepts
    UserService ..> UserOut : returns
    UserService ..> TokenOut : returns
```

## Product service classes and operations

![Product service schemas, fields, and operations](images/class_diagram_product_service.png)

```mermaid
classDiagram
    direction LR
    class Product {
        +int id
        +str name
        +str description
        +str category
        +float price
        +int stock
        +str? image_url
        +bool is_active
        +datetime? disabled_at
    }
    class ProductIn {
        +str name
        +str description
        +str category
        +float price
        +int stock
        +str? image_url
        +validate_image_url(value) str?
    }
    class ProductOut {
        +int id
        +str name
        +str description
        +str category
        +float price
        +int stock
        +str? image_url
        +bool is_active
        +datetime? disabled_at
    }
    class ProductDetail {
        +dict? rating
        +bool rating_available
    }
    class QuantityIn {
        +int quantity
    }
    class ProductStatusIn {
        +bool is_active
    }
    class ProductService {
        <<module>>
        +Settings settings
        +Engine engine
        +SessionLocal
        +get_db: Dependency
        +require_admin: Dependency
        +get_optional_current_user: Dependency
        +ServiceClient client
        +StatsCache cache
        +Path IMAGE_DIR
        +int MAX_IMAGE_SIZE
        +dict IMAGE_TYPES
        +float SLOW_QUERY_SECONDS
        +APIRouter router
        +APIRouter images
        +APIRouter internal
        +list_products(skip, limit, include_disabled) List~ProductOut~
        +search_products(q, category, min_price, max_price, sort, order, skip, limit) List~ProductOut~
        +cache_stats() dict
        +get_product(product_id, include_rating, include_disabled) ProductDetail
        +create_product(ProductIn) ProductOut
        +update_product(product_id, ProductIn) ProductOut
        +upload_product_image(product_id, file) ProductOut
        +get_product_image(filename) FileResponse
        +delete_product(product_id) None
        +update_product_status(product_id, ProductStatusIn) ProductOut
        +reserve_stock(product_id, QuantityIn) dict
        +release_stock(product_id, QuantityIn) dict
        +require_internal_key(key) None
        +fetch_rating(product_id) dict?
        +image_media_type(content) str?
        +_dict(Product) dict
        +seed() None
        +startup() None
    }
    ProductService ..> Product : persists
    ProductService ..> ProductIn : accepts
    ProductService ..> ProductOut : returns
    ProductService ..> ProductDetail : returns
    ProductService ..> QuantityIn : accepts
    ProductService ..> ProductStatusIn : accepts
    ProductDetail --|> ProductOut
```

## Order service classes and operations

![Order service schemas, fields, and operations](images/class_diagram_order_service.png)

```mermaid
classDiagram
    direction LR
    class CartItem {
        +int id
        +int user_id
        +int product_id
        +str product_name
        +float unit_price
        +int quantity
    }
    class Order {
        +int id
        +int user_id
        +str status
        +float total
        +datetime created_at
        +datetime updated_at
        +List~OrderItem~ items
        +List~OrderEvent~ history
    }
    class OrderItem {
        +int id
        +int order_id
        +int product_id
        +str product_name
        +float unit_price
        +int quantity
    }
    class OrderEvent {
        +int id
        +int order_id
        +str status
        +str note
        +datetime created_at
    }
    class CartItemIn {
        +int product_id
        +int quantity
    }
    class OrderItemOut {
        +int product_id
        +str product_name
        +float unit_price
        +int quantity
    }
    class OrderEventOut {
        +str status
        +str note
        +datetime created_at
    }
    class OrderOut {
        +int id
        +int user_id
        +str status
        +float total
        +datetime created_at
        +datetime updated_at
        +List~OrderItemOut~ items
        +List~OrderEventOut~ history
    }
    class StatusIn {
        +str status
        +str note
    }
    class OrderService {
        <<module>>
        +Settings settings
        +Engine engine
        +SessionLocal
        +get_db: Dependency
        +get_current_user: Dependency
        +require_admin: Dependency
        +ServiceClient client
        +dict INTERNAL
        +APIRouter cart
        +APIRouter orders
        +get_cart(CurrentUser) dict
        +add_to_cart(CartItemIn, CurrentUser) dict
        +remove_from_cart(product_id, CurrentUser) dict
        +clear_cart(CurrentUser) dict
        +checkout(CurrentUser) OrderOut
        +list_orders(all, skip, limit, CurrentUser) List~OrderOut~
        +get_order(order_id, CurrentUser) OrderOut
        +cancel_order(order_id, CurrentUser) OrderOut
        +update_status(order_id, StatusIn) OrderOut
        +fetch_product(product_id) dict
        +release_stock(reserved) None
        +cart_view(db, user_id) dict
        +_load_order(db, order_id, CurrentUser) Order
        +_apply_status(order, status, note, db) None
        +startup() None
    }
    Order "1" *-- "0..*" OrderItem : items
    Order "1" *-- "0..*" OrderEvent : history
    OrderService ..> CartItem : persists
    OrderService ..> Order : persists
    OrderService ..> CartItemIn : accepts
    OrderService ..> StatusIn : accepts
    OrderService ..> OrderOut : returns
```

## Review service classes and operations

![Review service schemas, fields, and operations](images/class_diagram_review_service.png)

```mermaid
classDiagram
    direction LR
    class Review {
        +int id
        +int product_id
        +int user_id
        +str user_email
        +int rating
        +str comment
        +datetime created_at
    }
    class ReviewIn {
        +int product_id
        +int rating
        +str comment
    }
    class ReviewOut {
        +int id
        +int product_id
        +int user_id
        +str user_email
        +int rating
        +str comment
        +datetime created_at
    }
    class ReviewService {
        <<module>>
        +Settings settings
        +Engine engine
        +SessionLocal
        +get_db: Dependency
        +get_current_user: Dependency
        +ServiceClient client
        +APIRouter router
        +create_or_update_review(ReviewIn, CurrentUser) ReviewOut
        +my_reviews(CurrentUser) List~ReviewOut~
        +product_reviews(product_id, skip, limit) List~ReviewOut~
        +product_rating_summary(product_id) dict
        +delete_review(review_id, CurrentUser) None
        +ensure_product_exists(product_id) None
        +startup() None
    }
    ReviewService ..> Review : persists
    ReviewService ..> ReviewIn : accepts
    ReviewService ..> ReviewOut : returns
```

## Shared infrastructure and edge classes

![Shared infrastructure, gateway, and notification classes](images/class_diagram_infrastructure.png)

```mermaid
classDiagram
    direction LR
    class Settings {
        +str service_name
        +int port
        +str database_url
        +str consul_url
        +str rabbitmq_url
        +str jwt_secret
        +int jwt_ttl_minutes
        +str internal_api_key
        +bool discovery_enabled
        +bool messaging_enabled
        +str? advertise_host
        +__init__(service_name, default_port)
    }
    class CurrentUser {
        +int id
        +str email
        +str role
        +is_admin: bool «property»
    }
    class CircuitBreaker {
        +str name
        +int failure_threshold
        +float recovery_timeout
        +str state
        +int _failures
        +float _opened_at
        +bool _probe_in_flight
        +callable _clock
        +Lock _lock
        +allow() bool
        +success() None
        +failure() None
    }
    class StatsCache {
        +int maxsize
        +int ttl
        +int hits
        +int misses
        +int invalidations
        +TTLCache _cache
        +RLock _lock
        +get(key) Any?
        +set(key, value) None
        +clear() None
        +stats() dict
    }
    class Registration {
        +Settings s
        +str host
        +str service_id
        +Event _stop
        +bool _registered
        +Thread? _thread
        +start() None
        +stop() None
        +_local_ip() str
        +_payload() dict
        +_run() None
    }
    class ServiceResolver {
        +Settings s
        +float ttl
        +dict _cache
        +dict _counters
        +Lock _lock
        +instances(name, refresh) List~str~
        +ainstances(name, refresh, client) List~str~
        +pick(name, urls) str
        +_override(name) List~str~?
        +_parse(entries) List~str~
        +_fresh(name) List~str~?
        +_stale(name) List~str~
        +_store(name, urls) List~str~
        +_url(name) str
    }
    class ServiceClient {
        +ServiceResolver resolver
        +int retries
        +float backoff
        +httpx.Client _http
        +dict _breakers
        +breaker(service) CircuitBreaker
        +call(service, method, path, json, params, headers) Response
    }
    class RateLimiter {
        +int limit
        +float window
        +dict hits
        +allow(key) bool
    }
    class RequestIdMiddleware {
        +dispatch(request, call_next) Response
    }
    class _RequestIdFilter {
        +filter(record) bool
    }
    class Consumer {
        +Event _stop_event
        +__init__()
        +_on_message(channel, method, properties, body) None
        +run() None
        +stop() None
    }
    class ServiceUnavailable {
        <<exception>>
    }
    class Gateway {
        <<module>>
        +Settings settings
        +dict ROUTES
        +set HOP_BY_HOP
        +set STRIP_FROM_RESPONSE
        +set IDEMPOTENT
        +ServiceResolver resolver
        +AsyncClient http
        +dict breakers
        +RateLimiter limiter
        +Path frontend_dir
        +int ATTEMPTS
        +int MAX_PRODUCT_IMAGE_REQUEST_SIZE
        +FastAPI app
        +index() FileResponse
        +admin() FileResponse
        +admin_transactions() FileResponse
        +routes_status() dict
        +proxy(full_path, request) Response
        +shutdown() None
    }
    class SharedHelpers {
        <<module operations>>
        +create_app(settings, title, startup, shutdown, register) FastAPI
        +make_engine(url) Engine
        +startup_lock(engine, key) ContextManager
        +init_db(engine, base, retries, delay) None
        +add_missing_columns(engine, table, columns) None
        +session_dependency(session_factory) Depends
        +get_db() Session
        +_bool(name, default) bool
        +hash_password(password) str
        +verify_password(password, stored) bool
        +create_token(settings, user_id, email, role) str
        +build_auth(settings) Dependencies
        +build_event(service, event, data) dict
        +publish(settings, queue, message) bool
        +emit(background, settings, queue, event, data) None
        +setup_logging(service_name) None
    }
    class NotificationService {
        <<module>>
        +deque received
        +Counter counters
        +Consumer consumer
        +describe(event, data) str
        +handle(queue, message) None
        +startup() None
        +recent_notifications(limit) List~dict~
        +stats() dict
    }
    ServiceClient --> ServiceResolver : discovers
    ServiceClient --> CircuitBreaker : protects calls
    Gateway --> ServiceResolver : routes to instances
    Gateway --> CircuitBreaker : protects routes
    Gateway --> RateLimiter : throttles requests
    Registration --> Settings : reads configuration
    ServiceResolver --> Settings : reads configuration
    ServiceClient --> Settings : configured by
    Consumer --> NotificationService : handles events
    SharedHelpers ..> Settings : configuration
    SharedHelpers ..> CurrentUser : authentication
    SharedHelpers ..> ServiceUnavailable : maps to 503
```

`Gateway` and `NotificationService` summarize module-level state and functions. `SharedHelpers` groups functions from
`common/app_factory.py`, `common/db.py`, `common/security.py`, `common/messaging.py`, and
`common/logging_utils.py`; these are module functions in Python, not separately instantiated classes. The
The diagrams include the declared fields and methods of the project classes. Framework-generated `BaseModel`,
SQLAlchemy, and `Thread` operations are not repeated. The base classes themselves carry no project-specific fields or
methods.

![Shared edge classes and operations](images/class_diagram_infrastructure_edge.png)

## Common module operations

![Gateway, app factory, and database helper operations](images/class_diagram_platform_modules.png)

![Security, messaging, and logging helper operations](images/class_diagram_helpers.png)
